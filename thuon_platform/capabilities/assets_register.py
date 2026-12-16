# capabilities/assets_register.py
"""Assets register: purchases, warranties, service history."""

from core.capability_support import clamp, require_text
from core.assets_register import AssetsRegisterStore


class AssetsRegisterCap:
	def __init__(self, store: AssetsRegisterStore | None = None):
		self._store = store or AssetsRegisterStore()

	def add_asset(self, name: str = '', category: str = '', serial: str = '',
				  purchase_date: str = '', purchase_price: str = '',
				  currency: str = '', warranty_months: str = '',
				  warranty_until: str = '', receipt_id: str = '',
				  location: str = '', notes: str = '') -> dict:
		require_text(name=name)
		try:
			row = self._store.add_asset(
				name, category=category, serial=serial,
				purchase_date=purchase_date,
				purchase_price=purchase_price or None, currency=currency,
				warranty_months=warranty_months or None,
				warranty_until=warranty_until, receipt_id=receipt_id,
				location=location, notes=notes)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'asset': row}

	def list_assets(self, status: str = '') -> dict:
		items = self._store.assets(status=status)
		return {'status': 'success', 'count': len(items), 'assets': items}

	def set_status(self, asset_id: str = '', status: str = '') -> dict:
		require_text(asset_id=asset_id, status=status)
		try:
			row = self._store.set_status(asset_id, status)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'asset': row}

	def log_service(self, asset_id: str = '', description: str = '',
					date: str = '', cost: str = '') -> dict:
		require_text(asset_id=asset_id)
		try:
			row = self._store.log_service(asset_id, description=description,
										  service_date=date, cost=cost or None)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'service': row}

	def service_history(self, asset_id: str = '') -> dict:
		require_text(asset_id=asset_id)
		try:
			out = self._store.service_history(asset_id)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', **out}

	def radar(self, days: str = '90') -> dict:
		out = self._store.radar(days=int(clamp(days, 0, 36500, default=90)))
		return {'status': 'success', **out}


CAPABILITIES: dict[str, dict] = {
	'assets_register': {
		'description': 'Assets register: owned items with purchase price/date, warranty deadlines (months or explicit date), linked receipts, service history, and a warranty radar with purchase-value totals.',
		'method': 'radar',
		'params': [{'name': 'days', 'type': 'str', 'required': False, 'default': '90'}],
		'deps': [],
		'module': 'capabilities.assets_register',
		'class': 'AssetsRegisterCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_asset': 'write', 'set_status': 'write',
						   'log_service': 'write'},
	},
}
