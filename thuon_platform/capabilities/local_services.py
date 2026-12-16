# capabilities/local_services.py
"""Local services: vetted tradespeople directory with job history."""

from core.capability_support import clamp, require_text
from core.local_services import LocalServicesStore


class LocalServicesCap:
	def __init__(self, store: LocalServicesStore | None = None):
		self._store = store or LocalServicesStore()

	def add_provider(self, name: str = '', trade: str = '', contact: str = '',
					 area: str = '', vetted: str = 'false', notes: str = '') -> dict:
		require_text(name=name)
		try:
			row = self._store.add_provider(
				name, trade=trade, contact=contact, area=area,
				vetted=str(vetted or '').strip().lower() in ('true', '1', 'yes'),
				notes=notes)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'provider': row}

	def log_job(self, provider: str = '', description: str = '', date: str = '',
				cost: str = '', rating: str = '') -> dict:
		require_text(provider=provider)
		try:
			row = self._store.log_job(provider, description=description,
									  job_date=date, cost=cost or None,
									  rating=rating or None)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'job': row}

	def list_providers(self, trade: str = '') -> dict:
		items = self._store.providers(trade=trade)
		return {'status': 'success', 'count': len(items), 'providers': items}

	def recommend(self, trade: str = '', area: str = '', limit: str = '5') -> dict:
		require_text(trade=trade)
		items = self._store.recommend(
			trade, area=area, limit=int(clamp(limit, 1, 100, default=5)))
		return {'status': 'success', 'count': len(items), 'providers': items}

	def provider_history(self, name: str = '') -> dict:
		require_text(name=name)
		try:
			out = self._store.provider_history(name)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', **out}


CAPABILITIES: dict[str, dict] = {
	'local_services': {
		'description': 'Local services directory: vetted tradespeople by trade/area with job history, spend and ratings; deterministic recommendations (vetted → rating → jobs done).',
		'method': 'list_providers',
		'params': [{'name': 'trade', 'type': 'str', 'required': False, 'default': ''}],
		'deps': [],
		'module': 'capabilities.local_services',
		'class': 'LocalServicesCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_provider': 'write', 'log_job': 'write'},
	},
}
