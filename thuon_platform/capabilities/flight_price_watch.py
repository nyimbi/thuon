# capabilities/flight_price_watch.py
"""Flight price watch: route+date watches with fare polling.

No flight API is configured by default: `check_watches` calls an
injected fetcher ``watch -> (price, airline)``; without one, each
watch records an error observation ('no fare fetcher configured')
instead of an invented price. `record_price` accepts fares entered
by the user/agent (e.g. seen in a browser) deterministically.
"""

from core.capability_support import clamp, require_text
from core.flight_price_watch import FlightPriceWatchStore


class FlightPriceWatchCap:
	def __init__(self, store: FlightPriceWatchStore | None = None, fetcher=None):
		self._store = store or FlightPriceWatchStore()
		self._fetcher = fetcher

	def add_watch(self, origin: str = '', destination: str = '',
				  depart_date: str = '', return_date: str = '',
				  currency: str = 'USD', target_price: str = '',
				  cabin: str = 'economy') -> dict:
		require_text(origin=origin, destination=destination,
					 depart_date=depart_date)
		try:
			row = self._store.add_watch(
				origin, destination, depart_date, return_date=return_date,
				currency=currency, target_price=target_price or None,
				cabin=cabin)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'watch': row}

	def record_price(self, watch_id: str = '', price: str = '',
					 airline: str = '') -> dict:
		require_text(watch_id=watch_id)
		try:
			row = self._store.record(watch_id, price=price or None,
									 airline=airline)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'observation': row}

	def check_watches(self) -> dict:
		results = []
		alerts = []
		for w in self._store.watches():
			if self._fetcher is None:
				obs = self._store.record(w['id'], error='no fare fetcher configured')
				results.append({'watch_id': w['id'], 'error': obs['error']})
				continue
			try:
				price, airline = self._fetcher(w)
				obs = self._store.record(w['id'], price=price, airline=airline or '')
			except Exception as exc:
				obs = self._store.record(w['id'], error=str(exc)[:500])
				results.append({'watch_id': w['id'], 'error': obs['error']})
				continue
			entry = {'watch_id': w['id'], 'price': obs['price'],
					 'airline': obs['airline']}
			if (obs['price'] is not None and w.get('target_price') is not None
					and float(obs['price']) <= float(w['target_price'])):
				entry['below_target'] = True
				alerts.append(entry)
			results.append(entry)
		return {'status': 'success', 'checked': len(results),
				'results': results, 'alerts': alerts}

	def list_watches(self) -> dict:
		items = self._store.watches()
		return {'status': 'success', 'count': len(items), 'watches': items}

	def price_history(self, watch_id: str = '', limit: str = '50') -> dict:
		require_text(watch_id=watch_id)
		items = self._store.history(
			watch_id, limit=int(clamp(limit, 1, 10000, default=50)))
		return {'status': 'success', 'count': len(items), 'observations': items}

	def delete_watch(self, watch_id: str = '') -> dict:
		require_text(watch_id=watch_id)
		if not self._store.delete_watch(watch_id):
			return {'status': 'error', 'error': f'unknown watch_id: {watch_id}'}
		return {'status': 'success', 'deleted': watch_id}


CAPABILITIES: dict[str, dict] = {
	'flight_price_watch': {
		'description': 'Flight price watch: route+date fare watches (shares the price_watch substrate) with injected-fetcher polling, manual fare recording, best/last price tracking and below-target alerts. No fares are invented when no fetcher is configured.',
		'method': 'list_watches',
		'params': [],
		'deps': [],
		'module': 'capabilities.flight_price_watch',
		'class': 'FlightPriceWatchCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_watch': 'write', 'record_price': 'write',
						   'check_watches': 'write', 'delete_watch': 'write'},
	},
}
