# core/obligations.py
"""Decision obligations: follow-through tracking for recorded decisions.

Layer 3 of docs/plans/strategic-thinking-core.md. When a big decision
is recorded, its implementation commitments become obligations with
acceptance criteria and a due date (+ grace). Lapsed obligations
(due+grace passed without completion) surface in the situation
picture and weekly review; cadence compliance is computable because
every obligation's lifecycle is a row here, not a memory.

Dual-backend like the other core stores: embedded PG by default in
production, SQLite for explicit paths (tests).
"""

from __future__ import annotations

import sqlite3
import threading
import time
import uuid
from pathlib import Path

from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()


class ObligationStore(PgDualMixin):
	_pg_schema = 'obligations'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'obligations.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS obligations (id TEXT PRIMARY KEY, '
					'decision_id TEXT NOT NULL DEFAULT \'\', title TEXT NOT NULL, '
					'acceptance_criteria TEXT NOT NULL DEFAULT \'\', '
					"due_date TEXT NOT NULL DEFAULT '', cadence TEXT NOT NULL DEFAULT '', "
					"grace_until TEXT NOT NULL DEFAULT '', "
					"status TEXT NOT NULL DEFAULT 'open', "
					'created_at DOUBLE PRECISION NOT NULL, completed_at DOUBLE PRECISION)')
				conn.commit()
			self._import_legacy_tables(['obligations'], 'obligations', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS obligations ('
					'id TEXT PRIMARY KEY, decision_id TEXT NOT NULL DEFAULT \'\', '
					'title TEXT NOT NULL, acceptance_criteria TEXT NOT NULL DEFAULT \'\', '
					'due_date TEXT NOT NULL DEFAULT \'\', cadence TEXT NOT NULL DEFAULT \'\', '
					'grace_until TEXT NOT NULL DEFAULT \'\', '
					"status TEXT NOT NULL DEFAULT 'open', "
					'created_at REAL NOT NULL, completed_at REAL)')

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def create(self, title: str, decision_id: str = '', acceptance_criteria: str = '',
			   due_date: str = '', cadence: str = '', grace_until: str = '') -> dict:
		title = str(title or '').strip()
		if not title:
			raise ValueError('title must be non-empty')
		oid = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO obligations (id, decision_id, title, acceptance_criteria, due_date, cadence, grace_until, status, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
				'INSERT INTO obligations (id, decision_id, title, acceptance_criteria, due_date, cadence, grace_until, status, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)',
				(oid, str(decision_id or '')[:40], title[:300],
				 str(acceptance_criteria or '')[:2000], str(due_date or '')[:10],
				 str(cadence or '')[:60], str(grace_until or '')[:10], 'open', time.time()))
		return self.get(oid) or {}

	def get(self, oid: str) -> dict | None:
		return self._query_one(
			'SELECT * FROM obligations WHERE id = ?', 'SELECT * FROM obligations WHERE id = %s',
			(str(oid),))

	def list_for_decision(self, decision_id: str) -> list[dict]:
		return self._query(
			'SELECT * FROM obligations WHERE decision_id = ? ORDER BY created_at',
			'SELECT * FROM obligations WHERE decision_id = %s ORDER BY created_at',
			(str(decision_id),))

	def open_obligations(self) -> list[dict]:
		sql = "SELECT * FROM obligations WHERE status = 'open' ORDER BY due_date, created_at"
		return self._query(sql, sql)

	def complete(self, oid: str) -> dict | None:
		with _LOCK:
			self._modify(
				"UPDATE obligations SET status = 'done', completed_at = ? WHERE id = ?",
				"UPDATE obligations SET status = 'done', completed_at = %s WHERE id = %s",
				(time.time(), str(oid)))
		return self.get(oid)

	def sweep_lapsed(self, today_iso: str) -> list[dict]:
		"""Mark open obligations past due+grace as lapsed; return them."""
		lapsed: list[dict] = []
		for row in self.open_obligations():
			deadline = str(row.get('grace_until') or row.get('due_date') or '')
			if deadline and deadline < str(today_iso)[:10]:
				with _LOCK:
					self._modify(
						"UPDATE obligations SET status = 'lapsed' WHERE id = ?",
						"UPDATE obligations SET status = 'lapsed' WHERE id = %s",
						(str(row['id']),))
				updated = self.get(str(row['id']))
				if updated:
					lapsed.append(updated)
		return lapsed

	def compliance(self) -> dict:
		sql = 'SELECT status, COUNT(*) AS n FROM obligations GROUP BY status'
		counts = {str(r['status']): int(r['n']) for r in self._query(sql, sql)}
		total = sum(counts.values())
		done = counts.get('done', 0)
		return {'total': total, 'done': done, 'open': counts.get('open', 0),
				'lapsed': counts.get('lapsed', 0),
				'compliance_pct': round(100.0 * done / total, 1) if total else None}
