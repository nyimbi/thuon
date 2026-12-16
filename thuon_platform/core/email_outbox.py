# core/email_outbox.py
"""Email outbox store: scheduled sends awaiting their moment.

Queued mail is immutable after queueing (no edit path — cancel
and re-queue instead), so an effects approval captured at queue
time stays meaningful when the scheduler flushes. Failed sends
retry up to MAX_ATTEMPTS, then park as 'failed' for inspection.
Dual-backend: embedded PG (outbox schema), SQLite explicit.
"""

from __future__ import annotations

import datetime as _dt
import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()
MAX_ATTEMPTS = 3


def _parse_when(value: str) -> _dt.datetime:
	value = str(value or '').strip()
	try:
		when = _dt.datetime.fromisoformat(value)
	except ValueError as exc:
		raise ValueError(
			f'send_at must be an ISO datetime, got {value!r}') from exc
	if when.tzinfo is None:
		when = when.replace(tzinfo=_dt.timezone.utc)
	return when


class EmailOutboxStore(PgDualMixin):
	_pg_schema = 'outbox'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'email_outbox.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		ddl = (
			'CREATE TABLE IF NOT EXISTS queued_emails (id TEXT PRIMARY KEY, '
			'to_addrs TEXT NOT NULL, cc TEXT NOT NULL DEFAULT \'\', '
			'subject TEXT NOT NULL, body TEXT NOT NULL, '
			"html_body TEXT NOT NULL DEFAULT '', attachments TEXT NOT NULL DEFAULT '[]', "
			"send_at TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued', "
			'attempts INTEGER NOT NULL DEFAULT 0, '
			"last_error TEXT NOT NULL DEFAULT '', sent_at TEXT NOT NULL DEFAULT '', "
			'created_at %s NOT NULL)')
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(ddl % 'DOUBLE PRECISION')
				conn.commit()
			self._import_legacy_tables(['queued_emails'], 'queued_emails',
									   self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(ddl % 'REAL')

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def queue_email(self, to: str, subject: str, body: str, send_at: str,
					cc: str = '', html_body: str = '',
					attachments: list | None = None) -> dict:
		when = _parse_when(send_at)
		qid = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO queued_emails (id, to_addrs, cc, subject, body, '
				'html_body, attachments, send_at, status, attempts, last_error, '
				'sent_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
				'INSERT INTO queued_emails (id, to_addrs, cc, subject, body, '
				'html_body, attachments, send_at, status, attempts, last_error, '
				'sent_at, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
				(qid, str(to or '')[:2000], str(cc or '')[:2000],
				 str(subject or '')[:500], str(body or '')[:100000],
				 str(html_body or '')[:100000],
				 json.dumps([str(a) for a in (attachments or [])]),
				 when.isoformat(), 'queued', 0, '', '', time.time()))
		return self._require(qid)

	def _require(self, qid: str) -> dict:
		rows = self._query(
			f'SELECT * FROM queued_emails WHERE id = {self._ph()}',
			'SELECT * FROM queued_emails WHERE id = %s',
			(str(qid or ''),))
		if not rows:
			raise ValueError(f'unknown queued email_id: {qid}')
		return self._decode(rows[0])

	@staticmethod
	def _decode(row: dict) -> dict:
		try:
			row['attachments'] = json.loads(row.get('attachments') or '[]')
		except (TypeError, ValueError):
			row['attachments'] = []
		return row

	def list_queued(self, status: str = 'queued') -> list[dict]:
		rows = self._query(
			'SELECT * FROM queued_emails ORDER BY send_at, created_at',
			'SELECT * FROM queued_emails ORDER BY send_at, created_at', ())
		if status:
			rows = [r for r in rows if str(r.get('status') or '') == status.lower()]
		return [self._decode(dict(r)) for r in rows]

	def cancel(self, qid: str) -> dict:
		row = self._require(qid)
		if row.get('status') != 'queued':
			raise ValueError(f"cannot cancel email in status {row.get('status')!r}")
		with _LOCK:
			self._modify(
				"UPDATE queued_emails SET status = 'cancelled' WHERE id = ?",
				"UPDATE queued_emails SET status = 'cancelled' WHERE id = %s",
				(str(qid),))
		return {**row, 'status': 'cancelled', 'attachments': row['attachments']}

	def due(self, now: _dt.datetime | None = None) -> list[dict]:
		now = now or _dt.datetime.now(_dt.timezone.utc)
		out = []
		for r in self.list_queued(status='queued'):
			try:
				when = _parse_when(str(r.get('send_at') or ''))
			except ValueError:
				continue
			if when <= now:
				out.append(r)
		return out

	def _record_attempt(self, qid: str, ok: bool, error: str = '') -> None:
		row = self._require(qid)
		attempts = int(row.get('attempts') or 0) + 1
		if ok:
			status, sent_at, last_error = 'sent', _dt.datetime.now(
				_dt.timezone.utc).isoformat(), ''
		elif attempts >= MAX_ATTEMPTS:
			status, sent_at, last_error = 'failed', '', str(error)[:500]
		else:
			status, sent_at, last_error = 'queued', '', str(error)[:500]
		with _LOCK:
			self._modify(
				'UPDATE queued_emails SET status = ?, attempts = ?, sent_at = ?, '
				'last_error = ? WHERE id = ?',
				'UPDATE queued_emails SET status = %s, attempts = %s, sent_at = %s, '
				'last_error = %s WHERE id = %s',
				(status, attempts, sent_at, last_error, str(qid)))

	def flush_due(self, sender, now: _dt.datetime | None = None) -> dict:
		"""Send every due queued email via sender(row) -> result dict.

		Per-item isolation: one failure never aborts the batch.
		Returns {'sent': n, 'failed': n, 'retried': n, 'skipped': n}."""
		sent = failed = retried = 0
		for row in self.due(now=now):
			try:
				result = sender(row)
				ok = isinstance(result, dict) and result.get('status') == 'success'
				error = '' if ok else str(
					(result or {}).get('error') or 'send failed')
			except Exception as exc:
				ok, error = False, f'{type(exc).__name__}: {exc}'
			self._record_attempt(str(row['id']), ok, error)
			if ok:
				sent += 1
			elif int(row.get('attempts') or 0) + 1 >= MAX_ATTEMPTS:
				failed += 1
			else:
				retried += 1
		return {'sent': sent, 'failed': failed, 'retried': retried}


def flush_outbox(sender=None) -> dict:
	"""Scheduler entry: flush due mail through the SMTP sender."""
	if sender is None:
		from tools.email_sender import EmailSender

		sender = lambda row: EmailSender().send(  # noqa: E731
			row.get('to_addrs') or '', row.get('subject') or '',
			row.get('body') or '', attachments=row.get('attachments') or [],
			cc=row.get('cc') or '', html_body=row.get('html_body') or '')
	return EmailOutboxStore().flush_due(sender)
