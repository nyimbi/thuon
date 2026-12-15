# core/glossary.py
"""Canonical definition glossary (kb-structure item 7).

One definition per term, stored once, so "runway" / "active client"
mean the same thing in every prompt. Definitions are user-authored
(or user-confirmed); the store never invents them. `prompt_block()`
renders matching terms for context injection (notebook/finance/
strategy prompts consume it opportunistically).

Dual-backend: embedded PG (glossary schema) by default in
production, SQLite for explicit paths (tests).
"""

from __future__ import annotations

import re
import sqlite3
import threading
import time
from pathlib import Path

from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()


def _key(term: str) -> str:
	return re.sub(r'\s+', ' ', str(term or '').strip().lower())


class GlossaryStore(PgDualMixin):
	_pg_schema = 'glossary'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'glossary.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS terms (term_key TEXT PRIMARY KEY, '
					'term TEXT NOT NULL, definition TEXT NOT NULL, '
					"source TEXT NOT NULL DEFAULT '', updated_at DOUBLE PRECISION NOT NULL)")
				conn.commit()
			self._import_legacy_tables(['terms'], 'terms', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS terms (term_key TEXT PRIMARY KEY, '
					'term TEXT NOT NULL, definition TEXT NOT NULL, '
					"source TEXT NOT NULL DEFAULT '', updated_at REAL NOT NULL)")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def define(self, term: str, definition: str, source: str = '') -> dict:
		term = re.sub(r'\s+', ' ', str(term or '').strip())
		definition = str(definition or '').strip()
		if not term or not definition:
			raise ValueError('term and definition must be non-empty')
		row = {'term_key': _key(term), 'term': term,
			   'definition': definition[:2000], 'source': str(source or '')[:200],
			   'updated_at': time.time()}
		if self._pg:
			sql = ('INSERT INTO terms (term_key, term, definition, source, updated_at) '
				   'VALUES (%s, %s, %s, %s, %s) ON CONFLICT (term_key) DO UPDATE SET '
				   'term = EXCLUDED.term, definition = EXCLUDED.definition, '
                   'source = EXCLUDED.source, updated_at = EXCLUDED.updated_at')
		else:
			sql = ('INSERT INTO terms (term_key, term, definition, source, updated_at) '
				   'VALUES (?, ?, ?, ?, ?) ON CONFLICT(term_key) DO UPDATE SET '
				   'term = excluded.term, definition = excluded.definition, '
                   'source = excluded.source, updated_at = excluded.updated_at')
		with _LOCK:
			self._modify(sql, sql, (row['term_key'], row['term'], row['definition'],
									row['source'], row['updated_at']))
		return row

	def lookup(self, term: str) -> dict | None:
		ph = '%s' if self._pg else '?'
		rows = self._query(f'SELECT * FROM terms WHERE term_key = {ph}',
						   f'SELECT * FROM terms WHERE term_key = {ph}',
						   (_key(term),))
		return rows[0] if rows else None

	def list_terms(self, limit: int = 100) -> list[dict]:
		sql = 'SELECT * FROM terms ORDER BY term_key LIMIT %s' if self._pg \
			else 'SELECT * FROM terms ORDER BY term_key LIMIT ?'
		return self._query(sql, sql, (int(limit),))

	def matching(self, text: str) -> list[dict]:
		"""Glossary terms whose (multi-word) term appears in text."""
		hay = _key(text)
		return [r for r in self.list_terms(limit=1000)
				if r.get('term_key') and r['term_key'] in hay]

	def prompt_block(self, text: str = '', limit: int = 10) -> str:
		rows = self.matching(text) if text else self.list_terms(limit=limit)
		if not rows:
			return ''
		lines = [f"- {r['term']}: {r['definition']}" for r in rows[:limit]]
		return 'Glossary (canonical definitions):\n' + '\n'.join(lines)
