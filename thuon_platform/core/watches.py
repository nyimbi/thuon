# core/watches.py
"""Watch (responsibility) entity store — the proactive-agent substrate
from docs/plans/proactive-agents-duet-dots-lessons.md: a named standing
mandate over sources, checked on a cadence, alerting only when the
underlying state changes.

One SQLite file (watches.db), the deadlines/job_scheduler store
pattern. The cap (capabilities/watch.py) interprets mandates; this
store only persists them plus last-run diff state.
"""

from __future__ import annotations

import sqlite3
import threading
import time
import uuid
from pathlib import Path

_LOCK = threading.Lock()


from core.pg_runtime import PgDualMixin


class WatchStore(PgDualMixin):
	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'watches.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS watches (id TEXT PRIMARY KEY, '
					'name TEXT NOT NULL UNIQUE, mandate TEXT NOT NULL, '
					'collection TEXT NOT NULL DEFAULT \'\', '
					'cadence_minutes INTEGER NOT NULL DEFAULT 60, '
					'alert_threshold TEXT NOT NULL DEFAULT \'\', '
					'prohibitions TEXT NOT NULL DEFAULT \'\', '
					'last_run_at DOUBLE PRECISION, last_hash TEXT NOT NULL DEFAULT \'\', '
					'last_summary TEXT NOT NULL DEFAULT \'\', created_at DOUBLE PRECISION NOT NULL)')
				cur.execute("ALTER TABLE watches ADD COLUMN IF NOT EXISTS source_kind TEXT NOT NULL DEFAULT 'kb'")
				cur.execute("ALTER TABLE watches ADD COLUMN IF NOT EXISTS gmail_query TEXT NOT NULL DEFAULT ''")
				conn.commit()
			self._import_legacy_tables(['watches'], 'watches', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS watches (
						id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE,
						mandate TEXT NOT NULL, collection TEXT NOT NULL DEFAULT '',
						cadence_minutes INTEGER NOT NULL DEFAULT 60,
						alert_threshold TEXT NOT NULL DEFAULT '',
						prohibitions TEXT NOT NULL DEFAULT '',
						last_run_at REAL, last_hash TEXT NOT NULL DEFAULT '',
						last_summary TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL
					);
					"""
				)
				cols = {r[1] for r in conn.execute('PRAGMA table_info(watches)').fetchall()}
				if 'source_kind' not in cols:
					conn.execute("ALTER TABLE watches ADD COLUMN source_kind TEXT NOT NULL DEFAULT 'kb'")
				if 'gmail_query' not in cols:
					conn.execute("ALTER TABLE watches ADD COLUMN gmail_query TEXT NOT NULL DEFAULT ''")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		return conn

	def create(self, name: str, mandate: str, collection: str = '', cadence_minutes: int = 60,
			   alert_threshold: str = '', prohibitions: str = '',
			   source_kind: str = 'kb', gmail_query: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('name must be non-empty')
		if not str(mandate or '').strip():
			raise ValueError('mandate must be non-empty')
		source_kind = str(source_kind or 'kb').strip().lower()
		if source_kind not in ('kb', 'gmail'):
			raise ValueError("source_kind must be 'kb' or 'gmail'")
		if source_kind == 'gmail' and not str(gmail_query or '').strip():
			raise ValueError('gmail watches require a gmail_query filter')
		if self.get_by_name(name) is not None:
			raise ValueError(f'watch already exists: {name}')
		row_id = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO watches (id, name, mandate, collection, cadence_minutes, '
				'alert_threshold, prohibitions, source_kind, gmail_query, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
				'INSERT INTO watches (id, name, mandate, collection, cadence_minutes, '
				'alert_threshold, prohibitions, source_kind, gmail_query, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
				(row_id, name[:120], str(mandate)[:4000], str(collection or '')[:500],
				 max(1, int(cadence_minutes or 60)), str(alert_threshold or '')[:1000],
				 str(prohibitions or '')[:1000], source_kind,
				 str(gmail_query or '')[:1000], time.time()))
		return self.get_by_name(name) or {}

	def get_by_name(self, name: str) -> dict | None:
		return self._query_one(
			'SELECT * FROM watches WHERE lower(name) = lower(?)',
			'SELECT * FROM watches WHERE lower(name) = lower(%s)', (str(name or ''),))

	def list_all(self) -> list[dict]:
		sql = 'SELECT * FROM watches ORDER BY created_at'
		return self._query(sql, sql)

	def record_run(self, name: str, state_hash: str, summary: str) -> dict | None:
		with _LOCK:
			self._modify(
				'UPDATE watches SET last_run_at = ?, last_hash = ?, last_summary = ? WHERE lower(name) = lower(?)',
				'UPDATE watches SET last_run_at = %s, last_hash = %s, last_summary = %s WHERE lower(name) = lower(%s)',
				(time.time(), str(state_hash), str(summary)[:4000], str(name)))
		return self.get_by_name(name)

	def delete(self, name: str) -> bool:
		with _LOCK:
			return self._modify(
				'DELETE FROM watches WHERE lower(name) = lower(?)',
				'DELETE FROM watches WHERE lower(name) = lower(%s)',
				(str(name or ''),)) > 0
