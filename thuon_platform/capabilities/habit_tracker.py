# capabilities/habit_tracker.py
"""Habit tracker: habits, check-ins, streaks, adherence.

Coaching loop: `check_in` (voice/chat/manual) → streaks + 7/28-day
adherence in `summary`, surfaced in daily_brief's habits section.
Dates default to today; backfilling a past date is allowed (the
date must be a real YYYY-MM-DD, never future-clamped silently).
"""

import datetime as _dt

from core.capability_support import clamp, require_text
from core.habit_tracker import HabitTrackerStore


class HabitTrackerCap:
	def __init__(self, store: HabitTrackerStore | None = None):
		self._store = store or HabitTrackerStore()

	def create_habit(self, name: str = '', target_per_week: str = '7',
					 unit: str = '') -> dict:
		require_text(name=name)
		try:
			row = self._store.create_habit(
				name, target_per_week=int(clamp(target_per_week, 1, 7, default=7)),
				unit=unit)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'habit': row}

	def list_habits(self) -> dict:
		out = self._store.summary()
		return {'status': 'success', **out}

	def check_in(self, habit: str = '', date: str = '', value: str = '1',
				 note: str = '') -> dict:
		require_text(habit=habit)
		try:
			fvalue = float(clamp(value, 0, 1e9, default=1))
			if str(date or '').strip():
				day = _dt.date.fromisoformat(str(date)[:10])
				if day > _dt.date.today():
					return {'status': 'error', 'error': 'check-in date is in the future'}
			row = self._store.check_in(habit, entry_date=date, value=fvalue, note=note)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'checkin': row}

	def habit_stats(self, habit: str = '', days: str = '90') -> dict:
		require_text(habit=habit)
		row = self._store.habit_by_name(habit)
		if row is None:
			return {'status': 'error', 'error': f'unknown habit: {habit}'}
		checkins = self._store.checkins(
			habit_id=str(row['id']), days=int(clamp(days, 1, 3650, default=90)))
		return {'status': 'success',
				**self._store.stats(row, checkins),
				'recent_checkins': checkins[-10:]}

	def due_today(self) -> dict:
		out = self._store.summary()
		return {'status': 'success', 'count': len(out['due_today']),
				'due_today': out['due_today']}


CAPABILITIES: dict[str, dict] = {
	'habit_tracker': {
		'description': 'Habit tracker: habits with weekly targets, dated check-ins, current/best streaks and 7/28-day adherence (feeds daily_brief).',
		'method': 'list_habits',
		'params': [],
		'deps': [],
		'module': 'capabilities.habit_tracker',
		'class': 'HabitTrackerCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'create_habit': 'write', 'check_in': 'write'},
	},
}
