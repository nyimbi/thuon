# core/job_scheduler.py
"""
User-defined schedules for pipelines, capabilities and chat queries.

A schedule spec is one of:
  every:<N>m | every:<N>h   — fixed interval
  daily:<HH:MM>             — every day at a local time
  weekly:<mon|tue|...>:<HH:MM>
  cron:<5 fields>           — minute hour day-of-month month day-of-week

Jobs persist in data/jobs.db. A daemon thread (started by the web app)
runs due jobs through an executor callback supplied by the caller;
the web layer's executor runs the pipeline/capability/chat query and
stores the output as a project artifact.
"""
from __future__ import annotations

import builtins
import json
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from core.chat_store import data_dir

_LOCK = threading.Lock()
_DAYS = {'mon': 0, 'monday': 0, 'tue': 1, 'tuesday': 1, 'wed': 2, 'wednesday': 2,
         'thu': 3, 'thursday': 3, 'fri': 4, 'friday': 4, 'sat': 5, 'saturday': 5, 'sun': 6, 'sunday': 6}


def _new_id() -> str:
	return f'job-{uuid.uuid4().hex[:12]}'


def _parse_field(expr: str, lo: int, hi: int) -> set[int]:
	out: set[int] = set()
	for part in expr.split(','):
		part = part.strip()
		if not part:
			continue
		step = 1
		if '/' in part:
			part, step_s = part.split('/', 1)
			step = max(1, int(step_s))
		if part == '*':
			start, end = lo, hi
		elif '-' in part:
			a, b = part.split('-', 1)
			start, end = int(a), int(b)
		else:
			start = end = int(part)
		out.update(range(start, end + 1, step))
	return out


def compute_next_run(spec: str, from_epoch: float | None = None) -> float | None:
	"""Next epoch (float) at which `spec` fires after `from_epoch`, or None if invalid."""
	from_epoch = time.time() if from_epoch is None else float(from_epoch)
	spec = (spec or '').strip()
	if not spec:
		return None
	start = datetime.fromtimestamp(from_epoch).replace(second=0, microsecond=0) + timedelta(minutes=1)

	if spec.startswith('every:'):
		amount = spec[len('every:'):]
		try:
			if amount.endswith('m'):
				delta = timedelta(minutes=int(amount[:-1]))
			elif amount.endswith('h'):
				delta = timedelta(hours=int(amount[:-1]))
			else:
				return None
		except ValueError:
			return None
		if delta.total_seconds() <= 0:
			return None
		return (datetime.fromtimestamp(from_epoch) + delta).timestamp()

	if spec.startswith('once:'):
		raw = spec[len('once:'):].strip()
		try:
			candidate = datetime.fromisoformat(raw)
		except ValueError:
			return None
		ts = candidate.timestamp()
		return ts if ts > from_epoch else None

	if spec.startswith('daily:'):
		hhmm = spec[len('daily:'):]
		try:
			hour, minute = (int(x) for x in hhmm.split(':'))
		except Exception:
			return None
		candidate = start.replace(hour=hour, minute=minute)
		if candidate < start:
			candidate += timedelta(days=1)
		return candidate.timestamp()

	if spec.startswith('weekly:'):
		rest = spec[len('weekly:'):]
		parts = rest.split(':')
		if len(parts) != 3 or parts[0].lower() not in _DAYS:
			return None
		try:
			hour, minute = int(parts[1]), int(parts[2])
		except Exception:
			return None
		target_day = _DAYS[parts[0].lower()]
		candidate = start.replace(hour=hour, minute=minute)
		while candidate.weekday() != target_day or candidate < start:
			candidate += timedelta(days=1)
		return candidate.timestamp()

	if spec.startswith('cron:'):
		fields = spec[len('cron:'):].split()
		if len(fields) != 5:
			return None
		try:
			minutes = _parse_field(fields[0], 0, 59)
			hours = _parse_field(fields[1], 0, 23)
			dom = _parse_field(fields[2], 1, 31)
			months = _parse_field(fields[3], 1, 12)
			dow_raw = _parse_field(fields[4], 0, 7)
		except Exception:
			return None
		dow = {0 if d == 7 else d for d in dow_raw}  # cron: 0 and 7 = Sunday; python Mon=0
		py_dow = {(d + 6) % 7 for d in dow}
		candidate = start
		for _ in range(600_000):
			if (candidate.minute in minutes and candidate.hour in hours
					and candidate.day in dom and candidate.month in months
					and candidate.weekday() in py_dow):
				return candidate.timestamp()
			candidate += timedelta(minutes=1)
		return None

	return None


class JobStore:
	"""Schedules store. Dual-backend: embedded PG by default in
	production (no explicit db_path, PG available, no data-dir env
	override); SQLite for explicit paths (tests). First PG start
	imports legacy jobs.db rows once while the PG table is empty."""

	def __init__(self, db_path: Path | None = None, pg_uri: str | None = None,
				 runtime=None):
		root = data_dir()
		self.db_path = Path(db_path) if db_path else root / 'jobs.db'
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		self._pg_uri = pg_uri
		self._runtime = runtime
		if pg_uri is None and runtime is None and db_path is None:
			import os as _os

			if (not _os.environ.get('THUON_DATA_DIR')
					and not _os.environ.get('THUON_CHAT_DATA_DIR')):
				from core.pg_runtime import get_pg_runtime, pg_enabled

				if pg_enabled():
					self._runtime = get_pg_runtime()
		self._pg = self._pg_uri is not None or self._runtime is not None
		self._is_default_pg = self._pg and pg_uri is None and db_path is None
		if self._pg:
			self._init_pg_schema()
			if self._is_default_pg:
				self._import_legacy_sqlite()
		else:
			self._init_schema()

	def _pg_connect(self):
		import psycopg

		if self._pg_uri:
			uri = self._pg_uri
		elif self._runtime is not None:
			uri = self._runtime.uri()
		else:
			raise RuntimeError('JobStore: PG mode without uri/runtime')
		return psycopg.connect(uri)

	def _init_pg_schema(self) -> None:
		with _LOCK, self._pg_connect() as conn, conn.cursor() as cur:
			cur.execute(
				'CREATE TABLE IF NOT EXISTS schedules ('
				'id TEXT PRIMARY KEY, project_id TEXT NOT NULL DEFAULT \'\', '
				'name TEXT NOT NULL, kind TEXT NOT NULL, '
				'target TEXT NOT NULL DEFAULT \'\', params TEXT NOT NULL DEFAULT \'{}\', '
				'schedule TEXT NOT NULL, enabled BOOLEAN NOT NULL DEFAULT TRUE, '
				'next_run_at DOUBLE PRECISION, last_run_at DOUBLE PRECISION, '
				'last_status TEXT NOT NULL DEFAULT \'\', '
				'last_error TEXT NOT NULL DEFAULT \'\', created_at DOUBLE PRECISION NOT NULL)')
			cur.execute('CREATE INDEX IF NOT EXISTS idx_sched_due ON schedules(enabled, next_run_at)')
			conn.commit()

	def _import_legacy_sqlite(self) -> int:
		if not self.db_path.exists():
			return 0
		with self._pg_connect() as conn, conn.cursor() as cur:
			cur.execute('SELECT COUNT(*) FROM schedules')
			row = cur.fetchone()
			if row and int(row[0]) > 0:
				return 0
		sconn = sqlite3.connect(str(self.db_path))
		sconn.row_factory = sqlite3.Row
		try:
			rows = [dict(r) for r in sconn.execute('SELECT * FROM schedules').fetchall()]
		except sqlite3.Error:
			return 0
		finally:
			sconn.close()
		if not rows:
			return 0
		with self._pg_connect() as conn, conn.cursor() as cur:
			for d in rows:
				cur.execute(
					'INSERT INTO schedules (id, project_id, name, kind, target, params, schedule, '
					'enabled, next_run_at, last_run_at, last_status, last_error, created_at) '
					'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) '
					'ON CONFLICT (id) DO NOTHING',
					(str(d.get('id') or ''), str(d.get('project_id') or ''), str(d.get('name') or ''),
					 str(d.get('kind') or ''), str(d.get('target') or ''), str(d.get('params') or '{}'),
					 str(d.get('schedule') or ''), bool(d.get('enabled')),
					 d.get('next_run_at'), d.get('last_run_at'), str(d.get('last_status') or ''),
					 str(d.get('last_error') or ''), float(d.get('created_at') or 0)))
			conn.commit()
		return len(rows)

	@staticmethod
	def _normalize(d: dict) -> dict:
		try:
			d['params'] = json.loads(d.get('params') or '{}')
		except Exception:
			d['params'] = {}
		d['enabled'] = bool(d.get('enabled'))
		return d

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path))
		conn.row_factory = sqlite3.Row
		return conn

	def _init_schema(self) -> None:
		with _LOCK, self._connect() as conn:
			conn.executescript(
				"""
				CREATE TABLE IF NOT EXISTS schedules (
					id TEXT PRIMARY KEY, project_id TEXT NOT NULL DEFAULT '',
					name TEXT NOT NULL, kind TEXT NOT NULL,
					target TEXT NOT NULL DEFAULT '', params TEXT NOT NULL DEFAULT '{}',
					schedule TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
					next_run_at REAL, last_run_at REAL, last_status TEXT NOT NULL DEFAULT '',
					last_error TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL
				);
				CREATE INDEX IF NOT EXISTS idx_sched_due ON schedules(enabled, next_run_at);
				"""
			)

	def create(self, project_id: str, name: str, kind: str, target: str, params: dict, schedule: str, enabled: bool = True) -> dict | None:
		next_run = compute_next_run(schedule)
		if next_run is None:
			return None
		job_id = _new_id()
		if self._pg:
			with _LOCK, self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'INSERT INTO schedules (id, project_id, name, kind, target, params, schedule, enabled, next_run_at, created_at) '
					'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
					(job_id, project_id or '', (name or '').strip()[:200], kind, target or '',
					 json.dumps(params or {}, default=str), schedule.strip(),
					 bool(enabled), next_run, time.time()))
				conn.commit()
			return self.get(job_id)
		with _LOCK, self._connect() as conn:
			conn.execute(
				"""INSERT INTO schedules (id, project_id, name, kind, target, params, schedule, enabled, next_run_at, created_at)
				   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
				(job_id, project_id or '', (name or '').strip()[:200], kind, target or '',
				 json.dumps(params or {}, default=str), schedule.strip(),
				 1 if enabled else 0, next_run, time.time()),
			)
		return self.get(job_id)

	def list(self, project_id: str | None = None) -> builtins.list[dict]:
		if self._pg:
			from psycopg.rows import dict_row

			with self._pg_connect() as conn, conn.cursor(row_factory=dict_row) as cur:
				if project_id:
					cur.execute('SELECT * FROM schedules WHERE project_id = %s ORDER BY created_at', (project_id,))
				else:
					cur.execute('SELECT * FROM schedules ORDER BY created_at')
				return [self._normalize(dict(r)) for r in cur.fetchall()]
		with self._connect() as conn:
			if project_id:
				rows = conn.execute('SELECT * FROM schedules WHERE project_id = ? ORDER BY created_at', (project_id,)).fetchall()
			else:
				rows = conn.execute('SELECT * FROM schedules ORDER BY created_at').fetchall()
		return [self._normalize(dict(r)) for r in rows]

	def get(self, job_id: str) -> dict | None:
		if self._pg:
			from psycopg.rows import dict_row

			with self._pg_connect() as conn, conn.cursor(row_factory=dict_row) as cur:
				cur.execute('SELECT * FROM schedules WHERE id = %s', (job_id,))
				row = cur.fetchone()
			return self._normalize(dict(row)) if row else None
		with self._connect() as conn:
			row = conn.execute('SELECT * FROM schedules WHERE id = ?', (job_id,)).fetchone()
		if row is None:
			return None
		return self._normalize(dict(row))

	def update(self, job_id: str, **fields) -> dict | None:
		job = self.get(job_id)
		if job is None:
			return None
		allowed = {'name', 'kind', 'target', 'params', 'schedule', 'enabled', 'project_id'}
		updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
		if 'schedule' in updates:
			next_run = compute_next_run(str(updates['schedule']), job['last_run_at'] or time.time())
			if next_run is None:
				return None
			updates['next_run_at'] = next_run
		if 'enabled' in updates:
			updates['enabled'] = 1 if updates['enabled'] else 0
		if 'params' in updates:
			updates['params'] = json.dumps(updates['params'] or {}, default=str)
		if 'name' in updates:
			updates['name'] = str(updates['name']).strip()[:200]
		if not updates:
			return job
		if self._pg:
			assignments = ', '.join(f'{k} = %s' for k in updates)
			values = [bool(v) if k == 'enabled' else v for k, v in updates.items()]
			from typing import Any, cast

			with _LOCK, self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(cast(Any, f'UPDATE schedules SET {assignments} WHERE id = %s'), (*values, job_id))
				conn.commit()
			return self.get(job_id)
		assignments = ', '.join(f'{k} = ?' for k in updates)
		with _LOCK, self._connect() as conn:
			conn.execute(f'UPDATE schedules SET {assignments} WHERE id = ?', (*updates.values(), job_id))
		return self.get(job_id)

	def delete(self, job_id: str) -> bool:
		if self._pg:
			with _LOCK, self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute('DELETE FROM schedules WHERE id = %s', (job_id,))
				deleted = cur.rowcount > 0
				conn.commit()
			return deleted
		with _LOCK, self._connect() as conn:
			cur = conn.execute('DELETE FROM schedules WHERE id = ?', (job_id,))
		return cur.rowcount > 0

	def due_jobs(self, now: float | None = None) -> builtins.list[dict]:
		now = time.time() if now is None else now
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'SELECT id FROM schedules WHERE enabled AND next_run_at IS NOT NULL '
					'AND next_run_at <= %s ORDER BY next_run_at',
					(now,),
				)
				ids = [r[0] for r in cur.fetchall()]
			return [j for j in (self.get(i) for i in ids) if j is not None]
		with self._connect() as conn:
			rows = conn.execute(
				'SELECT id FROM schedules WHERE enabled = 1 AND next_run_at IS NOT NULL AND next_run_at <= ? ORDER BY next_run_at',
				(now,),
			).fetchall()
		return [j for j in (self.get(r['id']) for r in rows) if j is not None]

	def record_run(self, job_id: str, status: str, error: str = '', advance: bool = True) -> dict | None:
		job = self.get(job_id)
		if job is None:
			return None
		now = time.time()
		is_once = str(job.get('schedule') or '').startswith('once:')
		next_run = compute_next_run(job['schedule'], now) if advance else job.get('next_run_at')
		if is_once and advance:
			next_run = None  # one-time jobs fire exactly once, then disable
		if self._pg:
			with _LOCK, self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'UPDATE schedules SET last_run_at = %s, last_status = %s, last_error = %s, next_run_at = %s WHERE id = %s',
					(now, status, (error or '')[:500], next_run, job_id),
				)
				if is_once and advance:
					cur.execute('UPDATE schedules SET enabled = FALSE WHERE id = %s', (job_id,))
				conn.commit()
			return self.get(job_id)
		with _LOCK, self._connect() as conn:
			conn.execute(
				'UPDATE schedules SET last_run_at = ?, last_status = ?, last_error = ?, next_run_at = ? WHERE id = ?',
				(now, status, (error or '')[:500], next_run, job_id),
			)
			if is_once and advance:
				conn.execute('UPDATE schedules SET enabled = 0 WHERE id = ?', (job_id,))
		return self.get(job_id)


def get_job_store() -> JobStore:
	return JobStore()


class JobRunner:
	"""Daemon thread that executes due jobs via the registered executor."""

	def __init__(self, store: JobStore | None = None):
		self._store = store
		self._explicit_store = store is not None
		self.executor = None  # callable(job: dict) -> result dict
		self._thread: threading.Thread | None = None
		self._started = False

	@property
	def store(self) -> JobStore:
		# Resolve lazily so a changed THUON_CHAT_DATA_DIR (tests, config) is honoured.
		if self._explicit_store and self._store is not None:
			return self._store
		if self._store is None or str(self._store.db_path) != str(data_dir() / 'jobs.db'):
			self._store = get_job_store()
		return self._store

	@store.setter
	def store(self, value) -> None:
		self._store = value
		self._explicit_store = value is not None

	def register_executor(self, executor) -> None:
		self.executor = executor

	def run_job(self, job: dict, scheduled: bool = True) -> dict:
		if self.executor is None:
			self.store.record_run(job['id'], 'error', 'no executor registered', advance=scheduled)
			return {'status': 'error', 'error': 'no executor registered'}
		try:
			result = self.executor(job) or {}
			self.store.record_run(job['id'], 'success', '', advance=scheduled)
			return {'status': 'success', 'result': result}
		except Exception as exc:
			self.store.record_run(job['id'], 'error', str(exc), advance=scheduled)
			return {'status': 'error', 'error': str(exc)}

	def _loop(self) -> None:
		while True:
			try:
				for job in self.store.due_jobs():
					if job:
						self.run_job(job, scheduled=True)
			except Exception:
				pass
			time.sleep(15)

	def start(self) -> None:
		if self._started:
			return
		self._started = True
		self._thread = threading.Thread(target=self._loop, daemon=True, name='thuon-job-scheduler')
		self._thread.start()


def get_job_runner() -> JobRunner:
	if not hasattr(get_job_runner, '_instance'):
		get_job_runner._instance = JobRunner()  # type: ignore[attr-defined]
	return get_job_runner._instance  # type: ignore[attr-defined]
