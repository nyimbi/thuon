# core/flight_price_watch.py
"""Flight price watch store: route+date watches and fare observations.

Shares the price_watch substrate pattern (watch → poll → observe →
alert below target) specialized for flights: origin/destination,
depart/return dates, cabin. The fare *fetcher* is injected by the
cap (no flight API key is configured by default — `record_price`
accepts agent/user-entered fares, and check results report
per-watch fetch errors instead of inventing prices).
Dual-backend: embedded PG (flights schema), SQLite explicit.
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


def _airport(value: str, field: str) -> str:
	code = str(value or '').strip().upper()
	if len(code) != 3 or not code.isalpha():
		raise ValueError(f'{field} must be a 3-letter airport code: {value!r}')
	return code


def _day(value: str, field: str) -> _dt.date:
	try:
		return _dt.date.fromisoformat(str(value or '').strip()[:10])
	except ValueError:
		raise ValueError(f'invalid {field} (want YYYY-MM-DD): {value!r}') from None


class FlightPriceWatchStore(PgDualMixin):
	_pg_schema = 'flights'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'flights.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS watches (id TEXT PRIMARY KEY, '
					"origin TEXT NOT NULL, destination TEXT NOT NULL, "
					"depart_date TEXT NOT NULL, return_date TEXT NOT NULL DEFAULT '', "
					"currency TEXT NOT NULL DEFAULT 'USD', target_price DOUBLE PRECISION, "
					"cabin TEXT NOT NULL DEFAULT 'economy', "
					'created_at DOUBLE PRECISION NOT NULL)')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS observations (id TEXT PRIMARY KEY, '
					'watch_id TEXT NOT NULL, observed_at DOUBLE PRECISION NOT NULL, '
					'price DOUBLE PRECISION, '
					"airline TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '')")
				cur.execute('CREATE INDEX IF NOT EXISTS idx_flight_obs '
							'ON observations(watch_id, observed_at)')
				conn.commit()
			self._import_legacy_tables(['watches', 'observations'],
									   'watches', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS watches (
						id TEXT PRIMARY KEY, origin TEXT NOT NULL,
						destination TEXT NOT NULL, depart_date TEXT NOT NULL,
						return_date TEXT NOT NULL DEFAULT '', currency TEXT NOT NULL DEFAULT 'USD',
						target_price REAL, cabin TEXT NOT NULL DEFAULT 'economy',
						created_at REAL NOT NULL);
					CREATE TABLE IF NOT EXISTS observations (
						id TEXT PRIMARY KEY, watch_id TEXT NOT NULL,
						observed_at REAL NOT NULL, price REAL,
						airline TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '');
					CREATE INDEX IF NOT EXISTS idx_flight_obs ON observations(watch_id, observed_at);
					""")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def add_watch(self, origin: str, destination: str, depart_date: str,
				  return_date: str = '', currency: str = 'USD',
				  target_price=None, cabin: str = 'economy') -> dict:
		origin = _airport(origin, 'origin')
		destination = _airport(destination, 'destination')
		depart = _day(depart_date, 'depart_date')
		ret = _day(return_date, 'return_date') if str(return_date or '').strip() else None
		if ret is not None and ret < depart:
			raise ValueError('return_date must be >= depart_date')
		target = None
		if target_price is not None and str(target_price).strip() != '':
			try:
				target = float(target_price)
			except (ValueError, TypeError):
				raise ValueError('target_price must be a number') from None
			if target < 0:
				raise ValueError('target_price must be >= 0')
		wid = uuid.uuid4().hex[:12]
		row = {'id': wid, 'origin': origin, 'destination': destination,
			   'depart_date': depart.isoformat(),
			   'return_date': ret.isoformat() if ret else '',
			   'currency': str(currency or 'USD').strip().upper()[:10],
			   'target_price': target,
			   'cabin': str(cabin or 'economy').strip().lower()[:30],
			   'created_at': time.time()}
		sql = ('INSERT INTO watches (id, origin, destination, depart_date, return_date, '
			   'currency, target_price, cabin, created_at) '
			   'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO watches (id, origin, destination, depart_date, return_date, '
			   'currency, target_price, cabin, created_at) '
			   'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def record(self, watch_id: str, price=None, airline: str = '',
			   error: str = '') -> dict:
		rows = self._query(f'SELECT id FROM watches WHERE id = {self._ph()}',
						   f'SELECT id FROM watches WHERE id = {self._ph()}',
						   (str(watch_id or ''),))
		if not rows:
			raise ValueError(f'unknown watch_id: {watch_id}')
		p = None
		if price is not None and str(price).strip() != '':
			try:
				p = float(price)
			except (ValueError, TypeError):
				raise ValueError('price must be a number') from None
			if p < 0:
				raise ValueError('price must be >= 0')
		oid = uuid.uuid4().hex[:12]
		row = {'id': oid, 'watch_id': str(watch_id), 'observed_at': time.time(),
			   'price': p, 'airline': str(airline or '')[:100],
			   'error': str(error or '')[:500]}
		sql = ('INSERT INTO observations (id, watch_id, observed_at, price, airline, error) '
			   'VALUES (%s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO observations (id, watch_id, observed_at, price, airline, error) '
			   'VALUES (?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def watches(self) -> list[dict]:
		rows = self._query('SELECT * FROM watches ORDER BY depart_date, origin',
						   'SELECT * FROM watches ORDER BY depart_date, origin')
		for r in rows:
			obs = self.history(str(r['id']), limit=10000)
			priced = [o for o in obs if o.get('price') is not None]
			r['last_price'] = priced[0]['price'] if priced else None
			r['best_price'] = min(float(o['price']) for o in priced) if priced else None
			r['observations'] = len(obs)
			r['below_target'] = bool(
				r['last_price'] is not None and r.get('target_price') is not None
				and float(r['last_price']) <= float(r['target_price']))
		return rows

	def history(self, watch_id: str, limit: int = 50) -> list[dict]:
		return self._query(
			f'SELECT * FROM observations WHERE watch_id = {self._ph()} '
			f'ORDER BY observed_at DESC LIMIT {self._ph()}',
			f'SELECT * FROM observations WHERE watch_id = {self._ph()} '
			f'ORDER BY observed_at DESC LIMIT {self._ph()}',
			(str(watch_id or ''), int(limit)))

	def delete_watch(self, watch_id: str) -> bool:
		with _LOCK:
			self._modify('DELETE FROM observations WHERE watch_id = ?',
						 'DELETE FROM observations WHERE watch_id = %s',
						 (str(watch_id),))
			n = self._modify('DELETE FROM watches WHERE id = ?',
							 'DELETE FROM watches WHERE id = %s',
							 (str(watch_id),))
		return n > 0
