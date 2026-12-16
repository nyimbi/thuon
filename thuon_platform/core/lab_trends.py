# core/lab_trends.py
"""Lab trends store: longitudinal lab results per person/test.

Values are stored as recorded (numeric expected for trend math;
non-numeric results are rejected rather than mangled). Latest
values flag against the reference range only when a range was
recorded — no invented medical normals. Dual-backend: embedded
PG (labs schema), SQLite explicit.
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


def _day(value: str) -> _dt.date:
	try:
		return _dt.date.fromisoformat(str(value or '').strip()[:10])
	except ValueError:
		raise ValueError(f'invalid date (want YYYY-MM-DD): {value!r}') from None


def _num(value, field: str) -> float | None:
	if value is None or str(value).strip() == '':
		return None
	try:
		return float(value)
	except (ValueError, TypeError):
		raise ValueError(f'{field} must be a number') from None


class LabTrendsStore(PgDualMixin):
	_pg_schema = 'labs'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'labs.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS results (id TEXT PRIMARY KEY, '
					"person TEXT NOT NULL, test_name TEXT NOT NULL, "
					'value DOUBLE PRECISION NOT NULL, '
					"unit TEXT NOT NULL DEFAULT '', ref_low DOUBLE PRECISION, "
					"ref_high DOUBLE PRECISION, result_date TEXT NOT NULL, "
					"source TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', "
					'created_at DOUBLE PRECISION NOT NULL)')
				cur.execute('CREATE INDEX IF NOT EXISTS idx_labs_series '
							'ON results(person, test_name, result_date)')
				conn.commit()
			self._import_legacy_tables(['results'], 'results', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS results (id TEXT PRIMARY KEY, '
					"person TEXT NOT NULL, test_name TEXT NOT NULL, "
					'value REAL NOT NULL, '
					"unit TEXT NOT NULL DEFAULT '', ref_low REAL, "
					"ref_high REAL, result_date TEXT NOT NULL, "
					"source TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', "
					'created_at REAL NOT NULL)')
				conn.execute('CREATE INDEX IF NOT EXISTS idx_labs_series '
							 'ON results(person, test_name, result_date)')

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def add_result(self, person: str, test_name: str, value, result_date: str,
				   unit: str = '', ref_low=None, ref_high=None,
				   source: str = '', notes: str = '') -> dict:
		person = str(person or '').strip()
		test_name = str(test_name or '').strip()
		if not person or not test_name:
			raise ValueError('person and test_name must be non-empty')
		val = _num(value, 'value')
		if val is None:
			raise ValueError('value is required and must be numeric')
		lo = _num(ref_low, 'ref_low')
		hi = _num(ref_high, 'ref_high')
		if lo is not None and hi is not None and hi < lo:
			raise ValueError('ref_high must be >= ref_low')
		rid = uuid.uuid4().hex[:12]
		row = {'id': rid, 'person': person[:200], 'test_name': test_name[:200],
			   'value': val, 'unit': str(unit or '')[:40],
			   'ref_low': lo, 'ref_high': hi,
			   'result_date': _day(result_date).isoformat(),
			   'source': str(source or '')[:200],
			   'notes': str(notes or '')[:1000], 'created_at': time.time()}
		sql = ('INSERT INTO results (id, person, test_name, value, unit, ref_low, '
			   'ref_high, result_date, source, notes, created_at) '
			   'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO results (id, person, test_name, value, unit, ref_low, '
			   'ref_high, result_date, source, notes, created_at) '
			   'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def series(self, person: str, test_name: str) -> list[dict]:
		rows = self._query(
			'SELECT * FROM results ORDER BY result_date, created_at',
			'SELECT * FROM results ORDER BY result_date, created_at')
		return [r for r in rows
				if str(r.get('person') or '').lower() == str(person).lower()
				and str(r.get('test_name') or '').lower() == str(test_name).lower()]

	def _flag(self, row: dict) -> str:
		val = float(row['value'])
		lo, hi = row.get('ref_low'), row.get('ref_high')
		if lo is None and hi is None:
			return 'unknown'
		if lo is not None and val < float(lo):
			return 'low'
		if hi is not None and val > float(hi):
			return 'high'
		return 'in_range'

	def trend(self, person: str, test_name: str) -> dict:
		rows = self.series(person, test_name)
		points = [{**r, 'flag': self._flag(r)} for r in rows]
		delta = None
		if len(points) >= 2:
			delta = round(float(points[-1]['value']) - float(points[0]['value']), 3)
		values = [float(p['value']) for p in points]
		return {'person': person, 'test_name': test_name,
				'readings': len(points), 'points': points,
				'first': values[0] if values else None,
				'latest': values[-1] if values else None,
				'delta_first_to_latest': delta,
				'min': min(values) if values else None,
				'max': max(values) if values else None,
				'avg': round(sum(values) / len(values), 3) if values else None,
				'latest_flag': points[-1]['flag'] if points else None}

	def list_tests(self, person: str = '') -> list[dict]:
		rows = self._query('SELECT * FROM results ORDER BY person, test_name, result_date',
						   'SELECT * FROM results ORDER BY person, test_name, result_date')
		if person:
			rows = [r for r in rows
					if str(r.get('person') or '').lower() == str(person).lower()]
		groups: dict[tuple[str, str], list[dict]] = {}
		for r in rows:
			groups.setdefault((str(r['person']), str(r['test_name'])), []).append(r)
		out = []
		for (p, t), items in sorted(groups.items()):
			latest = items[-1]
			out.append({'person': p, 'test_name': t, 'readings': len(items),
						'latest_value': latest['value'],
						'latest_date': latest['result_date'],
						'latest_flag': self._flag(latest),
						'unit': latest.get('unit') or ''})
		return out

	def out_of_range(self, person: str = '') -> list[dict]:
		out = []
		for t in self.list_tests(person):
			if t['latest_flag'] in ('low', 'high'):
				out.append(t)
		return out
