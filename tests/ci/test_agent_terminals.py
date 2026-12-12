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
				return 0, 'hello from fake pane\nsecond line\n', ''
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
