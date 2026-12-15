# core/workout_planner.py
"""Workout planner store: exercise library + generated weekly plans.

Plan per docs/plans/everyday-life-capabilities.md: weekly plan by
goal/equipment/time. Generation is deterministic (same inputs →
same plan): exercises are filtered by available equipment
(bodyweight '' always allowed) and optional muscle focus, rotated
muscle-group-first from a week-derived offset, and set counts are
truncated to fit the session time budget (~4 min per set incl.
rest). Ad-hoc workout *logging* stays in the health cap; this store
owns prescribed plan entries and their done flags.

Dual-backend: embedded PG (workout schema), SQLite explicit.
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
GOALS = {'strength': (5, '5'), 'hypertrophy': (4, '10'),
		 'endurance': (3, '15'), 'general': (3, '10')}
MIN_PER_SET = 4
_MUSCLE_ORDER = ['chest', 'back', 'legs', 'shoulders', 'arms', 'core', 'glutes', 'cardio']


def valid_day(value: str) -> _dt.date:
	day = str(value or '').strip()[:10]
	try:
		return _dt.date.fromisoformat(day)
	except ValueError:
		raise ValueError(f'invalid date (want YYYY-MM-DD): {value!r}') from None


def _norm_list(value: str) -> list[str]:
	return [s.strip().lower() for s in str(value or '').split(',') if s.strip()]


class WorkoutPlannerStore(PgDualMixin):
	_pg_schema = 'workout'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'workouts.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS exercises (id TEXT PRIMARY KEY, '
					"name TEXT NOT NULL, muscle TEXT NOT NULL DEFAULT '', "
					"equipment TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL DEFAULT 'strength', "
					'created_at DOUBLE PRECISION NOT NULL)')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS plan_entries (id TEXT PRIMARY KEY, '
					'entry_date TEXT NOT NULL, exercise_id TEXT NOT NULL DEFAULT \'\', '
					"exercise_name TEXT NOT NULL DEFAULT '', muscle TEXT NOT NULL DEFAULT '', "
					'sets INTEGER NOT NULL DEFAULT 3, reps TEXT NOT NULL DEFAULT \'10\', '
					'done INTEGER NOT NULL DEFAULT 0, created_at DOUBLE PRECISION NOT NULL)')
				cur.execute('CREATE INDEX IF NOT EXISTS idx_wp_entries '
							'ON plan_entries(entry_date)')
				conn.commit()
			self._import_legacy_tables(['exercises', 'plan_entries'],
									   'exercises', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS exercises (
						id TEXT PRIMARY KEY, name TEXT NOT NULL,
						muscle TEXT NOT NULL DEFAULT '', equipment TEXT NOT NULL DEFAULT '',
						kind TEXT NOT NULL DEFAULT 'strength', created_at REAL NOT NULL);
					CREATE TABLE IF NOT EXISTS plan_entries (
						id TEXT PRIMARY KEY, entry_date TEXT NOT NULL,
						exercise_id TEXT NOT NULL DEFAULT '', exercise_name TEXT NOT NULL DEFAULT '',
						muscle TEXT NOT NULL DEFAULT '', sets INTEGER NOT NULL DEFAULT 3,
						reps TEXT NOT NULL DEFAULT '10', done INTEGER NOT NULL DEFAULT 0,
						created_at REAL NOT NULL);
					CREATE INDEX IF NOT EXISTS idx_wp_entries ON plan_entries(entry_date);
					""")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	# -- exercise library ----------------------------------------------
	def add_exercise(self, name: str, muscle: str = '', equipment: str = '',
					 kind: str = 'strength') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('exercise name must be non-empty')
		eid = uuid.uuid4().hex[:12]
		row = {'id': eid, 'name': name,
			   'muscle': str(muscle or '').strip().lower(),
			   'equipment': str(equipment or '').strip().lower(),
			   'kind': str(kind or 'strength').strip().lower(),
			   'created_at': time.time()}
		sql = ('INSERT INTO exercises (id, name, muscle, equipment, kind, created_at) '
			   'VALUES (%s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO exercises (id, name, muscle, equipment, kind, created_at) '
			   'VALUES (?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def exercises(self, muscle: str = '', equipment: str = '') -> list[dict]:
		out = self._query('SELECT * FROM exercises ORDER BY muscle, name',
						  'SELECT * FROM exercises ORDER BY muscle, name')
		if muscle:
			out = [e for e in out if str(e.get('muscle') or '') == str(muscle).lower()]
		if equipment:
			out = [e for e in out if str(e.get('equipment') or '') == str(equipment).lower()]
		return out

	# -- plan generation -----------------------------------------------
	def _eligible(self, equipment: list[str], focus: list[str]) -> list[dict]:
		pool = []
		for e in self.exercises():
			eq = str(e.get('equipment') or '')
			if eq and eq not in equipment:
				continue
			if focus and str(e.get('muscle') or '') not in focus:
				continue
			pool.append(e)
		return pool

	def generate_week(self, start: str, goal: str = 'general', days: int = 3,
					  minutes: int = 45, equipment: str = '', focus: str = '') -> list[dict]:
		goal = str(goal or 'general').strip().lower()
		if goal not in GOALS:
			raise ValueError(f'goal must be one of {sorted(GOALS)}')
		start_day = valid_day(start)
		days = max(1, min(7, int(days or 3)))
		minutes = max(10, min(600, int(minutes or 45)))
		pool = self._eligible(_norm_list(equipment), _norm_list(focus))
		if not pool:
			raise ValueError('no exercises match the equipment/focus filters')
		goal_sets, goal_reps = GOALS[goal]
		sets_budget = max(1, minutes // MIN_PER_SET)
		# Session picks: muscle-group rotation from a week-derived offset.
		offset = start_day.isocalendar().week % len(_MUSCLE_ORDER)
		groups = _MUSCLE_ORDER[offset:] + _MUSCLE_ORDER[:offset]
		by_muscle: dict[str, list[dict]] = {}
		for e in pool:
			by_muscle.setdefault(str(e.get('muscle') or 'misc'), []).append(e)
		ordered_groups = [g for g in groups if g in by_muscle]
		ordered_groups += sorted(g for g in by_muscle if g not in ordered_groups)

		created: list[dict] = []
		used_cursor: dict[str, int] = {}
		# Training days spread across the week (Mon/Wed/Fri style):
		span = [round(i * 7 / days) for i in range(days)]
		for day_index, off in enumerate(span):
			day = (start_day + _dt.timedelta(days=off)).isoformat()
			# Replace that day's previous plan.
			with _LOCK:
				self._modify('DELETE FROM plan_entries WHERE entry_date = ?',
							 'DELETE FROM plan_entries WHERE entry_date = %s', (day,))
			remaining = sets_budget
			gi = day_index  # rotate starting muscle group per session
			picks: list[dict] = []
			while remaining >= 2 and len(picks) < len(pool):
				g = ordered_groups[gi % len(ordered_groups)]
				gi += 1
				candidates = by_muscle[g]
				cur = used_cursor.get(g, 0)
				pick = None
				for attempt in range(len(candidates)):
					cand = candidates[(cur + attempt) % len(candidates)]
					if cand not in picks:
						pick = cand
						used_cursor[g] = cur + attempt + 1
						break
				if pick is None:
					continue
				sets = min(goal_sets, remaining)
				if sets < 2 and picks:
					break
				remaining -= sets
				picks.append({**pick, '_sets': sets})
			for p in picks:
				created.append(self._insert_entry(day, p, goal_reps))
		return created

	def _insert_entry(self, day: str, exercise: dict, reps: str) -> dict:
		eid = uuid.uuid4().hex[:12]
		row = {'id': eid, 'entry_date': day,
			   'exercise_id': str(exercise.get('id') or ''),
			   'exercise_name': str(exercise.get('name') or ''),
			   'muscle': str(exercise.get('muscle') or ''),
			   'sets': int(exercise.get('_sets') or 3), 'reps': str(reps),
			   'done': 0, 'created_at': time.time()}
		sql = ('INSERT INTO plan_entries (id, entry_date, exercise_id, exercise_name, muscle, '
			   'sets, reps, done, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)'
			   if self._pg else
			   'INSERT INTO plan_entries (id, entry_date, exercise_id, exercise_name, muscle, '
			   'sets, reps, done, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def entries_between(self, start: str, days: int = 7) -> list[dict]:
		start_day = valid_day(start)
		end = (start_day + _dt.timedelta(days=max(1, int(days)))).isoformat()
		ph = self._ph()
		return self._query(
			f'SELECT * FROM plan_entries WHERE entry_date >= {ph} AND entry_date < {ph} '
			'ORDER BY entry_date, exercise_name',
			f'SELECT * FROM plan_entries WHERE entry_date >= {ph} AND entry_date < {ph} '
			'ORDER BY entry_date, exercise_name',
			(start_day.isoformat(), end))

	def mark_done(self, entry_id: str, done: bool = True) -> bool:
		with _LOCK:
			n = self._modify(
				'UPDATE plan_entries SET done = ? WHERE id = ?',
				'UPDATE plan_entries SET done = %s WHERE id = %s',
				(1 if done else 0, str(entry_id)))
		return n > 0

	def week_summary(self, start: str, days: int = 7) -> dict:
		entries = self.entries_between(start, days)
		done = sum(1 for e in entries if e.get('done'))
		total_sets = sum(int(e.get('sets') or 0) for e in entries)
		done_sets = sum(int(e.get('sets') or 0) for e in entries if e.get('done'))
		return {'start': valid_day(start).isoformat(), 'days': int(days),
				'entries': len(entries), 'done_entries': done,
				'completion': round(done / len(entries), 3) if entries else 0.0,
				'total_sets': total_sets, 'done_sets': done_sets,
				'estimated_minutes': total_sets * MIN_PER_SET}
