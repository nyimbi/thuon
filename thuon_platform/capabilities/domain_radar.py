# capabilities/domain_radar.py
"""Domain radar: registrar/expiry register with expiry radar."""

from core.capability_support import clamp, require_text
from core.domain_radar import DomainRadarStore

_TRUTHY = ('true', '1', 'yes', 'y')


class DomainRadarCap:
	def __init__(self, store: DomainRadarStore | None = None):
		self._store = store or DomainRadarStore()

	def radar(self, days: str = '60') -> dict:
		window = int(clamp(days, 0, 3660, default=60))
		return {'status': 'success', **self._store.radar(days=window)}

	def add_domain(self, domain: str = '', registrar: str = '',
				   registered_date: str = '', expiry_date: str = '',
				   auto_renew: str = 'false', notes: str = '') -> dict:
		require_text(domain=domain)
		try:
			row = self._store.add_domain(
				domain, registrar=registrar, registered_date=registered_date,
				expiry_date=expiry_date,
				auto_renew=str(auto_renew or '').strip().lower() in _TRUTHY,
				notes=notes)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'domain': row}

	def list_domains(self, status: str = '') -> dict:
		rows = self._store.list_domains(status=str(status or ''))
		return {'status': 'success', 'count': len(rows), 'domains': rows}

	def retire_domain(self, domain_id: str = '') -> dict:
		require_text(domain_id=domain_id)
		try:
			row = self._store.set_status(domain_id, 'retired')
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'domain': row}

	def delete_domain(self, domain_id: str = '') -> dict:
		require_text(domain_id=domain_id)
		if not self._store.delete_domain(domain_id):
			return {'status': 'error', 'error': f'unknown domain_id: {domain_id}'}
		return {'status': 'success', 'deleted': domain_id}


CAPABILITIES: dict[str, dict] = {
	'domain_radar': {
		'description': 'Domain register with registrar and expiry dates: radar for expired and expiring domains (auto-renew state surfaced), feeding the proactive scan.',
		'method': 'radar',
		'params': [
			{'name': 'days', 'type': 'str', 'required': False, 'default': '60',
			 'description': 'Radar window in days'},
		],
		'deps': [],
		'module': 'capabilities.domain_radar',
		'class': 'DomainRadarCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_domain': 'write', 'retire_domain': 'write',
						   'delete_domain': 'irreversible'},
	},
}
