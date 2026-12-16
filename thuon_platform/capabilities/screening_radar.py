# capabilities/screening_radar.py
"""Screening radar: vaccinations/screenings due per person."""

from core.capability_support import clamp, require_text
from core.screening_radar import ScreeningRadarStore


class ScreeningRadarCap:
	def __init__(self, store: ScreeningRadarStore | None = None):
		self._store = store or ScreeningRadarStore()

	def add_screening(self, person: str = '', name: str = '',
					  interval_days: str = '', last_done: str = '',
					  next_due: str = '', provider: str = '',
					  notes: str = '') -> dict:
		require_text(person=person, name=name)
		try:
			row = self._store.add_screening(
				person, name, interval_days=interval_days or None,
				last_done=last_done, next_due=next_due, provider=provider,
				notes=notes)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'screening': row}

	def list_screenings(self, person: str = '') -> dict:
		items = self._store.screenings(person=person)
		return {'status': 'success', 'count': len(items), 'screenings': items}

	def log_done(self, screening_id: str = '', date: str = '',
				 provider: str = '', notes: str = '') -> dict:
		require_text(screening_id=screening_id)
		try:
			row = self._store.log_done(screening_id, done_date=date,
									   provider=provider, notes=notes)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'completion': row}

	def history(self, screening_id: str = '') -> dict:
		require_text(screening_id=screening_id)
		try:
			out = self._store.history(screening_id)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', **out}

	def radar(self, days: str = '60') -> dict:
		out = self._store.radar(days=int(clamp(days, 0, 36500, default=60)))
		return {'status': 'success', **out}


CAPABILITIES: dict[str, dict] = {
	'screening_radar': {
		'description': 'Screening radar: per-person vaccinations and health screenings with interval-based due dates, completion logging, and an overdue/due-soon/unknown radar.',
		'method': 'radar',
		'params': [{'name': 'days', 'type': 'str', 'required': False, 'default': '60'}],
		'deps': [],
		'module': 'capabilities.screening_radar',
		'class': 'ScreeningRadarCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_screening': 'write', 'log_done': 'write'},
	},
}
