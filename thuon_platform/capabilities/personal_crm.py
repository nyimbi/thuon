# capabilities/personal_crm.py
"""Personal CRM over the shared people graph (core/people.py).

People, relations, birthdays, last-contact tracking, gift ideas and
occasion radar — design adapted from PersonalOS domains/social/crm
and conversation_continuity (clean-room, Thuon idiom).
"""

from core.capability_support import clamp, require_text
from core.people import PeopleStore


class PersonalCrmCap:
	def __init__(self, store: PeopleStore | None = None):
		self._store = store or PeopleStore()

	def occasions(self, days: str = '30') -> dict:
		"""Birthdays coming up within `days` (default method)."""
		window = int(clamp(days, 0, 366, default=30))
		items = self._store.occasions(days=window)
		return {'status': 'success', 'days': window, 'count': len(items), 'people': items}

	def add_person(self, name: str = '', relation: str = '', birthday: str = '', email: str = '',
				   phone: str = '', notes: str = '') -> dict:
		require_text(name=name)
		try:
			row = self._store.add_person(name, relation=relation, birthday=birthday,
										 email=email, phone=phone, notes=notes)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'person': row}

	def list_people(self, search: str = '') -> dict:
		people = self._store.list_people(search=search)
		return {'status': 'success', 'count': len(people), 'people': people}

	def log_interaction(self, name: str = '', summary: str = '', kind: str = 'contact') -> dict:
		require_text(name=name)
		try:
			row = self._store.log_interaction(name, summary=summary, kind=kind)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'interaction': row}

	def add_gift_idea(self, name: str = '', idea: str = '') -> dict:
		require_text(name=name, idea=idea)
		try:
			row = self._store.add_gift_idea(name, idea)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'person': row}

	def overdue_contacts(self, days: str = '90') -> dict:
		"""People not contacted within `days` (or never logged)."""
		window = int(clamp(days, 1, 3650, default=90))
		items = self._store.overdue_contacts(days=window)
		return {'status': 'success', 'days': window, 'count': len(items), 'people': items}


CAPABILITIES: dict[str, dict] = {
	'personal_crm': {
		'description': 'Personal CRM over the shared people graph: people, relations, birthdays, last-contact tracking, gift ideas, occasion radar and overdue-contact surfacing.',
		'method': 'occasions',
		'params': [
			{'name': 'days', 'type': 'str', 'required': False, 'default': '30',
			 'description': 'Occasion window in days'},
		],
		'deps': [],
		'module': 'capabilities.personal_crm',
		'class': 'PersonalCrmCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_person': 'write', 'log_interaction': 'write', 'add_gift_idea': 'write'},
	},
}
