# core/garden_log.py
"""Garden log store: plants, care events, thirst radar.

Care events (watering/feeding/pruning/harvest/...) per plant;
the radar flags growing plants whose last watering is older
than a threshold (or never), which the proactive scan surfaces.
Dual-backend: embedded PG (garden schema), SQLite explicit.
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
PLANT_KINDS = ('vegetable', 'herb', 'flower', 'tree', 'shrub', 'other')
STATUSES = ('growing', 'harvested', 'dead')
CARE_KINDS = ('watering', 'feeding', 'pruning', 'harvest', 'pest', 'note')


def _day(value: str, field: str) -> str:
	value = str(value or '')[:10]
	try:
		_dt.date.fromisoformat(value)
	except ValueError as exc:
		raise ValueError(f'{field} must be YYYY-MM-DD, got {value!r}') from exc
	return value


class GardenLogStore(PgDualMixin):
	_pg_schema = 'garden'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'garden.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS plants (id TEXT PRIMARY KEY, '
					'name TEXT NOT NULL, kind TEXT NOT NULL DEFAULT \'other\', '
					"planted_date TEXT NOT NULL DEFAULT '', "
					"location TEXT NOT NULL DEFAULT '', "
					"status TEXT NOT NULL DEFAULT 'growing', "
					"notes TEXT NOT NULL DEFAULT '', created_at DOUBLE PRECISION NOT NULL)")
				cur.execute(
					'CREATE TABLE IF NOT EXISTS care_events (id TEXT PRIMARY KEY, '
					'plant_id TEXT NOT NULL REFERENCES plants(id), '
					"kind TEXT NOT NULL DEFAULT 'note', at_date TEXT NOT NULL, "
					"details TEXT NOT NULL DEFAULT '', "
					"yield_amount TEXT NOT NULL DEFAULT '', "
					'created_at DOUBLE PRECISION NOT NULL)')
				conn.commit()
			self._import_legacy_tables(['plants'], 'plants', self.db_path)
			self._import_legacy_tables(['care_events'], 'care_events', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS plants (id TEXT PRIMARY KEY, '
					"name TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'other', "
					"planted_date TEXT NOT NULL DEFAULT '', "
					"location TEXT NOT NULL DEFAULT '', "
					"status TEXT NOT NULL DEFAULT 'growing', "
					"notes TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL)")
				conn.execute(
					'CREATE TABLE IF NOT EXISTS care_events (id TEXT PRIMARY KEY, '
					'plant_id TEXT NOT NULL, '
					"kind TEXT NOT NULL DEFAULT 'note', at_date TEXT NOT NULL, "
					"details TEXT NOT NULL DEFAULT '', "
					"yield_amount TEXT NOT NULL DEFAULT '', "
					'created_at REAL NOT NULL, '
					'FOREIGN KEY (plant_id) REFERENCES plants(id))')

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def add_plant(self, name: str, kind: str = 'other', planted_date: str = '',
				  location: str = '', notes: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('plant name must be non-empty')
		kind = str(kind or 'other').strip().lower()
		if kind not in PLANT_KINDS:
			raise ValueError(f'kind must be one of {PLANT_KINDS}')
		when = _day(planted_date, 'planted_date') if planted_date else ''
		if self.get_by_name(name) is not None:
			raise ValueError(f'plant already exists: {name}')
		pid = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO plants (id, name, kind, planted_date, location, status, '
				'notes, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
				'INSERT INTO plants (id, name, kind, planted_date, location, status, '
				'notes, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)',
				(pid, name[:120], kind, when, str(location or '')[:120],
				 'growing', str(notes or '')[:1000], time.time()))
		return self._require_plant(pid)

	def get_by_name(self, name: str) -> dict | None:
		rows = self._query(
			f'SELECT * FROM plants WHERE lower(name) = lower({self._ph()}) '
			'ORDER BY created_at LIMIT 1',
			'SELECT * FROM plants WHERE lower(name) = lower(%s) '
			'ORDER BY created_at LIMIT 1',
			(str(name or ''),))
		return rows[0] if rows else None

	def _require_plant(self, plant_id: str) -> dict:
		rows = self._query(f'SELECT * FROM plants WHERE id = {self._ph()}',
						   f'SELECT * FROM plants WHERE id = {self._ph()}',
						   (str(plant_id or ''),))
		if not rows:
			raise ValueError(f'unknown plant_id: {plant_id}')
		return rows[0]

	def resolve(self, plant: str) -> dict:
		plant = str(plant or '').strip()
		if not plant:
			raise ValueError('plant must be non-empty')
		by_name = self.get_by_name(plant)
		if by_name:
			return by_name
		return self._require_plant(plant)

	def list_plants(self, status: str = '', kind: str = '') -> list[dict]:
		rows = self._query('SELECT * FROM plants ORDER BY name',
						   'SELECT * FROM plants ORDER BY name', ())
		if status:
			rows = [r for r in rows if str(r.get('status') or '') == status.lower()]
		if kind:
			rows = [r for r in rows if str(r.get('kind') or '') == kind.lower()]
		return rows

	def set_status(self, plant_id: str, status: str) -> dict:
		status = str(status or '').strip().lower()
		if status not in STATUSES:
			raise ValueError(f'status must be one of {STATUSES}')
		row = self._require_plant(plant_id)
		with _LOCK:
			self._modify('UPDATE plants SET status = ? WHERE id = ?',
						 'UPDATE plants SET status = %s WHERE id = %s',
						 (status, str(plant_id)))
		return {**row, 'status': status}

	def log_care(self, plant: str, kind: str = 'note', at_date: str = '',
				 details: str = '', yield_amount: str = '') -> dict:
		row_plant = self.resolve(plant)
		kind = str(kind or 'note').strip().lower()
		if kind not in CARE_KINDS:
			raise ValueError(f'kind must be one of {CARE_KINDS}')
		when = _day(at_date, 'at_date') if at_date \
			else _dt.date.today().isoformat()
		eid = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO care_events (id, plant_id, kind, at_date, details, '
				'yield_amount, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)',
				'INSERT INTO care_events (id, plant_id, kind, at_date, details, '
				'yield_amount, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s)',
				(eid, row_plant['id'], kind, when,
				 str(details or '')[:1000], str(yield_amount or '')[:120],
				 time.time()))
		rows = self._query(
			'SELECT e.*, p.name AS plant_name FROM care_events e '
			'JOIN plants p ON p.id = e.plant_id '
			f'WHERE e.id = {self._ph()}',
			'SELECT e.*, p.name AS plant_name FROM care_events e '
			'JOIN plants p ON p.id = e.plant_id '
			'WHERE e.id = %s',
			(eid,))
		return rows[0] if rows else {}

	def history(self, plant: str, limit: int = 100) -> list[dict]:
		row_plant = self.resolve(plant)
		rows = self._query(
			'SELECT e.*, p.name AS plant_name FROM care_events e '
			'JOIN plants p ON p.id = e.plant_id '
			f'WHERE e.plant_id = {self._ph()} '
			'ORDER BY e.at_date DESC, e.created_at DESC',
			'SELECT e.*, p.name AS plant_name FROM care_events e '
			'JOIN plants p ON p.id = e.plant_id '
			'WHERE e.plant_id = %s '
			'ORDER BY e.at_date DESC, e.created_at DESC',
			(str(row_plant['id']),))
		return rows[:max(1, int(limit))]

	def _last_care(self, plant_id: str, kind: str) -> str:
		rows = self._query(
			f'SELECT MAX(at_date) AS d FROM care_events WHERE plant_id = {self._ph()} '
			f'AND kind = {self._ph()}',
			'SELECT MAX(at_date) AS d FROM care_events WHERE plant_id = %s '
			'AND kind = %s',
			(str(plant_id), kind))
		return str(rows[0].get('d') or '') if rows else ''

	def radar(self, thirsty_days: int = 7) -> dict:
		today = _dt.date.today()
		thirsty = []
		for p in self.list_plants(status='growing'):
			last = self._last_care(str(p['id']), 'watering')
			if not last:
				thirsty.append({**p, 'last_watered': '', 'days_since_water': None})
				continue
			try:
				days = (today - _dt.date.fromisoformat(last[:10])).days
			except ValueError:
				continue
			if days >= max(1, int(thirsty_days)):
				thirsty.append({**p, 'last_watered': last,
								'days_since_water': days})
		thirsty.sort(key=lambda r: -(r['days_since_water'] or 10 ** 6))
		return {'thirsty_days': int(thirsty_days), 'thirsty': thirsty,
				'thirsty_count': len(thirsty),
				'total_growing': len(self.list_plants(status='growing'))}
