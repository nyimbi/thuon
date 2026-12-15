# core/reading_queue.py
"""Reading queue store: read-later triage over saved links.

Items arrive manually or via bulk bookmark import (Chrome export
parsed by bookmark_import.parse_bookmarks). Dedupe is by URL —
re-adding an existing URL returns the existing row flagged
`duplicate`. Triage ordering is deterministic: status, then
priority (1=now … 5=someday) desc-by-urgency (lower number first),
then oldest first. Status lifecycle queue→reading→done/archived
with timestamps. Dual-backend: embedded PG (reading schema),
SQLite explicit.
"""

from __future__ import annotations

import sqlite3
import threading
import time
import uuid
from pathlib import Path

from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()
STATUSES = ('queue', 'reading', 'done', 'archived')


class ReadingQueueStore(PgDualMixin):
	_pg_schema = 'reading'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'reading.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, '
					'url TEXT NOT NULL UNIQUE, title TEXT NOT NULL DEFAULT \'\', '
					"source TEXT NOT NULL DEFAULT 'manual', tags TEXT NOT NULL DEFAULT '', "
					'priority INTEGER NOT NULL DEFAULT 3, est_minutes INTEGER, '
					"status TEXT NOT NULL DEFAULT 'queue', "
					'added_at DOUBLE PRECISION NOT NULL, started_at DOUBLE PRECISION, '
					'finished_at DOUBLE PRECISION, notes TEXT NOT NULL DEFAULT \'\')')
				cur.execute('CREATE INDEX IF NOT EXISTS idx_reading_status '
							'ON items(status, priority, added_at)')
				conn.commit()
			self._import_legacy_tables(['items'], 'items', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS items (
						id TEXT PRIMARY KEY, url TEXT NOT NULL UNIQUE,
						title TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT 'manual',
						tags TEXT NOT NULL DEFAULT '', priority INTEGER NOT NULL DEFAULT 3,
						est_minutes INTEGER, status TEXT NOT NULL DEFAULT 'queue',
						added_at REAL NOT NULL, started_at REAL, finished_at REAL,
						notes TEXT NOT NULL DEFAULT '');
					CREATE INDEX IF NOT EXISTS idx_reading_status
						ON items(status, priority, added_at);
					""")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def _by_url(self, url: str) -> dict | None:
		rows = self._query(f'SELECT * FROM items WHERE url = {self._ph()}',
						   f'SELECT * FROM items WHERE url = {self._ph()}',
						   (str(url or ''),))
		return rows[0] if rows else None

	def add_item(self, url: str, title: str = '', source: str = 'manual',
				 tags: str = '', priority: int = 3, est_minutes=None,
				 notes: str = '') -> dict:
		url = str(url or '').strip()
		if not url.startswith(('http://', 'https://')):
			raise ValueError('url must start with http:// or https://')
		existing = self._by_url(url)
		if existing is not None:
			return {**existing, 'duplicate': True}
		est = None
		if est_minutes is not None and str(est_minutes).strip() != '':
			try:
				est = max(0, int(float(est_minutes)))
			except (ValueError, TypeError):
				raise ValueError('est_minutes must be a number') from None
		iid = uuid.uuid4().hex[:12]
		row = {'id': iid, 'url': url[:2000],
			   'title': str(title or '')[:500],
			   'source': str(source or 'manual')[:120],
			   'tags': str(tags or '')[:300].lower(),
			   'priority': max(1, min(5, int(priority or 3))),
			   'est_minutes': est, 'status': 'queue',
			   'added_at': time.time(), 'started_at': None,
			   'finished_at': None, 'notes': str(notes or '')[:1000]}
		sql = ('INSERT INTO items (id, url, title, source, tags, priority, est_minutes, '
			   'status, added_at, started_at, finished_at, notes) '
			   'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO items (id, url, title, source, tags, priority, est_minutes, '
			   'status, added_at, started_at, finished_at, notes) '
			   'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return {**row, 'duplicate': False}

	def bulk_add(self, entries: list[dict], source: str = 'bookmarks') -> dict:
		added = skipped = 0
		for e in entries:
			out = self.add_item(e.get('url') or '', title=e.get('title') or '',
								source=source, tags=e.get('folder') or '')
			if out.get('duplicate'):
				skipped += 1
			else:
				added += 1
		return {'added': added, 'skipped_duplicates': skipped}

	def list_items(self, status: str = '', limit: int = 100) -> list[dict]:
		rows = self._query('SELECT * FROM items ORDER BY priority ASC, added_at ASC',
						   'SELECT * FROM items ORDER BY priority ASC, added_at ASC')
		if status:
			rows = [r for r in rows if str(r.get('status') or '') == str(status).lower()]
		return rows[:int(limit)]

	def next_up(self, limit: int = 5) -> list[dict]:
		rows = self.list_items(status='', limit=10000)
		rank = {'reading': 0, 'queue': 1}
		rows = [r for r in rows if r.get('status') in rank]
		rows.sort(key=lambda r: (rank[str(r['status'])], int(r.get('priority') or 3),
								 float(r.get('added_at') or 0)))
		return rows[:int(limit)]

	def set_status(self, item_id: str, status: str) -> dict:
		status = str(status or '').strip().lower()
		if status not in STATUSES:
			raise ValueError(f'status must be one of {STATUSES}')
		rows = self._query(f'SELECT * FROM items WHERE id = {self._ph()}',
						   f'SELECT * FROM items WHERE id = {self._ph()}',
						   (str(item_id or ''),))
		if not rows:
			raise ValueError(f'unknown item_id: {item_id}')
		now = time.time()
		updates: dict[str, object] = {'status': status}
		if status == 'reading' and rows[0].get('started_at') is None:
			updates['started_at'] = now
		if status in ('done', 'archived'):
			updates['finished_at'] = now
		cols = ', '.join(f'{k} = ?' if not self._pg else f'{k} = %s' for k in updates)
		params = tuple(updates.values()) + (str(item_id),)
		with _LOCK:
			self._modify(f'UPDATE items SET {cols} WHERE id = {self._ph()}',
						 f'UPDATE items SET {cols} WHERE id = {self._ph()}',
						 params)
		return {**rows[0], **updates}

	def stats(self) -> dict:
		rows = self._query('SELECT * FROM items', 'SELECT * FROM items')
		by_status = {s: 0 for s in STATUSES}
		for r in rows:
			by_status[str(r.get('status') or 'queue')] = \
				by_status.get(str(r.get('status') or 'queue'), 0) + 1
		queued = [r for r in rows if r.get('status') == 'queue']
		oldest_age = None
		if queued:
			oldest = min(float(r.get('added_at') or 0) for r in queued)
			oldest_age = round((time.time() - oldest) / 86400.0, 1)
		week_ago = time.time() - 7 * 86400
		done_week = sum(1 for r in rows if r.get('status') == 'done'
						and (r.get('finished_at') or 0) >= week_ago)
		return {'total': len(rows), 'by_status': by_status,
				'oldest_queued_days': oldest_age, 'done_last_7d': done_week}
