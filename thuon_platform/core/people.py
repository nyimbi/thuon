# core/people.py
"""People graph store: the shared CRM substrate for personal_crm and
future relationship-aware capabilities (architecture principle 3).

One SQLite file (people.db), the deadlines store pattern. Birthdays
stored as MM-DD or YYYY-MM-DD; occasions() computes next occurrences.
"""

from __future__ import annotations

import sqlite3
import threading
import time
import uuid
from datetime import date
from pathlib import Path

_LOCK = threading.Lock()


def _today() -> date:
	return date.today()


def _parse_birthday(value: str) -> tuple[int, int, int | None] | None:
	parts = str(value or '').strip().split('-')
	try:
		if len(parts) == 2:
			mm, dd = int(parts[0]), int(parts[1])
			date(2000, mm, dd)
			return mm, dd, None
		if len(parts) == 3:
			yy, mm, dd = int(parts[0]), int(parts[1]), int(parts[2])
			date(yy, mm, dd)
			return mm, dd, yy
	except (ValueError, TypeError):
		return None
	return None


def _next_occurrence(mm: int, dd: int, today: date, window_end: date) -> date | None:
	for year in (today.year, today.year + 1):
		try:
			d = date(year, mm, dd)
		except ValueError:
			# Feb 29 birthdays are observed on Feb 28 in non-leap years
			try:
				d = date(year, mm, dd - 1)
			except ValueError:
				continue
		if today <= d <= window_end:
			return d
	return None


from core.pg_runtime import PgDualMixin


class PeopleStore(PgDualMixin):
	_pg_schema = 'people'
	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'people.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS people (id TEXT PRIMARY KEY, '
					'name TEXT NOT NULL, relation TEXT NOT NULL DEFAULT \'\', '
					'birthday TEXT NOT NULL DEFAULT \'\', email TEXT NOT NULL DEFAULT \'\', '
					'phone TEXT NOT NULL DEFAULT \'\', notes TEXT NOT NULL DEFAULT \'\', '
					'gift_ideas TEXT NOT NULL DEFAULT \'\', '
					'last_contact_date TEXT NOT NULL DEFAULT \'\', '
					'created_at DOUBLE PRECISION NOT NULL)')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS interactions (id TEXT PRIMARY KEY, '
					'person_id TEXT NOT NULL REFERENCES people(id), '
					'kind TEXT NOT NULL DEFAULT \'contact\', summary TEXT NOT NULL DEFAULT \'\', '
					'at_date TEXT NOT NULL)')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS commitments (id TEXT PRIMARY KEY, '
					'person_id TEXT NOT NULL REFERENCES people(id), text TEXT NOT NULL, '
					'due_date TEXT NOT NULL DEFAULT \'\', status TEXT NOT NULL DEFAULT \'open\', '
					'created_at DOUBLE PRECISION NOT NULL)')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS gifts (id TEXT PRIMARY KEY, '
					'person_id TEXT NOT NULL REFERENCES people(id), gift TEXT NOT NULL, '
					'direction TEXT NOT NULL DEFAULT \'given\', '
					'occasion TEXT NOT NULL DEFAULT \'\', at_date TEXT NOT NULL, '
					'created_at DOUBLE PRECISION NOT NULL)')
				conn.commit()
			for t in ('people', 'interactions', 'commitments', 'gifts'):
				self._import_legacy_tables([t], t, self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS people (
						id TEXT PRIMARY KEY, name TEXT NOT NULL, relation TEXT NOT NULL DEFAULT '',
						birthday TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '',
						phone TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
						gift_ideas TEXT NOT NULL DEFAULT '', last_contact_date TEXT NOT NULL DEFAULT '',
						created_at REAL NOT NULL
					);
					CREATE TABLE IF NOT EXISTS interactions (
						id TEXT PRIMARY KEY, person_id TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'contact',
						summary TEXT NOT NULL DEFAULT '', at_date TEXT NOT NULL,
						FOREIGN KEY (person_id) REFERENCES people(id)
					);
					CREATE TABLE IF NOT EXISTS commitments (
						id TEXT PRIMARY KEY, person_id TEXT NOT NULL, text TEXT NOT NULL,
						due_date TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'open',
						created_at REAL NOT NULL,
						FOREIGN KEY (person_id) REFERENCES people(id)
					);
					CREATE TABLE IF NOT EXISTS gifts (
						id TEXT PRIMARY KEY, person_id TEXT NOT NULL, gift TEXT NOT NULL,
						direction TEXT NOT NULL DEFAULT 'given', occasion TEXT NOT NULL DEFAULT '',
						at_date TEXT NOT NULL, created_at REAL NOT NULL,
						FOREIGN KEY (person_id) REFERENCES people(id)
					);
					"""
				)

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		return conn

	@staticmethod
	def _row(row) -> dict:
		return dict(row)

	def add_person(self, name: str, relation: str = '', birthday: str = '', email: str = '',
				   phone: str = '', notes: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('name must be non-empty')
		if self.get_by_name(name) is not None:
			raise ValueError(f'person already exists: {name}')
		if birthday and _parse_birthday(str(birthday)) is None:
			raise ValueError('birthday must be MM-DD or YYYY-MM-DD')
		pid = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO people (id, name, relation, birthday, email, phone, notes, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
				'INSERT INTO people (id, name, relation, birthday, email, phone, notes, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s, %s, %s)',
				(pid, name[:200], str(relation or '')[:120], str(birthday or '')[:20],
				 str(email or '')[:300], str(phone or '')[:60], str(notes or '')[:4000], time.time()))
		return self.get(pid) or {}

	def get(self, person_id: str) -> dict | None:
		row = self._query_one(
			'SELECT * FROM people WHERE id = ?', 'SELECT * FROM people WHERE id = %s',
			(str(person_id),))
		return self._row(row) if row else None

	def get_by_name(self, name: str) -> dict | None:
		row = self._query_one(
			'SELECT * FROM people WHERE lower(name) = lower(?) ORDER BY created_at LIMIT 1',
			'SELECT * FROM people WHERE lower(name) = lower(%s) ORDER BY created_at LIMIT 1',
			(str(name or ''),))
		return self._row(row) if row else None

	def list_people(self, search: str = '') -> list[dict]:
		sql = 'SELECT * FROM people ORDER BY name'
		rows = self._query(sql, sql)
		out = [self._row(r) for r in rows]
		q = str(search or '').strip().lower()
		if q:
			out = [p for p in out if q in str(p.get('name') or '').lower()
				   or q in str(p.get('relation') or '').lower()
				   or q in str(p.get('notes') or '').lower()]
		return out

	def log_interaction(self, name: str, summary: str = '', kind: str = 'contact',
						at_date: str = '') -> dict:
		person = self.get_by_name(name)
		if not person:
			raise ValueError(f'no such person: {name}')
		when = str(at_date or _today().isoformat())[:10]
		try:
			date.fromisoformat(when)
		except ValueError as exc:
			raise ValueError(f'at_date must be YYYY-MM-DD, got {at_date!r}') from exc
		iid = uuid.uuid4().hex[:12]
		if self._pg:
			with _LOCK, self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'INSERT INTO interactions (id, person_id, kind, summary, at_date) '
					'VALUES (%s, %s, %s, %s, %s)',
					(iid, person['id'], str(kind or 'contact')[:60], str(summary or '')[:2000], when))
				# Backfilled older interactions must not move last-contact backwards
				cur.execute(
					'UPDATE people SET last_contact_date = %s WHERE id = %s AND last_contact_date < %s',
					(when, person['id'], when))
				conn.commit()
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'INSERT INTO interactions (id, person_id, kind, summary, at_date) VALUES (?, ?, ?, ?, ?)',
					(iid, person['id'], str(kind or 'contact')[:60], str(summary or '')[:2000], when))
				conn.execute(
					'UPDATE people SET last_contact_date = ? WHERE id = ? AND last_contact_date < ?',
					(when, person['id'], when))
		return {'id': iid, 'person_id': person['id'], 'person': person['name'],
				'kind': str(kind), 'summary': str(summary or ''), 'at_date': when}

	def add_gift_idea(self, name: str, idea: str) -> dict:
		# Read-modify-write holds the lock across both steps: concurrent
		# appends previously lost most writes.
		with _LOCK:
			person = self.get_by_name(name)
			if not person:
				raise ValueError(f'no such person: {name}')
			ideas = [x for x in str(person.get('gift_ideas') or '').split('\n') if x.strip()]
			ideas.append(str(idea or '')[:500])
			self._modify(
				'UPDATE people SET gift_ideas = ? WHERE id = ?',
				'UPDATE people SET gift_ideas = %s WHERE id = %s',
				('\n'.join(ideas), person['id']))
		return self.get(person['id']) or {}

	# -- gift journal (given/received log; ideas live on the person row) ---

	def log_gift(self, name: str, gift: str, direction: str = 'given',
				 occasion: str = '', at_date: str = '') -> dict:
		person = self.get_by_name(name)
		if not person:
			raise ValueError(f'no such person: {name}')
		gift = str(gift or '').strip()
		if not gift:
			raise ValueError('gift must be non-empty')
		direction = str(direction or 'given').strip().lower()
		if direction not in ('given', 'received'):
			raise ValueError("direction must be 'given' or 'received'")
		when = str(at_date or _today().isoformat())[:10]
		try:
			date.fromisoformat(when)
		except ValueError as exc:
			raise ValueError(f'at_date must be YYYY-MM-DD, got {at_date!r}') from exc
		gid = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO gifts (id, person_id, gift, direction, occasion, at_date, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?, ?)',
				'INSERT INTO gifts (id, person_id, gift, direction, occasion, at_date, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s, %s)',
				(gid, person['id'], gift[:500], direction,
				 str(occasion or '')[:120], when, time.time()))
		return self._gift(gid) or {}

	def _gift(self, gid: str) -> dict | None:
		return self._query_one(
			'SELECT g.*, p.name AS person_name FROM gifts g '
			'JOIN people p ON p.id = g.person_id WHERE g.id = ?',
			'SELECT g.*, p.name AS person_name FROM gifts g '
			'JOIN people p ON p.id = g.person_id WHERE g.id = %s',
			(str(gid),))

	def list_gifts(self, person_name: str = '', limit: int = 50) -> list[dict]:
		ph = '%s' if self._pg else '?'
		sql = ('SELECT g.*, p.name AS person_name FROM gifts g '
			   'JOIN people p ON p.id = g.person_id WHERE 1=1')
		params: list = []
		if person_name:
			sql += f' AND lower(p.name) = lower({ph})'
			params.append(str(person_name))
		sql += ' ORDER BY g.at_date DESC, g.created_at DESC'
		return self._query(sql, sql, params)[:max(1, int(limit))]

	def occasions(self, days: int = 30) -> list[dict]:
		today = _today()
		from datetime import timedelta

		end = today + timedelta(days=max(0, int(days)))
		out: list[dict] = []
		for person in self.list_people():
			parsed = _parse_birthday(str(person.get('birthday') or ''))
			if not parsed:
				continue
			mm, dd, yy = parsed
			when = _next_occurrence(mm, dd, today, end)
			if when:
				out.append({**person, 'occasion_date': when.isoformat(),
							'days_until': (when - today).days,
							'turning_year': when.year - yy if yy else None})
		out.sort(key=lambda p: p['days_until'])
		return out

	# -- commitments (conversation continuity: open loops) ----------------

	def add_commitment(self, name: str, text: str, due_date: str = '') -> dict:
		person = self.get_by_name(name)
		if not person:
			raise ValueError(f'no such person: {name}')
		if not str(text or '').strip():
			raise ValueError('text must be non-empty')
		if due_date:
			try:
				date.fromisoformat(str(due_date)[:10])
			except ValueError as exc:
				raise ValueError('due_date must be YYYY-MM-DD') from exc
		cid = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO commitments (id, person_id, text, due_date, status, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?)',
				'INSERT INTO commitments (id, person_id, text, due_date, status, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s)',
				(cid, person['id'], str(text)[:1000], str(due_date or '')[:10], 'open', time.time()))
		return self._commitment(cid) or {}

	def _commitment(self, cid: str) -> dict | None:
		return self._query_one(
			'SELECT c.*, p.name AS person_name FROM commitments c '
			'JOIN people p ON p.id = c.person_id WHERE c.id = ?',
			'SELECT c.*, p.name AS person_name FROM commitments c '
			'JOIN people p ON p.id = c.person_id WHERE c.id = %s',
			(str(cid),))

	def list_commitments(self, status: str = 'open', person_name: str = '') -> list[dict]:
		ph = '%s' if self._pg else '?'
		sql = ('SELECT c.*, p.name AS person_name FROM commitments c '
			   'JOIN people p ON p.id = c.person_id WHERE 1=1')
		params: list = []
		if status:
			sql += f' AND c.status = {ph}'
			params.append(str(status))
		if person_name:
			sql += f' AND lower(p.name) = lower({ph})'
			params.append(str(person_name))
		empty_lit = "''" if self._pg else '""'
		sql += f' ORDER BY (c.due_date = {empty_lit}), c.due_date, c.created_at'
		return self._query(sql, sql, params)

	def complete_commitment(self, cid: str) -> dict:
		with _LOCK:
			changed = self._modify(
				"UPDATE commitments SET status = 'done' WHERE id = ?",
				"UPDATE commitments SET status = 'done' WHERE id = %s",
				(str(cid),))
			if changed == 0:
				raise ValueError(f'no such commitment: {cid}')
		return self._commitment(str(cid)) or {}

	def recent_interactions(self, days: int = 7, limit: int = 20) -> list[dict]:
		from datetime import timedelta

		since = (_today() - timedelta(days=int(days))).isoformat()
		return self._query(
			'SELECT i.*, p.name AS person_name FROM interactions i '
			'JOIN people p ON p.id = i.person_id WHERE i.at_date >= ? '
			'ORDER BY i.at_date DESC LIMIT ?',
			'SELECT i.*, p.name AS person_name FROM interactions i '
			'JOIN people p ON p.id = i.person_id WHERE i.at_date >= %s '
			'ORDER BY i.at_date DESC LIMIT %s',
			(since, int(limit)))

	def overdue_commitments(self) -> list[dict]:
		today = _today().isoformat()
		return [c for c in self.list_commitments(status='open')
				if c.get('due_date') and str(c['due_date']) < today]

	def overdue_contacts(self, days: int = 90) -> list[dict]:
		today = _today()
		out: list[dict] = []
		for person in self.list_people():
			last = str(person.get('last_contact_date') or '')
			if not last:
				out.append({**person, 'days_since_contact': None, 'reason': 'never logged'})
				continue
			try:
				gap = (today - date.fromisoformat(last[:10])).days
			except ValueError:
				continue
			if gap > int(days):
				out.append({**person, 'days_since_contact': gap, 'reason': f'no contact in {gap}d'})
		return out
