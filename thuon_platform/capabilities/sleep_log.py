# capabilities/sleep_log.py
"""Sleep log: nightly duration + quality entries with debt stats."""

from core.capability_support import clamp, require_text
from core.sleep_log import SleepLogStore


class SleepLogCap:
	def __init__(self, store: SleepLogStore | None = None):
		self._store = store or SleepLogStore()

	def summary(self, days: str = '7', target_hours: str = '8') -> dict:
		window = int(clamp(days, 1, 366, default=7))
		try:
			target = float(clamp(target_hours, 1, 16, default=8))
		except (TypeError, ValueError):
			return {'status': 'error', 'error': 'target_hours must be a number'}
		return {'status': 'success',
				**self._store.summary(days=window, target_hours=target)}

	def log_sleep(self, sleep_date: str = '', bedtime: str = '', wake: str = '',
				  hours: str = '', quality: str = '', notes: str = '') -> dict:
		hours_val = None
		if str(hours or '').strip():
			try:
				hours_val = float(hours)
			except (TypeError, ValueError):
				return {'status': 'error', 'error': 'hours must be a number'}
		quality_val = None
		if str(quality or '').strip():
			try:
				quality_val = int(float(quality))
			except (TypeError, ValueError):
				return {'status': 'error', 'error': 'quality must be a number'}
		try:
			row = self._store.log_sleep(
				sleep_date=sleep_date, bedtime=bedtime, wake=wake,
				hours=hours_val, quality=quality_val, notes=notes)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'entry': row}

	def recent(self, days: str = '7') -> dict:
		window = int(clamp(days, 1, 366, default=7))
		rows = self._store.entries(days=window)
		return {'status': 'success', 'count': len(rows), 'entries': rows}

	def delete_entry(self, entry_id: str = '') -> dict:
		require_text(entry_id=entry_id)
		if not self._store.delete_entry(entry_id):
			return {'status': 'error', 'error': f'unknown entry_id: {entry_id}'}
		return {'status': 'success', 'deleted': entry_id}


CAPABILITIES: dict[str, dict] = {
	'sleep_log': {
		'description': 'Sleep log: nightly entries (duration from hours or bedtime/wake times, quality 1-5) with window summaries — averages, short nights and sleep debt against a target.',
		'method': 'summary',
		'params': [
			{'name': 'days', 'type': 'str', 'required': False, 'default': '7',
			 'description': 'Window in days'},
			{'name': 'target_hours', 'type': 'str', 'required': False, 'default': '8',
			 'description': 'Nightly target hours for debt calculation'},
		],
		'deps': [],
		'module': 'capabilities.sleep_log',
		'class': 'SleepLogCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'log_sleep': 'write', 'delete_entry': 'irreversible'},
	},
}
