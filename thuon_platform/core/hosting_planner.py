# core/hosting_planner.py
"""Hosting planner store: events, guests/RSVPs, menus.

Menu items can reference meal_planner recipes by name/id (the
planner stays the recipe substrate; this store only links).
Invite *texts* are composed here deterministically — sending them
is chat/messaging-cap dispatch, like meeting nudges.
Dual-backend: embedded PG (hosting schema), SQLite explicit.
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
RSVP_STATUSES = ('invited', 'accepted', 'declined', 'maybe')


def _day(value: str, field: str = 'event_date') -> _dt.date | None:
	text = str(value or '').strip()[:10]
	if not text:
		return None
	try:
		return _dt.date.fromisoformat(text)
	except ValueError:
		raise ValueError(f'invalid {field} (want YYYY-MM-DD): {value!r}') from None


def compose_invite(event: dict, guest: dict) -> str:
	when = str(event.get('event_date') or 'TBD')
	where = f" at {event['location']}" if event.get('location') else ''
	name = str(guest.get('name') or '').strip()
	hi = f'Hi {name} — ' if name else 'Hi — '
	return (f"{hi}you're invited to {event.get('title') or 'our gathering'} "
			f"on {when}{where}. Hope you can make it — please RSVP!")


class HostingPlannerStore(PgDualMixin):
	_pg_schema = 'hosting'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'hosting.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, '
					"title TEXT NOT NULL, event_date TEXT NOT NULL DEFAULT '', "
					"location TEXT NOT NULL DEFAULT '', expected_guests INTEGER, "
					"notes TEXT NOT NULL DEFAULT '', created_at DOUBLE PRECISION NOT NULL)")
				cur.execute(
					'CREATE TABLE IF NOT EXISTS guests (id TEXT PRIMARY KEY, '
					'event_id TEXT NOT NULL, name TEXT NOT NULL, '
					"contact TEXT NOT NULL DEFAULT '', "
					"status TEXT NOT NULL DEFAULT 'invited', "
					'plus_ones INTEGER NOT NULL DEFAULT 0, '
					'status_at DOUBLE PRECISION, created_at DOUBLE PRECISION NOT NULL)')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS menu_items (id TEXT PRIMARY KEY, '
					'event_id TEXT NOT NULL, kind TEXT NOT NULL DEFAULT \'food\', '
					"text TEXT NOT NULL, recipe_id TEXT NOT NULL DEFAULT '', "
					'created_at DOUBLE PRECISION NOT NULL)')
				conn.commit()
			self._import_legacy_tables(['events', 'guests', 'menu_items'],
									   'events', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS events (
						id TEXT PRIMARY KEY, title TEXT NOT NULL,
						event_date TEXT NOT NULL DEFAULT '', location TEXT NOT NULL DEFAULT '',
						expected_guests INTEGER, notes TEXT NOT NULL DEFAULT '',
						created_at REAL NOT NULL);
					CREATE TABLE IF NOT EXISTS guests (
						id TEXT PRIMARY KEY, event_id TEXT NOT NULL, name TEXT NOT NULL,
						contact TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'invited',
						plus_ones INTEGER NOT NULL DEFAULT 0, status_at REAL,
						created_at REAL NOT NULL);
					CREATE TABLE IF NOT EXISTS menu_items (
						id TEXT PRIMARY KEY, event_id TEXT NOT NULL,
						kind TEXT NOT NULL DEFAULT 'food', text TEXT NOT NULL,
						recipe_id TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL);
					""")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def _require_event(self, event_id: str) -> dict:
		rows = self._query(f'SELECT * FROM events WHERE id = {self._ph()}',
						   f'SELECT * FROM events WHERE id = {self._ph()}',
						   (str(event_id or ''),))
		if not rows:
			raise ValueError(f'unknown event_id: {event_id}')
		return rows[0]

	# -- events -----------------------------------------------------------
	def create_event(self, title: str, event_date: str = '', location: str = '',
					 expected_guests=None, notes: str = '') -> dict:
		title = str(title or '').strip()
		if not title:
			raise ValueError('event title must be non-empty')
		day = _day(event_date)
		exp = None
		if expected_guests is not None and str(expected_guests).strip() != '':
			try:
				exp = max(0, int(float(expected_guests)))
			except (ValueError, TypeError):
				raise ValueError('expected_guests must be a number') from None
		eid = uuid.uuid4().hex[:12]
		row = {'id': eid, 'title': title[:300],
			   'event_date': day.isoformat() if day else '',
			   'location': str(location or '')[:300], 'expected_guests': exp,
			   'notes': str(notes or '')[:2000], 'created_at': time.time()}
		sql = ('INSERT INTO events (id, title, event_date, location, expected_guests, '
			   'notes, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO events (id, title, event_date, location, expected_guests, '
			   'notes, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def events(self, limit: int = 50) -> list[dict]:
		return self._query(
			f'SELECT * FROM events ORDER BY event_date DESC, created_at DESC '
			f'LIMIT {self._ph()}',
			f'SELECT * FROM events ORDER BY event_date DESC, created_at DESC '
			f'LIMIT {self._ph()}',
			(int(limit),))

	# -- guests -------------------------------------------------------------
	def add_guest(self, event_id: str, name: str, contact: str = '',
				  plus_ones: int = 0) -> dict:
		event = self._require_event(event_id)
		name = str(name or '').strip()
		if not name:
			raise ValueError('guest name must be non-empty')
		gid = uuid.uuid4().hex[:12]
		row = {'id': gid, 'event_id': event['id'], 'name': name[:200],
			   'contact': str(contact or '')[:300], 'status': 'invited',
			   'plus_ones': max(0, int(plus_ones or 0)), 'status_at': None,
			   'created_at': time.time()}
		sql = ('INSERT INTO guests (id, event_id, name, contact, status, plus_ones, '
			   'status_at, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)'
			   if self._pg else
			   'INSERT INTO guests (id, event_id, name, contact, status, plus_ones, '
			   'status_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def set_rsvp(self, guest_id: str, status: str, plus_ones=None) -> dict:
		status = str(status or '').strip().lower()
		if status not in RSVP_STATUSES:
			raise ValueError(f'status must be one of {RSVP_STATUSES}')
		rows = self._query(f'SELECT * FROM guests WHERE id = {self._ph()}',
						   f'SELECT * FROM guests WHERE id = {self._ph()}',
						   (str(guest_id or ''),))
		if not rows:
			raise ValueError(f'unknown guest_id: {guest_id}')
		row = dict(rows[0])
		po = row.get('plus_ones') or 0
		if plus_ones is not None and str(plus_ones).strip() != '':
			po = max(0, int(float(plus_ones)))
		now = time.time()
		with _LOCK:
			self._modify(
				'UPDATE guests SET status = ?, plus_ones = ?, status_at = ? WHERE id = ?',
				'UPDATE guests SET status = %s, plus_ones = %s, status_at = %s WHERE id = %s',
				(status, int(po), now, str(guest_id)))
		row.update({'status': status, 'plus_ones': int(po), 'status_at': now})
		return row

	def guests(self, event_id: str) -> list[dict]:
		event = self._require_event(event_id)
		return self._query(
			f'SELECT * FROM guests WHERE event_id = {self._ph()} ORDER BY name',
			f'SELECT * FROM guests WHERE event_id = {self._ph()} ORDER BY name',
			(str(event['id']),))

	def invite_text(self, guest_id: str) -> dict:
		rows = self._query(f'SELECT * FROM guests WHERE id = {self._ph()}',
						   f'SELECT * FROM guests WHERE id = {self._ph()}',
						   (str(guest_id or ''),))
		if not rows:
			raise ValueError(f'unknown guest_id: {guest_id}')
		guest = rows[0]
		event = self._require_event(str(guest['event_id']))
		return {'guest_id': guest['id'], 'contact': guest.get('contact') or '',
				'invite_text': compose_invite(event, guest)}

	def summary(self, event_id: str) -> dict:
		event = self._require_event(event_id)
		guests = self.guests(str(event['id']))
		by_status = {s: 0 for s in RSVP_STATUSES}
		headcount = 0
		for g in guests:
			st = str(g.get('status') or 'invited')
			by_status[st] = by_status.get(st, 0) + 1
			if st == 'accepted':
				headcount += 1 + int(g.get('plus_ones') or 0)
		return {'event': event, 'guest_count': len(guests),
				'by_status': by_status, 'confirmed_headcount': headcount,
				'expected_guests': event.get('expected_guests'),
				'menu': self.menu(str(event['id']))}

	# -- menu -----------------------------------------------------------------
	def add_menu_item(self, event_id: str, text: str, kind: str = 'food',
					  recipe_id: str = '') -> dict:
		event = self._require_event(event_id)
		text = str(text or '').strip()
		if not text:
			raise ValueError('menu item text must be non-empty')
		mid = uuid.uuid4().hex[:12]
		row = {'id': mid, 'event_id': event['id'],
			   'kind': str(kind or 'food').strip().lower()[:40],
			   'text': text[:500], 'recipe_id': str(recipe_id or '')[:60],
			   'created_at': time.time()}
		sql = ('INSERT INTO menu_items (id, event_id, kind, text, recipe_id, created_at) '
			   'VALUES (%s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO menu_items (id, event_id, kind, text, recipe_id, created_at) '
			   'VALUES (?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def menu(self, event_id: str) -> list[dict]:
		event = self._require_event(event_id)
		return self._query(
			f'SELECT * FROM menu_items WHERE event_id = {self._ph()} ORDER BY kind, text',
			f'SELECT * FROM menu_items WHERE event_id = {self._ph()} ORDER BY kind, text',
			(str(event['id']),))
