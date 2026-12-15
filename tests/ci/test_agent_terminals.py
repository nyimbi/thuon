# tests/ci/test_agent_terminals.py
"""Agent terminal manager: fake-runner unit tests + live tmux integration."""

import os
import shutil
import sys
import time
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))

from core.agent_terminal import AgentTerminalManager


class _FakeRunner:
	def __init__(self):
		self.calls = []
		self.sessions: dict[str, list[str]] = {}
		self.pane_text = 'hello from fake pane\nsecond line\n'

	def run(self, args, timeout=30):
		self.calls.append(list(args))
		if args[0] == 'git':
			return 0, '', ''
		if args[0] != 'tmux':
			return 0, '', ''
		rest = args[args.index('-L') + 2:] if '-L' in args else args[1:]
		cmd = rest[0] if rest else ''
		if cmd == '-V':
			return 0, 'tmux 3.8a', ''
		if cmd == 'new-session':
			name = rest[rest.index('-s') + 1]
			self.sessions[name] = rest
			return 0, '', ''
		if cmd == 'list-sessions':
			return 0, '\n'.join(self.sessions), ''
		if cmd == 'capture-pane':
			name = rest[rest.index('-t') + 1]
			if name in self.sessions:
				return 0, self.pane_text, ''
			return 1, '', 'no session'
		if cmd == 'kill-session':
			name = rest[rest.index('-t') + 1]
			self.sessions.pop(name, None)
			return 0, '', ''
		return 0, '', ''


class TestManagerWithFakeTmux:
	def test_spawn_prompt_capture_kill(self, tmp_path):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner, worktrees_root=tmp_path / 'wt')
		rec = mgr.create_session(label='Shellie', kind='shell', cwd=str(tmp_path), cols=100, rows=30)
		assert rec['state'] == 'running'
		spawn = next(c for c in runner.calls if 'new-session' in c)
		assert '-L' in spawn and 'thoun-agents' in spawn
		assert '-x' in spawn and '100' in spawn
		out = mgr.prompt(rec['id'], 'echo hi')
		assert 'hello from fake pane' in out['scrollback']
		killed = mgr.kill_session(rec['id'])
		assert killed['state'] == 'killed'
		assert runner.sessions == {}

	def test_worktree_session_records_branch_and_path(self, tmp_path):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner, worktrees_root=tmp_path / 'wt')
		rec = mgr.create_session(label='WT', kind='claude', cwd=str(tmp_path), worktree=True, branch='feat/x')
		assert rec['branch'] == 'feat/x'
		assert rec['worktree_path'].endswith(rec['id'])
		git_calls = [c for c in runner.calls if c[0] == 'git']
		assert git_calls and 'worktree' in git_calls[0]

	def test_claude_resume_command_recorded(self, tmp_path):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='claude', cwd=str(tmp_path), harness_session_id='sess-123')
		assert rec['resume_command'] == ['claude', '--resume', 'sess-123']
		mgr.kill_session(rec['id'])
		resumed = mgr.resume(rec['id'])
		assert resumed['state'] == 'running'
		assert any('claude' in ' '.join(c) and '--resume' in ' '.join(c) for c in runner.calls)

	def test_events_drive_state(self, tmp_path):
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=_FakeRunner())
		rec = mgr.create_session(kind='shell', cwd=str(tmp_path))
		assert mgr.record_event(rec['id'], 'permission_request')['state'] == 'waiting'
		assert mgr.record_event(rec['id'], 'stop')['state'] == 'idle'

	def test_zsh_bash_shell_presets(self, tmp_path):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		kinds = {h['kind'] for h in mgr.available_harnesses()}
		assert {'shell', 'zsh', 'bash'} <= kinds
		for kind in ('zsh', 'bash'):
			rec = mgr.create_session(kind=kind, cwd=str(tmp_path))
			assert rec['command'] == [kind]
			spawn = [c for c in runner.calls if 'new-session' in c][-1]
			assert any(kind in arg for arg in spawn)

	def test_kimi_preset_and_harness_listing(self, tmp_path):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		kinds = {h['kind']: h for h in mgr.available_harnesses()}
		assert kinds['kimi']['command'] == 'kimi'
		rec = mgr.create_session(kind='kimi', cwd=str(tmp_path))
		spawn = next(c for c in runner.calls if 'new-session' in c)
		assert any('kimi' in arg for arg in spawn)
		assert rec['command'] == ['kimi']

	def test_pipe_logging_started_and_readable(self, tmp_path):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='shell', cwd=str(tmp_path))
		assert rec['log_path'].endswith('.log')
		assert any('pipe-pane' in c for c in runner.calls)
		from pathlib import Path
		Path(rec['log_path']).write_text('logged output line\n')
		assert mgr.log_text(rec['id']) == 'logged output line\n'

	def test_settings_persist(self, tmp_path):
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=_FakeRunner())
		rec = mgr.create_session(kind='claude', cwd=str(tmp_path))
		updated = mgr.update_settings(rec['id'], auto_continue=True, auto_continue_text='keep going',
		                              auto_resume_goal=False, idle_seconds=45)
		assert updated['auto_continue'] == 1
		assert updated['auto_continue_text'] == 'keep going'
		assert updated['auto_resume_goal'] == 0
		assert updated['idle_seconds'] == 45


class TestWatcher:
	def test_goal_paused_auto_resumes_once(self, tmp_path):
		runner = _FakeRunner()
		runner.pane_text = 'work done\n⏸ Goal paused. Run /goal resume to continue when ready.\n❯ \n'
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='claude', cwd=str(tmp_path))
		actions = mgr.poll_once()
		assert {'session_id': rec['id'], 'action': 'goal_resume'} in actions
		sent = ' '.join(' '.join(c) for c in runner.calls if 'send-keys' in c)
		assert '/goal resume' in sent
		# Same still-visible paused text must not spam another resume.
		actions2 = mgr.poll_once()
		assert 'goal_resume' not in [a['action'] for a in actions2]

	def test_waiting_detected_then_cleared_on_new_output(self, tmp_path):
		runner = _FakeRunner()
		runner.pane_text = 'About to edit files.\nDo you want to proceed? [y/n]\n'
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='claude', cwd=str(tmp_path))
		actions = mgr.poll_once()
		assert 'waiting_detected' in [a['action'] for a in actions]
		assert mgr.get_session(rec['id'])['state'] == 'waiting'
		assert mgr.capture(rec['id'])['needs_attention'] is True
		# No re-notify while the same prompt is still up.
		assert 'waiting_detected' not in [a['action'] for a in mgr.poll_once()]
		# User answered; fresh output with the prompt gone clears waiting.
		runner.pane_text = 'proceeding...\nrunning tests\nall passing\n❯ \n'
		mgr.poll_once()
		assert mgr.get_session(rec['id'])['state'] == 'running'

	def test_goal_detected_above_blank_padding(self, tmp_path):
		# capture-pane pads a 36-row pane with trailing blanks; the paused
		# line sits well above the last 25 raw lines.
		runner = _FakeRunner()
		runner.pane_text = 'Goal paused. Run /goal resume to continue.\n' + ('\n' * 40)
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='opencode', cwd=str(tmp_path))
		assert 'goal_resume' in [a['action'] for a in mgr.poll_once()]

	def test_goal_paused_without_auto_resume_alerts_instead(self, tmp_path):
		runner = _FakeRunner()
		runner.pane_text = 'Goal paused — run /goal resume when ready.\n'
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='opencode', cwd=str(tmp_path), auto_resume_goal=False)
		actions = mgr.poll_once()
		assert 'goal_paused' in [a['action'] for a in actions]
		assert mgr.get_session(rec['id'])['state'] == 'waiting'
		sent = ' '.join(' '.join(c) for c in runner.calls if 'send-keys' in c)
		assert '/goal resume' not in sent

	def test_auto_continue_fires_for_idle_coder_not_shell(self, tmp_path):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='claude', cwd=str(tmp_path), auto_continue=True,
		                         auto_continue_text='keep going', idle_seconds=0)
		actions = mgr.poll_once()
		assert 'auto_continue' in [a['action'] for a in actions]
		sent = ' '.join(' '.join(c) for c in runner.calls if 'send-keys' in c)
		assert 'keep going' in sent

		runner2 = _FakeRunner()
		mgr2 = AgentTerminalManager(tmp_path / 'db2.sqlite', runner=runner2)
		mgr2.create_session(kind='shell', cwd=str(tmp_path), auto_continue=True, idle_seconds=0)
		assert 'auto_continue' not in [a['action'] for a in mgr2.poll_once()]


class TestTemplatesRulesFollowups:
	def test_template_crud_and_default(self, tmp_path):
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=_FakeRunner())
		tpl = mgr.create_template('Claude work', {'kind': 'claude', 'cwd': str(tmp_path), 'auto_continue': True},
		                          project_id='p1', is_default=True)
		assert tpl['payload']['kind'] == 'claude'
		assert mgr.list_templates('p1')[0]['is_default'] == 1
		rec = mgr.create_from_template(tpl['id'], {'label': 'from tpl'})
		assert rec['kind'] == 'claude' and rec['label'] == 'from tpl'
		assert mgr.delete_template(tpl['id'])

	def test_rule_sends_text_once_per_cooldown(self, tmp_path):
		runner = _FakeRunner()
		runner.pane_text = 'Proceed? [y/n]\n'
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='claude', cwd=str(tmp_path))
		mgr.create_rule(r'\[y/n\]', action='send_text', action_text='y', scope_session_id=rec['id'])
		actions = mgr.poll_once()
		assert 'rule_send' in [a['action'] for a in actions]
		assert 'rule_send' not in [a['action'] for a in mgr.poll_once()]

	def test_followup_contains_and_spawn_on_done(self, tmp_path):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='claude', cwd=str(tmp_path))
		mgr.create_followup(rec['id'], 'when_contains', pattern='ready', text='go ahead')
		runner.pane_text = 'agent ready\n'
		assert 'followup_sent' in [a['action'] for a in mgr.poll_once()]

		tpl = mgr.create_template('next', {'kind': 'shell', 'cwd': str(tmp_path)})
		mgr.create_followup(rec['id'], 'when_done', action_kind='spawn', template_id=tpl['id'])
		runner.pane_text = 'All tests pass.\n'
		mgr.poll_once()
		mgr.poll_once()
		sessions = mgr.list_sessions()
		assert len(sessions) == 2
		assert {s['kind'] for s in sessions} == {'claude', 'shell'}

	def test_initial_prompt_followup(self, tmp_path):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='shell', cwd=str(tmp_path), initial_prompt='hello task')
		fus = mgr.list_followups(rec['id'])
		assert len(fus) == 1 and fus[0]['trigger'] == 'after_seconds' and fus[0]['text'] == 'hello task'


class TestWatcherStates:
	def test_done_and_error_detection(self, tmp_path):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='claude', cwd=str(tmp_path))
		runner.pane_text = 'All tests pass.\n'
		assert 'done_detected' in [a['action'] for a in mgr.poll_once()]
		assert mgr.get_session(rec['id'])['state'] == 'done'
		runner.pane_text = 'Traceback (most recent call last):\n  File "x.py", line 1\n'
		mgr.poll_once()  # changed output clears done -> running
		assert 'error_detected' in [a['action'] for a in mgr.poll_once()]
		assert mgr.get_session(rec['id'])['state'] == 'error'

	def test_stalled_after_silence(self, tmp_path):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='claude', cwd=str(tmp_path), stalled_seconds=180)
		mgr.poll_once()
		text = mgr.capture(rec['id'])['scrollback']
		mgr._seen[rec['id']] = (str(hash(text)), time.time() - 200)
		assert 'stalled_detected' in [a['action'] for a in mgr.poll_once()]

	def test_looping_repeated_output(self, tmp_path):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='claude', cwd=str(tmp_path))
		runner.pane_text = 'a\n' * 10
		mgr.poll_once()
		runner.pane_text = 'same line\n' * 12
		assert 'looping_detected' in [a['action'] for a in mgr.poll_once()]

	def test_global_pause_blocks_goal_resume(self, tmp_path):
		runner = _FakeRunner()
		runner.pane_text = 'Goal paused. Run /goal resume to continue.\n'
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='claude', cwd=str(tmp_path))
		mgr.set_autopilot_paused(True)
		actions = mgr.poll_once()
		assert 'goal_resume' not in [a['action'] for a in actions]
		sent = ' '.join(' '.join(c) for c in runner.calls if 'send-keys' in c)
		assert '/goal resume' not in sent
		mgr.set_autopilot_paused(False)
		assert 'goal_resume' in [a['action'] for a in mgr.poll_once()]

	def test_watchdog_resumes_dead_pane(self, tmp_path):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='claude', cwd=str(tmp_path), auto_resume_dead=True)
		runner.sessions.pop(rec['tmux_name'], None)
		actions = mgr.poll_once()
		assert 'watchdog_resume' in [a['action'] for a in actions]
		assert rec['tmux_name'] in runner.sessions


class TestLifecycleExtras:
	def test_meta_pin_archive_trash_restore_purge(self, tmp_path):
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=_FakeRunner())
		rec = mgr.create_session(kind='shell', cwd=str(tmp_path))
		assert mgr.update_session_meta(rec['id'], label='Renamed', pinned=True)['label'] == 'Renamed'
		assert mgr.list_sessions()[0]['pinned'] == 1
		mgr.update_session_meta(rec['id'], archived=True)
		assert mgr.list_sessions() == []
		assert len(mgr.list_sessions(include_archived=True)) == 1
		mgr.update_session_meta(rec['id'], archived=False)
		assert mgr.delete_session(rec['id'])  # soft
		assert mgr.list_sessions() == []
		assert len(mgr.list_sessions(include_deleted=True)) == 1
		mgr.restore_session(rec['id'])
		assert len(mgr.list_sessions()) == 1
		assert mgr.delete_session(rec['id'], purge=True)
		assert mgr.get_session(rec['id']) is None

	def test_adopt_discover_export_doctor(self, tmp_path):
		runner = _FakeRunner()
		runner.sessions['my-claude'] = []
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		discovered = mgr.discover_tmux_sessions()
		assert discovered and discovered[0]['tmux_name'] == 'my-claude'
		rec = mgr.adopt_tmux_session('my-claude', label='Mine')
		assert rec['kind'] == 'adopted' and rec['socket_name'] == ''
		summary = mgr.share_summary(rec['id'])
		assert 'Mine' in summary
		import io, zipfile
		bundle = mgr.export_bundle(rec['id'])
		names = zipfile.ZipFile(io.BytesIO(bundle)).namelist()
		assert {'summary.md', 'metadata.json', 'events.json', 'scrollback.txt'} <= set(names)
		doc = mgr.doctor()
		assert doc['tmux_available'] and any(h['kind'] == 'kimi' for h in doc['harnesses'])
		assert mgr.reconcile()['doctor']['db_path']

	def test_classify_and_typed_and_clear(self, tmp_path):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='shell', cwd=str(tmp_path))
		cls = mgr.classify('Do you want to proceed? [y/n]\n')
		assert cls['waiting'] and cls['reason'] == 'waiting for a decision'
		assert mgr.classify('/goal resume\n')['goal'] == []  # bare echo filtered
		mgr.send_text(rec['id'], 'x')
		assert any('send-keys' in c and 'x' in c for c in runner.calls)
		mgr.clear_history(rec['id'])
		assert any('clear-history' in c for c in runner.calls)

	def test_cleanup_worktree_fake_git(self, tmp_path):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner, worktrees_root=tmp_path / 'wt')
		rec = mgr.create_session(kind='shell', cwd=str(tmp_path), worktree=True, branch='feat/clean')
		out = mgr.cleanup_worktree(rec['id'])
		assert out['cleaned']
		assert mgr.get_session(rec['id'])['worktree_path'] == ''


class TestSupervisor:
	def _mgr(self, tmp_path, decision, pane='Proceed? [y/n]\n', **kw):
		runner = _FakeRunner()
		runner.pane_text = pane
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='claude', cwd=str(tmp_path), supervisor_enabled=True, **kw)
		calls = []
		def fn(context):
			calls.append(context)
			return decision
		mgr.supervisor_fn = fn
		return mgr, runner, rec, calls

	def test_confident_decision_submitted_once(self, tmp_path):
		mgr, runner, rec, calls = self._mgr(
			tmp_path, {'action': 'send_text', 'text': 'y', 'confidence': 0.92, 'reason': 'routine permission'})
		actions = mgr.poll_once()
		assert 'supervisor_sent' in [a['action'] for a in actions]
		sent = ' '.join(' '.join(c) for c in runner.calls if 'send-keys' in c)
		assert 'y' in sent
		evs = [e['type'] for e in mgr.get_session(rec['id'])['events']]
		assert 'supervisor_decision' in evs and 'supervisor_sent' in evs
		assert mgr.get_session(rec['id'])['state'] == 'running'
		mgr.poll_once()
		assert len(calls) == 1  # same paused text is not re-decided

	def test_low_confidence_escalates_without_sending(self, tmp_path):
		mgr, runner, rec, calls = self._mgr(
			tmp_path, {'action': 'send_text', 'text': 'y', 'confidence': 0.3, 'reason': 'unsure'})
		actions = mgr.poll_once()
		assert 'supervisor_sent' not in [a['action'] for a in actions]
		assert 'waiting_detected' in [a['action'] for a in actions]
		assert mgr.get_session(rec['id'])['state'] == 'waiting'
		assert not any('send-keys' in c for c in runner.calls)

	def test_destructive_action_blocked(self, tmp_path):
		mgr, runner, rec, calls = self._mgr(
			tmp_path, {'action': 'send_text', 'text': 'rm -rf /', 'confidence': 0.99, 'reason': 'bad'})
		actions = mgr.poll_once()
		assert 'supervisor_sent' not in [a['action'] for a in actions]
		assert mgr.get_session(rec['id'])['state'] == 'waiting'
		assert not any('rm -rf' in ' '.join(c) for c in runner.calls)

	def test_dry_run_suggests_only(self, tmp_path):
		mgr, runner, rec, calls = self._mgr(
			tmp_path, {'action': 'send_text', 'text': 'y', 'confidence': 0.95, 'reason': 'ok'},
			supervisor_dry_run=True)
		actions = mgr.poll_once()
		assert 'supervisor_dry_run' in [a['action'] for a in actions]
		assert not any('send-keys' in c for c in runner.calls)
		evs = [e['type'] for e in mgr.get_session(rec['id'])['events']]
		assert 'supervisor_suggestion' in evs
		assert mgr.get_session(rec['id'])['state'] == 'waiting'

	def test_global_pause_blocks_supervisor(self, tmp_path):
		mgr, runner, rec, calls = self._mgr(
			tmp_path, {'action': 'send_text', 'text': 'y', 'confidence': 0.99, 'reason': 'ok'})
		mgr.set_autopilot_paused(True)
		mgr.poll_once()
		assert calls == []

	def test_send_key_decision(self, tmp_path):
		mgr, runner, rec, calls = self._mgr(
			tmp_path, {'action': 'send_key', 'key': 'Down', 'confidence': 0.9, 'reason': 'choose second option'})
		assert 'supervisor_sent' in [a['action'] for a in mgr.poll_once()]
		assert any('Down' in c for c in runner.calls if 'send-keys' in c)

	def test_decide_parses_noisy_llm_json(self, tmp_path):
		mgr, runner, rec, calls = self._mgr(tmp_path, {})
		mgr.supervisor_fn = None
		rec = mgr.update_settings(rec['id'], supervisor_model='fake-model')
		class _FakeLLM:
			model_name = 'fake-model'
			def generate_text(self, prompt):
				if 'adversarial critic' in prompt:
					return '{"verdict":"ok","reason":"routine proceed"}'
				return 'Sure! {"action":"send_text","text":"proceed","confidence":0.9,"reason":"looks safe"} hope that helps'
		mgr._supervisor_llm = _FakeLLM()
		mgr._supervisor_llm_model = 'fake-model'
		decision = mgr._decide_supervisor(rec, ['Do you want to proceed?'])
		assert decision['action'] == 'send_text' and decision['text'] == 'proceed'
		assert decision['confidence'] == 0.9


class TestListChoices:
	CURSOR_PANE = 'Do you want to proceed?\n❯ 1. Yes, proceed\n  2. No, stop\n  3. Ask me later\n'
	NUMBERED_PANE = 'Choose a model [y/n]?\n1. fast\n2. thorough\n'
	CHECK_PANE = 'Select features:\n❯ ☑ alpha\n  ☐ beta\n  ☑ gamma\n'

	def _keys(self, runner):
		return [tok for c in runner.calls if 'send-keys' in c for tok in c
		        if tok in ('Down', 'Up', 'Space', 'Enter', 'BSpace')]

	def test_parse_kinds(self, tmp_path):
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=_FakeRunner())
		cursor = mgr.parse_options(self.CURSOR_PANE.splitlines())
		assert cursor['kind'] == 'cursor' and cursor['options'][0]['highlighted']
		assert [o['label'] for o in cursor['options']] == ['Yes, proceed', 'No, stop', 'Ask me later']
		numbered = mgr.parse_options(self.NUMBERED_PANE.splitlines())
		assert numbered['kind'] == 'numbered' and numbered['options'][1]['number'] == 2
		check = mgr.parse_options(self.CHECK_PANE.splitlines())
		assert check['kind'] == 'checkbox' and check['multiple'] is True
		assert [o['checked'] for o in check['options']] == [True, False, True]
		# Numbered prose that is not a trailing choice is not a menu.
		prose = mgr.parse_options(['Summary:', '1. did a thing', '2. did another', 'and that is all.'])
		assert prose['options'] == []
		cls = mgr.classify(self.CURSOR_PANE)
		assert cls['choice_kind'] == 'cursor' and len(cls['options']) == 3

	def test_apply_numbered_sends_number(self, tmp_path):
		runner = _FakeRunner()
		runner.pane_text = self.NUMBERED_PANE
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='shell', cwd=str(tmp_path))
		mgr.apply_selection(rec['id'], [1])
		sent = ' '.join(' '.join(c) for c in runner.calls if 'send-keys' in c)
		assert "'2'" in sent or ' 2' in sent
		assert 'Enter' in self._keys(runner)

	def test_apply_cursor_moves_and_confirms(self, tmp_path):
		runner = _FakeRunner()
		runner.pane_text = self.CURSOR_PANE
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='shell', cwd=str(tmp_path))
		mgr.apply_selection(rec['id'], [2])
		assert self._keys(runner) == ['Down', 'Down', 'Enter']

	def test_apply_checkbox_toggles_to_exact_set(self, tmp_path):
		runner = _FakeRunner()
		runner.pane_text = self.CHECK_PANE
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='shell', cwd=str(tmp_path))
		mgr.apply_selection(rec['id'], [1])  # only beta: untick alpha+gamma, tick beta
		assert self._keys(runner) == ['Space', 'Down', 'Space', 'Down', 'Space', 'Enter']

	def test_supervisor_selects_from_cursor_menu(self, tmp_path):
		runner = _FakeRunner()
		runner.pane_text = self.CURSOR_PANE
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='claude', cwd=str(tmp_path), supervisor_enabled=True)
		seen = {}
		def fn(context):
			seen.update(context)
			return {'action': 'select_options', 'option_indexes': [1], 'confidence': 0.9, 'reason': 'proceed is safe'}
		mgr.supervisor_fn = fn
		assert 'supervisor_sent' in [a['action'] for a in mgr.poll_once()]
		assert seen['choice_kind'] == 'cursor' and len(seen['options']) == 3
		assert self._keys(runner) == ['Down', 'Enter']
		log = mgr.list_supervisor_log(rec['id'])
		assert len(log) == 1 and log[0]['outcome'] == 'sent'
		assert log[0]['option_indexes'] == [1] and log[0]['choice_kind'] == 'cursor'
		assert log[0]['reason'] == 'proceed is safe' and log[0]['confidence'] == 0.9

	def test_supervisor_triggers_on_pure_list_choice(self, tmp_path):
		# No [y/n] or other waiting pattern — the trailing numbered menu
		# alone (agent blocked on read) must trigger the supervisor.
		runner = _FakeRunner()
		runner.pane_text = 'Choose a model:\n1. fast\n2. thorough\n'
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='shell', cwd=str(tmp_path), supervisor_enabled=True)
		mgr.supervisor_fn = lambda ctx: {'action': 'select_options', 'option_indexes': [1],
		                                 'confidence': 0.9, 'reason': 'thorough is safer'}
		assert 'supervisor_sent' in [a['action'] for a in mgr.poll_once()]
		sent = ' '.join(' '.join(c) for c in runner.calls if 'send-keys' in c)
		assert ' 2' in sent
		log = mgr.list_supervisor_log(rec['id'])
		assert log[0]['outcome'] == 'sent' and log[0]['choice_kind'] == 'numbered'

	def test_supervisor_out_of_range_index_escalates(self, tmp_path):
		runner = _FakeRunner()
		runner.pane_text = self.CURSOR_PANE
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='claude', cwd=str(tmp_path), supervisor_enabled=True)
		mgr.supervisor_fn = lambda ctx: {'action': 'select_options', 'option_indexes': [9],
		                                 'confidence': 0.99, 'reason': 'nope'}
		actions = mgr.poll_once()
		assert 'supervisor_sent' not in [a['action'] for a in actions]
		assert mgr.get_session(rec['id'])['state'] == 'waiting'
		assert mgr.list_supervisor_log(rec['id'])[0]['outcome'] == 'escalated'


class TestSupervisorLog:
	def test_sent_and_escalated_rows_persist(self, tmp_path):
		runner = _FakeRunner()
		runner.pane_text = 'Proceed? [y/n]\n'
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='claude', cwd=str(tmp_path), supervisor_enabled=True)
		mgr.supervisor_fn = lambda ctx: {'action': 'send_text', 'text': 'y', 'confidence': 0.95,
		                                 'reason': 'routine permission'}
		mgr.poll_once()
		log = mgr.list_supervisor_log(rec['id'])
		assert len(log) == 1
		assert log[0]['outcome'] == 'sent' and log[0]['action'] == 'send_text'
		assert log[0]['text'] == 'y' and log[0]['reason'] == 'routine permission'

	def test_dry_run_and_blocked_rows(self, tmp_path):
		runner = _FakeRunner()
		runner.pane_text = 'Proceed? [y/n]\n'
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='claude', cwd=str(tmp_path), supervisor_enabled=True,
		                         supervisor_dry_run=True)
		mgr.supervisor_fn = lambda ctx: {'action': 'send_text', 'text': 'y', 'confidence': 0.95, 'reason': 'ok'}
		mgr.poll_once()
		assert mgr.list_supervisor_log(rec['id'])[0]['outcome'] == 'dry_run'


class TestIntentAndProactive:
	def test_intent_crud(self, tmp_path):
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=_FakeRunner())
		rec = mgr.create_session(kind='shell', cwd=str(tmp_path))
		assert mgr.get_intent(rec['id']) is None
		saved = mgr.save_intent(rec['id'], {'goal': 'Ship it', 'autonomy': 'autonomous', 'constraints': 'no deploys',
		                                   'philosophy': 'Verification is a computation, not a manual step',
		                                   'customers': 'release operators'})
		assert saved['goal'] == 'Ship it' and saved['autonomy'] == 'autonomous'
		assert saved['philosophy'].startswith('Verification is a computation')
		assert saved['customers'] == 'release operators'
		assert mgr.get_intent(rec['id'])['constraints'] == 'no deploys'
		assert mgr.delete_intent(rec['id']) and mgr.get_intent(rec['id']) is None

	def test_interview_flow_extracts_intent(self, tmp_path):
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=_FakeRunner())
		rec = mgr.create_session(kind='shell', cwd=str(tmp_path))
		steps = [
			{'done': False, 'question': 'What does success look like?'},
			{'done': True, 'intent': {'goal': 'Fix checkout', 'deliverables': 'green tests',
			                          'success_criteria': 'suite passes', 'autonomy': 'standard'}},
		]
		mgr.interviewer_fn = lambda ctx: steps.pop(0)
		started = mgr.start_interview(rec['id'])
		assert started['question'] and started['turn'] == 0
		r1 = mgr.interview_answer(rec['id'], 'Fix the checkout flow')
		assert r1['done'] is False and r1['question'] == 'What does success look like?'
		r2 = mgr.interview_answer(rec['id'], 'All tests green')
		assert r2['done'] is True and r2['intent']['goal'] == 'Fix checkout'
		saved = mgr.get_intent(rec['id'])
		assert saved['deliverables'] == 'green tests'
		assert len(saved['transcript']) == 2

	def test_blank_screen_proactive_kickoff(self, tmp_path):
		runner = _FakeRunner()
		runner.pane_text = '➜  Thuon  \n'
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='shell', cwd=str(tmp_path), supervisor_enabled=True)
		mgr.save_intent(rec['id'], {'goal': 'Verify the build', 'autonomy': 'standard'})
		seen = {}
		def fn(context):
			seen.update(context)
			return {'action': 'send_text', 'text': 'Run the test suite and report',
			        'confidence': 0.9, 'reason': 'blank screen: start with tests'}
		mgr.supervisor_fn = fn
		mgr.poll_once()  # first sight: idle clock starts
		text = mgr.capture(rec['id'])['scrollback']
		mgr._seen[rec['id']] = (str(hash(text)), time.time() - 5)
		actions = mgr.poll_once()
		assert 'supervisor_sent' in [a['action'] for a in actions]
		assert seen['mode'] == 'blank'
		assert seen['intent']['goal'] == 'Verify the build'
		sent = ' '.join(' '.join(c) for c in runner.calls if 'send-keys' in c)
		assert 'Run the test suite' in sent
		log = mgr.list_supervisor_log(rec['id'])
		assert log and log[0]['outcome'] == 'sent'

	def test_idle_progress_after_prompt(self, tmp_path):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='claude', cwd=str(tmp_path), supervisor_enabled=True,
		                         idle_seconds=0)
		mgr.save_intent(rec['id'], {'goal': 'Ship feature X', 'autonomy': 'autonomous'})
		mgr.prompt(rec['id'], 'start work')  # no longer blank
		seen = {}
		def fn(context):
			seen.update(context)
			return {'action': 'send_text', 'text': 'Now write the tests', 'confidence': 0.9,
			        'reason': 'advance deliverable'}
		mgr.supervisor_fn = fn
		actions = mgr.poll_once()
		assert 'supervisor_sent' in [a['action'] for a in actions]
		assert seen['mode'] == 'idle_progress'

	def test_no_intent_or_cautious_blocks_proactive(self, tmp_path):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='shell', cwd=str(tmp_path), supervisor_enabled=True)
		calls = []
		mgr.supervisor_fn = lambda ctx: calls.append(ctx) or {'action': 'send_text', 'text': 'x', 'confidence': 0.99}
		mgr.poll_once()
		text = mgr.capture(rec['id'])['scrollback']
		mgr._seen[rec['id']] = (str(hash(text)), time.time() - 30)
		mgr.poll_once()
		assert calls == []  # no intent -> supervisor stays out of blank/idle
		mgr.save_intent(rec['id'], {'goal': 'G', 'autonomy': 'cautious'})
		mgr._seen[rec['id']] = (str(hash(text)), time.time() - 30)
		mgr._proactive_seen.pop(rec['id'], None)
		mgr.poll_once()
		assert calls == []  # cautious autonomy -> no proactive proposals


class TestPlanLoop:
	PLAN_V1 = '## Plan\nGoal restated.\nSteps:\n1. Do X (depends: none)\nRisks: low.\nPLAN_READY_FOR_REVIEW\n'
	PLAN_V2 = '## Plan\nGoal restated.\nSteps:\n1. Do X (depends: none); verify: run tests\nRisks: low, mitigated by tests.\nVerification: full suite.\nPLAN_READY_FOR_REVIEW\n'

	def _setup(self, tmp_path, decisions, **create_kw):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='shell', cwd=str(tmp_path), supervisor_enabled=True, **create_kw)
		mgr.save_intent(rec['id'], {'goal': 'Verify the build', 'deliverables': 'green tests'})
		ctxs = []
		def reviewer(ctx):
			ctxs.append(ctx)
			return decisions.pop(0)
		mgr.plan_reviewer_fn = reviewer
		return mgr, runner, rec, ctxs

	def test_request_plan_sends_prompt_and_writes_file(self, tmp_path):
		mgr, runner, rec, ctxs = self._setup(tmp_path, [])
		plan = mgr.request_plan(rec['id'])
		assert plan['status'] == 'drafting'
		sent = ' '.join(' '.join(c) for c in runner.calls if 'send-keys' in c)
		assert 'PLAN_READY_FOR_REVIEW' in sent and 'Verify the build' in sent
		files = list((tmp_path / 'docs' / 'plans').glob('*.md'))
		assert files and 'Verify the build' in files[0].read_text()

	def test_revise_then_ready_implements(self, tmp_path):
		mgr, runner, rec, ctxs = self._setup(tmp_path, [
			{'verdict': 'revise', 'score': 0.4, 'issues': ['Add verification per step'], 'summary': 'thin'},
			{'verdict': 'ready', 'score': 0.9, 'issues': [], 'summary': 'solid'},
		])
		mgr.request_plan(rec['id'])
		runner.pane_text = self.PLAN_V1
		mgr.poll_once()
		plan = mgr.get_plan(rec['id'])
		assert plan['status'] == 'drafting' and plan['rounds'] == 1
		sent = ' '.join(' '.join(c) for c in runner.calls if 'send-keys' in c)
		assert 'Add verification per step' in sent  # critique sent back to agent
		runner.pane_text = self.PLAN_V2
		mgr.poll_once()
		plan = mgr.get_plan(rec['id'])
		assert plan['status'] == 'implementing' and plan['rounds'] == 2
		assert len(plan['critiques']) == 2
		sent = ' '.join(' '.join(c) for c in runner.calls if 'send-keys' in c)
		assert 'Plan approved' in sent and 'Do X' in sent
		# Every iteration lives in docs/plans/: request, round files, final.
		names = sorted(p.name for p in (tmp_path / 'docs' / 'plans').glob('*.md'))
		assert any(n.endswith('-request.md') for n in names)
		assert any('-round-1.md' in n for n in names) and any('-round-2.md' in n for n in names)
		final = [p for p in (tmp_path / 'docs' / 'plans').glob('*.md')
		         if '-round-' not in p.name and '-request' not in p.name]
		assert final and 'Approved plan' in final[0].read_text()
		assert 'Add verification per step' in (tmp_path / 'docs' / 'plans').glob('*-round-1.md').__next__().read_text()
		assert plan['plan_path'] == str(final[0])
		log = mgr.list_supervisor_log(rec['id'])
		assert {e['action'] for e in log} >= {'plan_review', 'plan_implement'}

	def test_exhausted_rounds_need_human(self, tmp_path):
		mgr, runner, rec, ctxs = self._setup(tmp_path, [
			{'verdict': 'revise', 'score': 0.3, 'issues': ['still vague'], 'summary': 'thin'},
		], plan_max_rounds=1)
		mgr.request_plan(rec['id'])
		runner.pane_text = self.PLAN_V1
		mgr.poll_once()
		plan = mgr.get_plan(rec['id'])
		assert plan['status'] == 'needs_human'
		assert mgr.get_session(rec['id'])['state'] == 'waiting'
		sent = ' '.join(' '.join(c) for c in runner.calls if 'send-keys' in c)
		assert 'Plan approved' not in sent

	def test_ready_below_threshold_revises(self, tmp_path):
		mgr, runner, rec, ctxs = self._setup(tmp_path, [
			{'verdict': 'ready', 'score': 0.5, 'issues': [], 'summary': 'meh'},
		])
		mgr.request_plan(rec['id'])
		runner.pane_text = self.PLAN_V1
		mgr.poll_once()
		assert mgr.get_plan(rec['id'])['status'] == 'drafting'

	def test_manual_approve_implements(self, tmp_path):
		mgr, runner, rec, ctxs = self._setup(tmp_path, [])
		mgr.request_plan(rec['id'])
		mgr._save_plan(rec['id'], status='needs_human', current_plan='## Plan\n1. Step one')
		plan = mgr.approve_plan(rec['id'])
		assert plan['status'] == 'implementing'
		sent = ' '.join(' '.join(c) for c in runner.calls if 'send-keys' in c)
		assert 'Step one' in sent

	def test_plan_first_blank_requests_plan_not_implementation(self, tmp_path):
		runner = _FakeRunner()
		runner.pane_text = '➜ Thuon\n'
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='shell', cwd=str(tmp_path), supervisor_enabled=True,
		                         plan_first=True)
		mgr.save_intent(rec['id'], {'goal': 'Verify the build'})
		calls = []
		mgr.supervisor_fn = lambda ctx: calls.append(ctx) or {'action': 'send_text', 'text': 'x', 'confidence': 0.99}
		mgr.poll_once()
		text = mgr.capture(rec['id'])['scrollback']
		mgr._seen[rec['id']] = (str(hash(text)), time.time() - 5)
		mgr.poll_once()
		assert mgr.get_plan(rec['id'])['status'] == 'drafting'
		assert calls == []  # plan requested deterministically, no LLM decision needed
		sent = ' '.join(' '.join(c) for c in runner.calls if 'send-keys' in c)
		assert 'PLAN_READY_FOR_REVIEW' in sent


class TestSpecLoop:
	PRD_V1 = '## PRD\nProblem: checkout is broken.\nFR-1: The system shall echo hello.\nPRD_READY_FOR_REVIEW\n'
	PRD_V2 = ('## PRD\n'
	          '## Research foundation\nFirst-principles domain research: queued work waits on a single operator; constraints are time and attention.\n'
	          'Theoretical underpinnings: queueing theory of the theory of constraints bottlenecks throughput. Target customers: release operators at mid-size firms.\n'
	          '## Philosophy\nCategory-defining belief: verification is a computation, not a manual step. Axiom: every claim is checked.\n'
	          '## Competitive research\nCompetitors: Alpha ($10/mo, https://alpha.example.com) and Beta (https://beta.example.com). Gap: no cited verification.\n'
	          'Feature parity matrix: vs Alpha/Beta best-in-class leaders — every material feature marked Adopt/Exceed/Waive with rationale.\n'
	          '## Jobs to be done\nWhen a release is cut, the operator wants confidence it works (functional), calm (emotional), and auditability (social).\n'
	          '## Pain points\nPain point: manual checks are skipped under deadline. Root cause: no automation. Severity: high.\n'
	          '## TRIZ analysis\nContradiction: more checks slow releases; Ideal Final Result: checks verify themselves. Principle: feedback.\n'
	          '## Innovation\nNovel: self-verifying release gate. Differentiation: cited competitor gap.\n'
	          'Moat: proprietary verification-evidence corpus plus regulator partnerships; code alone cannot replicate the accumulated evidence.\n'
	          'Problem: checkout is broken.\nGoals: verify output. Non-goals: deploys.\n'
	          'FR-1: The system shall echo hello.\nNon-functional requirements: fast (<1s).\n'
	          'Acceptance criteria: stdout equals hello. Success criteria: suite green.\n'
	          'Open questions: none (TBD: none).\nPRD_READY_FOR_REVIEW\n')

	def _setup(self, tmp_path, decisions, **create_kw):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='shell', cwd=str(tmp_path), supervisor_enabled=True,
		                         spec_first=True, **create_kw)
		mgr.save_intent(rec['id'], {'goal': 'Verify the build'})
		mgr.competitive_research_fn = lambda rec_, intent, lvl: {
			'answer': 'Alpha lacks automated verification.', 'status': 'success',
			'sources': [{'title': 'Alpha', 'url': 'https://alpha.example.com'}]}
		mgr.domain_research_fn = lambda rec_, intent, lvl: {
			'answer': 'Workers verify releases manually; queueing constraints dominate.',
			'status': 'success', 'sources': [{'title': 'Domain paper', 'url': 'https://domain.example.com'}]}
		mgr.spec_reviewer_fn = lambda ctx: decisions.pop(0)
		mgr.plan_reviewer_fn = lambda ctx: {'verdict': 'ready', 'score': 0.95, 'issues': [], 'summary': 'ok'}
		return mgr, runner, rec

	def test_revise_then_ready_auto_develops_plan(self, tmp_path):
		mgr, runner, rec = self._setup(tmp_path, [
			{'verdict': 'revise', 'score': 0.4, 'issues': ['Add acceptance criteria'], 'summary': 'thin'},
			{'verdict': 'ready', 'score': 0.9, 'issues': [], 'summary': 'complete'},
		])
		mgr.request_spec(rec['id'])
		runner.pane_text = self.PRD_V1
		mgr.poll_once()
		spec = mgr.get_spec(rec['id'])
		assert spec['status'] == 'drafting' and spec['rounds'] == 1
		sent = ' '.join(' '.join(c) for c in runner.calls if 'send-keys' in c)
		assert 'Add acceptance criteria' in sent
		runner.pane_text = self.PRD_V2
		mgr.poll_once()
		spec = mgr.get_spec(rec['id'])
		assert spec['status'] == 'approved' and spec['rounds'] == 2
		plan = mgr.get_plan(rec['id'])
		assert plan and plan['status'] == 'drafting'  # plan auto-developed from PRD
		sent = ' '.join(' '.join(c) for c in runner.calls if 'send-keys' in c)
		assert 'Approved PRD' in sent and 'FR-1' in sent and 'produce a PLAN' in sent
		names = sorted(p.name for p in (tmp_path / 'docs' / 'specs').glob('*.md'))
		assert any(n.endswith('-prd-request.md') for n in names)
		assert any('-prd-round-1.md' in n for n in names) and any('-prd-round-2.md' in n for n in names)
		final = [p for p in (tmp_path / 'docs' / 'specs').glob('*-prd.md')]
		assert final and 'PRD (complete)' in final[0].read_text()
		assert (tmp_path / 'docs' / 'plans').exists()

	def test_missing_sections_gate_forces_revision(self, tmp_path):
		# Reviewer says ready at 0.95, but the PRD has no philosophy,
		# TRIZ, JTBD, pain points, or cited sources: the deterministic
		# completeness gate must force a revision.
		mgr, runner, rec = self._setup(tmp_path, [
			{'verdict': 'ready', 'score': 0.95, 'issues': [], 'summary': 'looks fine'},
		])
		mgr.request_spec(rec['id'])
		runner.pane_text = self.PRD_V1  # thin PRD: no mandatory sections
		mgr.poll_once()
		spec = mgr.get_spec(rec['id'])
		assert spec['status'] == 'drafting'  # revised, not approved
		issues = ' '.join(spec['critiques'][-1]['issues'])
		for needle in ('philosophy', 'TRIZ', 'jobs to be done', 'pain points', 'cited competitor',
		               'feature parity', 'moat', 'first-principles', 'theoretical', 'target customers'):
			assert needle.lower() in issues.lower(), needle
		assert mgr.get_plan(rec['id']) is None

	def test_request_spec_prompt_requires_new_sections(self, tmp_path):
		mgr, runner, rec = self._setup(tmp_path, [])
		mgr.request_spec(rec['id'])
		sent = ' '.join(' '.join(c) for c in runner.calls if 'send-keys' in c)
		for needle in ('philosophy', 'COMPETITIVE RESEARCH', 'Jobs to be done', 'Pain points', 'TRIZ', 'Innovation',
		               'FEATURE PARITY MATRIX', 'MOAT'):
			assert needle.lower() in sent.lower(), needle

	def test_fast_agent_response_still_reviews(self, tmp_path):
		# Agent answered before the request-time digest was taken: the
		# digest already matches the response, but the marker appears
		# twice (request echo + agent reply) and must still trigger.
		mgr, runner, rec = self._setup(tmp_path, [
			{'verdict': 'ready', 'score': 0.9, 'issues': [], 'summary': 'complete'},
		])
		mgr.request_spec(rec['id'])
		runner.pane_text = 'End with: PRD_READY_FOR_REVIEW\n' + self.PRD_V2
		text = mgr.capture(rec['id'])['scrollback']
		mgr._save_spec(rec['id'], last_digest=str(hash('\n'.join(mgr._plain_tail(text, 120)))))
		mgr.poll_once()
		assert mgr.get_spec(rec['id'])['status'] == 'approved'

	def test_plan_gated_until_prd_ready(self, tmp_path):
		mgr, runner, rec = self._setup(tmp_path, [])
		with pytest.raises(ValueError):
			mgr.request_plan(rec['id'])

	def test_spec_exhausted_needs_human(self, tmp_path):
		mgr, runner, rec = self._setup(tmp_path, [
			{'verdict': 'revise', 'score': 0.3, 'issues': ['still missing NFRs'], 'summary': 'thin'},
		], spec_max_rounds=1)
		mgr.request_spec(rec['id'])
		runner.pane_text = self.PRD_V1
		mgr.poll_once()
		assert mgr.get_spec(rec['id'])['status'] == 'needs_human'
		assert mgr.get_session(rec['id'])['state'] == 'waiting'
		assert mgr.get_plan(rec['id']) is None

	def test_spec_first_blank_requests_prd(self, tmp_path):
		runner = _FakeRunner()
		runner.pane_text = '➜ Thuon\n'
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='shell', cwd=str(tmp_path), supervisor_enabled=True,
		                         spec_first=True)
		mgr.save_intent(rec['id'], {'goal': 'Verify the build'})
		mgr.competitive_research_fn = lambda rec_, intent, lvl: {
			'answer': 'Alpha lacks automated verification.', 'status': 'success',
			'sources': [{'title': 'Alpha', 'url': 'https://alpha.example.com'}]}
		mgr.domain_research_fn = lambda rec_, intent, lvl: {
			'answer': 'Workers verify releases manually; queueing constraints dominate.',
			'status': 'success', 'sources': [{'title': 'Domain paper', 'url': 'https://domain.example.com'}]}
		calls = []
		mgr.supervisor_fn = lambda ctx: calls.append(ctx) or {'action': 'send_text', 'text': 'x', 'confidence': 0.99}
		mgr.poll_once()
		text = mgr.capture(rec['id'])['scrollback']
		mgr._seen[rec['id']] = (str(hash(text)), time.time() - 5)
		mgr.poll_once()
		assert mgr.get_spec(rec['id'])['status'] == 'drafting'
		assert calls == []
		sent = ' '.join(' '.join(c) for c in runner.calls if 'send-keys' in c)
		assert 'Write a PRD' in sent and 'PRD_READY_FOR_REVIEW' in sent


class TestCompetitiveResearch:
	def _mgr(self, tmp_path):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='shell', cwd=str(tmp_path), supervisor_enabled=True, spec_first=True)
		mgr.save_intent(rec['id'], {'goal': 'Verify releases', 'philosophy': 'Verification is computation'})
		calls = []
		def fn(rec_, intent, lvl):
			calls.append(lvl)
			return {'answer': 'Alpha lacks automated verification; Beta is manual.',
			        'status': 'success', 'elapsed_seconds': 1.5,
			        'sources': [{'title': 'Alpha', 'url': 'https://alpha.example.com'},
			                    {'title': 'Beta', 'url': 'https://beta.example.com'}]}
		mgr.competitive_research_fn = fn
		return mgr, runner, rec, calls

	def test_run_caches_and_writes_file(self, tmp_path):
		mgr, runner, rec, calls = self._mgr(tmp_path)
		out = mgr.run_competitive_research(rec['id'], level='shallow')
		assert out['level'] == 'shallow' and len(out['sources']) == 2
		assert 'Alpha lacks' in out['report']
		assert out['path'].startswith(str(tmp_path / 'docs' / 'specs'))
		assert 'Alpha lacks' in open(out['path']).read()
		again = mgr.run_competitive_research(rec['id'])
		assert again['report'] == out['report'] and calls == ['shallow']  # cached
		mgr.run_competitive_research(rec['id'], force=True)
		assert len(calls) == 2

	def test_request_spec_injects_research_into_prompt(self, tmp_path):
		mgr, runner, rec, calls = self._mgr(tmp_path)
		mgr.spec_reviewer_fn = lambda ctx: {'verdict': 'ready', 'score': 0.9, 'issues': [], 'summary': 'ok'}
		mgr.request_spec(rec['id'])
		sent = ' '.join(' '.join(c) for c in runner.calls if 'send-keys' in c)
		assert 'ALREADY CONDUCTED' in sent and 'Alpha lacks' in sent
		assert mgr.get_spec(rec['id'])['status'] == 'drafting'
		# Reviewer sees the research report in its context.
		seen = {}
		def reviewer(ctx):
			seen.update(ctx)
			return {'verdict': 'ready', 'score': 0.9, 'issues': [], 'summary': 'ok'}
		mgr.spec_reviewer_fn = reviewer
		runner.pane_text = TestSpecLoop.PRD_V2
		mgr.poll_once()
		assert 'Alpha lacks' in seen.get('competitive_research', '')


class TestDomainResearch:
	def test_run_domain_research_caches_and_writes_file(self, tmp_path):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='shell', cwd=str(tmp_path))
		mgr.save_intent(rec['id'], {'goal': 'Verify releases', 'customers': 'operators'})
		calls = []
		def fn(rec_, intent, lvl):
			calls.append(lvl)
			return {'answer': 'From first principles, verification is a queueing problem.',
			        'status': 'success',
			        'sources': [{'title': 'Queueing paper', 'url': 'https://domain.example.com/q'}]}
		mgr.domain_research_fn = fn
		out = mgr.run_domain_research(rec['id'], level='shallow')
		assert out['level'] == 'shallow' and len(out['sources']) == 1
		assert 'first principles' in out['report'].lower()
		assert out['path'].startswith(str(tmp_path / 'docs' / 'specs'))
		assert 'queueing' in open(out['path']).read()
		again = mgr.run_domain_research(rec['id'])
		assert again['report'] == out['report'] and calls == ['shallow']
		mgr.run_domain_research(rec['id'], force=True)
		assert len(calls) == 2

	def test_request_spec_runs_domain_before_competitive(self, tmp_path):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='shell', cwd=str(tmp_path), supervisor_enabled=True, spec_first=True)
		mgr.save_intent(rec['id'], {'goal': 'Verify releases', 'customers': 'operators'})
		order = []
		mgr.domain_research_fn = lambda r, i, l: (order.append('domain'),
			{'answer': 'Domain: queueing dominates.', 'status': 'success',
			 'sources': [{'title': 'D', 'url': 'https://domain.example.com'}]})[1]
		mgr.competitive_research_fn = lambda r, i, l: (order.append('competitive'),
			{'answer': 'Alpha lacks verification.', 'status': 'success',
			 'sources': [{'title': 'A', 'url': 'https://alpha.example.com'}]})[1]
		mgr.request_spec(rec['id'])
		assert order == ['domain', 'competitive']
		sent = ' '.join(' '.join(c) for c in runner.calls if 'send-keys' in c)
		assert 'Domain research ALREADY CONDUCTED' in sent
		assert 'queueing dominates' in sent
		assert mgr.get_domain_research(rec['id']) is not None

	def test_spec_review_context_includes_domain_research(self, tmp_path):
		runner = _FakeRunner()
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', runner=runner)
		rec = mgr.create_session(kind='shell', cwd=str(tmp_path), supervisor_enabled=True, spec_first=True)
		mgr.save_intent(rec['id'], {'goal': 'Verify releases'})
		mgr.domain_research_fn = lambda r, i, l: {'answer': 'Domain: queueing dominates.',
		                                          'status': 'success', 'sources': []}
		mgr.competitive_research_fn = lambda r, i, l: {'answer': 'Alpha lacks verification.',
		                                               'status': 'success', 'sources': []}
		seen = {}
		def reviewer(ctx):
			seen.update(ctx)
			return {'verdict': 'ready', 'score': 0.9, 'issues': [], 'summary': 'ok'}
		mgr.spec_reviewer_fn = reviewer
		mgr.request_spec(rec['id'])
		runner.pane_text = TestSpecLoop.PRD_V2
		mgr.poll_once()
		assert 'queueing dominates' in seen.get('domain_research', '')


class TestCapabilityWrapper:
	def test_wrapper_delegates(self, monkeypatch):
		from capabilities.agent_terminal import AgentTerminal
		calls = {}

		class _FakeMgr:
			def create_session(self, **kw):
				calls['create'] = kw
				return {'id': 'at-1', 'label': kw.get('label'), 'kind': kw.get('kind'), 'state': 'running'}

			def list_sessions(self, project_id=None):
				return []

			def available(self):
				return True

		monkeypatch.setattr('capabilities.agent_terminal.get_agent_terminal_manager', lambda: _FakeMgr())
		out = AgentTerminal().spawn_session(label='L', kind='claude', worktree='true')
		assert out['status'] == 'success'
		assert calls['create']['worktree'] is True


_HAS_TMUX = shutil.which('tmux') is not None


def _create_test_app():
	with patch('interfaces.web_app.OllamaModel', return_value=MagicMock(generate_text=lambda *a, **k: '{}')), \
	     patch('interfaces.web_app.DuckDuckGoSearch', return_value=MagicMock(search=lambda *a, **k: [])), \
	     patch('interfaces.web_app.DatabaseHandler'), \
	     patch('interfaces.web_app.KnowledgeGraphManager'), \
	     patch('interfaces.web_app.RAGEngine'), \
	     patch('interfaces.web_app.TemplateManager'):
		from interfaces.web_app import create_app
		app = create_app()
		app.config['TESTING'] = True
		return app


import pytest  # noqa: E402


@pytest.mark.skipif(not _HAS_TMUX, reason='tmux not available')
class TestLiveTmux:
	def test_spawn_prompt_capture_kill(self, tmp_path):
		mgr = AgentTerminalManager(tmp_path / 'db.sqlite', worktrees_root=tmp_path / 'wt')
		if not mgr.available():
			pytest.skip('tmux runner unavailable')
		rec = mgr.create_session(label='Live', kind='shell', cwd=str(tmp_path))
		try:
			mgr.prompt(rec['id'], 'echo hello-thuon-term')
			deadline = time.time() + 8
			text = ''
			while time.time() < deadline:
				text = mgr.capture(rec['id'])['scrollback']
				if 'hello-thuon-term' in text:
					break
				time.sleep(0.4)
			assert 'hello-thuon-term' in text
		finally:
			mgr.kill_session(rec['id'])
			mgr.delete_session(rec['id'])

	def test_endpoint_roundtrip(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		created = client.post('/api/agent-terminals', json={'label': 'EP', 'kind': 'shell', 'cwd': str(tmp_path)})
		assert created.status_code == 201, created.get_data(as_text=True)
		sid = created.get_json()['id']
		try:
			client.post(f'/api/agent-terminals/{sid}/prompt', json={'text': 'echo marker-42'})
			deadline = time.time() + 8
			text = ''
			while time.time() < deadline:
				text = client.get(f'/api/agent-terminals/{sid}').get_json().get('scrollback', '')
				if 'marker-42' in text:
					break
				time.sleep(0.4)
			assert 'marker-42' in text
		finally:
			client.post(f'/api/agent-terminals/{sid}/kill', json={})
			client.post(f'/api/agent-terminals/{sid}/delete', json={})

	def test_autopilot_settings_and_log_endpoints(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		created = client.post('/api/agent-terminals', json={
			'label': 'AP', 'kind': 'shell', 'cwd': str(tmp_path), 'auto_continue': True, 'idle_seconds': 7})
		assert created.status_code == 201, created.get_data(as_text=True)
		body = created.get_json()
		sid = body['id']
		assert body['auto_continue'] == 1 and body['idle_seconds'] == 7
		assert body['log_path']
		try:
			updated = client.post(f'/api/agent-terminals/{sid}/settings', json={
				'auto_continue': False, 'auto_resume_goal': False, 'idle_seconds': 33,
				'auto_continue_text': 'go on'})
			assert updated.status_code == 200, updated.get_data(as_text=True)
			upd = updated.get_json()
			assert upd['auto_continue'] == 0 and upd['auto_resume_goal'] == 0
			assert upd['idle_seconds'] == 33 and upd['auto_continue_text'] == 'go on'
			client.post(f'/api/agent-terminals/{sid}/prompt', json={'text': 'echo autopilot-log-marker'})
			deadline = time.time() + 8
			log_text = ''
			while time.time() < deadline:
				log_text = client.get(f'/api/agent-terminals/{sid}/log').get_data(as_text=True)
				if 'autopilot-log-marker' in log_text:
					break
				time.sleep(0.4)
			assert 'autopilot-log-marker' in log_text
		finally:
			client.post(f'/api/agent-terminals/{sid}/kill', json={})
			client.post(f'/api/agent-terminals/{sid}/delete', json={})


class TestTerminalsPage:
	def test_page_and_sidebar(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		html = client.get('/terminals').get_data(as_text=True)
		for marker in ('id="termScreen"', 'id="termPrompt"', 'id="nfCreate"', 'terminals'):
			assert marker in html, marker
		home = client.get('/').get_data(as_text=True)
		assert 'href="/terminals"' in home

	def test_ansi_renderer_and_folder_picker_present(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		html = _create_test_app().test_client().get('/terminals').get_data(as_text=True)
		assert 'ansiToHtml' in html
		assert 'id="nfCwdMenu"' in html
		assert '/api/fs/list-dir' in html
		assert 'data-capability' in html  # sidebar drag sources still present
		# Autopilot UI: kimi preset, red waiting border, settings + log controls.
		assert 'value="kimi"' in html
		assert 'Kimi' in html
		assert 'value="zsh"' in html and 'value="bash"' in html
		assert '.term-screen.waiting' in html
		assert 'id="termAlert"' in html
		assert 'id="apSave"' in html
		assert 'id="apContinue"' in html
		assert 'id="apGoal"' in html
		assert 'id="termLog"' in html
		assert '/settings' in html
		assert '/log' in html
		# Mission-control affordances
		for marker in ('id="apPauseAll"', 'id="termSearch"', 'id="termKeybar"', 'id="compareTray"',
		               'id="panelRules"', 'id="panelMaint"', 'id="doctorBtn"', 'id="tplSave"',
		               'id="termInspector"', 'id="directToggle"', 'nf-matrix', 'data-quick',
		               'id="termShowTrash"', 'id="termMobileSelect"', 'id="pathMenu"',
		               'id="snippetToggle"', 'id="snippetMenu"', 'data-snippet',
		               'id="apSupervisor"', 'id="apSupThreshold"', 'id="apSupDry"', 'id="nfSupervisor"',
		               'id="supervisorLogList"', 'id="termOptionChips"', '_renderOptionChips', 'loadSupervisorLog',
		               'id="panelIntent"', 'id="ivStart"', 'id="inGoal"', 'id="apProactive"', 'loadIntent',
		               'id="panelPlan"', 'id="planRequest"', 'id="planApprove"', 'id="apPlanFirst"', 'loadPlan',
		               'id="panelSpec"', 'id="specRequest"', 'id="specApprove"', 'id="apSpecFirst"', 'loadSpec',
		               'id="inPhilosophy"', 'id="domainResearchBtn"', 'id="inCustomers"', 'id="apDomainLevel"'):
			assert marker in html, marker

	def test_templates_rules_doctor_export_endpoints(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		tpl = client.post('/api/agent-terminals/templates', json={
			'name': 'EP tpl', 'project_id': 'p1', 'payload': {'kind': 'shell', 'cwd': str(tmp_path)}})
		assert tpl.status_code == 201, tpl.get_data(as_text=True)
		assert client.get('/api/agent-terminals/templates').get_json()['templates']
		rule = client.post('/api/agent-terminals/rules', json={'pattern': 'ready', 'action': 'notify'})
		assert rule.status_code == 201
		doc = client.get('/api/agent-terminals/doctor').get_json()
		assert any(h['kind'] == 'kimi' for h in doc['harnesses'])
		paused = client.post('/api/agent-terminals/autopilot-pause', json={'paused': True}).get_json()
		assert paused['autopilot_paused'] is True
		client.post('/api/agent-terminals/autopilot-pause', json={'paused': False})
		created = client.post('/api/agent-terminals', json={'label': 'EP2', 'kind': 'shell', 'cwd': str(tmp_path)})
		sid = created.get_json()['id']
		try:
			meta = client.post(f'/api/agent-terminals/{sid}/meta', json={'pinned': True, 'label': 'Pinned EP'})
			assert meta.get_json()['pinned'] == 1 and meta.get_json()['label'] == 'Pinned EP'
			gs = client.get(f'/api/agent-terminals/{sid}/git-status').get_json()
			assert 'branch' in gs and 'dirty' in gs
			summary = client.get(f'/api/agent-terminals/{sid}/summary')
			assert 'Pinned EP' in summary.get_data(as_text=True)
			bundle = client.get(f'/api/agent-terminals/{sid}/export.zip')
			assert bundle.status_code == 200 and bundle.get_data()[:2] == b'PK'
			fu = client.post(f'/api/agent-terminals/{sid}/followups', json={
				'trigger': 'when_contains', 'pattern': 'never-matches-xyz', 'text': 'later'})
			assert fu.status_code == 201
			assert client.get(f'/api/agent-terminals/{sid}/followups').get_json()['followups']
		finally:
			client.post(f'/api/agent-terminals/{sid}/kill', json={})
			client.post(f'/api/agent-terminals/{sid}/delete', json={'purge': True})

	def test_plan_endpoints_and_docs_plans_files(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		created = client.post('/api/agent-terminals', json={'label': 'Plan EP', 'kind': 'shell', 'cwd': str(tmp_path)})
		sid = created.get_json()['id']
		try:
			assert client.post(f'/api/agent-terminals/{sid}/plan/request', json={}).status_code == 400  # no intent yet
			client.post(f'/api/agent-terminals/{sid}/intent', json={'goal': 'Verify the build'})
			req = client.post(f'/api/agent-terminals/{sid}/plan/request', json={})
			assert req.status_code == 201 and req.get_json()['status'] == 'drafting'
			plan = client.get(f'/api/agent-terminals/{sid}/plan').get_json()['plan']
			assert plan['plan_path'].startswith(str(tmp_path / 'docs' / 'plans'))
			assert (tmp_path / 'docs' / 'plans').exists()
			assert list((tmp_path / 'docs' / 'plans').glob('*.md'))
		finally:
			client.post(f'/api/agent-terminals/{sid}/kill', json={})
			client.post(f'/api/agent-terminals/{sid}/delete', json={'purge': True})

	def test_spec_endpoints_and_docs_specs_files(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		from core.agent_terminal import get_agent_terminal_manager
		get_agent_terminal_manager().competitive_research_fn = lambda rec_, intent, lvl: {
			'answer': 'Alpha lacks automated verification.', 'status': 'success',
			'sources': [{'title': 'Alpha', 'url': 'https://alpha.example.com'}]}
		get_agent_terminal_manager().domain_research_fn = lambda rec_, intent, lvl: {
			'answer': 'Workers verify releases manually; queueing constraints dominate.',
			'status': 'success', 'sources': [{'title': 'Domain paper', 'url': 'https://domain.example.com'}]}
		client = _create_test_app().test_client()
		created = client.post('/api/agent-terminals', json={'label': 'Spec EP', 'kind': 'shell', 'cwd': str(tmp_path)})
		sid = created.get_json()['id']
		try:
			assert client.post(f'/api/agent-terminals/{sid}/spec/request', json={}).status_code == 400
			client.post(f'/api/agent-terminals/{sid}/intent', json={'goal': 'Verify the build'})
			req = client.post(f'/api/agent-terminals/{sid}/spec/request', json={})
			assert req.status_code == 201 and req.get_json()['status'] == 'drafting'
			spec = client.get(f'/api/agent-terminals/{sid}/spec').get_json()['spec']
			assert spec['spec_path'].startswith(str(tmp_path / 'docs' / 'specs'))
			assert list((tmp_path / 'docs' / 'specs').glob('*.md'))
			research = client.get(f'/api/agent-terminals/{sid}/spec/research').get_json()['research']
			assert research and len(research['sources']) == 1
			assert list((tmp_path / 'docs' / 'specs').glob('*competitive-research.md'))
		finally:
			client.post(f'/api/agent-terminals/{sid}/kill', json={})
			client.post(f'/api/agent-terminals/{sid}/delete', json={'purge': True})

	def test_autopilot_endpoints_reject_unknown_session(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		assert client.post('/api/agent-terminals/at-nope/settings', json={'auto_continue': True}).status_code == 400
		assert client.get('/api/agent-terminals/at-nope/log').status_code == 400


class TestFolderListing:
	def test_list_dir_prefix_and_parent(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		(tmp_path / 'src' / 'alpha').mkdir(parents=True)
		(tmp_path / 'src' / 'beta').mkdir(parents=True)
		(tmp_path / 'src' / 'file.txt').write_text('x')
		(tmp_path / 'other').mkdir()
		client = _create_test_app().test_client()
		d = client.get('/api/fs/list-dir', query_string={'path': str(tmp_path / 'sr')}).get_json()
		assert [e['name'] for e in d['entries']] == ['src']
		assert d['parent'] == str(tmp_path.parent)  # parent of the listed directory
		d2 = client.get('/api/fs/list-dir', query_string={'path': str(tmp_path / 'src')}).get_json()
		assert [e['name'] for e in d2['entries']] == ['alpha', 'beta']  # files excluded
		assert client.get('/api/fs/list-dir', query_string={'path': '/definitely/not/here-xyz'}).status_code == 400
