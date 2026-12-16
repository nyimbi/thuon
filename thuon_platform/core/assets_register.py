# core/assets_register.py
"""Assets register: owned items with purchase, warranty, service state.

Distinct from household assets (static facts): this register tracks
purchase price/date, warranty expiry (explicit months or date),
linked receipts, and a service log. Warranty radar buckets
expiring/expired; total value sums purchase prices of active
assets by currency. Dual-backend: embedded PG (assets schema),
SQLite explicit.
"""

from __future__ import annotations

import calendar as _cal
import datetime as _dt
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()
STATUSES = ('owned', 'sold', 'disposed', 'lost')


def _day(value: str, field: str) -> _dt.date | None:
	text = str(value or '').strip()[:10]
	if not text:
		return None
	try:
		return _dt.date.fromisoformat(text)
	except ValueError:
		raise ValueError(f'invalid {field} (want YYYY-MM-DD): {value!r}') from None


def add_months(day: _dt.date, months: int) -> _dt.date:
	total = day.year * 12 + (day.month - 1) + int(months)
	year, month0 = divmod(total, 12)
	month = month0 + 1
	return _dt.date(year, month, min(day.day, _cal.monthrange(year, month)[1]))


class AssetsRegisterStore(PgDualMixin):
	_pg_schema = 'assets'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'assets_register.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS assets (id TEXT PRIMARY KEY, '
					"name TEXT NOT NULL, category TEXT NOT NULL DEFAULT '', "
					"serial TEXT NOT NULL DEFAULT '', purchase_date TEXT NOT NULL DEFAULT '', "
					'purchase_price DOUBLE PRECISION, '
					"currency TEXT NOT NULL DEFAULT '', warranty_until TEXT NOT NULL DEFAULT '', "
					"receipt_id TEXT NOT NULL DEFAULT '', location TEXT NOT NULL DEFAULT '', "
					"status TEXT NOT NULL DEFAULT 'owned', "
					"notes TEXT NOT NULL DEFAULT '', created_at DOUBLE PRECISION NOT NULL)")
				cur.execute(
					'CREATE TABLE IF NOT EXISTS services (id TEXT PRIMARY KEY, '
					'asset_id TEXT NOT NULL, service_date TEXT NOT NULL, '
					"description TEXT NOT NULL DEFAULT '', cost DOUBLE PRECISION, "
					'created_at DOUBLE PRECISION NOT NULL)')
				conn.commit()
			self._import_legacy_tables(['assets', 'services'], 'assets', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS assets (
						id TEXT PRIMARY KEY, name TEXT NOT NULL,
						category TEXT NOT NULL DEFAULT '', serial TEXT NOT NULL DEFAULT '',
						purchase_date TEXT NOT NULL DEFAULT '', purchase_price REAL,
						currency TEXT NOT NULL DEFAULT '', warranty_until TEXT NOT NULL DEFAULT '',
						receipt_id TEXT NOT NULL DEFAULT '', location TEXT NOT NULL DEFAULT '',
						status TEXT NOT NULL DEFAULT 'owned', notes TEXT NOT NULL DEFAULT '',
						created_at REAL NOT NULL);
					CREATE TABLE IF NOT EXISTS services (
						id TEXT PRIMARY KEY, asset_id TEXT NOT NULL,
						service_date TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
						cost REAL, created_at REAL NOT NULL);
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
			due = _day(str(r.get('warranty_until') or ''), 'warranty_until')
			r['warranty_days_left'] = (due - today).days if due else None
			r['in_warranty'] = bool(due and due >= today)
		return rows

	def add_asset(self, name: str, category: str = '', serial: str = '',
				  purchase_date: str = '', purchase_price=None, currency: str = '',
				  warranty_months=None, warranty_until: str = '',
				  receipt_id: str = '', location: str = '',
				  notes: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('asset name must be non-empty')
		purchased = _day(purchase_date, 'purchase_date')
		explicit = _day(warranty_until, 'warranty_until')
		months = None
		if warranty_months is not None and str(warranty_months).strip() != '':
			try:
				months = max(0, int(float(warranty_months)))
			except (ValueError, TypeError):
				raise ValueError('warranty_months must be a number') from None
		if explicit is not None:
			warr = explicit
		elif months and purchased is not None:
			warr = add_months(purchased, months)
		elif months:
			warr = add_months(_dt.date.today(), months)
		else:
			warr = None
		price = None
		if purchase_price is not None and str(purchase_price).strip() != '':
			try:
				price = float(purchase_price)
			except (ValueError, TypeError):
				raise ValueError('purchase_price must be a number') from None
			if price < 0:
				raise ValueError('purchase_price must be >= 0')
		aid = uuid.uuid4().hex[:12]
		row = {'id': aid, 'name': name[:300],
			   'category': str(category or '').strip().lower()[:80],
			   'serial': str(serial or '')[:120],
			   'purchase_date': purchased.isoformat() if purchased else '',
			   'purchase_price': price,
			   'currency': str(currency or '').strip().upper()[:10],
			   'warranty_until': warr.isoformat() if warr else '',
			   'receipt_id': str(receipt_id or '')[:60],
			   'location': str(location or '')[:200], 'status': 'owned',
			   'notes': str(notes or '')[:1000], 'created_at': time.time()}
		sql = ('INSERT INTO assets (id, name, category, serial, purchase_date, '
			   'purchase_price, currency, warranty_until, receipt_id, location, status, '
			   'notes, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)'
			   if self._pg else
			   'INSERT INTO assets (id, name, category, serial, purchase_date, '
			   'purchase_price, currency, warranty_until, receipt_id, location, status, '
			   'notes, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def assets(self, status: str = '', today: _dt.date | None = None) -> list[dict]:
		rows = self._query('SELECT * FROM assets ORDER BY name',
						   'SELECT * FROM assets ORDER BY name')
		if status:
			rows = [r for r in rows if str(r.get('status') or '') == status.lower()]
		return self._decorate(rows, today or _dt.date.today())

	def _require(self, asset_id: str) -> dict:
		rows = self._query(f'SELECT * FROM assets WHERE id = {self._ph()}',
						   f'SELECT * FROM assets WHERE id = {self._ph()}',
						   (str(asset_id or ''),))
		if not rows:
			raise ValueError(f'unknown asset_id: {asset_id}')
		return rows[0]

	def set_status(self, asset_id: str, status: str) -> dict:
		status = str(status or '').strip().lower()
		if status not in STATUSES:
			raise ValueError(f'status must be one of {STATUSES}')
		row = self._require(asset_id)
		with _LOCK:
			self._modify('UPDATE assets SET status = ? WHERE id = ?',
						 'UPDATE assets SET status = %s WHERE id = %s',
						 (status, str(asset_id)))
		return {**row, 'status': status}

	def log_service(self, asset_id: str, description: str = '',
					service_date: str = '', cost=None) -> dict:
		asset = self._require(asset_id)
		day = _day(service_date, 'service_date') or _dt.date.today()
		cost_v = None
		if cost is not None and str(cost).strip() != '':
			try:
				cost_v = float(cost)
			except (ValueError, TypeError):
				raise ValueError('cost must be a number') from None
			if cost_v < 0:
				raise ValueError('cost must be >= 0')
		sid = uuid.uuid4().hex[:12]
		row = {'id': sid, 'asset_id': asset['id'],
			   'service_date': day.isoformat(),
			   'description': str(description or '')[:1000], 'cost': cost_v,
			   'created_at': time.time()}
		sql = ('INSERT INTO services (id, asset_id, service_date, description, cost, '
			   'created_at) VALUES (%s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO services (id, asset_id, service_date, description, cost, '
			   'created_at) VALUES (?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def service_history(self, asset_id: str) -> dict:
		asset = self._require(asset_id)
		rows = self._query(
			f'SELECT * FROM services WHERE asset_id = {self._ph()} '
			'ORDER BY service_date DESC',
			f'SELECT * FROM services WHERE asset_id = {self._ph()} '
			'ORDER BY service_date DESC',
			(str(asset['id']),))
		asset = self._decorate([asset], _dt.date.today())[0]
		return {'asset': asset, 'services': rows,
				'service_spend': round(sum(float(r['cost']) for r in rows
										   if r.get('cost') is not None), 2)}

	def radar(self, days: int = 90, today: _dt.date | None = None) -> dict:
		today = today or _dt.date.today()
		owned = [a for a in self.assets(status='owned', today=today)]
		expiring = [a for a in owned if a['warranty_days_left'] is not None
					and 0 <= a['warranty_days_left'] <= int(days)]
		expired = [a for a in owned if a['warranty_days_left'] is not None
				   and a['warranty_days_left'] < 0]
		unknown = [a for a in owned if a['warranty_days_left'] is None]
		by_currency: dict[str, float] = {}
		for a in owned:
			if a.get('purchase_price') is not None:
				c = str(a.get('currency') or '') or 'unknown'
				by_currency[c] = round(by_currency.get(c, 0.0)
									   + float(a['purchase_price']), 2)
		return {'today': today.isoformat(), 'soon_days': int(days),
				'owned_count': len(owned),
				'warranty_expiring': expiring, 'warranty_expired': expired,
				'unknown_warranty': unknown,
				'purchase_value_by_currency': by_currency}
