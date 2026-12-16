# capabilities/personal_crm.py
"""Personal CRM over the shared people graph (core/people.py).

People, relations, birthdays, last-contact tracking, gift ideas and
occasion radar — design adapted from PersonalOS domains/social/crm
and conversation_continuity (clean-room, Thuon idiom).
"""

from core.capability_support import clamp, require_text
from core.people import PeopleStore


class PersonalCrmCap:
	def __init__(self, store: PeopleStore | None = None, ai_engine=None):
		self._store = store or PeopleStore()
		self.ai_engine = ai_engine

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

	def log_gift(self, name: str = '', gift: str = '', direction: str = 'given',
				 occasion: str = '', gift_date: str = '') -> dict:
		require_text(name=name, gift=gift)
		try:
			row = self._store.log_gift(name, gift, direction=direction,
									   occasion=occasion, at_date=gift_date)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'gift': row}

	def gift_history(self, name: str = '', limit: str = '50') -> dict:
		items = self._store.list_gifts(person_name=str(name or ''),
									   limit=int(clamp(limit, 1, 500, default=50)))
		return {'status': 'success', 'count': len(items), 'gifts': items}

	def add_commitment(self, name: str = '', text: str = '', due: str = '') -> dict:
		require_text(name=name, text=text)
		try:
			row = self._store.add_commitment(name, text, due_date=due)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'commitment': row}

	def list_commitments(self, status: str = 'open') -> dict:
		items = self._store.list_commitments(status=status)
		overdue = self._store.overdue_commitments() if status == 'open' else []
		return {'status': 'success', 'count': len(items), 'commitments': items,
				'overdue_count': len(overdue)}

	def complete_commitment(self, id: str = '') -> dict:
		require_text(id=id)
		try:
			row = self._store.complete_commitment(id)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'commitment': row}

	def communication_digest(self, days: str = '7') -> dict:
		"""Recent interactions + open/overdue commitments + upcoming
		occasions, summarised (LLM when available, templated otherwise)."""
		window = int(clamp(days, 1, 90, default=7))
		recent = self._store.recent_interactions(days=window)
		open_c = self._store.list_commitments(status='open')
		overdue = self._store.overdue_commitments()
		occasions = self._store.occasions(days=30)
		summary = ''
		if self.ai_engine is not None:
			try:
				from core.capability_support import text_engine

				prompt = (
					'Summarise this communication digest in 3-5 sentences: recent '
					f'interactions {recent}, open commitments {open_c}, '
					f'overdue commitments {overdue}, upcoming occasions {occasions}.')
				summary = str(text_engine(self.ai_engine).generate_text(prompt) or '').strip()
			except Exception:
				summary = ''
		if not summary:
			parts = []
			if overdue:
				parts.append(f"{len(overdue)} overdue commitment(s): " +
							 '; '.join(f"{c['person_name']}: {c['text']}" for c in overdue[:5]))
			if open_c:
				parts.append(f"{len(open_c)} open commitment(s) total.")
			if recent:
				parts.append(f"{len(recent)} interaction(s) in the last {window} day(s).")
			if occasions:
				parts.append(f"Upcoming: {occasions[0]['name']} in {occasions[0]['days_until']}d.")
			summary = ' '.join(parts) or 'Nothing needs attention.'
		return {'status': 'success', 'days': window, 'summary': summary,
				'recent_interactions': recent, 'open_commitments': open_c,
				'overdue_commitments': overdue, 'occasions': occasions}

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
		'deps': ['ai_engine'],
		'module': 'capabilities.personal_crm',
		'class': 'PersonalCrmCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_person': 'write', 'log_interaction': 'write', 'add_gift_idea': 'write',
						   'log_gift': 'write',
						   'add_commitment': 'write', 'complete_commitment': 'write'},
	},
}
