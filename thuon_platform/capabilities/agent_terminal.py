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
	                  worktree: bool | str = False, branch: str = '', project_id: str = '',
	                  auto_continue: bool | str = False, auto_continue_text: str = 'continue',
	                  auto_resume_goal: bool | str = True, idle_seconds: int | str = 20,
	                  auto_resume_dead: bool | str = False, initial_prompt: str = '',
	                  template_id: str = '', supervisor_enabled: bool | str = False,
	                  supervisor_threshold: float | str = 0.75,
	                  supervisor_dry_run: bool | str = False, supervisor_model: str = '',
	                  plan_first: bool | str = False, supervisor_proactive: bool | str = True,
	                  spec_first: bool | str = False) -> dict:
		if template_id:
			rec = self.manager.create_from_template(template_id, {
				'label': label, 'kind': kind, 'command': command or None, 'cwd': cwd or '',
				'worktree': _as_bool(worktree), 'branch': branch or '', 'project_id': project_id or '',
				'initial_prompt': initial_prompt or '',
				'supervisor_enabled': _as_bool(supervisor_enabled),
				'supervisor_threshold': float(supervisor_threshold or 0.75),
				'supervisor_dry_run': _as_bool(supervisor_dry_run),
				'supervisor_model': supervisor_model or '',
				'supervisor_proactive': _as_bool(supervisor_proactive),
				'plan_first': _as_bool(plan_first),
				'spec_first': _as_bool(spec_first),
			})
			return {'status': 'success', 'session': _summary(rec)}
		rec = self.manager.create_session(
			label=label or '', kind=kind or 'shell', command=command or None,
			cwd=cwd or '', worktree=_as_bool(worktree), branch=branch or '',
			project_id=project_id or '',
			auto_continue=_as_bool(auto_continue),
			auto_continue_text=auto_continue_text or 'continue',
			auto_resume_goal=True if auto_resume_goal in (None, '') else _as_bool(auto_resume_goal),
			idle_seconds=int(20 if idle_seconds in (None, '') else idle_seconds),
			auto_resume_dead=_as_bool(auto_resume_dead),
			initial_prompt=initial_prompt or '',
			supervisor_enabled=_as_bool(supervisor_enabled),
			supervisor_threshold=float(supervisor_threshold or 0.75),
			supervisor_dry_run=_as_bool(supervisor_dry_run),
			supervisor_model=supervisor_model or '',
			supervisor_proactive=_as_bool(supervisor_proactive),
			plan_first=_as_bool(plan_first),
			spec_first=_as_bool(spec_first),
		)
		return {'status': 'success', 'session': _summary(rec)}

	def update_autopilot(self, session_id: str, auto_continue: bool | str | None = None,
	                     auto_continue_text: str | None = None,
	                     auto_resume_goal: bool | str | None = None,
	                     idle_seconds: int | str | None = None,
	                     auto_resume_dead: bool | str | None = None,
	                     stalled_seconds: int | str | None = None,
	                     max_auto_per_hour: int | str | None = None,
	                     supervisor_enabled: bool | str | None = None,
	                     supervisor_threshold: float | str | None = None,
	                     supervisor_dry_run: bool | str | None = None,
	                     supervisor_model: str | None = None,
	                     supervisor_proactive: bool | str | None = None,
	                     plan_first: bool | str | None = None,
	                     plan_max_rounds: int | str | None = None,
	                     plan_ready_threshold: float | str | None = None,
	                     spec_first: bool | str | None = None,
	                     spec_max_rounds: int | str | None = None,
	                     spec_ready_threshold: float | str | None = None,
	                     competitive_research_level: str | None = None,
	                     domain_research_level: str | None = None) -> dict:
		require_text(session_id=session_id)
		rec = self.manager.update_settings(
			session_id,
			auto_continue=None if auto_continue is None else _as_bool(auto_continue),
			auto_continue_text=auto_continue_text,
			auto_resume_goal=None if auto_resume_goal is None else _as_bool(auto_resume_goal),
			idle_seconds=None if idle_seconds is None else int(idle_seconds),
			auto_resume_dead=None if auto_resume_dead is None else _as_bool(auto_resume_dead),
			stalled_seconds=None if stalled_seconds is None else int(stalled_seconds),
			max_auto_per_hour=None if max_auto_per_hour is None else int(max_auto_per_hour),
			supervisor_enabled=None if supervisor_enabled is None else _as_bool(supervisor_enabled),
			supervisor_threshold=None if supervisor_threshold is None else float(supervisor_threshold),
			supervisor_dry_run=None if supervisor_dry_run is None else _as_bool(supervisor_dry_run),
			supervisor_model=supervisor_model,
			supervisor_proactive=None if supervisor_proactive is None else _as_bool(supervisor_proactive),
			plan_first=None if plan_first is None else _as_bool(plan_first),
			plan_max_rounds=None if plan_max_rounds is None else int(plan_max_rounds),
			plan_ready_threshold=None if plan_ready_threshold is None else float(plan_ready_threshold),
			spec_first=None if spec_first is None else _as_bool(spec_first),
			spec_max_rounds=None if spec_max_rounds is None else int(spec_max_rounds),
			spec_ready_threshold=None if spec_ready_threshold is None else float(spec_ready_threshold),
			competitive_research_level=competitive_research_level,
			domain_research_level=domain_research_level,
		)
		return {'status': 'success', 'session': _summary(rec)}

	def set_autopilot_paused(self, paused: bool | str = True) -> dict:
		return {'status': 'success', 'autopilot_paused': self.manager.set_autopilot_paused(_as_bool(paused))}

	def update_session_meta(self, session_id: str, label: str = '', project_id: str = '',
	                        pinned: bool | str | None = None, archived: bool | str | None = None) -> dict:
		require_text(session_id=session_id)
		rec = self.manager.update_session_meta(
			session_id, label=label or None, project_id=project_id or None,
			pinned=None if pinned is None else _as_bool(pinned),
			archived=None if archived is None else _as_bool(archived))
		return {'status': 'success', 'session': _summary(rec)}

	def git_status(self, session_id: str) -> dict:
		require_text(session_id=session_id)
		return {'status': 'success', **self.manager.git_status(session_id)}

	def session_summary(self, session_id: str) -> dict:
		require_text(session_id=session_id)
		return {'status': 'success', 'summary': self.manager.share_summary(session_id)}

	def doctor(self) -> dict:
		return {'status': 'success', **self.manager.doctor()}

	def list_templates(self, project_id: str = '') -> dict:
		tpls = self.manager.list_templates(project_id or None)
		return {'status': 'success', 'count': len(tpls), 'templates': tpls}

	def add_followup(self, session_id: str, trigger: str = 'when_idle', text: str = '',
	                 pattern: str = '', delay_seconds: int | str = 0) -> dict:
		require_text(session_id=session_id)
		rec = self.manager.create_followup(session_id, trigger=trigger, text=text, pattern=pattern,
		                                   delay_seconds=int(delay_seconds or 0))
		return {'status': 'success', 'followup': rec}

	def session_log(self, session_id: str) -> dict:
		require_text(session_id=session_id)
		return {'status': 'success', 'session_id': session_id,
		        'log_tail': (self.manager.log_text(session_id) or '')[-20000:]}

	def select_options(self, session_id: str, indexes: list = None) -> dict:
		require_text(session_id=session_id)
		rec = self.manager.apply_selection(session_id, list(indexes or []), source='capability')
		return {'status': 'success', 'session_id': session_id, 'state': rec.get('state')}

	def set_intent(self, session_id: str, goal: str = '', deliverables: str = '',
	               constraints: str = '', success_criteria: str = '',
	               autonomy: str = 'standard', context: str = '', philosophy: str = '') -> dict:
		require_text(session_id=session_id)
		intent = self.manager.save_intent(session_id, {
			'philosophy': philosophy, 'goal': goal, 'deliverables': deliverables, 'constraints': constraints,
			'success_criteria': success_criteria, 'autonomy': autonomy, 'context': context})
		return {'status': 'success', 'intent': intent}

	def get_intent(self, session_id: str) -> dict:
		require_text(session_id=session_id)
		return {'status': 'success', 'intent': self.manager.get_intent(session_id)}

	def start_intent_interview(self, session_id: str) -> dict:
		require_text(session_id=session_id)
		return {'status': 'success', **self.manager.start_interview(session_id)}

	def answer_intent_interview(self, session_id: str, answer: str = '') -> dict:
		require_text(session_id=session_id)
		return {'status': 'success', **self.manager.interview_answer(session_id, answer or '')}

	def run_domain_research(self, session_id: str, level: str = '', force: bool = False) -> dict:
		require_text(session_id=session_id)
		rec = self.manager.run_domain_research(session_id, level=level or None, force=bool(force))
		return {'status': 'success', 'research': rec}

	def get_domain_research(self, session_id: str) -> dict:
		require_text(session_id=session_id)
		return {'status': 'success', 'research': self.manager.get_domain_research(session_id)}

	def run_competitive_research(self, session_id: str, level: str = '', force: bool = False) -> dict:
		require_text(session_id=session_id)
		rec = self.manager.run_competitive_research(session_id, level=level or None, force=bool(force))
		return {'status': 'success', 'research': rec}

	def get_competitive_research(self, session_id: str) -> dict:
		require_text(session_id=session_id)
		return {'status': 'success', 'research': self.manager.get_competitive_research(session_id)}

	def request_spec(self, session_id: str) -> dict:
		require_text(session_id=session_id)
		return {'status': 'success', 'spec': self.manager.request_spec(session_id, source='capability')}

	def get_spec(self, session_id: str) -> dict:
		require_text(session_id=session_id)
		return {'status': 'success', 'spec': self.manager.get_spec(session_id)}

	def approve_spec(self, session_id: str) -> dict:
		require_text(session_id=session_id)
		return {'status': 'success', 'spec': self.manager.approve_spec(session_id, source='capability')}

	def revise_spec(self, session_id: str, issues: list = None) -> dict:
		require_text(session_id=session_id)
		return {'status': 'success', 'spec': self.manager.revise_spec(session_id, issues=list(issues or []))}

	def abandon_spec(self, session_id: str) -> dict:
		require_text(session_id=session_id)
		return {'status': 'success', 'spec': self.manager.abandon_spec(session_id)}

	def request_plan(self, session_id: str) -> dict:
		require_text(session_id=session_id)
		return {'status': 'success', 'plan': self.manager.request_plan(session_id, source='capability')}

	def get_plan(self, session_id: str) -> dict:
		require_text(session_id=session_id)
		return {'status': 'success', 'plan': self.manager.get_plan(session_id)}

	def approve_plan(self, session_id: str) -> dict:
		require_text(session_id=session_id)
		return {'status': 'success', 'plan': self.manager.approve_plan(session_id, source='capability')}

	def revise_plan(self, session_id: str, issues: list = None) -> dict:
		require_text(session_id=session_id)
		return {'status': 'success', 'plan': self.manager.revise_plan(session_id, issues=list(issues or []))}

	def abandon_plan(self, session_id: str) -> dict:
		require_text(session_id=session_id)
		return {'status': 'success', 'plan': self.manager.abandon_plan(session_id)}

	def supervisor_log(self, session_id: str = '') -> dict:
		entries = self.manager.list_supervisor_log(session_id or None)
		return {'status': 'success', 'count': len(entries), 'entries': entries}

	def resume_session(self, session_id: str) -> dict:
		require_text(session_id=session_id)
		rec = self.manager.resume(session_id)
		return {'status': 'success', 'session_id': session_id, 'state': rec.get('state')}

	def list_sessions(self, project_id: str = '') -> dict:
		sessions = self.manager.list_sessions(project_id or None)
		return {'status': 'success', 'count': len(sessions), 'sessions': sessions,
		        'tmux_available': self.manager.available()}

	def rank_sessions(self, project_id: str = '') -> dict:
		"""Goal-score sessions: waiting-on-you first, then longest-running.
	
		Scoring: waiting states 100, blocked 90, running 60 (+age up to +30),
		idle 20, other 40; +10 if autopilot is on. Sorts descending."""
		sessions = self.manager.list_sessions(project_id or None)
		import time as _time

		now = _time.time()
	
		def _score(s: dict) -> float:
			state = str(s.get('state') or '').lower()
			base = {'waiting': 100, 'waiting_user': 100, 'awaiting_input': 100, 'blocked': 90, 'running': 60, 'idle': 20}.get(state, 40)
			try:
				age_min = max(0.0, (now - float(s.get('updated_at') or s.get('created_at') or now)) / 60)
			except Exception:
				age_min = 0.0
			return round(base + min(30.0, age_min * 0.1) + (10 if s.get('autopilot') else 0), 1)

		ranked = sorted(sessions, key=lambda s: -_score(s))
		return {'status': 'success', 'count': len(ranked),
		        'sessions': [{**s, 'goal_score': _score(s)} for s in ranked]}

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


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'agent_terminal': {'description': 'Manage coding-agent terminal sessions (tmux): spawn shell/Claude/Codex/OpenCode '
	                'sessions — optionally in a fresh git worktree — prompt them, tail output, '
	                'interrupt, resume and kill them.',
	 'method': 'spawn_session',
	 'params': [{'name': 'label',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Session label'},
	            {'name': 'kind',
	             'type': 'str',
	             'required': False,
	             'default': 'shell',
	             'description': 'shell | zsh | bash | claude | codex | opencode | kimi | pi | qwen | '
	                            'gemini | copilot | crush | aider | goose | custom command'},
	            {'name': 'command',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Custom command override (shlex-parsed)'},
	            {'name': 'cwd',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Working directory (defaults to home)'},
	            {'name': 'worktree',
	             'type': 'bool',
	             'required': False,
	             'default': False,
	             'description': 'Create a dedicated git worktree + branch for this session'},
	            {'name': 'branch', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'project_id',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Optional Thuon project to tag the session with'},
	            {'name': 'auto_continue',
	             'type': 'bool',
	             'required': False,
	             'default': False,
	             'description': 'Autopilot: send the continue text when a coder session sits idle'},
	            {'name': 'auto_continue_text',
	             'type': 'str',
	             'required': False,
	             'default': 'continue',
	             'description': 'Text sent by auto-continue'},
	            {'name': 'auto_resume_goal',
	             'type': 'bool',
	             'required': False,
	             'default': True,
	             'description': 'Autopilot: enter /goal resume when a goal shows paused'},
	            {'name': 'idle_seconds',
	             'type': 'int',
	             'required': False,
	             'default': 20,
	             'description': 'Seconds of no output before auto-continue fires'},
	            {'name': 'auto_resume_dead',
	             'type': 'bool',
	             'required': False,
	             'default': False,
	             'description': 'Watchdog: automatically resume if the pane dies unexpectedly'},
	            {'name': 'initial_prompt',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Prompt sent to the new session a few seconds after spawn'},
	            {'name': 'template_id',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Launch template ID to spawn from (overrides win)'},
	            {'name': 'supervisor_enabled',
	             'type': 'bool',
	             'required': False,
	             'default': False,
	             'description': 'AI supervisor: when the agent pauses for a decision, a model reads '
	                            'the pane and submits a confident safe answer'},
	            {'name': 'supervisor_threshold',
	             'type': 'float',
	             'required': False,
	             'default': 0.75,
	             'description': 'Minimum supervisor confidence (0-1) before it may act; below that it '
	                            'escalates to the human'},
	            {'name': 'supervisor_dry_run', 'type': 'bool', 'required': False, 'default': False},
	            {'name': 'supervisor_model', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'plan_first', 'type': 'bool', 'required': False, 'default': False},
	            {'name': 'supervisor_proactive', 'type': 'bool', 'required': False, 'default': True},
	            {'name': 'spec_first', 'type': 'bool', 'required': False, 'default': False}],
	 'deps': ['ai_engine', 'search_engine'],
	 'module': 'capabilities.agent_terminal',
	 'class': 'AgentTerminal',
	 'category': 'dev',
	 'builder': True,
	 'effects': 'irreversible'},
}
