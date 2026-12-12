# capabilities/agent_terminal.py
"""Agent terminal sessions as a Thuon capability (chat/MCP/pipeline surface).

Thin wrapper over core.agent_terminal.AgentTerminalManager: spawn agent
CLIs (or shells) in tmux sessions, prompt them, tail their output, and
kill/resume them — from chat tool-calling, pipelines, or schedules.
"""

from typing import Any

from core.agent_terminal import get_agent_terminal_manager
from core.capability_support import require_text


def _summary(rec: dict) -> dict:
	out = {k: v for k, v in rec.items() if k != 'events'}
	out['event_count'] = len(rec.get('events') or [])
	return out


def _as_bool(value: Any) -> bool:
	if isinstance(value, bool):
		return value
	return str(value or '').strip().lower() in ('true', '1', 'yes')


class AgentTerminal:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine
		self.manager = get_agent_terminal_manager()

	def spawn_session(self, label: str = '', kind: str = 'shell', command: str = '', cwd: str = '',
	                  worktree: bool | str = False, branch: str = '', project_id: str = '') -> dict:
		rec = self.manager.create_session(
			label=label or '', kind=kind or 'shell', command=command or None,
			cwd=cwd or '', worktree=_as_bool(worktree), branch=branch or '',
			project_id=project_id or '',
		)
		return {'status': 'success', 'session': _summary(rec)}

	def list_sessions(self, project_id: str = '') -> dict:
		sessions = self.manager.list_sessions(project_id or None)
		return {'status': 'success', 'count': len(sessions), 'sessions': sessions,
		        'tmux_available': self.manager.available()}

	def send_prompt(self, session_id: str, text: str = '') -> dict:
		require_text(session_id=session_id)
		rec = self.manager.prompt(session_id, text or '', enter=True)
		return {'status': 'success', 'session_id': session_id,
		        'scrollback_tail': (rec.get('scrollback') or '')[-3000:]}

	def tail_session(self, session_id: str) -> dict:
		require_text(session_id=session_id)
		rec = self.manager.capture(session_id)
		return {'status': 'success', 'session': _summary(rec),
		        'scrollback_tail': (rec.get('scrollback') or '')[-6000:]}

	def kill_session(self, session_id: str) -> dict:
		require_text(session_id=session_id)
		rec = self.manager.kill_session(session_id)
		return {'status': 'success', 'session_id': session_id, 'state': rec.get('state')}
