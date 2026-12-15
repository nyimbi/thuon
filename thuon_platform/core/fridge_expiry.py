# core/fridge_expiry.py
"""Fridge/pantry/freezer stock expiry store.

Distinct from expiry_radar (document/deadline expiries in the shared
deadlines store): this tracks physical food stock — quantities,
locations, opened dates — and answers "what expires first, what is
already dead, what do I use up today?" Deterministic date math;
items without an expiry date are reported as `unknown`, never
guessed. Dual-backend: embedded PG (fridge schema), SQLite explicit.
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
LOCATIONS = ('fridge', 'freezer', 'pantry', 'counter')


def parse_day(value: str) -> _dt.date | None:
	day = str(value or '').strip()[:10]
	if not day:
		return None
	try:
		return _dt.date.fromisoformat(day)
	except ValueError:
		raise ValueError(f'invalid date (want YYYY-MM-DD): {value!r}') from None


def status_for(expires_on: str, today: _dt.date, soon_days: int) -> tuple[str, int | None]:
	day = parse_day(expires_on)
	if day is None:
		return 'unknown', None
	days = (day - today).days
	if days < 0:
		return 'expired', days
	if days <= soon_days:
		return 'expiring', days
	return 'ok', days


class FridgeExpiryStore(PgDualMixin):
	_pg_schema = 'fridge'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'fridge.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS stock (id TEXT PRIMARY KEY, '
					"name TEXT NOT NULL, location TEXT NOT NULL DEFAULT 'fridge', "
					'qty DOUBLE PRECISION NOT NULL DEFAULT 1, '
					"unit TEXT NOT NULL DEFAULT '', expires_on TEXT NOT NULL DEFAULT '', "
					"opened_on TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', "
					'created_at DOUBLE PRECISION NOT NULL, disposed_at DOUBLE PRECISION)')
				conn.commit()
			self._import_legacy_tables(['stock'], 'stock', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS stock (id TEXT PRIMARY KEY, '
					"name TEXT NOT NULL, location TEXT NOT NULL DEFAULT 'fridge', "
					'qty REAL NOT NULL DEFAULT 1, '
					"unit TEXT NOT NULL DEFAULT '', expires_on TEXT NOT NULL DEFAULT '', "
					"opened_on TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', "
					'created_at REAL NOT NULL, disposed_at REAL)')

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def _decorate(self, rows: list[dict], today: _dt.date, soon_days: int) -> list[dict]:
		for r in rows:
			status, days = status_for(str(r.get('expires_on') or ''), today, soon_days)
			r['status'] = status
			r['days_until'] = days
		return rows

	def add_item(self, name: str, expires_on: str = '', location: str = 'fridge',
				 qty: float = 1.0, unit: str = '', opened_on: str = '',
				 notes: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('item name must be non-empty')
		loc = str(location or 'fridge').strip().lower()
		if loc not in LOCATIONS:
			raise ValueError(f'location must be one of {LOCATIONS}')
		exp = parse_day(expires_on)
		opened = parse_day(opened_on)
		sid = uuid.uuid4().hex[:12]
		row = {'id': sid, 'name': name, 'location': loc,
			   'qty': float(qty), 'unit': str(unit or '').strip().lower(),
			   'expires_on': exp.isoformat() if exp else '',
			   'opened_on': opened.isoformat() if opened else '',
			   'notes': str(notes or '')[:500], 'created_at': time.time(),
			   'disposed_at': None}
		sql = ('INSERT INTO stock (id, name, location, qty, unit, expires_on, opened_on, '
			   'notes, created_at, disposed_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)'
			   if self._pg else
			   'INSERT INTO stock (id, name, location, qty, unit, expires_on, opened_on, '
			   'notes, created_at, disposed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def add_or_merge(self, name: str, expires_on: str = '', location: str = 'fridge',
				   qty: float = 1.0, unit: str = '', opened_on: str = '',
				   notes: str = '') -> dict:
		"""Add stock, merging quantity into an identical live row
		(same name+location+unit+expiry) when one exists."""
		loc = str(location or 'fridge').strip().lower()
		unit_l = str(unit or '').strip().lower()
		_exp_day = parse_day(expires_on)
		exp = _exp_day.isoformat() if _exp_day else ''
		for row in self.list_items(location=loc):
			if (str(row.get('name') or '').lower() == str(name or '').strip().lower()
					and str(row.get('unit') or '') == unit_l
					and str(row.get('expires_on') or '') == exp):
				new_qty = round(float(row.get('qty') or 0) + float(qty), 3)
				with _LOCK:
					self._modify('UPDATE stock SET qty = ? WHERE id = ?',
								 'UPDATE stock SET qty = %s WHERE id = %s',
								 (new_qty, str(row['id'])))
				return {**row, 'qty': new_qty, 'merged': True}
		row = self.add_item(name, expires_on=expires_on, location=location,
							qty=qty, unit=unit, opened_on=opened_on, notes=notes)
		return {**row, 'merged': False}

	def list_items(self, location: str = '', include_disposed: bool = False,
				   today: _dt.date | None = None, soon_days: int = 7) -> list[dict]:
		ph = self._ph()
		sql = 'SELECT * FROM stock WHERE 1=1'
		params: list = []
		if not include_disposed:
			sql += ' AND disposed_at IS NULL'
		if location:
			sql += f' AND location = {ph}'
			params.append(str(location).strip().lower())
		sql += ' ORDER BY (expires_on = \'\') ASC, expires_on ASC, name ASC'
		rows = self._query(sql, sql, params)
		return self._decorate(rows, today or _dt.date.today(), soon_days)

	def radar(self, days: int = 7, today: _dt.date | None = None) -> dict:
		today = today or _dt.date.today()
		items = self.list_items(today=today, soon_days=days)
		buckets = {'expired': [], 'expiring': [], 'ok': [], 'unknown': []}
		for it in items:
			buckets[it['status']].append(it)
		return {'today': today.isoformat(), 'soon_days': int(days),
				'count': len(items),
				'expired_count': len(buckets['expired']),
				'expiring_count': len(buckets['expiring']),
				'unknown_count': len(buckets['unknown']),
				'expired': buckets['expired'],
				'expiring_soon': buckets['expiring'],
				'use_first': buckets['expired'] + buckets['expiring'],
				'unknown': buckets['unknown']}

	def _get(self, item_id: str) -> dict | None:
		rows = self._query(f'SELECT * FROM stock WHERE id = {self._ph()}',
						   f'SELECT * FROM stock WHERE id = {self._ph()}',
						   (str(item_id or ''),))
		return rows[0] if rows else None

	def use_item(self, item_id: str, qty: float = 1.0) -> dict:
		row = self._get(item_id)
		if row is None or row.get('disposed_at') is not None:
			raise ValueError(f'unknown or disposed item: {item_id}')
		new_qty = round(float(row.get('qty') or 0) - float(qty), 3)
		if new_qty < 0:
			raise ValueError(f'cannot use {qty} of {row["name"]}: only {row["qty"]} in stock')
		with _LOCK:
			self._modify('UPDATE stock SET qty = ? WHERE id = ?',
						 'UPDATE stock SET qty = %s WHERE id = %s',
						 (new_qty, str(item_id)))
		return {**row, 'qty': new_qty}

	def dispose(self, item_id: str) -> bool:
		row = self._get(item_id)
		if row is None:
			return False
		with _LOCK:
			n = self._modify(
				'UPDATE stock SET disposed_at = ? WHERE id = ? AND disposed_at IS NULL',
				'UPDATE stock SET disposed_at = %s WHERE id = %s AND disposed_at IS NULL',
				(time.time(), str(item_id)))
		return n > 0
