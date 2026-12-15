# capabilities/household.py
"""Household entity over core/household.py: members, profile facts
(dietary/allergy, address, preferences) and assets (vehicles, pets,
policies, appliances). The static facts other life caps key off.
"""

from core.capability_support import require_text
from core.household import HouseholdStore


class HouseholdCap:
	def __init__(self, store: HouseholdStore | None = None):
		self._store = store or HouseholdStore()

	def summary(self) -> dict:
		"""Full household picture: facts + members + assets."""
		out = self._store.summary()
		return {'status': 'success', **out}

	def set_fact(self, key: str = '', value: str = '') -> dict:
		require_text(key=key)
		try:
			row = self._store.set_fact(key, value)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'fact': row}

	def add_member(self, name: str = '', role: str = '', birth_year: str = '', notes: str = '') -> dict:
		require_text(name=name)
		try:
			row = self._store.add_member(name, role=role, birth_year=birth_year, notes=notes)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'member': row}

	def add_asset(self, kind: str = '', name: str = '', identifier: str = '', expires_on: str = '',
				  notes: str = '') -> dict:
		require_text(name=name)
		try:
			row = self._store.add_asset(kind or 'asset', name, identifier=identifier,
										expires_on=expires_on, notes=notes)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'asset': row}

	def list_assets(self, kind: str = '') -> dict:
		assets = self._store.assets(kind=kind)
		return {'status': 'success', 'count': len(assets), 'assets': assets}


CAPABILITIES: dict[str, dict] = {
	'household': {
		'description': 'Household entity: members, profile facts (dietary/allergy, address, preferences) and assets (vehicles, pets, policies, appliances) other life capabilities key off.',
		'method': 'summary',
		'params': [],
		'deps': [],
		'module': 'capabilities.household',
		'class': 'HouseholdCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'set_fact': 'write', 'add_member': 'write', 'add_asset': 'write'},
	},
}
