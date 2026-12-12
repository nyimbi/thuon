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
		assert '.term-screen.waiting' in html
		assert 'id="termAlert"' in html
		assert 'id="apSave"' in html
		assert 'id="apContinue"' in html
		assert 'id="apGoal"' in html
		assert 'id="termLog"' in html
		assert '/settings' in html
		assert '/log' in html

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
