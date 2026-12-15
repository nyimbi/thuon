# core/health.py
"""Health stack store: medications + dose logs, symptom diary,
appointments, workouts and meals — one SQLite file (health.db),
the deadlines store pattern. Local-first by design: health data
never leaves the machine except through user-invoked exports.
"""

from __future__ import annotations

import sqlite3
import threading
import time
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

_LOCK = threading.RLock()


def _today() -> date:
	return date.today()


def _now_iso() -> str:
	return datetime.now().isoformat(timespec='minutes')


from core.pg_runtime import PgDualMixin

_TABLES = ('medications', 'dose_logs', 'symptom_entries', 'appointments', 'workouts', 'meals')


class HealthStore(PgDualMixin):
	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'health.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS medications (id TEXT PRIMARY KEY, '
					'name TEXT NOT NULL, dosage TEXT NOT NULL DEFAULT \'\', '
					'times TEXT NOT NULL DEFAULT \'08:00\', prescriber TEXT NOT NULL DEFAULT \'\', '
					'refill_date TEXT NOT NULL DEFAULT \'\', notes TEXT NOT NULL DEFAULT \'\', '
					'active INTEGER NOT NULL DEFAULT 1, created_at DOUBLE PRECISION NOT NULL)')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS dose_logs (id TEXT PRIMARY KEY, '
					'medication_id TEXT NOT NULL, taken_at TEXT NOT NULL, '
					'taken INTEGER NOT NULL DEFAULT 1, note TEXT NOT NULL DEFAULT \'\')')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS symptom_entries (id TEXT PRIMARY KEY, '
					'logged_at TEXT NOT NULL, text TEXT NOT NULL, '
					'severity INTEGER NOT NULL DEFAULT 3, tags TEXT NOT NULL DEFAULT \'\', '
					'created_at DOUBLE PRECISION NOT NULL)')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS appointments (id TEXT PRIMARY KEY, '
					'title TEXT NOT NULL, when_iso TEXT NOT NULL, '
					'provider TEXT NOT NULL DEFAULT \'\', questions TEXT NOT NULL DEFAULT \'\', '
					'created_at DOUBLE PRECISION NOT NULL)')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS workouts (id TEXT PRIMARY KEY, '
					'name TEXT NOT NULL, minutes DOUBLE PRECISION NOT NULL DEFAULT 0, '
					'kind TEXT NOT NULL DEFAULT \'\', workout_date TEXT NOT NULL, '
					'notes TEXT NOT NULL DEFAULT \'\', created_at DOUBLE PRECISION NOT NULL)')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS meals (id TEXT PRIMARY KEY, '
					'meal_date TEXT NOT NULL, text TEXT NOT NULL, calories INTEGER, '
					'photo_path TEXT NOT NULL DEFAULT \'\', created_at DOUBLE PRECISION NOT NULL)')
				conn.commit()
			for _t in _TABLES:
				self._import_legacy_tables([_t], _t, self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS medications (
						id TEXT PRIMARY KEY, name TEXT NOT NULL, dosage TEXT NOT NULL DEFAULT '',
						times TEXT NOT NULL DEFAULT '08:00', prescriber TEXT NOT NULL DEFAULT '',
						refill_date TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
						active INTEGER NOT NULL DEFAULT 1, created_at REAL NOT NULL
					);
					CREATE TABLE IF NOT EXISTS dose_logs (
						id TEXT PRIMARY KEY, medication_id TEXT NOT NULL,
						taken_at TEXT NOT NULL, taken INTEGER NOT NULL DEFAULT 1,
						note TEXT NOT NULL DEFAULT ''
					);
					CREATE TABLE IF NOT EXISTS symptom_entries (
						id TEXT PRIMARY KEY, logged_at TEXT NOT NULL, text TEXT NOT NULL,
						severity INTEGER NOT NULL DEFAULT 3, tags TEXT NOT NULL DEFAULT '',
						created_at REAL NOT NULL
					);
					CREATE TABLE IF NOT EXISTS appointments (
						id TEXT PRIMARY KEY, title TEXT NOT NULL, when_iso TEXT NOT NULL,
						provider TEXT NOT NULL DEFAULT '', questions TEXT NOT NULL DEFAULT '',
						created_at REAL NOT NULL
					);
					CREATE TABLE IF NOT EXISTS workouts (
						id TEXT PRIMARY KEY, name TEXT NOT NULL, minutes REAL NOT NULL DEFAULT 0,
						kind TEXT NOT NULL DEFAULT '', workout_date TEXT NOT NULL,
						notes TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL
					);
					CREATE TABLE IF NOT EXISTS meals (
						id TEXT PRIMARY KEY, meal_date TEXT NOT NULL, text TEXT NOT NULL,
						calories INTEGER, photo_path TEXT NOT NULL DEFAULT '',
						created_at REAL NOT NULL
					);
					"""
				)

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		return conn

	# -- medications ---------------------------------------------------------

	def add_medication(self, name: str, dosage: str = '', times: str = '08:00',
					   prescriber: str = '', refill_date: str = '', notes: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('name must be non-empty')
		slots = [t.strip() for t in str(times or '').split(',') if t.strip()]
		for slot in slots:
			try:
				hh, mm = (int(x) for x in slot.split(':'))
				if not (0 <= hh < 24 and 0 <= mm < 60):
					raise ValueError
			except (ValueError, TypeError) as exc:
				raise ValueError(f'invalid dose time {slot!r} (want HH:MM)') from exc
		mid = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO medications (id, name, dosage, times, prescriber, refill_date, notes, active, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)',
				'INSERT INTO medications (id, name, dosage, times, prescriber, refill_date, notes, active, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s, %s, 1, %s)',
				(mid, name[:200], str(dosage or '')[:200], ','.join(slots) or '08:00',
				 str(prescriber or '')[:200], str(refill_date or '')[:10],
				 str(notes or '')[:2000], time.time()))
		return self._med(mid) or {}

	def _med(self, mid: str) -> dict | None:
		return self._query_one(
			'SELECT * FROM medications WHERE id = ?', 'SELECT * FROM medications WHERE id = %s',
			(str(mid),))

	def get_medication(self, ref: str) -> dict | None:
		row = self._med(ref)
		if row:
			return row
		return self._query_one(
			'SELECT * FROM medications WHERE lower(name) = lower(?) ORDER BY created_at LIMIT 1',
			'SELECT * FROM medications WHERE lower(name) = lower(%s) ORDER BY created_at LIMIT 1',
			(str(ref or ''),))

	def medications(self, active_only: bool = True) -> list[dict]:
		sql = 'SELECT * FROM medications' + (' WHERE active = 1' if active_only else '') + ' ORDER BY name'
		return self._query(sql, sql)

	def _slots(self, med: dict) -> list[str]:
		return [t for t in str(med.get('times') or '').split(',') if t.strip()]

	def log_dose(self, ref: str, taken: bool = True, at: str = '', note: str = '') -> dict:
		med = self.get_medication(ref)
		if not med:
			raise ValueError(f'no such medication: {ref}')
		when = str(at or _now_iso())[:16]
		try:
			datetime.fromisoformat(when)
		except ValueError as exc:
			raise ValueError(f'at must be ISO datetime, got {at!r}') from exc
		lid = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO dose_logs (id, medication_id, taken_at, taken, note) VALUES (?, ?, ?, ?, ?)',
				'INSERT INTO dose_logs (id, medication_id, taken_at, taken, note) VALUES (%s, %s, %s, %s, %s)',
				(lid, med['id'], when, 1 if taken else 0, str(note or '')[:500]))
		return {'id': lid, 'medication': med['name'], 'taken_at': when, 'taken': bool(taken)}

	def _taken_count(self, med_id: str, day: str) -> int:
		row = self._query_one(
			'SELECT COUNT(*) AS n FROM dose_logs WHERE medication_id = ? AND taken = 1 '
			'AND substr(taken_at, 1, 10) = ?',
			'SELECT COUNT(*) AS n FROM dose_logs WHERE medication_id = %s AND taken = 1 '
			'AND substr(taken_at, 1, 10) = %s',
			(str(med_id), str(day)))
		return int(row['n'] or 0) if row else 0

	def due_today(self) -> list[dict]:
		now_min = datetime.now().hour * 60 + datetime.now().minute
		out: list[dict] = []
		for med in self.medications(active_only=True):
			slots = self._slots(med)
			due = []
			for slot in slots:
				try:
					hh, mm = (int(x) for x in slot.split(':'))
				except ValueError:
					continue
				if hh * 60 + mm <= now_min:
					due.append(slot)
			taken = self._taken_count(str(med['id']), _today().isoformat())
			out.append({**med, 'due_slots': due, 'taken_today': taken,
						'remaining_today': max(0, len(due) - taken)})
		return out

	def adherence(self, days: int = 7) -> dict:
		end = _today()
		start = end - timedelta(days=max(0, int(days)) - 1)
		per_med: list[dict] = []
		total_expected = total_taken = 0
		for med in self.medications(active_only=True):
			n_slots = len(self._slots(med))
			expected = n_slots * int(days)
			row = self._query_one(
				'SELECT COUNT(*) AS n FROM dose_logs WHERE medication_id = ? AND taken = 1 '
				'AND substr(taken_at, 1, 10) BETWEEN ? AND ?',
				'SELECT COUNT(*) AS n FROM dose_logs WHERE medication_id = %s AND taken = 1 '
				'AND substr(taken_at, 1, 10) BETWEEN %s AND %s',
				(str(med['id']), start.isoformat(), end.isoformat())) or {}
			taken = min(int(row.get('n') or 0), expected) if expected else int(row.get('n') or 0)
			total_expected += expected
			total_taken += taken
			per_med.append({'name': med['name'], 'expected': expected, 'taken': taken,
							'pct': round(100.0 * taken / expected, 1) if expected else None})
		return {'days': int(days), 'expected': total_expected, 'taken': total_taken,
				'pct': round(100.0 * total_taken / total_expected, 1) if total_expected else None,
				'by_medication': per_med}

	# -- symptoms ------------------------------------------------------------

	def log_symptom(self, text: str, severity: int = 3, tags: str = '', at: str = '') -> dict:
		if not str(text or '').strip():
			raise ValueError('text must be non-empty')
		sev = int(severity or 3)
		if not (1 <= sev <= 5):
			raise ValueError('severity must be 1-5')
		when = str(at or _now_iso())[:16]
		try:
			datetime.fromisoformat(when)
		except ValueError as exc:
			raise ValueError(f'at must be ISO datetime, got {at!r}') from exc
		sid = uuid.uuid4().hex[:12]
		row = {'id': sid, 'logged_at': when, 'text': str(text)[:2000], 'severity': sev,
			   'tags': str(tags or '')[:200], 'created_at': time.time()}
		with _LOCK:
			self._modify(
				'INSERT INTO symptom_entries (id, logged_at, text, severity, tags, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?)',
				'INSERT INTO symptom_entries (id, logged_at, text, severity, tags, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s)',
				(row['id'], row['logged_at'], row['text'], row['severity'], row['tags'], row['created_at']))
		return row

	def symptoms_since(self, days: int = 30, limit: int = 100) -> list[dict]:
		since = (_today() - timedelta(days=max(0, int(days)) - 1)).isoformat()
		return self._query(
			'SELECT * FROM symptom_entries WHERE substr(logged_at, 1, 10) >= ? '
			'ORDER BY logged_at DESC LIMIT ?',
			'SELECT * FROM symptom_entries WHERE substr(logged_at, 1, 10) >= %s '
			'ORDER BY logged_at DESC LIMIT %s',
			(since, int(limit)))

	# -- appointments ----------------------------------------------------------

	def add_appointment(self, title: str, when_iso: str, provider: str = '', questions: str = '') -> dict:
		if not str(title or '').strip():
			raise ValueError('title must be non-empty')
		try:
			datetime.fromisoformat(str(when_iso)[:16])
		except ValueError as exc:
			raise ValueError(f'when must be ISO datetime, got {when_iso!r}') from exc
		aid = uuid.uuid4().hex[:12]
		row = {'id': aid, 'title': str(title)[:300], 'when_iso': str(when_iso)[:16],
			   'provider': str(provider or '')[:200], 'questions': str(questions or '')[:4000],
			   'created_at': time.time()}
		with _LOCK:
			self._modify(
				'INSERT INTO appointments (id, title, when_iso, provider, questions, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?)',
				'INSERT INTO appointments (id, title, when_iso, provider, questions, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s)',
				(row['id'], row['title'], row['when_iso'], row['provider'], row['questions'], row['created_at']))
		return row

	def appointments(self, upcoming_only: bool = True, limit: int = 50) -> list[dict]:
		sql = 'SELECT * FROM appointments'
		params: list = []
		if upcoming_only:
			sql += f" WHERE when_iso >= {'%s' if self._pg else '?'}" 
			params.append(datetime.now().isoformat(timespec='minutes')[:16])
		sql += f" ORDER BY when_iso LIMIT {'%s' if self._pg else '?'}"
		params.append(int(limit))
		return self._query(sql, sql, params)

	def get_appointment(self, aid: str) -> dict | None:
		return self._query_one(
			'SELECT * FROM appointments WHERE id = ?', 'SELECT * FROM appointments WHERE id = %s',
			(str(aid),))

	# -- workouts & meals -------------------------------------------------------

	def log_workout(self, name: str, minutes: float, kind: str = '', workout_date: str = '',
					notes: str = '') -> dict:
		if not str(name or '').strip():
			raise ValueError('name must be non-empty')
		if float(minutes or 0) < 0:
			raise ValueError('minutes must be >= 0')
		day = str(workout_date or _today().isoformat())[:10]
		try:
			date.fromisoformat(day)
		except ValueError as exc:
			raise ValueError('workout_date must be YYYY-MM-DD') from exc
		wid = uuid.uuid4().hex[:12]
		row = {'id': wid, 'name': str(name)[:200], 'minutes': round(float(minutes or 0), 1),
			   'kind': str(kind or '')[:80], 'workout_date': day,
			   'notes': str(notes or '')[:1000], 'created_at': time.time()}
		with _LOCK:
			self._modify(
				'INSERT INTO workouts (id, name, minutes, kind, workout_date, notes, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?, ?)',
				'INSERT INTO workouts (id, name, minutes, kind, workout_date, notes, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s, %s)',
				(row['id'], row['name'], row['minutes'], row['kind'], row['workout_date'],
				 row['notes'], row['created_at']))
		return row

	def workouts_since(self, days: int = 7) -> dict:
		since = (_today() - timedelta(days=max(0, int(days)) - 1)).isoformat()
		rows = self._query(
			'SELECT * FROM workouts WHERE workout_date >= ? ORDER BY workout_date DESC',
			'SELECT * FROM workouts WHERE workout_date >= %s ORDER BY workout_date DESC',
			(since,))
		by_kind: dict[str, float] = {}
		for r in rows:
			k = str(r.get('kind') or 'general')
			by_kind[k] = round(by_kind.get(k, 0.0) + float(r.get('minutes') or 0), 1)
		return {'workouts': rows, 'total_minutes': round(sum(float(r['minutes']) for r in rows), 1),
				'by_kind': by_kind, 'days': int(days)}

	def log_meal(self, text: str, calories: int | None = None, photo_path: str = '',
				 meal_date: str = '') -> dict:
		if not str(text or '').strip() and not str(photo_path or '').strip():
			raise ValueError('text or photo_path is required')
		mid = uuid.uuid4().hex[:12]
		day = str(meal_date or _today().isoformat())[:10]
		row = {'id': mid, 'meal_date': day, 'text': str(text or '')[:2000],
			   'calories': int(calories) if calories is not None else None,
			   'photo_path': str(photo_path or '')[:500], 'created_at': time.time()}
		with _LOCK:
			self._modify(
				'INSERT INTO meals (id, meal_date, text, calories, photo_path, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?)',
				'INSERT INTO meals (id, meal_date, text, calories, photo_path, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s)',
				(row['id'], row['meal_date'], row['text'], row['calories'], row['photo_path'], row['created_at']))
		return row

	def meals_since(self, days: int = 7, limit: int = 50) -> list[dict]:
		since = (_today() - timedelta(days=max(0, int(days)) - 1)).isoformat()
		return self._query(
			'SELECT * FROM meals WHERE meal_date >= ? ORDER BY meal_date DESC, created_at DESC LIMIT ?',
			'SELECT * FROM meals WHERE meal_date >= %s ORDER BY meal_date DESC, created_at DESC LIMIT %s',
			(since, int(limit)))
