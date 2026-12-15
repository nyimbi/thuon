# core/journal.py
"""Journal store: morning/evening/free entries with optional mood,
the substrate behind the journal capability."""

from __future__ import annotations

import sqlite3
import threading
import time
import uuid
from datetime import date, timedelta
from pathlib import Path

_LOCK = threading.RLock()
_KINDS = {'morning', 'evening', 'free'}


from core.pg_runtime import PgDualMixin


class JournalStore(PgDualMixin):
	_pg_schema = 'journal'  # vs accounting.journal_entries -- same table name
	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'journal.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS journal_entries ('
					'id TEXT PRIMARY KEY, entry_date TEXT NOT NULL, kind TEXT NOT NULL, '
					'text TEXT NOT NULL, mood TEXT NOT NULL DEFAULT \'\', '
					'created_at DOUBLE PRECISION NOT NULL)')
				conn.commit()
			self._import_legacy_tables(['journal_entries'], 'journal_entries', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS journal_entries ('
					'id TEXT PRIMARY KEY, entry_date TEXT NOT NULL, kind TEXT NOT NULL, '
					'text TEXT NOT NULL, mood TEXT NOT NULL DEFAULT "", created_at REAL NOT NULL)')

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		return conn

	def add(self, kind: str, text: str, mood: str = '', entry_date: str = '') -> dict:
		kind = str(kind or 'free').strip().lower()
		if kind not in _KINDS:
			raise ValueError(f'kind must be one of {sorted(_KINDS)}')
		if not str(text or '').strip():
			raise ValueError('text must be non-empty')
		day = str(entry_date or date.today().isoformat())[:10]
		try:
			date.fromisoformat(day)
		except ValueError as exc:
			raise ValueError('entry_date must be YYYY-MM-DD') from exc
		eid = uuid.uuid4().hex[:12]
		row = {'id': eid, 'entry_date': day, 'kind': kind, 'text': str(text)[:8000],
			   'mood': str(mood or '')[:60], 'created_at': time.time()}
		with _LOCK:
			self._modify(
				'INSERT INTO journal_entries (id, entry_date, kind, text, mood, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?)',
				'INSERT INTO journal_entries (id, entry_date, kind, text, mood, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s)',
				(row['id'], row['entry_date'], row['kind'], row['text'], row['mood'], row['created_at']))
		return row

	def list_entries(self, kind: str = '', days: int = 7, limit: int = 100) -> list[dict]:
		ph = '%s' if self._pg else '?'
		since = (date.today() - timedelta(days=max(0, int(days)) - 1)).isoformat()
		sql = f'SELECT * FROM journal_entries WHERE entry_date >= {ph}'
		params: list = [since]
		if kind:
			sql += f' AND kind = {ph}'
			params.append(str(kind))
		sql += f' ORDER BY entry_date, created_at LIMIT {ph}'
		params.append(int(limit))
		return self._query(sql, sql, params)

	def week_review(self, days: int = 7) -> dict:
		entries = self.list_entries(days=int(days), limit=500)
		by_kind: dict[str, int] = {}
		by_mood: dict[str, int] = {}
		for e in entries:
			by_kind[str(e['kind'])] = by_kind.get(str(e['kind']), 0) + 1
			if e.get('mood'):
				by_mood[str(e['mood'])] = by_mood.get(str(e['mood']), 0) + 1
		days_covered = len({str(e['entry_date']) for e in entries})
		return {'entries': entries, 'count': len(entries), 'by_kind': by_kind,
				'by_mood': by_mood, 'days_covered': days_covered,
				'window_days': int(days)}
