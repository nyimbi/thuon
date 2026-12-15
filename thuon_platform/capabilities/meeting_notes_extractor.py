"""
Extracts structured meeting notes, decisions, and action items from raw transcripts.
Action items are pushed to TaskStore and follow-ups to CalendarStore; the outcome of
each side effect is reported, never swallowed.
"""
from __future__ import annotations

import datetime as _dt
from typing import Any

from core.capability_support import require_text, structured_call, text_engine


def _normalise_action_items(raw) -> tuple[list[dict], list[str]]:
	items: list[dict] = []
	warnings: list[str] = []
	for i, item in enumerate(raw if isinstance(raw, list) else []):
		if isinstance(item, str):
			item = {'task': item}
		if not isinstance(item, dict):
			warnings.append(f'action item {i} dropped: not an object')
			continue
		task = str(item.get('task') or '').strip()
		if not task:
			warnings.append(f'action item {i} dropped: empty task')
			continue
		try:
			priority = int(item.get('priority') or 2)
		except (TypeError, ValueError):
			priority = 2
		priority = min(3, max(1, priority))
		deadline = str(item.get('deadline') or '').strip()
		if deadline:
			try:
				_dt.date.fromisoformat(deadline)
			except ValueError:
				warnings.append(f'action item {task!r}: invalid deadline {deadline!r} cleared')
				deadline = ''
		items.append({
			'task': task,
			'owner': str(item.get('owner') or ''),
			'deadline': deadline,
			'priority': priority,
			'notes': str(item.get('notes') or ''),
		})
	return items, warnings


class MeetingNotesExtractor:
	def __init__(self, ai_engine: Any, company_profile: Any | None = None) -> None:
		self._ai      = ai_engine
		self._profile = company_profile

	def extract(
		self,
		transcript: str,
		meeting_title: str = '',
		attendees: str = '',
		meeting_date: str = '',
		auto_create_tasks: bool = True,
	) -> dict[str, Any]:
		"""
		Extract structured notes from a meeting transcript.

		Returns:
		  summary, key_points, decisions, action_items, open_questions,
		  follow_up_dates, sentiment, tags, tasks_created, side_effects
		"""
		require_text(transcript=transcript)

		company_context = ''
		if self._profile:
			try:
				company_context = self._profile.get_context('meeting client project')[:600]
			except Exception:
				company_context = ''

		prompt = f"""You are extracting structured meeting notes from a transcript.

{f'Company context: {company_context}' if company_context else ''}
{f'Meeting title: {meeting_title}' if meeting_title else ''}
{f'Attendees: {attendees}' if attendees else ''}
{f'Meeting date: {meeting_date}' if meeting_date else ''}

TRANSCRIPT:
{transcript[:8000]}

Extract and return JSON with exactly this structure:
{{
  "summary": "2-3 sentence executive summary of the meeting",
  "key_points": ["bullet point 1", "bullet point 2"],
  "decisions": [{{"decision": "what was decided", "owner": "who owns it or empty string", "context": "why"}}],
  "action_items": [{{
      "task": "specific actionable task description",
      "owner": "person responsible (first name or role)",
      "deadline": "YYYY-MM-DD or empty string",
      "priority": 1,
      "notes": "any context"
  }}],
  "open_questions": ["question 1", "question 2"],
  "follow_up_dates": [{{"title": "follow-up event title", "date": "YYYY-MM-DD", "type": "meeting|milestone|reminder"}}],
  "sentiment": "positive|neutral|tense|mixed",
  "tags": ["tag1", "tag2"],
  "risks_flagged": ["any risks mentioned in the meeting"]
}}

Use YYYY-MM-DD for all dates; leave deadline empty when none was mentioned.
Return only the JSON object."""

		result = structured_call(
			text_engine(self._ai), prompt,
			required_keys=['summary', 'action_items', 'decisions'],
			optional_keys=['key_points', 'follow_up_dates', 'risks_flagged'],
		)

		action_items, warnings = _normalise_action_items(result.get('action_items'))
		warnings += list(result.get('warnings') or [])

		data: dict[str, Any] = {
			'summary': str(result.get('summary') or ''),
			'key_points': result.get('key_points') if isinstance(result.get('key_points'), list) else [],
			'decisions': result.get('decisions') if isinstance(result.get('decisions'), list) else [],
			'action_items': action_items,
			'open_questions': result.get('open_questions') if isinstance(result.get('open_questions'), list) else [],
			'follow_up_dates': result.get('follow_up_dates') if isinstance(result.get('follow_up_dates'), list) else [],
			'sentiment': str(result.get('sentiment') or 'neutral'),
			'tags': result.get('tags') if isinstance(result.get('tags'), list) else [],
			'risks_flagged': result.get('risks_flagged') if isinstance(result.get('risks_flagged'), list) else [],
			'status': 'success' if result.get('status') == 'success' else 'degraded',
			'warnings': warnings,
		}
		if result.get('status') == 'degraded':
			data['raw_response'] = result.get('raw_response', '')

		side_effects: dict[str, dict] = {
			'tasks':    {'created': [], 'errors': []},
			'calendar': {'created': [], 'errors': []},
			'memory':   {'logged': False, 'error': ''},
		}

		if auto_create_tasks and action_items:
			try:
				from core.task_store import get_task_store
				store = get_task_store()
				for item in action_items:
					try:
						task = store.create(
							title=item['task'],
							notes=f"From meeting: {meeting_title or 'untitled'}\nOwner: {item['owner']}\n{item['notes']}",
							priority=item['priority'],
							due_date=item['deadline'] or None,
							project=meeting_title or '',
							tags='meeting,action-item',
						)
						if task is None:
							side_effects['tasks']['errors'].append(f'{item["task"]}: create() returned None')
						else:
							side_effects['tasks']['created'].append(task['id'])
					except Exception as exc:
						side_effects['tasks']['errors'].append(f'{item["task"]}: {exc}')
			except Exception as exc:
				side_effects['tasks']['errors'].append(f'task store unavailable: {exc}')

		for follow_up in data['follow_up_dates']:
			if not isinstance(follow_up, dict) or not follow_up.get('date'):
				continue
			try:
				_dt.date.fromisoformat(str(follow_up['date']))
			except ValueError:
				side_effects['calendar']['errors'].append(f'invalid date {follow_up["date"]!r}')
				continue
			try:
				from core.calendar_store import get_calendar_store
				event_type = {'meeting': 'meeting', 'milestone': 'milestone'}.get(follow_up.get('type', ''), 'reminder')
				get_calendar_store().create(
					title=follow_up.get('title', 'Follow-up'),
					date=follow_up['date'],
					event_type=event_type,
					notes=f'Auto-created from meeting: {meeting_title}',
				)
				side_effects['calendar']['created'].append(follow_up['date'])
			except Exception as exc:
				side_effects['calendar']['errors'].append(f'{follow_up.get("date")}: {exc}')

		try:
			from core.memory_store import get_memory_store
			import uuid
			get_memory_store().log_episode(
				session_id=str(uuid.uuid4()),
				event_type='meeting',
				content=f"Meeting: {meeting_title or 'untitled'}\n{data['summary']}",
				metadata={'action_items': len(action_items), 'date': meeting_date},
			)
			side_effects['memory']['logged'] = True
		except Exception as exc:
			side_effects['memory']['error'] = str(exc)

		data['tasks_created'] = len(side_effects['tasks']['created'])
		data['task_ids'] = side_effects['tasks']['created']
		data['follow_ups_created'] = len(side_effects['calendar']['created'])
		data['side_effects'] = side_effects
		return data


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'meeting_notes_extractor': {'description': 'Extract decisions, action items, and follow-ups from meeting transcripts. '
	                'Auto-creates tasks and calendar events.',
	 'method': 'extract',
	 'params': [{'name': 'transcript', 'type': 'text', 'required': True},
	            {'name': 'meeting_title', 'type': 'string', 'required': False, 'default': ''},
	            {'name': 'attendees', 'type': 'string', 'required': False, 'default': ''},
	            {'name': 'meeting_date', 'type': 'string', 'required': False, 'default': ''},
	            {'name': 'auto_create_tasks', 'type': 'bool', 'required': False, 'default': True}],
	 'deps': ['ai_engine', 'company_profile'],
	 'module': 'capabilities.meeting_notes_extractor',
	 'class': 'MeetingNotesExtractor',
	 'category': 'research',
	 'builder': False,
	 'effects': 'write'},
}
