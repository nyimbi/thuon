# core/energy_dashboard.py
"""Energy dashboard store: utility readings and cost trends.

Readings are per-period (date + usage + unit + cost). Trends are
deterministic: period-over-period delta, cost-per-unit, and spike
flags when usage exceeds the mean of the previous three readings
by >30%. Missing costs stay None (reported, never estimated).
Dual-backend: embedded PG (energy schema), SQLite explicit.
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
UTILITIES = ('electricity', 'water', 'gas', 'solar', 'other')


def _day(value: str) -> _dt.date:
	try:
		return _dt.date.fromisoformat(str(value or '').strip()[:10])
	except ValueError:
		raise ValueError(f'invalid date (want YYYY-MM-DD): {value!r}') from None


class EnergyDashboardStore(PgDualMixin):
	_pg_schema = 'energy'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'energy.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS readings (id TEXT PRIMARY KEY, '
					"utility TEXT NOT NULL, reading_date TEXT NOT NULL, "
					'usage DOUBLE PRECISION NOT NULL, '
					"unit TEXT NOT NULL DEFAULT '', cost DOUBLE PRECISION, "
					"currency TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', "
					'created_at DOUBLE PRECISION NOT NULL)')
				cur.execute('CREATE INDEX IF NOT EXISTS idx_energy_util '
							'ON readings(utility, reading_date)')
				conn.commit()
			self._import_legacy_tables(['readings'], 'readings', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS readings (id TEXT PRIMARY KEY, '
					"utility TEXT NOT NULL, reading_date TEXT NOT NULL, "
					'usage REAL NOT NULL, '
					"unit TEXT NOT NULL DEFAULT '', cost REAL, "
					"currency TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', "
					'created_at REAL NOT NULL)')
				conn.execute('CREATE INDEX IF NOT EXISTS idx_energy_util '
							 'ON readings(utility, reading_date)')

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def add_reading(self, utility: str, reading_date: str, usage,
					unit: str = '', cost=None, currency: str = '',
					notes: str = '') -> dict:
		utility = str(utility or '').strip().lower()
		if utility not in UTILITIES:
			raise ValueError(f'utility must be one of {UTILITIES}')
		try:
			usage_v = float(usage)
		except (TypeError, ValueError):
			raise ValueError('usage must be a number') from None
		if usage_v < 0:
			raise ValueError('usage must be >= 0')
		cost_v = None
		if cost is not None and str(cost).strip() != '':
			try:
				cost_v = float(cost)
			except (ValueError, TypeError):
				raise ValueError('cost must be a number') from None
			if cost_v < 0:
				raise ValueError('cost must be >= 0')
		rid = uuid.uuid4().hex[:12]
		row = {'id': rid, 'utility': utility,
			   'reading_date': _day(reading_date).isoformat(),
			   'usage': usage_v, 'unit': str(unit or '')[:30],
			   'cost': cost_v, 'currency': str(currency or '').strip().upper()[:10],
			   'notes': str(notes or '')[:1000], 'created_at': time.time()}
		sql = ('INSERT INTO readings (id, utility, reading_date, usage, unit, cost, '
			   'currency, notes, created_at) '
			   'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO readings (id, utility, reading_date, usage, unit, cost, '
			   'currency, notes, created_at) '
			   'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def readings(self, utility: str = '') -> list[dict]:
		rows = self._query(
			'SELECT * FROM readings ORDER BY utility, reading_date',
			'SELECT * FROM readings ORDER BY utility, reading_date')
		if utility:
			rows = [r for r in rows if str(r.get('utility') or '') == utility.lower()]
		return rows

	def trend(self, utility: str) -> dict:
		rows = [r for r in self.readings(utility)
				if str(r.get('utility') or '') == str(utility).lower()]
		points = []
		for i, r in enumerate(rows):
			prev = rows[i - 1] if i else None
			usage = float(r.get('usage') or 0)
			delta = round(usage - float(prev['usage']), 2) if prev else None
			pct = None
			if prev and delta is not None and float(prev.get('usage') or 0):
				pct = round(100.0 * delta / float(prev['usage']), 1)
			spike = False
			if i >= 3:
				window = [float(x['usage']) for x in rows[i - 3:i]]
				mean = sum(window) / len(window)
				spike = mean > 0 and usage > mean * 1.3
			points.append({**r, 'delta': delta, 'delta_pct': pct,
						   'cost_per_unit': (round(float(r['cost']) / usage, 4)
											 if r.get('cost') is not None and usage > 0
											 else None),
						   'spike': spike})
		costs = [float(p['cost']) for p in points if p.get('cost') is not None]
		return {'utility': str(utility).lower(), 'readings': len(points),
				'points': points,
				'total_cost_known': round(sum(costs), 2) if costs else None,
				'costed_readings': len(costs),
				'latest': points[-1] if points else None,
				'spike_count': sum(1 for p in points if p['spike'])}

	def summary(self) -> dict:
		out = {}
		for util in UTILITIES:
			t = self.trend(util)
			if t['readings']:
				out[util] = {'readings': t['readings'],
							 'latest_usage': t['latest']['usage'],
							 'latest_date': t['latest']['reading_date'],
							 'total_cost_known': t['total_cost_known'],
							 'spike_count': t['spike_count']}
		return {'utilities': out, 'tracked': sorted(out)}
