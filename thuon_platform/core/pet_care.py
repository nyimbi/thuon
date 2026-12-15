# core/pet_care.py
"""Pet care store: pets, health events, recurring care tasks.

Pets are first-class (household assets only *mention* pets).
Health events (vet visits, vaccinations, medication, weight) form
the medical timeline; recurring tasks (flea treatment, grooming,
dental) carry interval-based next-due dates like home maintenance.
The radar surfaces overdue/due-soon tasks and pets whose last vet
visit is stale (>12 months). Dual-backend: embedded PG (pets
schema), SQLite explicit.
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
EVENT_KINDS = ('vet', 'vaccine', 'medication', 'weight', 'grooming', 'other')
VET_STALE_DAYS = 365


def parse_day(value: str) -> _dt.date | None:
	day = str(value or '').strip()[:10]
	if not day:
		return None
	try:
		return _dt.date.fromisoformat(day)
	except ValueError:
		raise ValueError(f'invalid date (want YYYY-MM-DD): {value!r}') from None


class PetCareStore(PgDualMixin):
	_pg_schema = 'pets'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'pets.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS pets (id TEXT PRIMARY KEY, '
					"name TEXT NOT NULL, name_key TEXT NOT NULL UNIQUE, "
					"species TEXT NOT NULL DEFAULT '', breed TEXT NOT NULL DEFAULT '', "
					"birth_date TEXT NOT NULL DEFAULT '', vet TEXT NOT NULL DEFAULT '', "
					"notes TEXT NOT NULL DEFAULT '', created_at DOUBLE PRECISION NOT NULL)")
				cur.execute(
					'CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, '
					'pet_id TEXT NOT NULL, event_date TEXT NOT NULL, '
					"kind TEXT NOT NULL DEFAULT 'other', weight DOUBLE PRECISION, "
					"notes TEXT NOT NULL DEFAULT '', created_at DOUBLE PRECISION NOT NULL)")
				cur.execute(
					'CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY, '
					'pet_id TEXT NOT NULL, task TEXT NOT NULL, '
					'interval_days INTEGER NOT NULL, '
					"last_done TEXT NOT NULL DEFAULT '', next_due TEXT NOT NULL, "
					'created_at DOUBLE PRECISION NOT NULL)')
				cur.execute('CREATE INDEX IF NOT EXISTS idx_pets_events '
							'ON events(pet_id, event_date)')
				conn.commit()
			self._import_legacy_tables(['pets', 'events', 'tasks'], 'pets', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS pets (
						id TEXT PRIMARY KEY, name TEXT NOT NULL,
						name_key TEXT NOT NULL UNIQUE, species TEXT NOT NULL DEFAULT '',
						breed TEXT NOT NULL DEFAULT '', birth_date TEXT NOT NULL DEFAULT '',
						vet TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
						created_at REAL NOT NULL);
					CREATE TABLE IF NOT EXISTS events (
						id TEXT PRIMARY KEY, pet_id TEXT NOT NULL,
						event_date TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'other',
						weight REAL, notes TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL);
					CREATE TABLE IF NOT EXISTS tasks (
						id TEXT PRIMARY KEY, pet_id TEXT NOT NULL, task TEXT NOT NULL,
						interval_days INTEGER NOT NULL, last_done TEXT NOT NULL DEFAULT '',
						next_due TEXT NOT NULL, created_at REAL NOT NULL);
					CREATE INDEX IF NOT EXISTS idx_pets_events ON events(pet_id, event_date);
					""")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	# -- pets -----------------------------------------------------------
	def add_pet(self, name: str, species: str = '', breed: str = '',
				birth_date: str = '', vet: str = '', notes: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('pet name must be non-empty')
		key = name.lower()
		if self._pet_by_key(key) is not None:
			raise ValueError(f'pet already exists: {name}')
		born = parse_day(birth_date)
		pid = uuid.uuid4().hex[:12]
		row = {'id': pid, 'name': name, 'name_key': key,
			   'species': str(species or '').strip().lower()[:60],
			   'breed': str(breed or '')[:120],
			   'birth_date': born.isoformat() if born else '',
			   'vet': str(vet or '')[:200], 'notes': str(notes or '')[:1000],
			   'created_at': time.time()}
		sql = ('INSERT INTO pets (id, name, name_key, species, breed, birth_date, vet, '
			   'notes, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)'
			   if self._pg else
			   'INSERT INTO pets (id, name, name_key, species, breed, birth_date, vet, '
			   'notes, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def _pet_by_key(self, key: str) -> dict | None:
		rows = self._query(f'SELECT * FROM pets WHERE name_key = {self._ph()}',
						   f'SELECT * FROM pets WHERE name_key = {self._ph()}',
						   (key,))
		return rows[0] if rows else None

	def _require_pet(self, name: str) -> dict:
		pet = self._pet_by_key(str(name or '').strip().lower())
		if pet is None:
			raise ValueError(f'unknown pet: {name}')
		return pet

	def pets(self, today: _dt.date | None = None) -> list[dict]:
		today = today or _dt.date.today()
		rows = self._query('SELECT * FROM pets ORDER BY name',
						   'SELECT * FROM pets ORDER BY name')
		for r in rows:
			born = parse_day(str(r.get('birth_date') or ''))
			r['age_days'] = (today - born).days if born else None
		return rows

	# -- events ---------------------------------------------------------
	def log_event(self, pet_name: str, kind: str = 'other', event_date: str = '',
				  weight=None, notes: str = '') -> dict:
		pet = self._require_pet(pet_name)
		kind = str(kind or 'other').strip().lower()
		if kind not in EVENT_KINDS:
			raise ValueError(f'kind must be one of {EVENT_KINDS}')
		w = None
		if weight is not None and str(weight).strip() != '':
			try:
				w = float(weight)
			except (ValueError, TypeError):
				raise ValueError('weight must be a number') from None
			if w < 0:
				raise ValueError('weight must be >= 0')
		day = parse_day(event_date) or _dt.date.today()
		eid = uuid.uuid4().hex[:12]
		row = {'id': eid, 'pet_id': pet['id'], 'event_date': day.isoformat(),
			   'kind': kind, 'weight': w, 'notes': str(notes or '')[:1000],
			   'created_at': time.time()}
		sql = ('INSERT INTO events (id, pet_id, event_date, kind, weight, notes, created_at) '
			   'VALUES (%s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO events (id, pet_id, event_date, kind, weight, notes, created_at) '
			   'VALUES (?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return {**row, 'pet_name': pet['name']}

	def events(self, pet_name: str = '', limit: int = 100) -> list[dict]:
		ph = self._ph()
		if pet_name:
			pet = self._require_pet(pet_name)
			return self._query(
				f'SELECT * FROM events WHERE pet_id = {ph} '
				'ORDER BY event_date DESC, created_at DESC LIMIT ' + ph,
				f'SELECT * FROM events WHERE pet_id = {ph} '
				'ORDER BY event_date DESC, created_at DESC LIMIT ' + ph,
				(str(pet['id']), int(limit)))
		return self._query(
			f'SELECT * FROM events ORDER BY event_date DESC, created_at DESC LIMIT {ph}',
			f'SELECT * FROM events ORDER BY event_date DESC, created_at DESC LIMIT {ph}',
			(int(limit),))

	# -- recurring tasks --------------------------------------------------
	def add_task(self, pet_name: str, task: str, interval_days: int,
				 last_done: str = '', next_due: str = '') -> dict:
		pet = self._require_pet(pet_name)
		task = str(task or '').strip()
		if not task:
			raise ValueError('task name must be non-empty')
		interval = int(interval_days or 0)
		if interval < 1:
			raise ValueError('interval_days must be >= 1')
		existing = self._query(
			f'SELECT * FROM tasks WHERE pet_id = {self._ph()} AND lower(task) = lower({self._ph()})',
			f'SELECT * FROM tasks WHERE pet_id = {self._ph()} AND lower(task) = lower({self._ph()})',
			(str(pet['id']), task))
		if existing:
			raise ValueError(f'task already exists for {pet["name"]}: {task}')
		last = parse_day(last_done)
		explicit = parse_day(next_due)
		if explicit is not None:
			due = explicit
		elif last is not None:
			due = last + _dt.timedelta(days=interval)
		else:
			due = _dt.date.today() + _dt.timedelta(days=interval)
		tid = uuid.uuid4().hex[:12]
		row = {'id': tid, 'pet_id': pet['id'], 'task': task,
			   'interval_days': interval,
			   'last_done': last.isoformat() if last else '',
			   'next_due': due.isoformat(), 'created_at': time.time()}
		sql = ('INSERT INTO tasks (id, pet_id, task, interval_days, last_done, next_due, '
			   'created_at) VALUES (%s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO tasks (id, pet_id, task, interval_days, last_done, next_due, '
			   'created_at) VALUES (?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return {**row, 'pet_name': pet['name']}

	def complete_task(self, pet_name: str, task: str, done_date: str = '') -> dict:
		pet = self._require_pet(pet_name)
		rows = self._query(
			f'SELECT * FROM tasks WHERE pet_id = {self._ph()} AND lower(task) = lower({self._ph()})',
			f'SELECT * FROM tasks WHERE pet_id = {self._ph()} AND lower(task) = lower({self._ph()})',
			(str(pet['id']), str(task or '').strip()))
		if not rows:
			raise ValueError(f'unknown task for {pet["name"]}: {task}')
		done = parse_day(done_date) or _dt.date.today()
		next_due = (done + _dt.timedelta(days=int(rows[0]['interval_days']))).isoformat()
		with _LOCK:
			self._modify(
				'UPDATE tasks SET last_done = ?, next_due = ? WHERE id = ?',
				'UPDATE tasks SET last_done = %s, next_due = %s WHERE id = %s',
				(done.isoformat(), next_due, str(rows[0]['id'])))
		return {**rows[0], 'last_done': done.isoformat(), 'next_due': next_due}

	def tasks(self, today: _dt.date | None = None) -> list[dict]:
		today = today or _dt.date.today()
		rows = self._query('SELECT * FROM tasks ORDER BY next_due, task',
						   'SELECT * FROM tasks ORDER BY next_due, task')
		pet_names = {str(p['id']): p['name'] for p in self.pets(today)}
		for r in rows:
			r['pet_name'] = pet_names.get(str(r.get('pet_id')))
			due = parse_day(str(r.get('next_due') or ''))
			r['days_until'] = (due - today).days if due else None
		return rows

	# -- summary / radar --------------------------------------------------
	def pet_summary(self, pet_name: str, today: _dt.date | None = None) -> dict:
		today = today or _dt.date.today()
		pet = self._require_pet(pet_name)
		events = self.events(pet_name, limit=10000)
		weights = [e for e in events if e.get('weight') is not None]
		vet_visits = [e for e in events if e.get('kind') == 'vet']
		born = parse_day(str(pet.get('birth_date') or ''))
		last_vet = parse_day(str(vet_visits[0]['event_date'])) if vet_visits else None
		return {'pet': pet['name'], 'species': pet.get('species'),
				'age_days': (today - born).days if born else None,
				'last_weight': weights[0]['weight'] if weights else None,
				'last_weight_date': weights[0]['event_date'] if weights else None,
				'events': len(events),
				'last_vet_visit': vet_visits[0]['event_date'] if vet_visits else None,
				'vet_stale': last_vet is None or (today - last_vet).days > VET_STALE_DAYS}

	def radar(self, days: int = 30, today: _dt.date | None = None) -> dict:
		today = today or _dt.date.today()
		tasks = self.tasks(today)
		overdue = [t for t in tasks if t['days_until'] is not None and t['days_until'] < 0]
		soon = [t for t in tasks if t['days_until'] is not None
				and 0 <= t['days_until'] <= int(days)]
		stale_vet = []
		for pet in self.pets(today):
			summary = self.pet_summary(str(pet['name']), today)
			if summary['vet_stale']:
				stale_vet.append({'pet': pet['name'],
								  'last_vet_visit': summary['last_vet_visit']})
		return {'today': today.isoformat(), 'soon_days': int(days),
				'overdue_tasks': overdue, 'due_soon_tasks': soon,
				'overdue_count': len(overdue), 'due_soon_count': len(soon),
				'stale_vet': stale_vet, 'stale_vet_count': len(stale_vet),
				'pet_count': len(self.pets(today))}
