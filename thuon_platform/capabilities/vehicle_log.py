# capabilities/vehicle_log.py
"""Vehicle log: fuel/service/inspection entries with due radar.

Consumables math (consumption, cost per distance) lives in the
core store; the proactive scan surfaces overdue/due-soon items.
"""

from core.capability_support import clamp, require_text
from core.vehicle_log import VehicleLogStore


class VehicleLogCap:
	def __init__(self, store: VehicleLogStore | None = None):
		self._store = store or VehicleLogStore()

	def list_vehicles(self) -> dict:
		vehicles = self._store.list_vehicles()
		return {'status': 'success', 'count': len(vehicles),
				'vehicles': vehicles}

	def add_vehicle(self, name: str = '', plate: str = '',
					fuel_type: str = 'petrol', notes: str = '') -> dict:
		require_text(name=name)
		try:
			row = self._store.add_vehicle(name, plate=plate,
										  fuel_type=fuel_type, notes=notes)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'vehicle': row}

	def log_entry(self, vehicle: str = '', kind: str = 'note', at_date: str = '',
				  odometer: str = '', litres: str = '', cost: str = '',
				  currency: str = '', description: str = '',
				  next_due: str = '') -> dict:
		require_text(vehicle=vehicle)
		nums: dict[str, float | None] = {}
		for label, raw in (('odometer', odometer), ('litres', litres),
						   ('cost', cost)):
			if str(raw or '').strip():
				try:
					nums[label] = float(raw)
				except (TypeError, ValueError):
					return {'status': 'error',
							'error': f'{label} must be a number'}
			else:
				nums[label] = None
		try:
			row = self._store.log_entry(
				vehicle, kind=kind, at_date=at_date, currency=currency,
				description=description, next_due=next_due, **nums)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'entry': row}

	def fuel_stats(self, vehicle: str = '') -> dict:
		require_text(vehicle=vehicle)
		try:
			stats = self._store.fuel_stats(vehicle)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'vehicle': vehicle, **stats}

	def history(self, vehicle: str = '', kind: str = '',
				limit: str = '100') -> dict:
		require_text(vehicle=vehicle)
		try:
			rows = self._store.history(
				vehicle, kind=str(kind or ''),
				limit=int(clamp(limit, 1, 1000, default=100)))
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'count': len(rows), 'entries': rows}

	def radar(self, days: str = '30') -> dict:
		window = int(clamp(days, 0, 366, default=30))
		r = self._store.radar(days=window)
		return {'status': 'success', 'days': window, **r}


CAPABILITIES: dict[str, dict] = {
	'vehicle_log': {
		'description': 'Vehicle log: vehicles with fuel/service/inspection/insurance entries, fuel consumption and running-cost stats, and a due-date radar for service, inspection and insurance renewals.',
		'method': 'list_vehicles',
		'params': [],
		'deps': [],
		'module': 'capabilities.vehicle_log',
		'class': 'VehicleLogCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_vehicle': 'write', 'log_entry': 'write'},
	},
}
