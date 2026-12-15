# capabilities/scheduler_assistant.py
"""Scheduler assistant: propose meeting times across calendars.

Busy time = CalendarStore events (timed = 60-min block from start,
all-day = whole day; naive times treated as UTC) + manually added
external blocks. Proposals rank by timezone fairness: total
participant-hours outside 08:00–20:00 local.
"""

import datetime as _dt

from core.capability_support import clamp, require_text
from core.scheduler_assistant import (SchedulerAssistantStore, find_slots,
									 parse_participants)


def _calendar_busy(store) -> list[tuple[_dt.datetime, _dt.datetime]]:
	out = []
	try:
		events = store.all(include_past=False)
	except TypeError:
		events = store.all()
	except Exception:
		return out
	for ev in events or []:
		day = str(ev.get('date') or '')[:10]
		if not day:
			continue
		try:
			base = _dt.date.fromisoformat(day)
		except ValueError:
			continue
		time_part = str(ev.get('time') or '').strip()
		if time_part:
			try:
				hh, mm = (int(x) for x in time_part[:5].split(':'))
			except ValueError:
				continue
			start = _dt.datetime(base.year, base.month, base.day, hh, mm,
								 tzinfo=_dt.timezone.utc)
			out.append((start, start + _dt.timedelta(minutes=60)))
		else:
			start = _dt.datetime(base.year, base.month, base.day,
								 tzinfo=_dt.timezone.utc)
			out.append((start, start + _dt.timedelta(days=1)))
	return out


class SchedulerAssistantCap:
	def __init__(self, store: SchedulerAssistantStore | None = None,
				 calendar_store=None):
		self._store = store or SchedulerAssistantStore()
		self._calendar_store = calendar_store

	def _cal(self):
		if self._calendar_store is not None:
			return self._calendar_store
		from core.calendar_store import get_calendar_store

		return get_calendar_store()

	def add_busy(self, start_at: str = '', end_at: str = '', label: str = '') -> dict:
		require_text(start_at=start_at, end_at=end_at)
		try:
			row = self._store.add_busy(start_at, end_at, label=label)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'busy': row}

	def list_busy(self) -> dict:
		items = self._store.list_busy()
		return {'status': 'success', 'count': len(items), 'busy': items}

	def find_slots(self, start_date: str = '', days: str = '7',
				   duration_minutes: str = '60', participants: str = '',
				   limit: str = '5', include_weekends: str = 'false') -> dict:
		require_text(start_date=start_date)
		try:
			day = _dt.date.fromisoformat(str(start_date)[:10])
		except ValueError:
			return {'status': 'error',
					'error': f'invalid start_date (want YYYY-MM-DD): {start_date!r}'}
		try:
			parts = parse_participants(participants)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		if not parts:
			parts = [{'name': 'me', 'offset_minutes': 0}]
		busy = _calendar_busy(self._cal()) + self._store.busy_blocks()
		slots = find_slots(
			busy, parts, day.isoformat(),
			days=int(clamp(days, 1, 31, default=7)),
			duration_minutes=int(clamp(duration_minutes, 5, 1440, default=60)),
			limit=int(clamp(limit, 1, 100, default=5)),
			include_weekends=str(include_weekends or '').strip().lower()
			in ('true', '1', 'yes'))
		return {'status': 'success', 'count': len(slots),
				'participants': parts, 'slots': slots}


CAPABILITIES: dict[str, dict] = {
	'scheduler_assistant': {
		'description': 'Scheduler assistant: proposes meeting times across the shared calendar plus manually added busy blocks, ranked by timezone fairness (participant-hours outside 08:00–20:00 local).',
		'method': 'find_slots',
		'params': [{'name': 'start_date', 'type': 'str', 'required': True, 'default': ''},
				   {'name': 'days', 'type': 'str', 'required': False, 'default': '7'},
				   {'name': 'duration_minutes', 'type': 'str', 'required': False, 'default': '60'},
				   {'name': 'participants', 'type': 'str', 'required': False, 'default': ''},
				   {'name': 'limit', 'type': 'str', 'required': False, 'default': '5'},
				   {'name': 'include_weekends', 'type': 'str', 'required': False, 'default': 'false'}],
		'deps': [],
		'module': 'capabilities.scheduler_assistant',
		'class': 'SchedulerAssistantCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_busy': 'write'},
	},
}
