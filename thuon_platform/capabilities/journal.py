# capabilities/journal.py
"""Journal: morning/evening/free reflection entries with mood,
weekly review rollups. Design adapted from PersonalOS journal
service (morning/evening sessions) — clean-room.
"""

from core.capability_support import clamp, require_text
from core.journal import JournalStore


class JournalCap:
	def __init__(self, store: JournalStore | None = None):
		self._store = store or JournalStore()

	def add_entry(self, kind: str = 'free', text: str = '', mood: str = '', entry_date: str = '') -> dict:
		require_text(text=text)
		try:
			row = self._store.add(kind, text, mood=mood, entry_date=entry_date)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'entry': row}

	def week_review(self, days: str = '7') -> dict:
		window = int(clamp(days, 1, 90, default=7))
		out = self._store.week_review(days=window)
		return {'status': 'success', **out}

	def recent(self, kind: str = '', days: str = '7') -> dict:
		window = int(clamp(days, 1, 365, default=7))
		entries = self._store.list_entries(kind=kind, days=window)
		return {'status': 'success', 'count': len(entries), 'entries': entries}


CAPABILITIES: dict[str, dict] = {
	'journal': {
		'description': 'Journal: morning/evening/free reflection entries with mood; week review rollups (counts by kind/mood, days covered).',
		'method': 'week_review',
		'params': [
			{'name': 'days', 'type': 'str', 'required': False, 'default': '7',
			 'description': 'Review window in days'},
		],
		'deps': [],
		'module': 'capabilities.journal',
		'class': 'JournalCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_entry': 'write'},
	},
}
