# core/nutrition_log.py
"""Nutrition log store: structured meal entries + daily targets.

Health-stack kin (health cap logs meals ad-hoc); this store owns
macro-structured diary entries and target-vs-actual summaries.
Photo entries store the vision caption verbatim with unknown
macros (None) — numbers are never inferred from a caption.
Dual-backend: embedded PG (nutrition schema), SQLite explicit.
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
MEAL_TYPES = ('breakfast', 'lunch', 'dinner', 'snack', 'other')
_MACROS = ('calories', 'protein', 'carbs', 'fat')


def valid_day(value: str) -> _dt.date:
	day = str(value or '').strip()[:10]
	if not day:
		return _dt.date.today()
	try:
		return _dt.date.fromisoformat(day)
	except ValueError:
		raise ValueError(f'invalid date (want YYYY-MM-DD): {value!r}') from None


def _num(value, field: str) -> float | None:
	if value is None or str(value).strip() == '':
		return None
	try:
		v = float(value)
	except (ValueError, TypeError):
		raise ValueError(f'{field} must be a number') from None
	if v < 0:
		raise ValueError(f'{field} must be >= 0')
	return v


class NutritionLogStore(PgDualMixin):
	_pg_schema = 'nutrition'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'nutrition.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS entries (id TEXT PRIMARY KEY, '
					'entry_date TEXT NOT NULL, meal_type TEXT NOT NULL DEFAULT \'other\', '
					'description TEXT NOT NULL, calories DOUBLE PRECISION, '
					'protein DOUBLE PRECISION, carbs DOUBLE PRECISION, fat DOUBLE PRECISION, '
					"photo_path TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT 'manual', "
					'created_at DOUBLE PRECISION NOT NULL)')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS targets (id TEXT PRIMARY KEY, '
					'calories DOUBLE PRECISION, protein DOUBLE PRECISION, '
					'updated_at DOUBLE PRECISION NOT NULL)')
				cur.execute('CREATE INDEX IF NOT EXISTS idx_nutrition_date '
							'ON entries(entry_date)')
				conn.commit()
			self._import_legacy_tables(['entries', 'targets'], 'entries', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS entries (
						id TEXT PRIMARY KEY, entry_date TEXT NOT NULL,
						meal_type TEXT NOT NULL DEFAULT 'other', description TEXT NOT NULL,
						calories REAL, protein REAL, carbs REAL, fat REAL,
						photo_path TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT 'manual',
						created_at REAL NOT NULL);
					CREATE TABLE IF NOT EXISTS targets (
						id TEXT PRIMARY KEY, calories REAL, protein REAL,
						updated_at REAL NOT NULL);
					CREATE INDEX IF NOT EXISTS idx_nutrition_date ON entries(entry_date);
					""")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def log_entry(self, description: str, meal_type: str = 'other',
				  date: str = '', calories=None, protein=None, carbs=None,
				  fat=None, photo_path: str = '', source: str = 'manual') -> dict:
		description = str(description or '').strip()
		if not description:
			raise ValueError('meal description must be non-empty')
		meal_type = str(meal_type or 'other').strip().lower()
		if meal_type not in MEAL_TYPES:
			raise ValueError(f'meal_type must be one of {MEAL_TYPES}')
		eid = uuid.uuid4().hex[:12]
		row = {'id': eid, 'entry_date': valid_day(date).isoformat(),
			   'meal_type': meal_type, 'description': description[:2000],
			   'calories': _num(calories, 'calories'),
			   'protein': _num(protein, 'protein'),
			   'carbs': _num(carbs, 'carbs'), 'fat': _num(fat, 'fat'),
			   'photo_path': str(photo_path or '')[:1000],
			   'source': str(source or 'manual')[:60],
			   'created_at': time.time()}
		sql = ('INSERT INTO entries (id, entry_date, meal_type, description, calories, '
			   'protein, carbs, fat, photo_path, source, created_at) '
			   'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO entries (id, entry_date, meal_type, description, calories, '
			   'protein, carbs, fat, photo_path, source, created_at) '
			   'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def entries_on(self, date: str = '') -> list[dict]:
		day = valid_day(date).isoformat()
		return self._query(
			f'SELECT * FROM entries WHERE entry_date = {self._ph()} ORDER BY created_at',
			f'SELECT * FROM entries WHERE entry_date = {self._ph()} ORDER BY created_at',
			(day,))

	def entries_between(self, start: str, days: int) -> list[dict]:
		start_day = valid_day(start)
		end = (start_day + _dt.timedelta(days=max(1, int(days)))).isoformat()
		ph = self._ph()
		return self._query(
			f'SELECT * FROM entries WHERE entry_date >= {ph} AND entry_date < {ph} '
			'ORDER BY entry_date, created_at',
			f'SELECT * FROM entries WHERE entry_date >= {ph} AND entry_date < {ph} '
			'ORDER BY entry_date, created_at',
			(start_day.isoformat(), end))

	def set_targets(self, calories=None, protein=None) -> dict:
		row = {'id': 'default', 'calories': _num(calories, 'calories'),
			   'protein': _num(protein, 'protein'), 'updated_at': time.time()}
		if self._pg:
			sql = ('INSERT INTO targets (id, calories, protein, updated_at) '
				   'VALUES (%s, %s, %s, %s) ON CONFLICT (id) DO UPDATE SET '
				   'calories = EXCLUDED.calories, protein = EXCLUDED.protein, '
				   'updated_at = EXCLUDED.updated_at')
		else:
			sql = ('INSERT INTO targets (id, calories, protein, updated_at) '
				   'VALUES (?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET '
				   'calories = excluded.calories, protein = excluded.protein, '
				   'updated_at = excluded.updated_at')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def get_targets(self) -> dict:
		rows = self._query("SELECT * FROM targets WHERE id = 'default'",
						   "SELECT * FROM targets WHERE id = 'default'")
		if rows:
			return {'calories': rows[0].get('calories'), 'protein': rows[0].get('protein')}
		return {'calories': None, 'protein': None}

	@staticmethod
	def _totals(entries: list[dict]) -> dict:
		out = {}
		for macro in _MACROS:
			vals = [float(e[macro]) for e in entries if e.get(macro) is not None]
			out[macro] = round(sum(vals), 1) if vals else None
			out[f'{macro}_known'] = len(vals)
		return out

	def day_summary(self, date: str = '') -> dict:
		day = valid_day(date)
		entries = self.entries_on(day.isoformat())
		targets = self.get_targets()
		totals = self._totals(entries)
		vs = {}
		for macro in ('calories', 'protein'):
			target = targets.get(macro)
			actual = totals.get(macro)
			vs[macro] = {'actual': actual, 'target': target,
						 'remaining': (round(target - actual, 1)
									   if target is not None and actual is not None else None),
						 'pct_of_target': (round(100.0 * actual / target, 1)
										   if target and actual is not None else None)}
		return {'date': day.isoformat(), 'entries': entries,
				'entry_count': len(entries), **totals, 'vs_targets': vs}

	def range_summary(self, end_date: str = '', days: int = 7) -> dict:
		end = valid_day(end_date)
		start = end - _dt.timedelta(days=max(1, int(days)) - 1)
		entries = self.entries_between(start.isoformat(), int(days))
		by_day: dict[str, list[dict]] = {}
		for e in entries:
			by_day.setdefault(str(e['entry_date']), []).append(e)
		cal_days = [self._totals(v)['calories'] for v in by_day.values()
					if self._totals(v)['calories'] is not None]
		return {'start': start.isoformat(), 'end': end.isoformat(),
				'days': int(days), 'logged_days': len(by_day),
				'entry_count': len(entries),
				'avg_calories_logged_days': (round(sum(cal_days) / len(cal_days), 1)
											 if cal_days else None),
				'daily': [{'date': d, **self._totals(by_day[d])} for d in sorted(by_day)]}
