# capabilities/energy_dashboard.py
"""Energy dashboard: utility usage/cost readings with trends."""

from core.capability_support import require_text
from core.energy_dashboard import EnergyDashboardStore


class EnergyDashboardCap:
	def __init__(self, store: EnergyDashboardStore | None = None):
		self._store = store or EnergyDashboardStore()

	def add_reading(self, utility: str = '', date: str = '', usage: str = '',
					unit: str = '', cost: str = '', currency: str = '',
					notes: str = '') -> dict:
		require_text(utility=utility, date=date)
		if not str(usage or '').strip():
			return {'status': 'error', 'error': 'usage is required'}
		try:
			row = self._store.add_reading(utility, date, usage, unit=unit,
										   cost=cost or None, currency=currency,
										   notes=notes)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'reading': row}

	def trend(self, utility: str = '') -> dict:
		require_text(utility=utility)
		try:
			out = self._store.trend(str(utility))
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', **out}

	def list_readings(self, utility: str = '') -> dict:
		items = self._store.readings(utility)
		return {'status': 'success', 'count': len(items), 'readings': items}

	def summary(self) -> dict:
		return {'status': 'success', **self._store.summary()}


CAPABILITIES: dict[str, dict] = {
	'energy_dashboard': {
		'description': 'Energy dashboard: utility readings (electricity/water/gas/solar) with period-over-period usage and cost trends, cost-per-unit, and >30% spike flags against the trailing three readings.',
		'method': 'summary',
		'params': [],
		'deps': [],
		'module': 'capabilities.energy_dashboard',
		'class': 'EnergyDashboardCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_reading': 'write'},
	},
}
