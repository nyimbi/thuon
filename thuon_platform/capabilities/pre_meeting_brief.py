"""
Generates a pre-meeting brief: who you're meeting, history, talking points,
open action items, recent news about the org.
"""
from __future__ import annotations

from typing import Any

from core.capability_support import (
	clamp,
	require_date,
	require_text,
	structured_call,
	text_engine,
)


def _as_list(value) -> list:
	if isinstance(value, list):
		return value
	if value in (None, ''):
		return []
	return [value]


class PreMeetingBrief:
	def __init__(self, ai_engine: Any, search_engine: Any | None = None, company_profile: Any | None = None) -> None:
		self._ai      = ai_engine
		self._search  = search_engine
		self._profile = company_profile

	def generate(
		self,
		attendees: str,
		meeting_purpose: str = '',
		meeting_date: str = '',
		duration_minutes: int = 60,
	) -> dict[str, Any]:
		"""
		Generate a pre-meeting brief.

		Returns:
		  attendee_profiles, relationship_history, talking_points,
		  open_action_items, context_summary, suggested_questions,
		  risks, prep_checklist
		"""
		require_text(attendees=attendees)
		if meeting_date:
			require_date('meeting_date', meeting_date)
		duration_minutes = int(clamp(duration_minutes, 5, 480, default=60))
		unavailable: list[str] = []

		company_context = ''
		if self._profile:
			try:
				company_context = self._profile.get_context(meeting_purpose or attendees)[:800]
			except Exception as exc:
				unavailable.append(f'company_profile: {exc}')

		# Pull open action items related to these attendees from task store
		open_items: list[str] = []
		try:
			from core.task_store import get_task_store
			store = get_task_store()
			for t in store.all():
				if any(name.strip().lower() in (t['title'] + t['notes']).lower()
				       for name in attendees.split(',')):
					open_items.append(f"- {t['title']} (due: {t['due_date'] or 'no date'})")
		except Exception as exc:
			unavailable.append(f'task_store: {exc}')

		# Pull relevant memory
		memory_context = ''
		try:
			from core.memory_store import get_memory_store
			ms = get_memory_store()
			memory_context = ms.get_context_block(query=f'{attendees} {meeting_purpose}', top_episodes=5)
		except Exception as exc:
			unavailable.append(f'memory_store: {exc}')

		# Search for recent news about attendees/orgs
		search_context = ''
		if self._search:
			try:
				results = self._search.search(f'{attendees} {meeting_purpose}'[:100], max_results=3)
				if results:
					search_context = '\n'.join(r.get('body', r.get('title', ''))[:200] for r in results[:3])
			except Exception as exc:
				unavailable.append(f'search_engine: {exc}')

		open_items_text = '\n'.join(open_items) if open_items else 'None found'

		prompt = f"""Generate a pre-meeting brief for an upcoming meeting.

ATTENDEES: {attendees}
PURPOSE: {meeting_purpose or 'General meeting'}
DATE: {meeting_date or 'Not specified'}
DURATION: {duration_minutes} minutes

COMPANY CONTEXT:
{company_context or 'No company context available'}

OPEN ACTION ITEMS WITH THESE ATTENDEES:
{open_items_text}

MEMORY / HISTORY:
{memory_context or 'No prior history found'}

RECENT NEWS/CONTEXT:
{search_context or 'No recent news available'}

Return ONLY a JSON object with these keys:
- attendee_profiles (list of objects: name, role, org, background, communication_style, priorities (list))
- relationship_history (str)
- context_summary (str)
- talking_points (list of objects: point, rationale, desired_outcome)
- open_action_items (list of str)
- suggested_questions (list of str)
- things_to_avoid (list of str)
- desired_outcomes (list of str)
- prep_checklist (list of str)
- risks (list of str)
"""

		result = structured_call(
			text_engine(self._ai), prompt,
			required_keys=['talking_points'],
			optional_keys=['attendee_profiles', 'context_summary', 'suggested_questions'],
		)

		brief: dict[str, Any] = {
			'attendee_profiles':   _as_list(result.get('attendee_profiles')),
			'relationship_history': str(result.get('relationship_history') or ''),
			'context_summary':     str(result.get('context_summary') or ''),
			'talking_points':      _as_list(result.get('talking_points')),
			'open_action_items':   _as_list(result.get('open_action_items')) or open_items,
			'suggested_questions': _as_list(result.get('suggested_questions')),
			'things_to_avoid':     _as_list(result.get('things_to_avoid')),
			'desired_outcomes':    _as_list(result.get('desired_outcomes')),
			'prep_checklist':      _as_list(result.get('prep_checklist')),
			'risks':               _as_list(result.get('risks')),
			'_meta': {
				'attendees':        attendees,
				'purpose':          meeting_purpose,
				'date':             meeting_date,
				'duration_minutes': duration_minutes,
			},
			'status':   'success' if result.get('status') == 'success' else 'degraded',
			'warnings': list(result.get('warnings') or []) + [
				f'source unavailable: {u}' for u in unavailable
			],
		}
		if result.get('status') == 'degraded':
			brief['raw_response'] = result.get('raw_response', '')
		return brief


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'pre_meeting_brief': {'description': 'Generate a pre-meeting brief: attendee profiles, relationship history, talking '
	                'points, open action items.',
	 'method': 'generate',
	 'params': [{'name': 'attendees', 'type': 'string', 'required': True},
	            {'name': 'meeting_purpose', 'type': 'string', 'required': False, 'default': ''},
	            {'name': 'meeting_date', 'type': 'string', 'required': False, 'default': ''},
	            {'name': 'duration_minutes', 'type': 'int', 'required': False, 'default': 60}],
	 'deps': ['ai_engine', 'search_engine', 'company_profile'],
	 'module': 'capabilities.pre_meeting_brief',
	 'class': 'PreMeetingBrief',
	 'category': 'research',
	 'builder': False,
	 'effects': 'write'},
}
