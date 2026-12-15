# tests/ci/test_model_switcher.py
"""Topbar model switcher: list models, persist choice to config.yaml."""

import os
import sys
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))


class _FakeSettings:
	def __init__(self, path):
		self.settings_file_path = str(path)
		self.settings = {
			'ollama': {'endpoint': 'http://localhost:11434', 'model': 'old:model', 'chat_model': 'old:model'},
			'litellm': {'model': 'openai/gpt-4o-mini'},
		}

	def get_setting(self, key_path, default=None):
		val = self.settings
		for k in key_path.split('.'):
			if not isinstance(val, dict) or k not in val:
				return default
			val = val[k]
		return val


class _Resp:
	def __init__(self, payload):
		self._payload = payload

	def raise_for_status(self):
		return None

	def json(self):
		return self._payload


def _fake_tags(*a, **k):
	return _Resp({'models': [
		{'name': 'deepseek-v4.1-flash:cloud', 'size': 3_000_000_000},
		{'name': 'qwen3:8b', 'size': 2_000_000_000},
		{'name': 'nomic-embed-text:latest', 'size': 300_000_000},
	]})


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


def _write_config(tmp_path):
	path = tmp_path / 'config.yaml'
	path.write_text(
		"# keep this comment\n"
		"ollama:\n"
		"  endpoint: 'http://localhost:11434'\n"
		"  model: 'old:model'\n"
		"  chat_model: 'old:model'\nlitellm:\n"
		"  model: 'openai/gpt-4o-mini'\n",
		encoding='utf-8',
	)
	return path


class TestModelList:
	def test_models_classified_and_current(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		fake = _FakeSettings(_write_config(tmp_path))
		client = _create_test_app().test_client()
		with patch('interfaces.web_app.get_settings', return_value=fake), patch('interfaces.route_modules.workspace_routes.get_settings', return_value=fake), \
		     patch('requests.get', side_effect=_fake_tags):
			body = client.get('/api/models').get_json()
		assert body['current'] == 'old:model'
		kinds = {m['name']: m['kind'] for m in body['models']}
		assert kinds['nomic-embed-text:latest'] == 'embedding'
		assert kinds['deepseek-v4.1-flash:cloud'] == 'chat'
		cloud = next(m for m in body['models'] if m['name'].endswith(':cloud'))
		assert cloud['cloud'] is True


class TestModelSwitch:
	def test_persists_preserving_comments_and_other_sections(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		path = _write_config(tmp_path)
		fake = _FakeSettings(path)
		client = _create_test_app().test_client()
		with patch('interfaces.web_app.get_settings', return_value=fake), patch('interfaces.route_modules.workspace_routes.get_settings', return_value=fake), \
		     patch('requests.get', side_effect=_fake_tags):
			resp = client.post('/api/settings/model', json={'model': 'qwen3:8b'})
		assert resp.status_code == 200, resp.get_data(as_text=True)
		assert resp.get_json()['previous'] == 'old:model'
		text = path.read_text(encoding='utf-8')
		assert '# keep this comment' in text
		assert "model: 'qwen3:8b'" in text
		assert "chat_model: 'qwen3:8b'" in text
		assert "model: 'openai/gpt-4o-mini'" in text  # litellm untouched

	def test_unknown_model_rejected(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		fake = _FakeSettings(_write_config(tmp_path))
		client = _create_test_app().test_client()
		with patch('interfaces.web_app.get_settings', return_value=fake), patch('interfaces.route_modules.workspace_routes.get_settings', return_value=fake), \
		     patch('requests.get', side_effect=_fake_tags):
			resp = client.post('/api/settings/model', json={'model': 'nope:1b'})
		assert resp.status_code == 400


class TestModelSwitcherUI:
	def test_topbar_picker_present(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		html = _create_test_app().test_client().get('/').get_data(as_text=True)
		assert 'id="modelPill"' in html
		assert 'id="modelMenu"' in html
		assert '/api/settings/model' in html


class TestAccountMenuAndSettings:
	def test_bottom_left_menu_and_collapse_present(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		monkeypatch.delenv('THUON_AUTH_TOKEN', raising=False)
		html = _create_test_app().test_client().get('/').get_data(as_text=True)
		assert 'id="userMenuBtn"' in html
		assert 'id="userMenu"' in html
		assert 'Usage + billing' in html
		assert 'Download mobile app' in html
		assert 'id="langToggle"' in html
		assert 'id="sbToggle"' in html
		assert 'sb-collapsed' in html

	def test_settings_page_sections(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		page = _create_test_app().test_client().get('/settings').get_data(as_text=True)
		for marker in ('id="usage"', 'id="mobile"', 'id="feedback"', 'id="guide"', 'id="account"'):
			assert marker in page, marker

	def test_usage_auth_feedback_endpoints(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		monkeypatch.delenv('THUON_AUTH_TOKEN', raising=False)
		client = _create_test_app().test_client()
		client.post('/api/calculator', json={'expression': '1 + 1'})
		usage = client.get('/api/usage').get_json()
		assert usage['capability_runs_total'] >= 1
		assert 'billing' in usage
		auth = client.get('/api/auth-state').get_json()
		assert auth['auth_enabled'] is False
		fb = client.post('/api/feedback', json={'message': 'Great app, needs dark mode everywhere', 'contact': 'a@b.c'})
		assert fb.status_code == 201
		saved = fb.get_json()['saved']
		assert os.path.exists(saved)
		os.unlink(saved)
		assert client.post('/api/feedback', json={'message': '  '}).status_code == 400

	def test_share_menu_present_on_capability_page(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		html = _create_test_app().test_client().get('/capability/calculator').get_data(as_text=True)
		assert 'id="shareBtn"' in html
		assert 'id="shareMenu"' in html
		assert 'ThuonShare.set' in html
		assert 'Copy link' in html
		assert 'Download result (.json)' in html
