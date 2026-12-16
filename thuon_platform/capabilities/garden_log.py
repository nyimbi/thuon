# capabilities/garden_log.py
"""Garden log: plants, care events, thirst radar."""

from core.capability_support import clamp, require_text
from core.garden_log import GardenLogStore


class GardenLogCap:
	def __init__(self, store: GardenLogStore | None = None):
		self._store = store or GardenLogStore()

	def list_plants(self, status: str = 'growing', kind: str = '') -> dict:
		rows = self._store.list_plants(status=str(status or ''),
									   kind=str(kind or ''))
		return {'status': 'success', 'count': len(rows), 'plants': rows}

	def add_plant(self, name: str = '', kind: str = 'other',
				  planted_date: str = '', location: str = '',
				  notes: str = '') -> dict:
		require_text(name=name)
		try:
			row = self._store.add_plant(name, kind=kind,
										planted_date=planted_date,
										location=location, notes=notes)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'plant': row}

	def log_care(self, plant: str = '', kind: str = 'note', at_date: str = '',
				 details: str = '', yield_amount: str = '') -> dict:
		require_text(plant=plant)
		try:
			row = self._store.log_care(plant, kind=kind, at_date=at_date,
									   details=details,
									   yield_amount=yield_amount)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'event': row}

	def set_status(self, plant_id: str = '', status: str = 'harvested') -> dict:
		require_text(plant_id=plant_id)
		try:
			row = self._store.set_status(plant_id, status)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'plant': row}

	def history(self, plant: str = '', limit: str = '100') -> dict:
		require_text(plant=plant)
		try:
			rows = self._store.history(
				plant, limit=int(clamp(limit, 1, 1000, default=100)))
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'count': len(rows), 'events': rows}

	def radar(self, thirsty_days: str = '7') -> dict:
		window = int(clamp(thirsty_days, 1, 366, default=7))
		return {'status': 'success',
				**self._store.radar(thirsty_days=window)}


CAPABILITIES: dict[str, dict] = {
	'garden_log': {
		'description': 'Garden log: plants (kind, planted date, bed/location, status) with care events (watering, feeding, pruning, harvest, pests) and a thirst radar flagging growing plants not watered within the threshold.',
		'method': 'list_plants',
		'params': [
			{'name': 'status', 'type': 'str', 'required': False, 'default': 'growing',
			 'description': 'Filter by status: growing, harvested or dead'},
			{'name': 'kind', 'type': 'str', 'required': False, 'default': '',
			 'description': 'Filter by plant kind'},
		],
		'deps': [],
		'module': 'capabilities.garden_log',
		'class': 'GardenLogCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_plant': 'write', 'log_care': 'write',
						   'set_status': 'write'},
	},
}
