# core/school_radar.py
"""School radar store: terms + key school dates per child.

Answers "what is due at school this week, and are we in term or
holiday?" Terms are explicit date ranges (never inferred from a
calendar); events (exams, meetings, form deadlines, trips, sports)
carry child/category and a done flag. The radar lists upcoming
undone events ordered by date. Dual-backend: embedded PG (school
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
CATEGORIES = ('exam', 'meeting', 'deadline', 'trip', 'sport', 'form', 'other')


def parse_day(value: str, field: str = 'date') -> _dt.date:
	day = str(value or '').strip()[:10]
	try:
		return _dt.date.fromisoformat(day)
	except ValueError:
		raise ValueError(f'invalid {field} (want YYYY-MM-DD): {value!r}') from None


class SchoolRadarStore(PgDualMixin):
	_pg_schema = 'school'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'school.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, '
					"child_name TEXT NOT NULL DEFAULT '', title TEXT NOT NULL, "
					"event_date TEXT NOT NULL, category TEXT NOT NULL DEFAULT 'other', "
					"location TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', "
					'done INTEGER NOT NULL DEFAULT 0, created_at DOUBLE PRECISION NOT NULL)')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS terms (id TEXT PRIMARY KEY, '
					"name TEXT NOT NULL, start_date TEXT NOT NULL, end_date TEXT NOT NULL, "
					'created_at DOUBLE PRECISION NOT NULL)')
				cur.execute('CREATE INDEX IF NOT EXISTS idx_school_events '
							'ON events(event_date)')
				conn.commit()
			self._import_legacy_tables(['events', 'terms'], 'events', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS events (
						id TEXT PRIMARY KEY, child_name TEXT NOT NULL DEFAULT '',
						title TEXT NOT NULL, event_date TEXT NOT NULL,
						category TEXT NOT NULL DEFAULT 'other', location TEXT NOT NULL DEFAULT '',
						notes TEXT NOT NULL DEFAULT '', done INTEGER NOT NULL DEFAULT 0,
						created_at REAL NOT NULL);
					CREATE TABLE IF NOT EXISTS terms (
						id TEXT PRIMARY KEY, name TEXT NOT NULL,
						start_date TEXT NOT NULL, end_date TEXT NOT NULL,
						created_at REAL NOT NULL);
					CREATE INDEX IF NOT EXISTS idx_school_events ON events(event_date);
					""")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	# -- events ---------------------------------------------------------
	def add_event(self, title: str, event_date: str, child_name: str = '',
				  category: str = 'other', location: str = '', notes: str = '') -> dict:
		title = str(title or '').strip()
		if not title:
			raise ValueError('event title must be non-empty')
		category = str(category or 'other').strip().lower()
		if category not in CATEGORIES:
			raise ValueError(f'category must be one of {CATEGORIES}')
		eid = uuid.uuid4().hex[:12]
		row = {'id': eid, 'child_name': str(child_name or '')[:120],
			   'title': title[:300],
			   'event_date': parse_day(event_date, 'event_date').isoformat(),
			   'category': category, 'location': str(location or '')[:200],
			   'notes': str(notes or '')[:1000], 'done': 0,
			   'created_at': time.time()}
		sql = ('INSERT INTO events (id, child_name, title, event_date, category, location, '
			   'notes, done, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)'
			   if self._pg else
			   'INSERT INTO events (id, child_name, title, event_date, category, location, '
			   'notes, done, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def _decorate(self, rows: list[dict], today: _dt.date) -> list[dict]:
		for r in rows:
			day = parse_day(str(r.get('event_date') or ''))
			r['days_until'] = (day - today).days
		return rows

	def events(self, child_name: str = '', category: str = '',
			   include_done: bool = False, today: _dt.date | None = None) -> list[dict]:
		rows = self._query('SELECT * FROM events ORDER BY event_date, title',
						   'SELECT * FROM events ORDER BY event_date, title')
		if not include_done:
			rows = [r for r in rows if not r.get('done')]
		if child_name:
			rows = [r for r in rows
					if str(r.get('child_name') or '').lower() == str(child_name).lower()]
		if category:
			rows = [r for r in rows
					if str(r.get('category') or '') == str(category).lower()]
		return self._decorate(rows, today or _dt.date.today())

	def complete_event(self, event_id: str, done: bool = True) -> bool:
		with _LOCK:
			n = self._modify(
				'UPDATE events SET done = ? WHERE id = ?',
				'UPDATE events SET done = %s WHERE id = %s',
				(1 if done else 0, str(event_id)))
		return n > 0

	# -- terms ----------------------------------------------------------
	def add_term(self, name: str, start_date: str, end_date: str) -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('term name must be non-empty')
		start = parse_day(start_date, 'start_date')
		end = parse_day(end_date, 'end_date')
		if end < start:
			raise ValueError('end_date must be >= start_date')
		terms = self.terms()
		for t in terms:
			ts, te = parse_day(str(t['start_date'])), parse_day(str(t['end_date']))
			if start <= te and end >= ts:
				raise ValueError(f'term overlaps existing term: {t["name"]}')
		tid = uuid.uuid4().hex[:12]
		row = {'id': tid, 'name': name[:120], 'start_date': start.isoformat(),
			   'end_date': end.isoformat(), 'created_at': time.time()}
		sql = ('INSERT INTO terms (id, name, start_date, end_date, created_at) '
			   'VALUES (%s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO terms (id, name, start_date, end_date, created_at) '
			   'VALUES (?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def terms(self) -> list[dict]:
		return self._query('SELECT * FROM terms ORDER BY start_date',
						   'SELECT * FROM terms ORDER BY start_date')

	def term_status(self, today: _dt.date | None = None) -> dict:
		today = today or _dt.date.today()
		terms = self.terms()
		for t in terms:
			start = parse_day(str(t['start_date']))
			end = parse_day(str(t['end_date']))
			if start <= today <= end:
				return {'in_term': True, 'term': t['name'],
						'days_left_in_term': (end - today).days,
						'next_term': None}
		next_terms = [t for t in terms if parse_day(str(t['start_date'])) > today]
		return {'in_term': False, 'term': None, 'days_left_in_term': None,
				'next_term': terms[terms.index(next_terms[0])] if next_terms else None,
				'days_until_next_term': ((parse_day(str(next_terms[0]['start_date'])) - today).days
										 if next_terms else None)}

	# -- radar ----------------------------------------------------------
	def radar(self, days: int = 30, today: _dt.date | None = None) -> dict:
		today = today or _dt.date.today()
		upcoming = [e for e in self.events(today=today)
					if 0 <= e['days_until'] <= int(days)]
		overdue = [e for e in self.events(today=today) if e['days_until'] < 0]
		status = self.term_status(today)
		return {'today': today.isoformat(), 'soon_days': int(days),
				'in_term': status['in_term'], 'term': status.get('term'),
				'next_term': status.get('next_term'),
				'upcoming_count': len(upcoming), 'overdue_count': len(overdue),
				'upcoming': upcoming, 'overdue': overdue}
