# core/screening_radar.py
"""Screening radar store: vaccinations/screenings due per person.

Expiry_radar kin, person-scoped: each screening has an interval
(flu yearly, dental 6-monthly…) or a one-off due date; logging a
completion advances next_due by the interval from the done date.
No-date items report unknown — medical due dates are never guessed.
Dual-backend: embedded PG (screening schema), SQLite explicit.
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


def _day(value: str, field: str) -> _dt.date | None:
	text = str(value or '').strip()[:10]
	if not text:
		return None
	try:
		return _dt.date.fromisoformat(text)
	except ValueError:
		raise ValueError(f'invalid {field} (want YYYY-MM-DD): {value!r}') from None


class ScreeningRadarStore(PgDualMixin):
	_pg_schema = 'screening'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'screening.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS screenings (id TEXT PRIMARY KEY, '
					"person TEXT NOT NULL, name TEXT NOT NULL, "
					'interval_days INTEGER, last_done TEXT NOT NULL DEFAULT \'\', '
					"next_due TEXT NOT NULL DEFAULT '', provider TEXT NOT NULL DEFAULT '', "
					"notes TEXT NOT NULL DEFAULT '', created_at DOUBLE PRECISION NOT NULL)")
				cur.execute(
					'CREATE TABLE IF NOT EXISTS completions (id TEXT PRIMARY KEY, '
					'screening_id TEXT NOT NULL, done_date TEXT NOT NULL, '
					"provider TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', "
					'created_at DOUBLE PRECISION NOT NULL)')
				conn.commit()
			self._import_legacy_tables(['screenings', 'completions'],
									   'screenings', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS screenings (
						id TEXT PRIMARY KEY, person TEXT NOT NULL, name TEXT NOT NULL,
						interval_days INTEGER, last_done TEXT NOT NULL DEFAULT '',
						next_due TEXT NOT NULL DEFAULT '', provider TEXT NOT NULL DEFAULT '',
						notes TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL);
					CREATE TABLE IF NOT EXISTS completions (
						id TEXT PRIMARY KEY, screening_id TEXT NOT NULL,
						done_date TEXT NOT NULL, provider TEXT NOT NULL DEFAULT '',
						notes TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL);
					""")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def _decorate(self, rows: list[dict], today: _dt.date) -> list[dict]:
		for r in rows:
			due = _day(str(r.get('next_due') or ''), 'next_due')
			r['days_until'] = (due - today).days if due else None
		return rows

	def add_screening(self, person: str, name: str, interval_days=None,
					  last_done: str = '', next_due: str = '',
					  provider: str = '', notes: str = '') -> dict:
		person = str(person or '').strip()
		name = str(name or '').strip()
		if not person or not name:
			raise ValueError('person and screening name must be non-empty')
		interval = None
		if interval_days is not None and str(interval_days).strip() != '':
			try:
				interval = int(float(interval_days))
			except (ValueError, TypeError):
				raise ValueError('interval_days must be a number') from None
			if interval < 1:
				raise ValueError('interval_days must be >= 1')
		last = _day(last_done, 'last_done')
		explicit = _day(next_due, 'next_due')
		if explicit is not None:
			due = explicit
		elif last is not None and interval:
			due = last + _dt.timedelta(days=interval)
		else:
			due = None
		sid = uuid.uuid4().hex[:12]
		row = {'id': sid, 'person': person[:200], 'name': name[:300],
			   'interval_days': interval,
			   'last_done': last.isoformat() if last else '',
			   'next_due': due.isoformat() if due else '',
			   'provider': str(provider or '')[:200],
			   'notes': str(notes or '')[:1000], 'created_at': time.time()}
		sql = ('INSERT INTO screenings (id, person, name, interval_days, last_done, '
			   'next_due, provider, notes, created_at) '
			   'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO screenings (id, person, name, interval_days, last_done, '
			   'next_due, provider, notes, created_at) '
			   'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def screenings(self, person: str = '',
				   today: _dt.date | None = None) -> list[dict]:
		rows = self._query('SELECT * FROM screenings ORDER BY next_due, person, name',
						   'SELECT * FROM screenings ORDER BY next_due, person, name')
		if person:
			rows = [r for r in rows
					if str(r.get('person') or '').lower() == str(person).lower()]
		return self._decorate(rows, today or _dt.date.today())

	def _require(self, screening_id: str) -> dict:
		rows = self._query(f'SELECT * FROM screenings WHERE id = {self._ph()}',
						   f'SELECT * FROM screenings WHERE id = {self._ph()}',
						   (str(screening_id or ''),))
		if not rows:
			raise ValueError(f'unknown screening_id: {screening_id}')
		return rows[0]

	def log_done(self, screening_id: str, done_date: str = '',
				 provider: str = '', notes: str = '') -> dict:
		row = self._require(screening_id)
		done = _day(done_date, 'done_date') or _dt.date.today()
		cid = uuid.uuid4().hex[:12]
		comp = {'id': cid, 'screening_id': row['id'],
				'done_date': done.isoformat(),
				'provider': str(provider or row.get('provider') or '')[:200],
				'notes': str(notes or '')[:1000], 'created_at': time.time()}
		sql = ('INSERT INTO completions (id, screening_id, done_date, provider, notes, '
			   'created_at) VALUES (%s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO completions (id, screening_id, done_date, provider, notes, '
			   'created_at) VALUES (?, ?, ?, ?, ?, ?)')
		interval = row.get('interval_days')
		next_due = ((done + _dt.timedelta(days=int(interval))).isoformat()
					if interval else '')
		with _LOCK:
			self._modify(sql, sql, tuple(comp.values()))
			self._modify(
				'UPDATE screenings SET last_done = ?, next_due = ? WHERE id = ?',
				'UPDATE screenings SET last_done = %s, next_due = %s WHERE id = %s',
				(done.isoformat(), next_due, str(row['id'])))
		return {**comp, 'next_due': next_due, 'person': row['person'],
				'name': row['name']}

	def history(self, screening_id: str) -> dict:
		row = self._require(screening_id)
		rows = self._query(
			f'SELECT * FROM completions WHERE screening_id = {self._ph()} '
			'ORDER BY done_date DESC',
			f'SELECT * FROM completions WHERE screening_id = {self._ph()} '
			'ORDER BY done_date DESC',
			(str(row['id']),))
		return {'screening': self._decorate([row], _dt.date.today())[0],
				'completions': rows}

	def radar(self, days: int = 60, today: _dt.date | None = None) -> dict:
		today = today or _dt.date.today()
		rows = self.screenings(today=today)
		overdue = [r for r in rows if r['days_until'] is not None and r['days_until'] < 0]
		soon = [r for r in rows if r['days_until'] is not None
				and 0 <= r['days_until'] <= int(days)]
		unknown = [r for r in rows if r['days_until'] is None]
		return {'today': today.isoformat(), 'soon_days': int(days),
				'count': len(rows), 'overdue': overdue, 'due_soon': soon,
				'unknown': unknown,
				'counts': {'overdue': len(overdue), 'due_soon': len(soon),
						   'unknown': len(unknown)}}
