# capabilities/agent_notes.py
"""Agent notes over core/agent_notes.py: per-scope living notes for
standing agents/watches (decisions, preferences, run summaries),
separate from global USER.md/MEMORY.md consolidation. Every note is
inspectable and deletable here (the anti-Dots property).
"""

from core.agent_notes import AgentNotesStore
from core.capability_support import clamp, require_text


class AgentNotesCap:
	def __init__(self, store: AgentNotesStore | None = None):
		self._store = store or AgentNotesStore()

	def list_notes(self, scope: str = '', limit: str = '20') -> dict:
		lim = int(clamp(limit, 1, 200, default=20))
		notes = self._store.list_notes(scope=scope, limit=lim)
		return {'status': 'success', 'count': len(notes), 'notes': notes}

	def add_note(self, scope: str = 'global', text: str = '', kind: str = 'note') -> dict:
		require_text(text=text)
		try:
			row = self._store.add(scope, text, kind=kind)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'note': row}

	def search_notes(self, query: str = '', limit: str = '20') -> dict:
		lim = int(clamp(limit, 1, 200, default=20))
		notes = self._store.search(query, limit=lim)
		return {'status': 'success', 'count': len(notes), 'notes': notes}

	def delete_note(self, id: str = '') -> dict:
		require_text(id=id)
		if not self._store.delete(id):
			return {'status': 'error', 'error': f'no such note: {id}'}
		return {'status': 'success', 'deleted': str(id)}


CAPABILITIES: dict[str, dict] = {
	'agent_notes': {
		'description': 'Per-scope agent notes: living notes per watch/capability/global scope (decisions, preferences, run summaries), searchable and individually deletable.',
		'method': 'list_notes',
		'params': [
			{'name': 'scope', 'type': 'str', 'required': False, 'default': '',
			 'description': 'Scope filter (watch name, capability, or empty for all)'},
			{'name': 'limit', 'type': 'str', 'required': False, 'default': '20'},
		],
		'deps': [],
		'module': 'capabilities.agent_notes',
		'class': 'AgentNotesCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_note': 'write', 'delete_note': 'write'},
	},
}
