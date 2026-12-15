# core/inbox_triage.py
"""Inbox triage store: scored messages with buckets and draft replies.

Priority is deterministic signal-scoring (urgency language, direct
question, VIP sender, newsletter markers, age) — the reasons are
stored with every score so "why is this P1?" is always answerable.
Draft replies are templates by bucket; an injected ai_engine may
polish wording at the cap layer, but the stored draft is the
deterministic one. Sending stays with connectors caps.
Dual-backend: embedded PG (inbox schema), SQLite explicit.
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
STATUSES = ('new', 'triaged', 'done', 'archived')
_URGENT = ('urgent', 'asap', 'action required', 'action needed', 'overdue',
		   'deadline', 'final notice', 'past due', 'immediate')
_NEWSLETTER = ('unsubscribe', '% off', 'sale ends', 'newsletter', 'promotion',
			   'discount', 'deal of', 'limited time', 'webinar')
_QUESTION_HINTS = ('?', 'could you', 'can you', 'please confirm', 'please reply',
				   'your thoughts')


def score_message(subject: str, sender: str, snippet: str,
				  vip_senders: list[str] | None = None,
				  received_at: _dt.datetime | None = None,
				  now: _dt.datetime | None = None) -> dict:
	now = now or _dt.datetime.now(_dt.timezone.utc)
	text = f'{subject or ""} {snippet or ""}'.lower()
	score = 10
	reasons: list[str] = []
	if any(u in text for u in _URGENT):
		score += 50
		reasons.append('urgency language')
	if '?' in str(subject or '') or any(q in text for q in _QUESTION_HINTS):
		score += 15
		reasons.append('asks a question')
	sender_l = str(sender or '').lower()
	for vip in vip_senders or []:
		if vip and vip.lower() in sender_l:
			score += 25
			reasons.append(f'VIP sender ({vip})')
			break
	if any(n in text for n in _NEWSLETTER):
		score -= 30
		reasons.append('newsletter/promotion markers')
	if received_at is not None:
		age_h = (now - received_at).total_seconds() / 3600.0
		if age_h > 72:
			score += 10
			reasons.append('waiting >72h')
		elif age_h > 24:
			score += 5
			reasons.append('waiting >24h')
	score = max(0, min(100, score))
	bucket = ('high' if score >= 60 else 'medium' if score >= 35 else
			  'newsletter' if any(n in text for n in _NEWSLETTER) else 'low')
	return {'score': score, 'bucket': bucket, 'reasons': reasons}


def draft_reply(subject: str, sender: str, bucket: str) -> str:
	first = str(sender or '').split('<')[0].strip().title() or 'there'
	subj = str(subject or '').strip()
	if bucket == 'high':
		return (f'Hi {first},\n\nThank you — noted on “{subj}”. '
				'I will review and respond in detail today.\n\nBest regards')
	if bucket == 'newsletter':
		return ''
	return (f'Hi {first},\n\nThanks for your message about “{subj}”. '
			'I will take a look and get back to you shortly.\n\nBest regards')


class InboxTriageStore(PgDualMixin):
	_pg_schema = 'inbox'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'inbox.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, '
					'msg_key TEXT NOT NULL UNIQUE, subject TEXT NOT NULL DEFAULT \'\', '
					"sender TEXT NOT NULL DEFAULT '', snippet TEXT NOT NULL DEFAULT '', "
					'received_at DOUBLE PRECISION, score INTEGER NOT NULL DEFAULT 0, '
					"bucket TEXT NOT NULL DEFAULT 'low', reasons TEXT NOT NULL DEFAULT '[]', "
					"status TEXT NOT NULL DEFAULT 'new', draft TEXT NOT NULL DEFAULT '', "
					'created_at DOUBLE PRECISION NOT NULL)')
				conn.commit()
			self._import_legacy_tables(['items'], 'items', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, '
					'msg_key TEXT NOT NULL UNIQUE, subject TEXT NOT NULL DEFAULT \'\', '
					"sender TEXT NOT NULL DEFAULT '', snippet TEXT NOT NULL DEFAULT '', "
					'received_at REAL, score INTEGER NOT NULL DEFAULT 0, '
					"bucket TEXT NOT NULL DEFAULT 'low', reasons TEXT NOT NULL DEFAULT '[]', "
					"status TEXT NOT NULL DEFAULT 'new', draft TEXT NOT NULL DEFAULT '', "
					'created_at REAL NOT NULL)')

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def ingest(self, messages: list[dict], vip_senders: list[str] | None = None,
			   now: _dt.datetime | None = None) -> dict:
		added = skipped = 0
		for m in messages or []:
			key = str(m.get('id') or m.get('msg_key') or '').strip()
			subject = str(m.get('subject') or '')[:500]
			sender = str(m.get('from') or m.get('sender') or '')[:300]
			snippet = str(m.get('snippet') or m.get('bodyPreview')
						  or m.get('body') or '')[:2000]
			if not key:
				key = f'hash:{abs(hash((subject, sender, snippet[:80]))):x}'
			existing = self._query(
				f'SELECT id FROM items WHERE msg_key = {self._ph()}',
				f'SELECT id FROM items WHERE msg_key = {self._ph()}', (key,))
			if existing:
				skipped += 1
				continue
			received = m.get('_received_dt')
			if received is None and m.get('date'):
				try:
					received = _dt.datetime.fromisoformat(
						str(m['date']).replace('Z', '+00:00'))
					if received.tzinfo is None:
						received = received.replace(tzinfo=_dt.timezone.utc)
				except ValueError:
					received = None
			scored = score_message(subject, sender, snippet,
								   vip_senders=vip_senders,
								   received_at=received, now=now)
			iid = uuid.uuid4().hex[:12]
			row = {'id': iid, 'msg_key': key[:500], 'subject': subject,
				   'sender': sender, 'snippet': snippet,
				   'received_at': received.timestamp() if received else None,
				   'score': scored['score'], 'bucket': scored['bucket'],
				   'reasons': json.dumps(scored['reasons']),
				   'status': 'new',
				   'draft': draft_reply(subject, sender, scored['bucket']),
				   'created_at': time.time()}
			sql = ('INSERT INTO items (id, msg_key, subject, sender, snippet, received_at, '
				   'score, bucket, reasons, status, draft, created_at) '
				   'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)' if self._pg else
				   'INSERT INTO items (id, msg_key, subject, sender, snippet, received_at, '
				   'score, bucket, reasons, status, draft, created_at) '
				   'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)')
			with _LOCK:
				self._modify(sql, sql, tuple(row.values()))
			added += 1
		return {'added': added, 'skipped_duplicates': skipped}

	def _decode(self, rows: list[dict]) -> list[dict]:
		for r in rows:
			try:
				r['reasons'] = json.loads(str(r.get('reasons') or '[]'))
			except (TypeError, ValueError):
				r['reasons'] = []
		return rows

	def items(self, bucket: str = '', status: str = 'new',
			  limit: int = 50) -> list[dict]:
		rows = self._query('SELECT * FROM items ORDER BY score DESC, created_at DESC',
						   'SELECT * FROM items ORDER BY score DESC, created_at DESC')
		if status:
			rows = [r for r in rows if str(r.get('status') or '') == status.lower()]
		if bucket:
			rows = [r for r in rows if str(r.get('bucket') or '') == bucket.lower()]
		return self._decode(rows)[:int(limit)]

	def get_item(self, item_id: str) -> dict | None:
		rows = self._query(f'SELECT * FROM items WHERE id = {self._ph()}',
						   f'SELECT * FROM items WHERE id = {self._ph()}',
						   (str(item_id or ''),))
		return self._decode(rows)[0] if rows else None

	def set_status(self, item_id: str, status: str) -> dict:
		status = str(status or '').strip().lower()
		if status not in STATUSES:
			raise ValueError(f'status must be one of {STATUSES}')
		row = self.get_item(item_id)
		if row is None:
			raise ValueError(f'unknown item_id: {item_id}')
		with _LOCK:
			self._modify('UPDATE items SET status = ? WHERE id = ?',
						 'UPDATE items SET status = %s WHERE id = %s',
						 (status, str(item_id)))
		return {**row, 'status': status}

	def stats(self) -> dict:
		rows = self._query('SELECT * FROM items', 'SELECT * FROM items')
		by_bucket: dict[str, int] = {}
		new_count = 0
		for r in rows:
			by_bucket[str(r.get('bucket') or 'low')] = \
				by_bucket.get(str(r.get('bucket') or 'low'), 0) + 1
			if str(r.get('status') or '') == 'new':
				new_count += 1
		return {'total': len(rows), 'new': new_count, 'by_bucket': by_bucket}
