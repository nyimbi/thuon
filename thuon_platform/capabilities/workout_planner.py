# capabilities/workout_planner.py
"""Workout planner: exercise library → generated weekly plan.

`generate_week` is deterministic: goal sets the set/rep scheme,
equipment filters the pool (bodyweight always allowed), focus
restricts muscle groups, and sets are truncated to the time budget
(~4 min/set). Regenerating a day replaces its previous plan.
"""

from core.capability_support import clamp, require_text
from core.workout_planner import WorkoutPlannerStore


class WorkoutPlannerCap:
	def __init__(self, store: WorkoutPlannerStore | None = None):
		self._store = store or WorkoutPlannerStore()

	def add_exercise(self, name: str = '', muscle: str = '', equipment: str = '',
					 kind: str = 'strength') -> dict:
		require_text(name=name)
		try:
			row = self._store.add_exercise(name, muscle=muscle,
										   equipment=equipment, kind=kind)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'exercise': row}

	def list_exercises(self, muscle: str = '', equipment: str = '') -> dict:
		items = self._store.exercises(muscle=muscle, equipment=equipment)
		return {'status': 'success', 'count': len(items), 'exercises': items}

	def generate_week(self, start_date: str = '', goal: str = 'general',
					  days_per_week: str = '3', minutes: str = '45',
					  equipment: str = '', focus: str = '') -> dict:
		require_text(start_date=start_date)
		try:
			created = self._store.generate_week(
				start_date, goal=goal,
				days=int(clamp(days_per_week, 1, 7, default=3)),
				minutes=int(clamp(minutes, 10, 600, default=45)),
				equipment=equipment, focus=focus)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'count': len(created), 'entries': created}

	def week_plan(self, start_date: str = '', days: str = '7') -> dict:
		require_text(start_date=start_date)
		try:
			items = self._store.entries_between(
				start_date, days=int(clamp(days, 1, 31, default=7)))
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'count': len(items), 'entries': items}

	def mark_done(self, entry_id: str = '', done: str = 'true') -> dict:
		require_text(entry_id=entry_id)
		flag = str(done or '').strip().lower() in ('true', '1', 'yes')
		if not self._store.mark_done(entry_id, done=flag):
			return {'status': 'error', 'error': f'unknown entry_id: {entry_id}'}
		return {'status': 'success', 'entry_id': entry_id, 'done': flag}

	def week_summary(self, start_date: str = '', days: str = '7') -> dict:
		require_text(start_date=start_date)
		try:
			out = self._store.week_summary(
				start_date, days=int(clamp(days, 1, 31, default=7)))
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', **out}


CAPABILITIES: dict[str, dict] = {
	'workout_planner': {
		'description': 'Workout planner: exercise library and deterministic weekly plans by goal (strength/hypertrophy/endurance/general), equipment and time budget, with done-tracking.',
		'method': 'list_exercises',
		'params': [{'name': 'muscle', 'type': 'str', 'required': False, 'default': ''},
				   {'name': 'equipment', 'type': 'str', 'required': False, 'default': ''}],
		'deps': [],
		'module': 'capabilities.workout_planner',
		'class': 'WorkoutPlannerCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_exercise': 'write', 'generate_week': 'write',
						   'mark_done': 'write'},
	},
}
