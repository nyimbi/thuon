# capabilities/pet_care.py
"""Pet care: pets, health-event timeline, recurring care-task radar."""

from core.capability_support import clamp, require_text
from core.pet_care import PetCareStore


class PetCareCap:
	def __init__(self, store: PetCareStore | None = None):
		self._store = store or PetCareStore()

	def add_pet(self, name: str = '', species: str = '', breed: str = '',
				birth_date: str = '', vet: str = '', notes: str = '') -> dict:
		require_text(name=name)
		try:
			row = self._store.add_pet(name, species=species, breed=breed,
									  birth_date=birth_date, vet=vet, notes=notes)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'pet': row}

	def list_pets(self) -> dict:
		items = self._store.pets()
		return {'status': 'success', 'count': len(items), 'pets': items}

	def log_event(self, pet: str = '', kind: str = 'other', date: str = '',
				  weight: str = '', notes: str = '') -> dict:
		require_text(pet=pet)
		try:
			row = self._store.log_event(pet, kind=kind, event_date=date,
										weight=weight or None, notes=notes)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'event': row}

	def pet_history(self, pet: str = '', limit: str = '100') -> dict:
		require_text(pet=pet)
		try:
			items = self._store.events(
				pet, limit=int(clamp(limit, 1, 10000, default=100)))
			summary = self._store.pet_summary(pet)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'count': len(items),
				'events': items, 'summary': summary}

	def add_task(self, pet: str = '', task: str = '', interval_days: str = '30',
				 last_done: str = '', next_due: str = '') -> dict:
		require_text(pet=pet, task=task)
		try:
			row = self._store.add_task(
				pet, task, interval_days=int(str(interval_days).strip() or '30'),
				last_done=last_done, next_due=next_due)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'task': row}

	def complete_task(self, pet: str = '', task: str = '', date: str = '') -> dict:
		require_text(pet=pet, task=task)
		try:
			row = self._store.complete_task(pet, task, done_date=date)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'task': row}

	def radar(self, days: str = '30') -> dict:
		out = self._store.radar(days=int(clamp(days, 0, 3650, default=30)))
		return {'status': 'success', **out}


CAPABILITIES: dict[str, dict] = {
	'pet_care': {
		'description': 'Pet care: pet profiles, health-event timeline (vet/vaccine/medication/weight), recurring care tasks with overdue/due-soon radar, and stale-vet flags.',
		'method': 'list_pets',
		'params': [],
		'deps': [],
		'module': 'capabilities.pet_care',
		'class': 'PetCareCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_pet': 'write', 'log_event': 'write',
						   'add_task': 'write', 'complete_task': 'write'},
	},
}
