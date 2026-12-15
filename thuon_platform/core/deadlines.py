# core/deadlines.py
"""Deadline entity store: the shared substrate for expiry_radar and
future reminder-bearing capabilities (architecture step: shared core
entities, docs/plans/architecture-for-growth.md).

One SQLite file (deadlines.db under the writable data dir), the
job_scheduler store pattern: lock-guarded writes, env-relocatable
path (THUON_DATA_DIR via writable_data_dir), injectable db_path for
tests. Dates are ISO YYYY-MM-DD strings — lexicographic order is
chronological order, which the window queries rely on.
"""

from __future__ import annotations

import sqlite3
import threading
import time
import uuid
from datetime import date, timedelta
from pathlib import Path

_LOCK = threading.Lock()


def _today() -> date:
	return date.today()


def _parse(value: str) -> date:
	return date.fromisoformat(str(value))


class DeadlineStore:
	def __init__(self, db_path: Path | str | None = None):
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'deadlines.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		self._init_schema()

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		return conn

	def _init_schema(self) -> None:
		with _LOCK, self._connect() as conn:
			conn.executescript(
				"""
				CREATE TABLE IF NOT EXISTS deadlines (
					id TEXT PRIMARY KEY, title TEXT NOT NULL,
					due_date TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'expiry',
					notes TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'open',
					created_at REAL NOT NULL
				);
				CREATE INDEX IF NOT EXISTS idx_deadlines_due ON deadlines(status, due_date);
				"""
			)

	@staticmethod
	def _row(row: sqlite3.Row) -> dict:
		out = dict(row)
		try:
			out['days_until'] = (_parse(str(out['due_date'])) - _today()).days
		except ValueError:
			out['days_until'] = None
		return out

	def add(self, title: str, due_date: str, kind: str = 'expiry', notes: str = '') -> dict:
		title = str(title or '').strip()
		if not title:
			raise ValueError('title must be non-empty')
		_parse(str(due_date))  # raises ValueError on malformed dates
		row_id = uuid.uuid4().hex[:12]
		with _LOCK, self._connect() as conn:
			conn.execute(
				'INSERT INTO deadlines (id, title, due_date, kind, notes, status, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?, ?)',
				(row_id, title[:300], str(due_date)[:10], str(kind or 'expiry')[:60],
				 str(notes or '')[:2000], 'open', time.time()))
		return self.get(row_id) or {}

	def get(self, row_id: str) -> dict | None:
		with self._connect() as conn:
			row = conn.execute('SELECT * FROM deadlines WHERE id = ?', (str(row_id),)).fetchone()
		return self._row(row) if row else None

	def list_all(self, status: str = '', kind: str = '') -> list[dict]:
		sql = 'SELECT * FROM deadlines WHERE 1=1'
		params: list[str] = []
		if status:
			sql += ' AND status = ?'
			params.append(str(status))
		if kind:
			sql += ' AND kind = ?'
			params.append(str(kind))
		sql += ' ORDER BY due_date, created_at'
		with self._connect() as conn:
			return [self._row(r) for r in conn.execute(sql, params).fetchall()]

	def upcoming(self, days: int = 30) -> list[dict]:
		"""Open deadlines due within `days` (overdue included), due-first."""
		horizon = (_today() + timedelta(days=max(0, int(days)))).isoformat()
		with self._connect() as conn:
			rows = conn.execute(
				"SELECT * FROM deadlines WHERE status = 'open' AND due_date <= ? "
				'ORDER BY due_date, created_at', (horizon,)).fetchall()
		return [self._row(r) for r in rows]

	def set_status(self, row_id: str, status: str) -> dict | None:
		with _LOCK, self._connect() as conn:
			conn.execute('UPDATE deadlines SET status = ? WHERE id = ?', (str(status), str(row_id)))
		return self.get(row_id)

	def delete(self, row_id: str) -> bool:
		with _LOCK, self._connect() as conn:
			cur = conn.execute('DELETE FROM deadlines WHERE id = ?', (str(row_id),))
			return cur.rowcount > 0
