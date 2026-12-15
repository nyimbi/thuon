# capabilities/home_maintenance.py
"""Home maintenance: recurring service schedules with a due radar.

`log_completion` advances next_due by the interval from the done
date; costs are recorded per completion. Distinct from household
assets (ownership) and expiry_radar (document deadlines).
"""

from core.capability_support import clamp, require_text
from core.home_maintenance import HomeMaintenanceStore


class HomeMaintenanceCap:
	def __init__(self, store: HomeMaintenanceStore | None = None):
		self._store = store or HomeMaintenanceStore()

	def add_schedule(self, name: str = '', interval_days: str = '365',
					 category: str = '', last_done: str = '', next_due: str = '',
					 notes: str = '') -> dict:
		require_text(name=name)
		try:
			row = self._store.add_schedule(
				name, interval_days=int(str(interval_days).strip() or '365'),
				category=category, last_done=last_done, next_due=next_due,
				notes=notes)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'schedule': row}

	def list_schedules(self, category: str = '') -> dict:
		items = self._store.list_schedules(category=category)
		return {'status': 'success', 'count': len(items), 'schedules': items}

	def log_completion(self, name: str = '', date: str = '', cost: str = '',
					   notes: str = '') -> dict:
		require_text(name=name)
		try:
			row = self._store.log_completion(name, done_date=date,
											 cost=cost or None, notes=notes)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'completion': row}

	def radar(self, days: str = '30') -> dict:
		out = self._store.radar(days=int(clamp(days, 0, 3650, default=30)))
		return {'status': 'success', **out}

	def history(self, name: str = '', limit: str = '50') -> dict:
		try:
			items = self._store.completions(
				name=name, limit=int(clamp(limit, 1, 10000, default=50)))
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'count': len(items), 'completions': items}

	def spend(self, days: str = '365') -> dict:
		out = self._store.spend(days=int(clamp(days, 1, 36500, default=365)))
		return {'status': 'success', **out}


CAPABILITIES: dict[str, dict] = {
	'home_maintenance': {
		'description': 'Home maintenance schedules: recurring service jobs (boiler, HVAC filter, alarms) with next-due tracking, overdue/due-soon radar, completion history and cost recording.',
		'method': 'radar',
		'params': [{'name': 'days', 'type': 'str', 'required': False, 'default': '30'}],
		'deps': [],
		'module': 'capabilities.home_maintenance',
		'class': 'HomeMaintenanceCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_schedule': 'write', 'log_completion': 'write'},
	},
}
