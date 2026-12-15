# capabilities/price_watch.py
"""Price watch: product URL/name → scheduled price checks with history
and drop/target alerts. Design adapted from PersonalOS
domains/price/watch (clean-room, Thuon idiom); fetching goes through
the SSRF-checked requester, storage is one SQLite file beside the
other core stores.
"""

import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from core.capability_support import require_text

_LOCK = threading.Lock()
_AMOUNT = re.compile(r'(\d{1,3}(?:,\d{3})+(?:\.\d{2})?|\d+\.\d{2})')
_CURRENCY = re.compile(r'(?:[$€£]|USD|EUR|GBP)\s*\d', re.I)


def _extract_price(text: str) -> float | None:
	"""Heuristic price extraction from page text: prefer a currency-marked
	amount near the word 'price', else the first currency amount, else
	the first decimal amount."""
	raw = str(text or '')
	if not raw:
		return None
	candidates: list[tuple[int, float, bool]] = []
	for m in _AMOUNT.finditer(raw):
		try:
			value = float(m.group(1).replace(',', ''))
		except ValueError:
			continue
		window_start = max(0, m.start() - 20)
		has_currency = bool(_CURRENCY.search(raw[window_start:m.end() + 4]))
		candidates.append((m.start(), value, has_currency))
	if not candidates:
		return None
	lower = raw.lower()
	price_at = lower.find('price')
	if price_at >= 0:
		near = [c for c in candidates if abs(c[0] - price_at) <= 80]
		if near:
			return round(min(near, key=lambda c: abs(c[0] - price_at))[1], 2)
	with_currency = [c for c in candidates if c[2]]
	return round((with_currency or candidates)[0][1], 2)


def _fetch_price(url: str) -> tuple[float | None, str]:
	"""Fetch via the SSRF-checked requester; returns (price, error)."""
	from capabilities.core_nodes import _checked_request

	try:
		resp, _final = _checked_request('GET', str(url), {'User-Agent': 'Thuon/1.0'}, None, 20.0)
		resp.raise_for_status()
	except Exception as exc:
		return None, f'{type(exc).__name__}: {str(exc)[:200]}'
	from bs4 import BeautifulSoup

	soup = BeautifulSoup(resp.content[:2_000_000], 'html.parser')
	for tag in soup(['script', 'style']):
		tag.decompose()
	price = _extract_price(soup.get_text(' ', strip=True))
	return price, '' if price is not None else 'no price found on page'


from core.pg_runtime import PgDualMixin


class _Store(PgDualMixin):
	_pg_schema = 'pricewatch'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'price_watch.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS pw_watches (id TEXT PRIMARY KEY, '
					'name TEXT NOT NULL, url TEXT NOT NULL, target_price DOUBLE PRECISION, '
					'created_at DOUBLE PRECISION NOT NULL)')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS pw_observations (id TEXT PRIMARY KEY, '
					'watch_id TEXT NOT NULL REFERENCES pw_watches(id), '
					"price DOUBLE PRECISION, error TEXT NOT NULL DEFAULT '', "
					'checked_at DOUBLE PRECISION NOT NULL)')
				conn.commit()
			for _t in ('pw_watches', 'pw_observations'):
				self._import_legacy_tables([_t], _t, self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS pw_watches (
						id TEXT PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL,
						target_price REAL, created_at REAL NOT NULL
					);
					CREATE TABLE IF NOT EXISTS pw_observations (
						id TEXT PRIMARY KEY, watch_id TEXT NOT NULL, price REAL,
						error TEXT NOT NULL DEFAULT '', checked_at REAL NOT NULL,
						FOREIGN KEY (watch_id) REFERENCES pw_watches(id)
					);
					"""
				)

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		return conn

	def add_watch(self, name: str, url: str, target_price: float | None) -> dict:
		wid = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO pw_watches (id, name, url, target_price, created_at) VALUES (?, ?, ?, ?, ?)',
				'INSERT INTO pw_watches (id, name, url, target_price, created_at) VALUES (%s, %s, %s, %s, %s)',
				(wid, name[:300], url[:2000], target_price, time.time()))
		return self.get_watch(wid) or {}

	def get_watch(self, wid: str) -> dict | None:
		return self._query_one(
			'SELECT * FROM pw_watches WHERE id = ?', 'SELECT * FROM pw_watches WHERE id = %s',
			(str(wid),))

	def list_watches(self) -> list[dict]:
		sql = 'SELECT * FROM pw_watches ORDER BY created_at'
		return self._query(sql, sql)

	def delete_watch(self, wid: str) -> bool:
		with _LOCK:
			if self._pg:
				with self._pg_connect() as conn, conn.cursor() as cur:
					cur.execute('DELETE FROM pw_observations WHERE watch_id = %s', (str(wid),))
					cur.execute('DELETE FROM pw_watches WHERE id = %s', (str(wid),))
					deleted = cur.rowcount > 0
					conn.commit()
				return deleted
			with self._connect() as conn:
				conn.execute('DELETE FROM pw_observations WHERE watch_id = ?', (str(wid),))
				cur = conn.execute('DELETE FROM pw_watches WHERE id = ?', (str(wid),))
				return cur.rowcount > 0

	def record(self, wid: str, price: float | None, error: str = '') -> dict:
		oid = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO pw_observations (id, watch_id, price, error, checked_at) VALUES (?, ?, ?, ?, ?)',
				'INSERT INTO pw_observations (id, watch_id, price, error, checked_at) VALUES (%s, %s, %s, %s, %s)',
				(oid, str(wid), price, str(error), time.time()))
		return {'id': oid, 'watch_id': str(wid), 'price': price, 'error': str(error), 'checked_at': time.time()}

	def last_observations(self, wid: str, limit: int = 2) -> list[dict]:
		return self._query(
			'SELECT * FROM pw_observations WHERE watch_id = ? AND price IS NOT NULL '
			'ORDER BY checked_at DESC LIMIT ?',
			'SELECT * FROM pw_observations WHERE watch_id = %s AND price IS NOT NULL '
			'ORDER BY checked_at DESC LIMIT %s',
			(str(wid), int(limit)))

	def history(self, wid: str, limit: int = 50) -> list[dict]:
		return self._query(
			'SELECT * FROM pw_observations WHERE watch_id = ? ORDER BY checked_at DESC LIMIT ?',
			'SELECT * FROM pw_observations WHERE watch_id = %s ORDER BY checked_at DESC LIMIT %s',
			(str(wid), int(limit)))


class PriceWatchCap:
	def __init__(self, store: _Store | None = None):
		self._store = store or _Store()

	def watch_product(self, name: str = '', url: str = '', target_price: str = '') -> dict:
		"""Watch a product page; target_price (optional) alerts at/below it."""
		require_text(name=name, url=url)
		url = str(url).strip()
		if not url.startswith(('http://', 'https://')):
			return {'status': 'error', 'error': 'url must be http(s)'}
		from capabilities.core_nodes import _host_blocked

		if _host_blocked(url):
			return {'status': 'error', 'error': 'blocked host (SSRF guard)'}
		target: float | None = None
		if str(target_price or '').strip():
			import math

			try:
				target = float(str(target_price).replace(',', '').replace('$', '').strip())
			except ValueError:
				return {'status': 'error', 'error': 'target_price must be numeric'}
			if not math.isfinite(target) or target < 0:
				return {'status': 'error', 'error': 'target_price must be finite and >= 0'}
		row = self._store.add_watch(str(name), url, target)
		return {'status': 'success', 'watch': row}

	def check_prices(self) -> dict:
		"""Fetch every watched page once; record observations and alerts
		(target reached, or >=10% drop vs the previous observation)."""
		results: list[dict] = []
		alerts: list[dict] = []
		for watch in self._store.list_watches():
			prev = self._store.last_observations(watch['id'], limit=1)
			prev_price = prev[0]['price'] if prev else None
			price, error = _fetch_price(str(watch['url']))
			self._store.record(watch['id'], price, error)
			entry: dict = {'watch_id': watch['id'], 'name': watch['name'], 'price': price, 'error': error or None}
			target = watch.get('target_price')
			if price is not None and target is not None and price <= float(target):
				alerts.append({**entry, 'reason': f'at/below target {target}', 'target_price': target})
			elif (price is not None and prev_price and float(prev_price) > 0
					and price <= 0.9 * float(prev_price)):
				alerts.append({**entry, 'reason': f'dropped >=10% vs previous {prev_price}',
							   'previous_price': prev_price})
			results.append(entry)
		return {'status': 'success', 'checked': len(results), 'results': results, 'alerts': alerts}

	def list_watches(self) -> dict:
		watches = self._store.list_watches()
		return {'status': 'success', 'count': len(watches), 'watches': watches}

	def price_history(self, watch_id: str = '') -> dict:
		require_text(watch_id=watch_id)
		if not self._store.get_watch(str(watch_id)):
			return {'status': 'error', 'error': f'no such watch: {watch_id}'}
		obs = self._store.history(str(watch_id), limit=50)
		return {'status': 'success', 'watch_id': str(watch_id), 'count': len(obs), 'observations': obs}

	def delete_watch(self, watch_id: str = '') -> dict:
		require_text(watch_id=watch_id)
		if not self._store.delete_watch(str(watch_id)):
			return {'status': 'error', 'error': f'no such watch: {watch_id}'}
		return {'status': 'success', 'deleted': str(watch_id)}


CAPABILITIES: dict[str, dict] = {
	'price_watch': {'description': 'Price watch: watch product pages by URL with an optional target price; scheduled '
	                'checks record price history and alert on target reached or >=10% drops. Fetches '
	                'go through the SSRF-checked requester.',
	 'method': 'watch_product',
	 'params': [{'name': 'name',
	             'type': 'str',
	             'required': True,
	             'description': 'Product/display name'},
	            {'name': 'url',
	             'type': 'str',
	             'required': True,
	             'description': 'Product page URL (http/https)'},
	            {'name': 'target_price',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Optional alert threshold price'}],
	 'deps': [],
	 'module': 'capabilities.price_watch',
	 'class': 'PriceWatchCap',
	 'category': 'personal',
	 'builder': True,
	 'effects': 'write'},
}
