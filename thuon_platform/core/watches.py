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


class WatchStore:
	def __init__(self, db_path: Path | str | None = None):
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'watches.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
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

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		return conn

	def create(self, name: str, mandate: str, collection: str = '', cadence_minutes: int = 60,
			   alert_threshold: str = '', prohibitions: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('name must be non-empty')
		if not str(mandate or '').strip():
			raise ValueError('mandate must be non-empty')
		if self.get_by_name(name) is not None:
			raise ValueError(f'watch already exists: {name}')
		row_id = uuid.uuid4().hex[:12]
		with _LOCK, self._connect() as conn:
			conn.execute(
				'INSERT INTO watches (id, name, mandate, collection, cadence_minutes, '
				'alert_threshold, prohibitions, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
				(row_id, name[:120], str(mandate)[:4000], str(collection or '')[:500],
				 max(1, int(cadence_minutes or 60)), str(alert_threshold or '')[:1000],
				 str(prohibitions or '')[:1000], time.time()))
		return self.get_by_name(name) or {}

	def get_by_name(self, name: str) -> dict | None:
		with self._connect() as conn:
			row = conn.execute(
				'SELECT * FROM watches WHERE lower(name) = lower(?)', (str(name or ''),)).fetchone()
		return dict(row) if row else None

	def list_all(self) -> list[dict]:
		with self._connect() as conn:
			return [dict(r) for r in conn.execute('SELECT * FROM watches ORDER BY created_at').fetchall()]

	def record_run(self, name: str, state_hash: str, summary: str) -> dict | None:
		with _LOCK, self._connect() as conn:
			conn.execute(
				'UPDATE watches SET last_run_at = ?, last_hash = ?, last_summary = ? WHERE lower(name) = lower(?)',
				(time.time(), str(state_hash), str(summary)[:4000], str(name)))
		return self.get_by_name(name)

	def delete(self, name: str) -> bool:
		with _LOCK, self._connect() as conn:
			cur = conn.execute('DELETE FROM watches WHERE lower(name) = lower(?)', (str(name or ''),))
			return cur.rowcount > 0
