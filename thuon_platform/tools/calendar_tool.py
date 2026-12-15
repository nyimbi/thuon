from datetime import datetime, timedelta, timezone, date
import os
import tempfile
from typing import Any
from uuid import uuid4

try:
	from icalendar import Calendar, Event
except ImportError:
	Calendar = None
	Event = None

from core.capability_support import clamp, require_text
from core.settings_manager import get_settings

_MAX_EVENTS = 500


def _parse_dt(value: str) -> datetime:
	parsed = datetime.fromisoformat(str(value).strip())
	return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _as_utc(value) -> datetime:
	if isinstance(value, date) and not isinstance(value, datetime):
		return datetime(value.year, value.month, value.day, tzinfo=timezone.utc)
	if isinstance(value, datetime) and value.tzinfo is None:
		return value.replace(tzinfo=timezone.utc)
	return value


class CalendarTool:

	def get_events(self, days_ahead: int = 7, calendar_path: str = '') -> dict[str, Any]:
		try:
			if Calendar is None:
				return {'status': 'error', 'error': 'Package icalendar not installed. Run: uv add icalendar'}

			settings = get_settings()
			path = calendar_path or settings.get_setting('tools.calendar.ics_path', '')
			if not path:
				return {'status': 'error', 'error': 'No calendar_path provided and tools.calendar.ics_path not configured'}
			days_ahead = int(clamp(days_ahead, 0, 365, default=7))

			with open(path, 'rb') as f:
				cal = Calendar.from_ical(f.read())

			now = datetime.now(tz=timezone.utc)
			cutoff = now + timedelta(days=days_ahead)
			events: list[dict[str, Any]] = []
			skipped = 0

			for component in cal.walk():
				if component.name != 'VEVENT':
					continue
				try:
					dtstart = component.get('DTSTART')
					dtend = component.get('DTEND')
					if dtstart is None:
						skipped += 1
						continue
					start_val = _as_utc(dtstart.dt)
					end_val = _as_utc(dtend.dt) if dtend else start_val
					if start_val < now or start_val > cutoff:
						continue
					events.append({
						'title': str(component.get('SUMMARY', '')),
						'start': start_val.isoformat(),
						'end': end_val.isoformat(),
						'description': str(component.get('DESCRIPTION', '')),
						'location': str(component.get('LOCATION', '')),
						'uid': str(component.get('UID', '')),
					})
				except Exception:
					skipped += 1
					continue

			events.sort(key=lambda e: e['start'])
			return {
				'status': 'success',
				'events': events[:_MAX_EVENTS],
				'count': min(len(events), _MAX_EVENTS),
				'skipped': skipped,
				'days_ahead': days_ahead,
			}

		except Exception as e:
			return {'status': 'error', 'error': str(e)}

	def create_event(
		self,
		title: str,
		start: str,
		end: str,
		description: str = '',
		location: str = '',
		calendar_path: str = '',
	) -> dict[str, Any]:
		try:
			if Calendar is None or Event is None:
				return {'status': 'error', 'error': 'Package icalendar not installed. Run: uv add icalendar'}
			require_text(title=title, start=start, end=end)

			settings = get_settings()
			path = calendar_path or settings.get_setting('tools.calendar.ics_path', '')
			if not path:
				return {'status': 'error', 'error': 'No calendar_path provided and tools.calendar.ics_path not configured'}

			start_dt = _parse_dt(start)
			end_dt = _parse_dt(end)
			if end_dt < start_dt:
				return {'status': 'error', 'error': 'end must be on or after start'}

			uid = str(uuid4())
			event = Event()
			event.add('SUMMARY', title)
			event.add('DTSTART', start_dt)
			event.add('DTEND', end_dt)
			event.add('UID', uid)
			if description:
				event.add('DESCRIPTION', description)
			if location:
				event.add('LOCATION', location)

			if os.path.exists(path):
				with open(path, 'rb') as f:
					cal = Calendar.from_ical(f.read())
			else:
				cal = Calendar()
				cal.add('PRODID', '-//CalendarTool//EN')
				cal.add('VERSION', '2.0')

			cal.add_component(event)

			# Atomic write: a failure must not truncate an existing calendar.
			directory = os.path.dirname(os.path.abspath(path))
			fd, tmp = tempfile.mkstemp(suffix='.ics', dir=directory)
			try:
				with os.fdopen(fd, 'wb') as f:
					f.write(cal.to_ical())
				os.replace(tmp, path)
			except Exception:
				if os.path.exists(tmp):
					os.unlink(tmp)
				raise

			return {
				'status': 'success',
				'uid': uid,
				'title': title,
				'start': start_dt.isoformat(),
				'end': end_dt.isoformat(),
				'calendar_path': path,
			}

		except Exception as e:
			return {'status': 'error', 'error': str(e)}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'calendar_tool': {'description': 'Read and create calendar events from/to .ics files. get_events returns upcoming '
	                'events within a configurable window; create_event appends a new VEVENT to an '
	                'existing or new .ics file.',
	 'method': 'get_events',
	 'params': [{'name': 'days_ahead',
	             'type': 'int',
	             'required': False,
	             'default': 7,
	             'description': 'Number of days ahead from now to include events'},
	            {'name': 'calendar_path',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Path to .ics file; falls back to tools.calendar.ics_path config '
	                            'setting'}],
	 'deps': [],
	 'module': 'tools.calendar_tool',
	 'class': 'CalendarTool',
	 'category': 'data',
	 'builder': False,
	 'effects': 'read'},
}
