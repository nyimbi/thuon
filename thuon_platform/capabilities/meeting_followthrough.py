# capabilities/meeting_followthrough.py
"""Meeting follow-through: owned action items, nudges, overdue radar.

Nudges are composed and recorded here; *sending* them goes through
chat/messaging-cap dispatch (effects-gated like everything else).
Overdue actions also escalate into situation_picture.
"""

from core.capability_support import clamp, require_text
from core.meeting_followthrough import MeetingFollowthroughStore


class MeetingFollowthroughCap:
	def __init__(self, store: MeetingFollowthroughStore | None = None):
		self._store = store or MeetingFollowthroughStore()

	def add_meeting(self, title: str = '', date: str = '', notes: str = '') -> dict:
		require_text(title=title)
		try:
			row = self._store.add_meeting(title, meeting_date=date, notes=notes)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'meeting': row}

	def add_action(self, text: str = '', meeting: str = '', owner: str = '',
				   due_date: str = '') -> dict:
		"""Add an action; `meeting` is a meeting title (created if new)."""
		require_text(text=text)
		try:
			row = self._store.add_action(text, meeting_title=meeting,
										 owner=owner, due_date=due_date)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'action': row}

	def list_actions(self, status: str = 'open', owner: str = '') -> dict:
		items = self._store.actions(status=status, owner=owner)
		return {'status': 'success', 'count': len(items), 'actions': items}

	def radar(self, days: str = '14') -> dict:
		out = self._store.radar(days=int(clamp(days, 0, 3650, default=14)))
		return {'status': 'success', **out}

	def nudge(self, action_id: str = '') -> dict:
		"""Compose (and record) a follow-up nudge for one open action."""
		require_text(action_id=action_id)
		try:
			row = self._store.record_nudge(action_id)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'action_id': action_id,
				'nudge_text': row['nudge_text'],
				'reminded_count': row['reminded_count']}

	def complete_action(self, action_id: str = '', status: str = 'done') -> dict:
		require_text(action_id=action_id)
		try:
			if not self._store.set_status(action_id, status):
				return {'status': 'error',
						'error': f'unknown action_id: {action_id}'}
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'action_id': action_id, 'action_status': status}


CAPABILITIES: dict[str, dict] = {
	'meeting_followthrough': {
		'description': 'Meeting follow-through: meetings and owned/dated action items, overdue + due-soon radar, deterministic nudge composition with reminder tracking, and situation_picture escalation for overdue actions.',
		'method': 'radar',
		'params': [{'name': 'days', 'type': 'str', 'required': False, 'default': '14'}],
		'deps': [],
		'module': 'capabilities.meeting_followthrough',
		'class': 'MeetingFollowthroughCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_meeting': 'write', 'add_action': 'write',
						   'nudge': 'write', 'complete_action': 'write'},
	},
}
