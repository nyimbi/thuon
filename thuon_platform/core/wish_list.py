# core/wish_list.py
"""Wish list store: buy-later items with target prices.

Distinct from grocery_list (consumables you shop for now) and
price_watch (the polling substrate): a wish item is a considered
purchase with a target price, priority and optional price_watch
link (watch_id) so the cap can show the latest observed price.
Dual-backend: embedded PG (wishlist schema), SQLite explicit.
"""

from __future__ import annotations

import sqlite3
import threading
import time
import uuid
from pathlib import Path

from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()
STATUSES = ('wanted', 'bought', 'dropped')
PRIORITIES = ('low', 'medium', 'high')


class WishListStore(PgDualMixin):
	_pg_schema = 'wishlist'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'wish_list.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, '
					'name TEXT NOT NULL, url TEXT NOT NULL DEFAULT \'\', '
					'target_price DOUBLE PRECISION, currency TEXT NOT NULL DEFAULT \'\', '
					"priority TEXT NOT NULL DEFAULT 'medium', "
					"status TEXT NOT NULL DEFAULT 'wanted', "
					"watch_id TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', "
					'bought_price DOUBLE PRECISION, bought_at DOUBLE PRECISION, '
					'created_at DOUBLE PRECISION NOT NULL)')
				conn.commit()
			self._import_legacy_tables(['items'], 'items', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS items (id TEXT PRIMARY KEY, '
					"name TEXT NOT NULL, url TEXT NOT NULL DEFAULT '', "
					'target_price REAL, currency TEXT NOT NULL DEFAULT \'\', '
					"priority TEXT NOT NULL DEFAULT 'medium', "
					"status TEXT NOT NULL DEFAULT 'wanted', "
					"watch_id TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', "
					'bought_price REAL, bought_at REAL, created_at REAL NOT NULL)')

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def add_item(self, name: str, url: str = '', target_price: float | None = None,
				 currency: str = '', priority: str = 'medium', watch_id: str = '',
				 notes: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('item name must be non-empty')
		priority = str(priority or 'medium').strip().lower()
		if priority not in PRIORITIES:
			raise ValueError(f'priority must be one of {PRIORITIES}')
		if target_price is not None and float(target_price) < 0:
			raise ValueError('target_price must be >= 0')
		iid = uuid.uuid4().hex[:12]
		row = (iid, name[:200], str(url or '')[:500],
			   None if target_price is None else float(target_price),
			   str(currency or '')[:10].upper(), priority, 'wanted',
			   str(watch_id or '')[:40], str(notes or '')[:1000], time.time())
		with _LOCK:
			self._modify(
				'INSERT INTO items (id, name, url, target_price, currency, priority, '
				'status, watch_id, notes, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
				'INSERT INTO items (id, name, url, target_price, currency, priority, '
				'status, watch_id, notes, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
				row)
		return self._require(iid)

	def _require(self, item_id: str) -> dict:
		rows = self._query(f'SELECT * FROM items WHERE id = {self._ph()}',
						   f'SELECT * FROM items WHERE id = {self._ph()}',
						   (str(item_id or ''),))
		if not rows:
			raise ValueError(f'unknown item_id: {item_id}')
		return rows[0]

	def list_items(self, status: str = '') -> list[dict]:
		rows = self._query('SELECT * FROM items ORDER BY created_at',
						   'SELECT * FROM items ORDER BY created_at', ())
		if status:
			rows = [r for r in rows if str(r.get('status') or '') == status.lower()]
		return rows

	def set_status(self, item_id: str, status: str,
				   bought_price: float | None = None) -> dict:
		status = str(status or '').strip().lower()
		if status not in STATUSES:
			raise ValueError(f'status must be one of {STATUSES}')
		row = self._require(item_id)
		bought_at = time.time() if status == 'bought' else None
		price = None
		if status == 'bought':
			price = (float(bought_price) if bought_price is not None
					 else row.get('target_price'))
		with _LOCK:
			self._modify(
				'UPDATE items SET status = ?, bought_at = ?, bought_price = ? '
				'WHERE id = ?',
				'UPDATE items SET status = %s, bought_at = %s, bought_price = %s '
				'WHERE id = %s',
				(status, bought_at, price, str(item_id)))
		return {**row, 'status': status, 'bought_at': bought_at,
				'bought_price': price}

	def delete_item(self, item_id: str) -> bool:
		with _LOCK:
			n = self._modify('DELETE FROM items WHERE id = ?',
							 'DELETE FROM items WHERE id = %s',
							 (str(item_id),))
		return n > 0

	def stats(self) -> dict:
		rows = self.list_items()
		by_status = {s: 0 for s in STATUSES}
		target_total = 0.0
		for r in rows:
			by_status[str(r.get('status') or 'wanted')] = \
				by_status.get(str(r.get('status') or 'wanted'), 0) + 1
			if str(r.get('status')) == 'wanted' and r.get('target_price') is not None:
				target_total += float(r['target_price'])
		return {'total': len(rows), 'by_status': by_status,
				'wanted_target_total': round(target_total, 2)}
