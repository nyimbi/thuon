# core/watchlist.py
"""Watchlist store: films/shows to watch, watched, rated.

Distinct from reading_queue (web reading triage): this is the
media queue — wanted/watching/finished lifecycle with ratings
and watched dates, deduped by (title, kind).
Dual-backend: embedded PG (watchlist schema), SQLite explicit.
"""

from __future__ import annotations

import datetime as _dt
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()
KINDS = ('film', 'show', 'documentary', 'course', 'other')
STATUSES = ('wanted', 'watching', 'finished', 'dropped')


class WatchlistStore(PgDualMixin):
	_pg_schema = 'watchlist'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'watchlist.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		ddl = (
			'CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, '
			'title TEXT NOT NULL, kind TEXT NOT NULL DEFAULT \'film\', '
			"status TEXT NOT NULL DEFAULT 'wanted', rating INTEGER, "
			"watched_date TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', "
			"tags TEXT NOT NULL DEFAULT '', created_at %s NOT NULL)")
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(ddl % 'DOUBLE PRECISION')
				conn.commit()
			self._import_legacy_tables(['items'], 'items', self.db_path)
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

	def add_item(self, title: str, kind: str = 'film', notes: str = '',
				 tags: str = '') -> dict:
		title = str(title or '').strip()
		if not title:
			raise ValueError('title must be non-empty')
		kind = str(kind or 'film').strip().lower()
		if kind not in KINDS:
			raise ValueError(f'kind must be one of {KINDS}')
		existing = self._query(
			f'SELECT * FROM items WHERE lower(title) = lower({self._ph()}) '
			f'AND kind = {self._ph()} LIMIT 1',
			'SELECT * FROM items WHERE lower(title) = lower(%s) '
			'AND kind = %s LIMIT 1',
			(title, kind))
		if existing:
			raise ValueError(f'item already on watchlist: {title} ({kind})')
		iid = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO items (id, title, kind, status, rating, watched_date, '
				'notes, tags, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
				'INSERT INTO items (id, title, kind, status, rating, watched_date, '
				'notes, tags, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)',
				(iid, title[:300], kind, 'wanted', None, '',
				 str(notes or '')[:2000], str(tags or '')[:500], time.time()))
		return self._require(iid)

	def _require(self, item_id: str) -> dict:
		rows = self._query(f'SELECT * FROM items WHERE id = {self._ph()}',
						   f'SELECT * FROM items WHERE id = {self._ph()}',
						   (str(item_id or ''),))
		if not rows:
			raise ValueError(f'unknown item_id: {item_id}')
		return rows[0]

	def list_items(self, status: str = '', kind: str = '',
				   search: str = '') -> list[dict]:
		rows = self._query('SELECT * FROM items ORDER BY created_at',
						   'SELECT * FROM items ORDER BY created_at', ())
		if status:
			rows = [r for r in rows if str(r.get('status') or '') == status.lower()]
		if kind:
			rows = [r for r in rows if str(r.get('kind') or '') == kind.lower()]
		q = str(search or '').strip().lower()
		if q:
			rows = [r for r in rows
					if q in str(r.get('title') or '').lower()
					or q in str(r.get('notes') or '').lower()
					or q in str(r.get('tags') or '').lower()]
		return rows

	def set_status(self, item_id: str, status: str,
				   rating: int | None = None, watched_date: str = '') -> dict:
		status = str(status or '').strip().lower()
		if status not in STATUSES:
			raise ValueError(f'status must be one of {STATUSES}')
		if rating is not None and not (1 <= int(rating) <= 5):
			raise ValueError('rating must be between 1 and 5')
		when = str(watched_date or '')[:10]
		if when:
			try:
				_dt.date.fromisoformat(when)
			except ValueError as exc:
				raise ValueError(
					f'watched_date must be YYYY-MM-DD, got {watched_date!r}') from exc
		row = self._require(item_id)
		if status == 'finished' and not when:
			when = str(row.get('watched_date') or '') \
				or _dt.date.today().isoformat()
		new_rating = int(rating) if rating is not None else row.get('rating')
		with _LOCK:
			self._modify(
				'UPDATE items SET status = ?, rating = ?, watched_date = ? WHERE id = ?',
				'UPDATE items SET status = %s, rating = %s, watched_date = %s '
				'WHERE id = %s',
				(status, new_rating, when, str(item_id)))
		return {**row, 'status': status, 'rating': new_rating,
				'watched_date': when}

	def delete_item(self, item_id: str) -> bool:
		with _LOCK:
			n = self._modify('DELETE FROM items WHERE id = ?',
							 'DELETE FROM items WHERE id = %s',
							 (str(item_id),))
		return n > 0

	def stats(self) -> dict:
		rows = self.list_items()
		ratings = [int(r['rating']) for r in rows if r.get('rating') is not None]
		year = str(_dt.date.today().year)
		return {'total': len(rows),
				'by_status': {s: sum(1 for r in rows if r.get('status') == s)
							  for s in STATUSES},
				'by_kind': {k: sum(1 for r in rows if r.get('kind') == k)
							for k in KINDS},
				'avg_rating': (round(sum(ratings) / len(ratings), 2)
							   if ratings else None),
				'finished_this_year': sum(
					1 for r in rows
					if str(r.get('watched_date') or '')[:4] == year
					and r.get('status') == 'finished')}
