# core/home_maintenance.py
"""Home maintenance schedules: recurring service intervals per item.

Distinct from household assets (what you own) and deadlines
(documents): this tracks *recurring jobs* — boiler service yearly,
HVAC filter quarterly, smoke-alarm test monthly. `log_completion`
advances `next_due = done_date + interval_days`; the radar buckets
overdue / due-soon / ok deterministically. Costs are recorded per
completion for a simple spend view. Dual-backend: embedded PG
(home schema), SQLite explicit.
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


def parse_day(value: str) -> _dt.date | None:
	day = str(value or '').strip()[:10]
	if not day:
		return None
	try:
		return _dt.date.fromisoformat(day)
	except ValueError:
		raise ValueError(f'invalid date (want YYYY-MM-DD): {value!r}') from None


class HomeMaintenanceStore(PgDualMixin):
	_pg_schema = 'home'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'home_maintenance.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS schedules (id TEXT PRIMARY KEY, '
					"name TEXT NOT NULL, name_key TEXT NOT NULL UNIQUE, "
					"category TEXT NOT NULL DEFAULT '', interval_days INTEGER NOT NULL, "
					"last_done TEXT NOT NULL DEFAULT '', next_due TEXT NOT NULL, "
					"notes TEXT NOT NULL DEFAULT '', created_at DOUBLE PRECISION NOT NULL)")
				cur.execute(
					'CREATE TABLE IF NOT EXISTS completions (id TEXT PRIMARY KEY, '
					'schedule_id TEXT NOT NULL, done_date TEXT NOT NULL, '
					'cost DOUBLE PRECISION, '
					"notes TEXT NOT NULL DEFAULT '', created_at DOUBLE PRECISION NOT NULL)")
				cur.execute('CREATE INDEX IF NOT EXISTS idx_home_nextdue '
							'ON schedules(next_due)')
				conn.commit()
			self._import_legacy_tables(['schedules', 'completions'],
									   'schedules', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS schedules (
						id TEXT PRIMARY KEY, name TEXT NOT NULL,
						name_key TEXT NOT NULL UNIQUE, category TEXT NOT NULL DEFAULT '',
						interval_days INTEGER NOT NULL, last_done TEXT NOT NULL DEFAULT '',
						next_due TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '',
						created_at REAL NOT NULL);
					CREATE TABLE IF NOT EXISTS completions (
						id TEXT PRIMARY KEY, schedule_id TEXT NOT NULL,
						done_date TEXT NOT NULL, cost REAL,
						notes TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL);
					CREATE INDEX IF NOT EXISTS idx_home_nextdue ON schedules(next_due);
					""")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def add_schedule(self, name: str, interval_days: int, category: str = '',
					 last_done: str = '', next_due: str = '', notes: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('schedule name must be non-empty')
		interval = int(interval_days or 0)
		if interval < 1:
			raise ValueError('interval_days must be >= 1')
		key = name.lower()
		if self._by_key(key) is not None:
			raise ValueError(f'schedule already exists: {name}')
		last = parse_day(last_done)
		explicit_next = parse_day(next_due)
		if explicit_next is not None:
			due = explicit_next
		elif last is not None:
			due = last + _dt.timedelta(days=interval)
		else:
			due = _dt.date.today() + _dt.timedelta(days=interval)
		sid = uuid.uuid4().hex[:12]
		row = {'id': sid, 'name': name, 'name_key': key,
			   'category': str(category or '').strip().lower()[:60],
			   'interval_days': interval,
			   'last_done': last.isoformat() if last else '',
			   'next_due': due.isoformat(),
			   'notes': str(notes or '')[:500], 'created_at': time.time()}
		sql = ('INSERT INTO schedules (id, name, name_key, category, interval_days, '
			   'last_done, next_due, notes, created_at) '
			   'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO schedules (id, name, name_key, category, interval_days, '
			   'last_done, next_due, notes, created_at) '
			   'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def _by_key(self, key: str) -> dict | None:
		rows = self._query(f'SELECT * FROM schedules WHERE name_key = {self._ph()}',
						   f'SELECT * FROM schedules WHERE name_key = {self._ph()}',
						   (key,))
		return rows[0] if rows else None

	def _decorate(self, rows: list[dict], today: _dt.date) -> list[dict]:
		for r in rows:
			due = parse_day(str(r.get('next_due') or ''))
			days = (due - today).days if due else None
			r['days_until'] = days
			r['status'] = ('overdue' if days is not None and days < 0 else
						   'due_today' if days == 0 else 'ok')
		return rows

	def list_schedules(self, category: str = '',
					   today: _dt.date | None = None) -> list[dict]:
		rows = self._query('SELECT * FROM schedules ORDER BY next_due, name',
						   'SELECT * FROM schedules ORDER BY next_due, name')
		if category:
			rows = [r for r in rows
					if str(r.get('category') or '') == str(category).lower()]
		return self._decorate(rows, today or _dt.date.today())

	def log_completion(self, name: str, done_date: str = '', cost=None,
					   notes: str = '') -> dict:
		row = self._by_key(str(name or '').strip().lower())
		if row is None:
			raise ValueError(f'unknown schedule: {name}')
		done = parse_day(done_date) or _dt.date.today()
		cost_val = None
		if cost is not None and str(cost).strip() != '':
			try:
				cost_val = float(cost)
			except (ValueError, TypeError):
				raise ValueError('cost must be a number') from None
			if cost_val < 0:
				raise ValueError('cost must be >= 0')
		cid = uuid.uuid4().hex[:12]
		comp = {'id': cid, 'schedule_id': row['id'],
				'done_date': done.isoformat(), 'cost': cost_val,
				'notes': str(notes or '')[:500], 'created_at': time.time()}
		sql = ('INSERT INTO completions (id, schedule_id, done_date, cost, notes, '
			   'created_at) VALUES (%s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO completions (id, schedule_id, done_date, cost, notes, '
			   'created_at) VALUES (?, ?, ?, ?, ?, ?)')
		next_due = (done + _dt.timedelta(days=int(row['interval_days']))).isoformat()
		with _LOCK:
			self._modify(sql, sql, tuple(comp.values()))
			self._modify(
				'UPDATE schedules SET last_done = ?, next_due = ? WHERE id = ?',
				'UPDATE schedules SET last_done = %s, next_due = %s WHERE id = %s',
				(done.isoformat(), next_due, str(row['id'])))
		return {**comp, 'next_due': next_due, 'name': row['name']}

	def radar(self, days: int = 30, today: _dt.date | None = None) -> dict:
		today = today or _dt.date.today()
		items = self.list_schedules(today=today)
		overdue = [i for i in items if i['status'] == 'overdue']
		due_today = [i for i in items if i['status'] == 'due_today']
		soon = [i for i in items if i['status'] == 'ok'
				and i['days_until'] is not None and i['days_until'] <= int(days)]
		return {'today': today.isoformat(), 'soon_days': int(days),
				'count': len(items), 'overdue_count': len(overdue),
				'due_today_count': len(due_today), 'due_soon_count': len(soon),
				'overdue': overdue, 'due_today': due_today, 'due_soon': soon}

	def completions(self, name: str = '', limit: int = 50) -> list[dict]:
		if name:
			row = self._by_key(str(name).strip().lower())
			if row is None:
				raise ValueError(f'unknown schedule: {name}')
			ph = self._ph()
			return self._query(
				f'SELECT * FROM completions WHERE schedule_id = {ph} '
				'ORDER BY done_date DESC, created_at DESC LIMIT ' + ph,
				f'SELECT * FROM completions WHERE schedule_id = {ph} '
				'ORDER BY done_date DESC, created_at DESC LIMIT ' + ph,
				(str(row['id']), int(limit)))
		ph = self._ph()
		return self._query(
			f'SELECT * FROM completions ORDER BY done_date DESC, created_at DESC LIMIT {ph}',
			f'SELECT * FROM completions ORDER BY done_date DESC, created_at DESC LIMIT {ph}',
			(int(limit),))

	def spend(self, days: int = 365, today: _dt.date | None = None) -> dict:
		today = today or _dt.date.today()
		rows = self.completions(limit=10000)
		cutoff = (today - _dt.timedelta(days=int(days))).isoformat()
		window = [r for r in rows
				  if str(r.get('done_date') or '') >= cutoff and r.get('cost') is not None]
		return {'days': int(days), 'total_cost': round(sum(float(r['cost']) for r in window), 2),
				'costed_completions': len(window)}
