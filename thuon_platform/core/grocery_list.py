# core/grocery_list.py
"""Grocery list store: persistent shopping lists with check-off.

Distinct from meal_planner.grocery_list (a computed aggregation):
this is the list you actually shop from — items deduped by
(name, unit) while pending, checked off as bought, and optionally
transferred into fridge_expiry stock at check-off time.
Dual-backend: embedded PG (groceries schema), SQLite explicit.
"""

from __future__ import annotations

import sqlite3
import threading
import time
import uuid
from pathlib import Path

from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()
STATUSES = ('pending', 'bought', 'skipped')


class GroceryListStore(PgDualMixin):
	_pg_schema = 'groceries'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'groceries.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, '
					"list_name TEXT NOT NULL DEFAULT 'Groceries', "
					'name TEXT NOT NULL, display_name TEXT NOT NULL, '
					'qty DOUBLE PRECISION NOT NULL DEFAULT 1, '
					"unit TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT 'manual', "
					"status TEXT NOT NULL DEFAULT 'pending', "
					'added_at DOUBLE PRECISION NOT NULL, bought_at DOUBLE PRECISION)')
				cur.execute('CREATE INDEX IF NOT EXISTS idx_grocery_list '
							'ON items(list_name, status, name)')
				conn.commit()
			self._import_legacy_tables(['items'], 'items', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, '
					"list_name TEXT NOT NULL DEFAULT 'Groceries', "
					'name TEXT NOT NULL, display_name TEXT NOT NULL, '
					'qty REAL NOT NULL DEFAULT 1, '
					"unit TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT 'manual', "
					"status TEXT NOT NULL DEFAULT 'pending', "
					'added_at REAL NOT NULL, bought_at REAL)')
				conn.execute('CREATE INDEX IF NOT EXISTS idx_grocery_list '
							 'ON items(list_name, status, name)')

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	@staticmethod
	def _key(name: str) -> str:
		return str(name or '').strip().lower()

	def add_item(self, name: str, list_name: str = 'Groceries', qty: float = 1.0,
				 unit: str = '', source: str = 'manual') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('item name must be non-empty')
		key = self._key(name)
		unit_l = str(unit or '').strip().lower()
		existing = self._query(
			f'SELECT * FROM items WHERE list_name = {self._ph()} AND name = {self._ph()} '
			f'AND unit = {self._ph()} AND status = {self._ph()}',
			f'SELECT * FROM items WHERE list_name = {self._ph()} AND name = {self._ph()} '
			f'AND unit = {self._ph()} AND status = {self._ph()}',
			(str(list_name or 'Groceries'), key, unit_l, 'pending'))
		if existing:
			new_qty = round(float(existing[0].get('qty') or 0) + float(qty or 1), 3)
			with _LOCK:
				self._modify('UPDATE items SET qty = ? WHERE id = ?',
							 'UPDATE items SET qty = %s WHERE id = %s',
							 (new_qty, str(existing[0]['id'])))
			return {**existing[0], 'qty': new_qty, 'merged': True}
		iid = uuid.uuid4().hex[:12]
		row = {'id': iid, 'list_name': str(list_name or 'Groceries')[:120],
			   'name': key, 'display_name': name[:200],
			   'qty': float(qty or 1), 'unit': unit_l,
			   'source': str(source or 'manual')[:60], 'status': 'pending',
			   'added_at': time.time(), 'bought_at': None}
		if float(qty or 1) < 0:
			raise ValueError('qty must be >= 0')
		sql = ('INSERT INTO items (id, list_name, name, display_name, qty, unit, source, '
			   'status, added_at, bought_at) '
			   'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO items (id, list_name, name, display_name, qty, unit, source, '
			   'status, added_at, bought_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return {**row, 'merged': False}

	def list_items(self, list_name: str = 'Groceries',
				   status: str = '') -> list[dict]:
		rows = self._query(
			f'SELECT * FROM items WHERE list_name = {self._ph()} '
			'ORDER BY status, added_at',
			f'SELECT * FROM items WHERE list_name = {self._ph()} '
			'ORDER BY status, added_at',
			(str(list_name or 'Groceries'),))
		if status:
			rows = [r for r in rows if str(r.get('status') or '') == status.lower()]
		return rows

	def _require(self, item_id: str) -> dict:
		rows = self._query(f'SELECT * FROM items WHERE id = {self._ph()}',
						   f'SELECT * FROM items WHERE id = {self._ph()}',
						   (str(item_id or ''),))
		if not rows:
			raise ValueError(f'unknown item_id: {item_id}')
		return rows[0]

	def set_status(self, item_id: str, status: str) -> dict:
		status = str(status or '').strip().lower()
		if status not in STATUSES:
			raise ValueError(f'status must be one of {STATUSES}')
		row = self._require(item_id)
		bought_at = time.time() if status == 'bought' else row.get('bought_at')
		with _LOCK:
			self._modify(
				'UPDATE items SET status = ?, bought_at = ? WHERE id = ?',
				'UPDATE items SET status = %s, bought_at = %s WHERE id = %s',
				(status, bought_at, str(item_id)))
		return {**row, 'status': status, 'bought_at': bought_at}

	def delete_item(self, item_id: str) -> bool:
		with _LOCK:
			n = self._modify('DELETE FROM items WHERE id = ?',
							 'DELETE FROM items WHERE id = %s',
							 (str(item_id),))
		return n > 0

	def clear_finished(self, list_name: str = 'Groceries') -> int:
		with _LOCK:
			n = self._modify(
				"DELETE FROM items WHERE list_name = ? AND status IN ('bought','skipped')",
				"DELETE FROM items WHERE list_name = %s AND status IN ('bought','skipped')",
				(str(list_name or 'Groceries'),))
		return n

	def stats(self, list_name: str = 'Groceries') -> dict:
		rows = self.list_items(list_name)
		by_status = {s: 0 for s in STATUSES}
		for r in rows:
			by_status[str(r.get('status') or 'pending')] = \
				by_status.get(str(r.get('status') or 'pending'), 0) + 1
		return {'list': list_name or 'Groceries', 'total': len(rows),
				'by_status': by_status,
				'pending': by_status.get('pending', 0)}
