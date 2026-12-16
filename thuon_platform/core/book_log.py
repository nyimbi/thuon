# core/book_log.py
"""Book log store: books with reading lifecycle + ratings.

Distinct from reading_queue (URL/bookmark read-later triage):
this is the finished-books register — author, started/finished
dates, rating, notes — deduped by (title, author).
Dual-backend: embedded PG (booklog schema), SQLite explicit.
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
STATUSES = ('want_to_read', 'reading', 'finished', 'abandoned')


def _day(value: str, field: str) -> str:
	value = str(value or '')[:10]
	try:
		_dt.date.fromisoformat(value)
	except ValueError as exc:
		raise ValueError(f'{field} must be YYYY-MM-DD, got {value!r}') from exc
	return value


class BookLogStore(PgDualMixin):
	_pg_schema = 'booklog'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'book_log.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		ddl = (
			'CREATE TABLE IF NOT EXISTS books (id TEXT PRIMARY KEY, '
			'title TEXT NOT NULL, author TEXT NOT NULL DEFAULT \'\', '
			"status TEXT NOT NULL DEFAULT 'want_to_read', rating INTEGER, "
			"started_date TEXT NOT NULL DEFAULT '', finished_date TEXT NOT NULL DEFAULT '', "
			"notes TEXT NOT NULL DEFAULT '', tags TEXT NOT NULL DEFAULT '', "
			'created_at %s NOT NULL)')
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(ddl % 'DOUBLE PRECISION')
				conn.commit()
			self._import_legacy_tables(['books'], 'books', self.db_path)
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

	def add_book(self, title: str, author: str = '', status: str = 'want_to_read',
				 started_date: str = '', finished_date: str = '',
				 rating: int | None = None, notes: str = '', tags: str = '') -> dict:
		title = str(title or '').strip()
		if not title:
			raise ValueError('title must be non-empty')
		status = str(status or 'want_to_read').strip().lower()
		if status not in STATUSES:
			raise ValueError(f'status must be one of {STATUSES}')
		if rating is not None and not (1 <= int(rating) <= 5):
			raise ValueError('rating must be between 1 and 5')
		started = _day(started_date, 'started_date') if started_date else ''
		finished = _day(finished_date, 'finished_date') if finished_date else ''
		if started and finished and finished < started:
			raise ValueError('finished_date must not be before started_date')
		author = str(author or '').strip()
		existing = self._query(
			f'SELECT * FROM books WHERE lower(title) = lower({self._ph()}) '
			f'AND lower(author) = lower({self._ph()}) LIMIT 1',
			'SELECT * FROM books WHERE lower(title) = lower(%s) '
			'AND lower(author) = lower(%s) LIMIT 1',
			(title, author))
		if existing:
			raise ValueError(f'book already logged: {title} by {author or "?"}')
		bid = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO books (id, title, author, status, rating, started_date, '
				'finished_date, notes, tags, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
				'INSERT INTO books (id, title, author, status, rating, started_date, '
				'finished_date, notes, tags, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
				(bid, title[:300], author[:200], status,
				 None if rating is None else int(rating), started, finished,
				 str(notes or '')[:2000], str(tags or '')[:500], time.time()))
		return self._require(bid)

	def _require(self, book_id: str) -> dict:
		rows = self._query(f'SELECT * FROM books WHERE id = {self._ph()}',
						   f'SELECT * FROM books WHERE id = {self._ph()}',
						   (str(book_id or ''),))
		if not rows:
			raise ValueError(f'unknown book_id: {book_id}')
		return rows[0]

	def list_books(self, status: str = '', search: str = '') -> list[dict]:
		rows = self._query('SELECT * FROM books ORDER BY created_at',
						   'SELECT * FROM books ORDER BY created_at', ())
		if status:
			rows = [r for r in rows if str(r.get('status') or '') == status.lower()]
		q = str(search or '').strip().lower()
		if q:
			rows = [r for r in rows
					if q in str(r.get('title') or '').lower()
					or q in str(r.get('author') or '').lower()
					or q in str(r.get('notes') or '').lower()
					or q in str(r.get('tags') or '').lower()]
		return rows

	def set_status(self, book_id: str, status: str,
				   rating: int | None = None, finished_date: str = '',
				   started_date: str = '') -> dict:
		status = str(status or '').strip().lower()
		if status not in STATUSES:
			raise ValueError(f'status must be one of {STATUSES}')
		if rating is not None and not (1 <= int(rating) <= 5):
			raise ValueError('rating must be between 1 and 5')
		finished = _day(finished_date, 'finished_date') if finished_date else ''
		started = _day(started_date, 'started_date') if started_date else ''
		row = self._require(book_id)
		if status == 'reading' and not started:
			started = str(row.get('started_date') or '') \
				or _dt.date.today().isoformat()
		if status == 'finished' and not finished:
			finished = str(row.get('finished_date') or '') \
				or _dt.date.today().isoformat()
		new_started = started or str(row.get('started_date') or '')
		new_finished = finished or str(row.get('finished_date') or '')
		new_rating = int(rating) if rating is not None else row.get('rating')
		with _LOCK:
			self._modify(
				'UPDATE books SET status = ?, rating = ?, started_date = ?, '
				'finished_date = ? WHERE id = ?',
				'UPDATE books SET status = %s, rating = %s, started_date = %s, '
				'finished_date = %s WHERE id = %s',
				(status, new_rating, new_started, new_finished, str(book_id)))
		return {**row, 'status': status, 'rating': new_rating,
				'started_date': new_started, 'finished_date': new_finished}

	def delete_book(self, book_id: str) -> bool:
		with _LOCK:
			n = self._modify('DELETE FROM books WHERE id = ?',
							 'DELETE FROM books WHERE id = %s',
							 (str(book_id),))
		return n > 0

	def stats(self) -> dict:
		rows = self.list_books()
		ratings = [int(r['rating']) for r in rows if r.get('rating') is not None]
		year = str(_dt.date.today().year)
		return {'total': len(rows),
				'by_status': {s: sum(1 for r in rows if r.get('status') == s)
							  for s in STATUSES},
				'avg_rating': (round(sum(ratings) / len(ratings), 2)
							   if ratings else None),
				'finished_this_year': sum(
					1 for r in rows
					if str(r.get('finished_date') or '')[:4] == year
					and r.get('status') == 'finished'),
				'currently_reading': sum(1 for r in rows
										 if r.get('status') == 'reading')}
