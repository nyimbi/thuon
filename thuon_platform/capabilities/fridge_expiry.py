# capabilities/fridge_expiry.py
"""Fridge expiry: physical food stock radar (see core/fridge_expiry.py).

Distinct from expiry_radar (documents/deadlines): quantities,
locations and use/dispose for actual food. `radar` buckets items
expired / expiring_soon / unknown and orders use-first by date.
"""

from core.capability_support import clamp, require_text
from core.fridge_expiry import FridgeExpiryStore


class FridgeExpiryCap:
	def __init__(self, store: FridgeExpiryStore | None = None):
		self._store = store or FridgeExpiryStore()

	def add_item(self, name: str = '', expires_on: str = '', location: str = 'fridge',
				 qty: str = '1', unit: str = '', opened_on: str = '',
				 notes: str = '') -> dict:
		require_text(name=name)
		try:
			row = self._store.add_item(
				name, expires_on=expires_on, location=location,
				qty=float(clamp(qty, 0, 1e9, default=1)), unit=unit,
				opened_on=opened_on, notes=notes)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'item': row}

	def list_items(self, location: str = '', soon_days: str = '7') -> dict:
		items = self._store.list_items(
			location=location,
			soon_days=int(clamp(soon_days, 0, 3650, default=7)))
		return {'status': 'success', 'count': len(items), 'items': items}

	def radar(self, days: str = '7') -> dict:
		out = self._store.radar(days=int(clamp(days, 0, 3650, default=7)))
		return {'status': 'success', **out}

	def use_item(self, item_id: str = '', qty: str = '1') -> dict:
		require_text(item_id=item_id)
		try:
			row = self._store.use_item(item_id, qty=float(clamp(qty, 0, 1e9, default=1)))
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'item': row}

	def dispose_item(self, item_id: str = '') -> dict:
		require_text(item_id=item_id)
		ok = self._store.dispose(item_id)
		if not ok:
			return {'status': 'error', 'error': f'unknown or already disposed: {item_id}'}
		return {'status': 'success', 'disposed': True, 'item_id': item_id}


CAPABILITIES: dict[str, dict] = {
	'fridge_expiry': {
		'description': 'Fridge/pantry/freezer stock expiry: quantities and locations with an expired/expiring-soon radar, use-first ordering, use/dispose accounting.',
		'method': 'radar',
		'params': [{'name': 'days', 'type': 'str', 'required': False, 'default': '7'}],
		'deps': [],
		'module': 'capabilities.fridge_expiry',
		'class': 'FridgeExpiryCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_item': 'write', 'use_item': 'write',
						   'dispose_item': 'write'},
	},
}
