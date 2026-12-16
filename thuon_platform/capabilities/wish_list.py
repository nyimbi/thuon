# capabilities/wish_list.py
"""Wish list: considered purchases with target prices.

Items carry an optional price_watch link; listings enrich wanted
items with the watch's latest observed price and whether it has
hit the target. Polling/alerts stay in price_watch.
"""

from core.capability_support import require_text
from core.wish_list import WishListStore


class WishListCap:
	def __init__(self, store: WishListStore | None = None, watch_store=None):
		self._store = store or WishListStore()
		self._watch_store = watch_store

	def _watches(self):
		if self._watch_store is not None:
			return self._watch_store
		from capabilities.price_watch import _Store

		return _Store()

	def _enrich(self, items: list[dict]) -> list[dict]:
		out = []
		cache: dict[str, dict] = {}
		for it in items:
			row = dict(it)
			wid = str(it.get('watch_id') or '')
			if wid:
				try:
					if wid not in cache:
						obs = self._watches().last_observations(wid, limit=1)
						cache[wid] = obs[0] if obs else {}
					last = cache[wid]
					price = last.get('price') if isinstance(last, dict) else None
					row['watch_last_price'] = price
					target = it.get('target_price')
					row['target_hit'] = bool(
						price is not None and target is not None
						and float(price) <= float(target))
				except Exception:
					row['watch_last_price'] = None
					row['target_hit'] = False
			out.append(row)
		return out

	def list_items(self, status: str = '') -> dict:
		items = self._enrich(self._store.list_items(status=str(status or '')))
		return {'status': 'success', 'count': len(items), 'items': items,
				**self._store.stats()}

	def add_item(self, name: str = '', url: str = '', target_price: str = '',
				 currency: str = '', priority: str = 'medium', watch_id: str = '',
				 notes: str = '') -> dict:
		require_text(name=name)
		price = None
		if str(target_price or '').strip():
			try:
				price = float(target_price)
			except (TypeError, ValueError):
				return {'status': 'error',
						'error': 'target_price must be a number'}
			if price < 0:
				return {'status': 'error',
						'error': 'target_price must be >= 0'}
		try:
			row = self._store.add_item(
				name, url=url, target_price=price, currency=currency,
				priority=priority, watch_id=watch_id, notes=notes)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'item': self._enrich([row])[0]}

	def set_status(self, item_id: str = '', status: str = 'bought',
				   bought_price: str = '') -> dict:
		require_text(item_id=item_id)
		price = None
		if str(bought_price or '').strip():
			try:
				price = float(bought_price)
			except (TypeError, ValueError):
				return {'status': 'error',
						'error': 'bought_price must be a number'}
		try:
			row = self._store.set_status(item_id, status, bought_price=price)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'item': row}

	def delete_item(self, item_id: str = '') -> dict:
		require_text(item_id=item_id)
		if not self._store.delete_item(item_id):
			return {'status': 'error', 'error': f'unknown item_id: {item_id}'}
		return {'status': 'success', 'deleted': item_id}


CAPABILITIES: dict[str, dict] = {
	'wish_list': {
		'description': 'Buy-later wish list with target prices and priorities; items can link a price_watch watch so listings show the latest price and target hits.',
		'method': 'list_items',
		'params': [
			{'name': 'status', 'type': 'str', 'required': False, 'default': '',
			 'description': 'Filter by status: wanted, bought or dropped'},
		],
		'deps': [],
		'module': 'capabilities.wish_list',
		'class': 'WishListCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_item': 'write', 'set_status': 'write',
						   'delete_item': 'irreversible'},
	},
}
