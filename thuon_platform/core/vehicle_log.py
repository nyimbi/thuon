# core/vehicle_log.py
"""Vehicle log store: vehicles, fuel/service entries, due radar.

Fuel entries (litres + odometer + cost) yield consumption and
running-cost stats; service/inspection/insurance entries carry
next_due dates feeding radar() (proactive scan surfaces it).
Dual-backend: embedded PG (vehicles schema), SQLite explicit.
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
KINDS = ('fuel', 'service', 'inspection', 'insurance', 'repair', 'note')


class VehicleLogStore(PgDualMixin):
	_pg_schema = 'vehicles'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'vehicle_log.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS vehicles (id TEXT PRIMARY KEY, '
					'name TEXT NOT NULL, plate TEXT NOT NULL DEFAULT \'\', '
					"fuel_type TEXT NOT NULL DEFAULT 'petrol', "
					"notes TEXT NOT NULL DEFAULT '', created_at DOUBLE PRECISION NOT NULL)")
				cur.execute(
					'CREATE TABLE IF NOT EXISTS entries (id TEXT PRIMARY KEY, '
					'vehicle_id TEXT NOT NULL REFERENCES vehicles(id), '
					"kind TEXT NOT NULL DEFAULT 'note', at_date TEXT NOT NULL, "
					'odometer DOUBLE PRECISION, litres DOUBLE PRECISION, '
					'cost DOUBLE PRECISION, currency TEXT NOT NULL DEFAULT \'\', '
					"description TEXT NOT NULL DEFAULT '', "
					"next_due TEXT NOT NULL DEFAULT '', "
					'created_at DOUBLE PRECISION NOT NULL)')
				conn.commit()
			self._import_legacy_tables(['vehicles', 'entries'], 'vehicles',
									   self.db_path)
			self._import_legacy_tables(['entries'], 'entries', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS vehicles (id TEXT PRIMARY KEY, '
					"name TEXT NOT NULL, plate TEXT NOT NULL DEFAULT '', "
					"fuel_type TEXT NOT NULL DEFAULT 'petrol', "
					"notes TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL)")
				conn.execute(
					'CREATE TABLE IF NOT EXISTS entries (id TEXT PRIMARY KEY, '
					'vehicle_id TEXT NOT NULL, '
					"kind TEXT NOT NULL DEFAULT 'note', at_date TEXT NOT NULL, "
					'odometer REAL, litres REAL, cost REAL, '
					"currency TEXT NOT NULL DEFAULT '', "
					"description TEXT NOT NULL DEFAULT '', "
					"next_due TEXT NOT NULL DEFAULT '', "
					'created_at REAL NOT NULL, '
					'FOREIGN KEY (vehicle_id) REFERENCES vehicles(id))')

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	@staticmethod
	def _day(value: str, field: str) -> str:
		value = str(value or '')[:10]
		try:
			_dt.date.fromisoformat(value)
		except ValueError as exc:
			raise ValueError(f'{field} must be YYYY-MM-DD, got {value!r}') from exc
		return value

	def add_vehicle(self, name: str, plate: str = '', fuel_type: str = 'petrol',
					notes: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('vehicle name must be non-empty')
		if self.get_by_name(name) is not None:
			raise ValueError(f'vehicle already exists: {name}')
		vid = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO vehicles (id, name, plate, fuel_type, notes, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?)',
				'INSERT INTO vehicles (id, name, plate, fuel_type, notes, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s)',
				(vid, name[:120], str(plate or '')[:40],
				 str(fuel_type or 'petrol')[:40], str(notes or '')[:1000],
				 time.time()))
		return self._require_vehicle(vid)

	def _require_vehicle(self, vehicle_id: str) -> dict:
		rows = self._query(f'SELECT * FROM vehicles WHERE id = {self._ph()}',
						   f'SELECT * FROM vehicles WHERE id = {self._ph()}',
						   (str(vehicle_id or ''),))
		if not rows:
			raise ValueError(f'unknown vehicle_id: {vehicle_id}')
		return rows[0]

	def get_by_name(self, name: str) -> dict | None:
		rows = self._query(
			f'SELECT * FROM vehicles WHERE lower(name) = lower({self._ph()}) '
			'ORDER BY created_at LIMIT 1',
			'SELECT * FROM vehicles WHERE lower(name) = lower(%s) '
			'ORDER BY created_at LIMIT 1',
			(str(name or ''),))
		return rows[0] if rows else None

	def list_vehicles(self) -> list[dict]:
		return self._query('SELECT * FROM vehicles ORDER BY name',
						   'SELECT * FROM vehicles ORDER BY name', ())

	def resolve(self, vehicle: str) -> dict:
		vehicle = str(vehicle or '').strip()
		if not vehicle:
			raise ValueError('vehicle must be non-empty')
		by_name = self.get_by_name(vehicle)
		if by_name:
			return by_name
		return self._require_vehicle(vehicle)

	def log_entry(self, vehicle: str, kind: str = 'note', at_date: str = '',
				  odometer: float | None = None, litres: float | None = None,
				  cost: float | None = None, currency: str = '',
				  description: str = '', next_due: str = '') -> dict:
		row_vehicle = self.resolve(vehicle)
		kind = str(kind or 'note').strip().lower()
		if kind not in KINDS:
			raise ValueError(f'kind must be one of {KINDS}')
		when = self._day(at_date, 'at_date') if at_date \
			else _dt.date.today().isoformat()
		due = self._day(next_due, 'next_due') if next_due else ''
		for label, val in (('odometer', odometer), ('litres', litres),
						   ('cost', cost)):
			if val is not None and float(val) < 0:
				raise ValueError(f'{label} must be >= 0')
		eid = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO entries (id, vehicle_id, kind, at_date, odometer, '
				'litres, cost, currency, description, next_due, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
				'INSERT INTO entries (id, vehicle_id, kind, at_date, odometer, '
				'litres, cost, currency, description, next_due, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
				(eid, row_vehicle['id'], kind, when,
				 None if odometer is None else float(odometer),
				 None if litres is None else float(litres),
				 None if cost is None else float(cost),
				 str(currency or '')[:10].upper(),
				 str(description or '')[:1000], due, time.time()))
		rows = self._query(
			'SELECT e.*, v.name AS vehicle_name FROM entries e '
			'JOIN vehicles v ON v.id = e.vehicle_id '
			f'WHERE e.id = {self._ph()}',
			'SELECT e.*, v.name AS vehicle_name FROM entries e '
			'JOIN vehicles v ON v.id = e.vehicle_id '
			'WHERE e.id = %s',
			(eid,))
		return rows[0] if rows else {}

	def history(self, vehicle: str, kind: str = '', limit: int = 100) -> list[dict]:
		row_vehicle = self.resolve(vehicle)
		rows = self._query(
			'SELECT e.*, v.name AS vehicle_name FROM entries e '
			'JOIN vehicles v ON v.id = e.vehicle_id '
			f'WHERE e.vehicle_id = {self._ph()} ORDER BY e.at_date DESC, e.created_at DESC',
			'SELECT e.*, v.name AS vehicle_name FROM entries e '
			'JOIN vehicles v ON v.id = e.vehicle_id '
			'WHERE e.vehicle_id = %s ORDER BY e.at_date DESC, e.created_at DESC',
			(str(row_vehicle['id']),))
		if kind:
			rows = [r for r in rows if str(r.get('kind')) == str(kind).lower()]
		return rows[:max(1, int(limit))]

	def fuel_stats(self, vehicle: str) -> dict:
		rows = [r for r in self.history(vehicle, kind='fuel', limit=1000)
				if r.get('odometer') is not None]
		rows.sort(key=lambda r: (str(r.get('at_date')), float(r.get('created_at') or 0)))
		out: dict = {'fillups': len(rows), 'distance': None,
					 'litres_between': None, 'consumption_per_unit': None,
					 'total_cost': 0.0, 'avg_cost_per_litre': None,
					 'cost_per_distance_unit': None}
		if not rows:
			return out
		costs = [float(r['cost']) for r in rows if r.get('cost') is not None]
		out['total_cost'] = round(sum(costs), 2)
		litres_total = sum(float(r['litres']) for r in rows
						   if r.get('litres') is not None)
		if costs and litres_total > 0:
			out['avg_cost_per_litre'] = round(sum(costs) / litres_total, 4)
		if len(rows) >= 2:
			distance = float(rows[-1]['odometer']) - float(rows[0]['odometer'])
			between = sum(float(r['litres']) for r in rows[1:]
						  if r.get('litres') is not None)
			out['distance'] = round(distance, 2)
			out['litres_between'] = round(between, 2)
			if distance > 0 and between > 0:
				out['consumption_per_unit'] = round(distance / between, 2)
				span_costs = [float(r['cost']) for r in rows[1:]
							  if r.get('cost') is not None]
				if span_costs:
					out['cost_per_distance_unit'] = round(
						sum(span_costs) / distance, 4)
		return out

	def radar(self, days: int = 30) -> dict:
		today = _dt.date.today()
		end = today + _dt.timedelta(days=max(0, int(days)))
		rows = self._query(
			"SELECT e.*, v.name AS vehicle_name FROM entries e "
			"JOIN vehicles v ON v.id = e.vehicle_id "
			"WHERE e.next_due <> ''",
			"SELECT e.*, v.name AS vehicle_name FROM entries e "
			"JOIN vehicles v ON v.id = e.vehicle_id "
			"WHERE e.next_due <> ''", ())
		overdue, due_soon = [], []
		for r in rows:
			try:
				due = _dt.date.fromisoformat(str(r.get('next_due'))[:10])
			except ValueError:
				continue
			item = {**r, 'days_until': (due - today).days}
			if due < today:
				overdue.append(item)
			elif due <= end:
				due_soon.append(item)
		overdue.sort(key=lambda r: r['days_until'])
		due_soon.sort(key=lambda r: r['days_until'])
		return {'overdue': overdue, 'due_soon': due_soon,
				'overdue_count': len(overdue), 'due_soon_count': len(due_soon)}
