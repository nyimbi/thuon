# capabilities/school_radar.py
"""School radar: terms, key dates, upcoming/overdue surface."""

from core.capability_support import clamp, require_text
from core.school_radar import SchoolRadarStore


class SchoolRadarCap:
	def __init__(self, store: SchoolRadarStore | None = None):
		self._store = store or SchoolRadarStore()

	def add_event(self, title: str = '', date: str = '', child_name: str = '',
				  category: str = 'other', location: str = '', notes: str = '') -> dict:
		require_text(title=title, date=date)
		try:
			row = self._store.add_event(title, date, child_name=child_name,
										category=category, location=location,
										notes=notes)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'event': row}

	def list_events(self, child_name: str = '', category: str = '',
					include_done: str = 'false') -> dict:
		items = self._store.events(
			child_name=child_name, category=category,
			include_done=str(include_done or '').strip().lower() in ('true', '1', 'yes'))
		return {'status': 'success', 'count': len(items), 'events': items}

	def complete_event(self, event_id: str = '', done: str = 'true') -> dict:
		require_text(event_id=event_id)
		flag = str(done or '').strip().lower() in ('true', '1', 'yes')
		if not self._store.complete_event(event_id, done=flag):
			return {'status': 'error', 'error': f'unknown event_id: {event_id}'}
		return {'status': 'success', 'event_id': event_id, 'done': flag}

	def add_term(self, name: str = '', start_date: str = '', end_date: str = '') -> dict:
		require_text(name=name, start_date=start_date, end_date=end_date)
		try:
			row = self._store.add_term(name, start_date, end_date)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'term': row}

	def term_status(self) -> dict:
		return {'status': 'success', **self._store.term_status()}

	def radar(self, days: str = '30') -> dict:
		out = self._store.radar(days=int(clamp(days, 0, 3650, default=30)))
		return {'status': 'success', **out}


CAPABILITIES: dict[str, dict] = {
	'school_radar': {
		'description': 'School radar: term dates with in-term/holiday status, per-child key dates (exams, meetings, form deadlines, trips) and an upcoming/overdue radar.',
		'method': 'radar',
		'params': [{'name': 'days', 'type': 'str', 'required': False, 'default': '30'}],
		'deps': [],
		'module': 'capabilities.school_radar',
		'class': 'SchoolRadarCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_event': 'write', 'complete_event': 'write',
						   'add_term': 'write'},
	},
}
