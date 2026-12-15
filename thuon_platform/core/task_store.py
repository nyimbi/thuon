"""
Persistent task / todo list — survives restarts, supports Kanban views.

Schema mirrors Hermes' TodoStore with extensions:
  - due_date, priority, project, tags for business context
  - parent_id for subtasks
  - Persisted to SQLite (not just in-memory)
"""
from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from core.bundle import writable_data_dir as _wdd
_DB_PATH = _wdd() / 'tasks.db'

_DDL = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS tasks (
    id          TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    notes       TEXT DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'pending',  -- pending|in_progress|completed|cancelled
    priority    INTEGER DEFAULT 2,                -- 1=high 2=medium 3=low
    due_date    TEXT,                             -- ISO date YYYY-MM-DD or NULL
    project     TEXT DEFAULT '',
    tags        TEXT DEFAULT '',                  -- comma-separated
    parent_id   TEXT REFERENCES tasks(id),
    created_at  REAL NOT NULL,
    updated_at  REAL NOT NULL,
    completed_at REAL
);

CREATE INDEX IF NOT EXISTS tasks_status ON tasks(status);
CREATE INDEX IF NOT EXISTS tasks_due    ON tasks(due_date);
CREATE INDEX IF NOT EXISTS tasks_proj   ON tasks(project);
"""

_VALID_STATUSES = {'pending', 'in_progress', 'completed', 'cancelled'}


from core.pg_runtime import PgDualMixin


class TaskStore(PgDualMixin):
	def __init__(self, db_path: Path | None = None, pg_uri: str | None = None,
				 runtime=None) -> None:
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		self._path = Path(db_path) if db_path else _DB_PATH
		self._path.parent.mkdir(parents=True, exist_ok=True)
		self._lock = threading.Lock()
		self._db: Any = None
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY, title TEXT NOT NULL, '
					'notes TEXT, status TEXT NOT NULL DEFAULT \'pending\', '
					'priority INTEGER DEFAULT 2, due_date TEXT, project TEXT, tags TEXT, '
					'parent_id TEXT REFERENCES tasks(id), created_at DOUBLE PRECISION NOT NULL, '
					'updated_at DOUBLE PRECISION NOT NULL, completed_at DOUBLE PRECISION)')
				cur.execute('CREATE INDEX IF NOT EXISTS tasks_status ON tasks(status)')
				cur.execute('CREATE INDEX IF NOT EXISTS tasks_due ON tasks(due_date)')
				cur.execute('CREATE INDEX IF NOT EXISTS tasks_proj ON tasks(project)')
				conn.commit()
			self._import_legacy_tables(['tasks'], 'tasks', self._path)
		else:
			self._db   = self._open()

	def _query_persists(self, sqlite_sql: str, pg_sql: str, params=()) -> list[dict]:
		if self._pg:
			from typing import Any, cast

			from psycopg.rows import dict_row

			with self._pg_connect() as conn, conn.cursor(row_factory=dict_row) as cur:
				cur.execute(cast(Any, pg_sql), params)
				return [dict(r) for r in cur.fetchall()]
		return [dict(r) for r in self._db.execute(sqlite_sql, params).fetchall()]

	def _query_one_persists(self, sqlite_sql: str, pg_sql: str, params=()) -> dict | None:
		rows = self._query_persists(sqlite_sql, pg_sql, params)
		return rows[0] if rows else None

	def _connect(self):
		# Mixin hook: SQLite mode uses the persistent connection.
		return self._db

	# ── CRUD ──────────────────────────────────────────────────────────────────

	def create(
		self,
		title: str,
		notes: str = '',
		priority: int = 2,
		due_date: str | None = None,
		project: str = '',
		tags: str = '',
		parent_id: str | None = None,
		status: str = 'pending',
	) -> dict[str, Any] | None:
		import uuid
		task_id = str(uuid.uuid4())
		now = time.time()
		with self._lock:
			self._modify(
				'INSERT INTO tasks (id, title, notes, status, priority, due_date, project, tags, parent_id, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
				'INSERT INTO tasks (id, title, notes, status, priority, due_date, project, tags, parent_id, created_at, updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)',
				(task_id, title, notes, status, priority, due_date, project, tags, parent_id, now, now),
			)
		return self.get(task_id)

	def get(self, task_id: str) -> dict[str, Any] | None:
		row = self._query_one_persists(
			'SELECT * FROM tasks WHERE id=?', 'SELECT * FROM tasks WHERE id=%s', (task_id,))
		return self._row(row) if row else None

	def update(self, task_id: str, **fields: Any) -> dict[str, Any] | None:
		allowed = {'title', 'notes', 'status', 'priority', 'due_date', 'project', 'tags', 'parent_id'}
		updates = {k: v for k, v in fields.items() if k in allowed}
		if not updates:
			return self.get(task_id)
		if 'status' in updates and updates['status'] not in _VALID_STATUSES:
			raise ValueError(f'Invalid status: {updates["status"]}')
		updates['updated_at'] = time.time()
		if updates.get('status') == 'completed':
			updates['completed_at'] = time.time()
		ph = '%s' if self._pg else '?'
		cols = ', '.join(f'{k}={ph}' for k in updates)
		vals = list(updates.values()) + [task_id]
		sql = f'UPDATE tasks SET {cols} WHERE id={ph}'
		with self._lock:
			self._modify(sql, sql, vals)
		return self.get(task_id)

	def delete(self, task_id: str) -> bool:
		with self._lock:
			return self._modify(
				'DELETE FROM tasks WHERE id=?', 'DELETE FROM tasks WHERE id=%s',
				(task_id,)) > 0

	# ── queries ───────────────────────────────────────────────────────────────

	def all(
		self,
		status: str | None = None,
		project: str | None = None,
		include_completed: bool = False,
	) -> list[dict[str, Any]]:
		ph = '%s' if self._pg else '?'
		clauses: list[str] = []
		params:  list[Any] = []
		if status:
			clauses.append(f'status={ph}'); params.append(status)
		elif not include_completed:
			clauses.append("status NOT IN ('completed','cancelled')")
		if project:
			clauses.append(f'project={ph}'); params.append(project)
		where = ('WHERE ' + ' AND '.join(clauses)) if clauses else ''
		sql = f'SELECT * FROM tasks {where} ORDER BY priority ASC, due_date ASC NULLS LAST, created_at ASC'
		rows = self._query_persists(sql, sql, params)
		return [self._row(r) for r in rows]

	def overdue(self) -> list[dict[str, Any]]:
		from datetime import date
		today = date.today().isoformat()
		rows = self._query_persists(
			"SELECT * FROM tasks WHERE status IN ('pending','in_progress') AND due_date < ? ORDER BY due_date ASC",
			"SELECT * FROM tasks WHERE status IN ('pending','in_progress') AND due_date < %s ORDER BY due_date ASC",
			(today,))
		return [self._row(r) for r in rows]

	def due_today(self) -> list[dict[str, Any]]:
		from datetime import date
		today = date.today().isoformat()
		rows = self._query_persists(
			"SELECT * FROM tasks WHERE status IN ('pending','in_progress') AND due_date = ?",
			"SELECT * FROM tasks WHERE status IN ('pending','in_progress') AND due_date = %s",
			(today,))
		return [self._row(r) for r in rows]

	def due_soon(self, days: int = 7) -> list[dict[str, Any]]:
		from datetime import date, timedelta
		today = date.today().isoformat()
		cutoff = (date.today() + timedelta(days=days)).isoformat()
		rows = self._query_persists(
			"SELECT * FROM tasks WHERE status IN ('pending','in_progress') AND due_date BETWEEN ? AND ? ORDER BY due_date ASC",
			"SELECT * FROM tasks WHERE status IN ('pending','in_progress') AND due_date BETWEEN %s AND %s ORDER BY due_date ASC",
			(today, cutoff))
		return [self._row(r) for r in rows]

	def by_status(self) -> dict[str, list[dict[str, Any]]]:
		result: dict[str, list] = {s: [] for s in _VALID_STATUSES}
		for t in self.all(include_completed=True):
			result.setdefault(t['status'], []).append(t)
		return result

	def projects(self) -> list[str]:
		sql = "SELECT DISTINCT project FROM tasks WHERE project != '' ORDER BY project"
		rows = self._query_persists(sql, sql)
		return [r['project'] for r in rows]

	def stats(self) -> dict[str, int]:
		sql = 'SELECT status, COUNT(*) AS n FROM tasks GROUP BY status'
		rows = self._query_persists(sql, sql)
		counts = {r['status']: r['n'] for r in rows}
		return {
			'total': sum(counts.values()),
			'pending': counts.get('pending', 0),
			'in_progress': counts.get('in_progress', 0),
			'completed': counts.get('completed', 0),
			'cancelled': counts.get('cancelled', 0),
			'overdue': len(self.overdue()),
		}

	# ── internals ─────────────────────────────────────────────────────────────

	def _open(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self._path), check_same_thread=False)
		conn.row_factory = sqlite3.Row
		conn.executescript(_DDL)
		conn.commit()
		return conn

	@staticmethod
	def _row(row) -> dict[str, Any]:
		return dict(row)


_store: TaskStore | None = None
_lock = threading.Lock()


def get_task_store() -> TaskStore:
	global _store
	if _store is None:
		with _lock:
			if _store is None:
				_store = TaskStore()
	return _store
