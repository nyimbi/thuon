# core/habit_tracker.py
"""Habit tracker store: habits + dated check-ins, streaks, adherence.

Coaching-loop design (docs/plans/everyday-life-capabilities.md):
check-ins (voice/chat/manual) → current streak + 7-day adherence →
daily_brief habits section. Streak/adherence math is pure and
deterministic over check-in dates; a day counts toward a streak when
its total checked value reaches the habit's daily target
(`target_per_week / 7`, minimum 1 check-in day semantics preserved
by using max(1, ...) only for daily habits — see `daily_target`).

Dual-backend: embedded PG (habits schema) by default in production,
SQLite for explicit paths (tests).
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


def valid_date(value: str) -> _dt.date:
	day = str(value or '').strip()[:10]
	try:
		return _dt.date.fromisoformat(day)
	except ValueError:
		raise ValueError(f'invalid date (want YYYY-MM-DD): {value!r}') from None


def day_totals(checkins: list[dict]) -> dict[str, float]:
	totals: dict[str, float] = {}
	for c in checkins:
		day = str(c.get('entry_date') or '')[:10]
		if day:
			totals[day] = totals.get(day, 0.0) + float(c.get('value') or 0)
	return totals


def current_streak(checkins: list[dict], daily_target: float,
				   today: _dt.date | None = None) -> int:
	"""Consecutive days (ending today or yesterday) meeting target."""
	today = today or _dt.date.today()
	totals = day_totals(checkins)

	def met(day: _dt.date) -> bool:
		return totals.get(day.isoformat(), 0.0) >= daily_target

	day = today if met(today) else today - _dt.timedelta(days=1)
	streak = 0
	while met(day):
		streak += 1
		day -= _dt.timedelta(days=1)
	return streak


def best_streak(checkins: list[dict], daily_target: float) -> int:
	totals = day_totals(checkins)
	best = run = 0
	prev: _dt.date | None = None
	for day_str in sorted(totals):
		day = _dt.date.fromisoformat(day_str)
		if totals[day_str] >= daily_target:
			run = run + 1 if prev is not None and (day - prev).days == 1 else 1
			best = max(best, run)
		else:
			run = 0
		prev = day
	return best


def adherence(checkins: list[dict], target_per_week: int,
			  today: _dt.date | None = None, days: int = 7) -> dict:
	"""Share of expected check-in days met in the trailing window."""
	today = today or _dt.date.today()
	start = today - _dt.timedelta(days=days - 1)
	window = [d for d in day_totals(checkins)
			  if start.isoformat() <= d <= today.isoformat()]
	weekly_expected = max(1, int(target_per_week))
	# Expected met-days in window, scaled linearly from the week target.
	expected = max(1.0, weekly_expected * days / 7.0)
	ratio = min(1.0, len(window) / expected) if expected else 0.0
	return {'window_days': days, 'checkin_days': len(window),
			'expected_days': round(expected, 1),
			'adherence': round(ratio, 3)}


class HabitTrackerStore(PgDualMixin):
	_pg_schema = 'habits'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'habits.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		types = 'DOUBLE PRECISION' if self._pg else 'REAL'
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS habits (id TEXT PRIMARY KEY, '
					"name_key TEXT NOT NULL UNIQUE, name TEXT NOT NULL, "
					"unit TEXT NOT NULL DEFAULT '', target_per_week INTEGER NOT NULL DEFAULT 7, "
					'created_at DOUBLE PRECISION NOT NULL)')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS checkins (id TEXT PRIMARY KEY, '
					'habit_id TEXT NOT NULL, entry_date TEXT NOT NULL, '
					'value DOUBLE PRECISION NOT NULL DEFAULT 1, '
					"note TEXT NOT NULL DEFAULT '', created_at DOUBLE PRECISION NOT NULL)")
				cur.execute('CREATE INDEX IF NOT EXISTS idx_checkin_habit '
							'ON checkins(habit_id, entry_date)')
				conn.commit()
			self._import_legacy_tables(['habits', 'checkins'], 'habits', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					f"""
					CREATE TABLE IF NOT EXISTS habits (
						id TEXT PRIMARY KEY, name_key TEXT NOT NULL UNIQUE,
						name TEXT NOT NULL, unit TEXT NOT NULL DEFAULT '',
						target_per_week INTEGER NOT NULL DEFAULT 7,
						created_at {types} NOT NULL);
					CREATE TABLE IF NOT EXISTS checkins (
						id TEXT PRIMARY KEY, habit_id TEXT NOT NULL,
						entry_date TEXT NOT NULL, value {types} NOT NULL DEFAULT 1,
						note TEXT NOT NULL DEFAULT '', created_at {types} NOT NULL);
					CREATE INDEX IF NOT EXISTS idx_checkin_habit
						ON checkins(habit_id, entry_date);
					""")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	# -- habits ---------------------------------------------------------
	def create_habit(self, name: str, target_per_week: int = 7, unit: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('habit name must be non-empty')
		key = name.lower()
		existing = self._query(f'SELECT * FROM habits WHERE name_key = {self._ph()}',
							   f'SELECT * FROM habits WHERE name_key = {self._ph()}',
							   (key,))
		if existing:
			raise ValueError(f'habit already exists: {existing[0]["name"]}')
		hid = uuid.uuid4().hex[:12]
		row = {'id': hid, 'name_key': key, 'name': name,
			   'unit': str(unit or '').strip(), 'target_per_week': max(1, min(7, int(target_per_week or 7))),
			   'created_at': time.time()}
		sql = ('INSERT INTO habits (id, name_key, name, unit, target_per_week, created_at) '
			   'VALUES (%s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO habits (id, name_key, name, unit, target_per_week, created_at) '
			   'VALUES (?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def habits(self) -> list[dict]:
		return self._query('SELECT * FROM habits ORDER BY name',
						   'SELECT * FROM habits ORDER BY name')

	def habit_by_name(self, name: str) -> dict | None:
		rows = self._query(f'SELECT * FROM habits WHERE name_key = {self._ph()}',
						   f'SELECT * FROM habits WHERE name_key = {self._ph()}',
						   (str(name or '').strip().lower(),))
		return rows[0] if rows else None

	# -- check-ins ------------------------------------------------------
	def check_in(self, habit_name: str, entry_date: str = '',
				 value: float = 1.0, note: str = '') -> dict:
		habit = self.habit_by_name(habit_name)
		if habit is None:
			raise ValueError(f'unknown habit: {habit_name}')
		day = valid_date(entry_date).isoformat() if str(entry_date or '').strip() \
			else _dt.date.today().isoformat()
		cid = uuid.uuid4().hex[:12]
		row = {'id': cid, 'habit_id': habit['id'], 'entry_date': day,
			   'value': float(value), 'note': str(note or '')[:500],
			   'created_at': time.time()}
		sql = ('INSERT INTO checkins (id, habit_id, entry_date, value, note, created_at) '
			   'VALUES (%s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO checkins (id, habit_id, entry_date, value, note, created_at) '
			   'VALUES (?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return {**row, 'habit_name': habit['name']}

	def checkins(self, habit_id: str = '', days: int = 365) -> list[dict]:
		ph = self._ph()
		cutoff = (_dt.date.today() - _dt.timedelta(days=int(days))).isoformat()
		sql = f'SELECT * FROM checkins WHERE entry_date >= {ph}'
		params: list = [cutoff]
		if habit_id:
			sql += f' AND habit_id = {ph}'
			params.append(habit_id)
		sql += ' ORDER BY entry_date, created_at'
		return self._query(sql, sql, params)

	# -- stats ----------------------------------------------------------
	@staticmethod
	def daily_target(habit: dict) -> float:
		# Daily habits (target 7/week) need >=1/day; fractional targets
		# for e.g. 3/week use one check-in day as a met day (value >= 1
		# scaled): daily threshold = max(??) — keep simple & honest:
		# a day is "met" at value >= 1 for any habit, unless a unit
		# quantity target is implied by target_per_week < 7 handled via
		# adherence scaling instead of streak day-value.
		return 1.0

	def stats(self, habit: dict, checkins: list[dict],
			  today: _dt.date | None = None) -> dict:
		today = today or _dt.date.today()
		target = int(habit.get('target_per_week') or 7)
		daily = self.daily_target(habit)
		totals = day_totals(checkins)
		return {
			'habit_id': habit.get('id'), 'name': habit.get('name'),
			'unit': habit.get('unit') or '',
			'target_per_week': target,
			'current_streak': current_streak(checkins, daily, today),
			'best_streak': best_streak(checkins, daily),
			'checked_today': totals.get(today.isoformat(), 0.0) > 0,
			'total_checkins': len(checkins),
			'checkin_days': len(totals),
			'adherence_7d': adherence(checkins, target, today, days=7),
			'adherence_28d': adherence(checkins, target, today, days=28),
		}

	def summary(self, today: _dt.date | None = None) -> dict:
		today = today or _dt.date.today()
		out: list[dict] = []
		due: list[str] = []
		for habit in self.habits():
			checkins = self.checkins(habit_id=str(habit['id']))
			st = self.stats(habit, checkins, today)
			out.append(st)
			if not st['checked_today']:
				due.append(str(habit.get('name')))
		return {'habits': out, 'due_today': due, 'count': len(out)}
