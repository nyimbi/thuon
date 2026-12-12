# tests/ci/test_web_security.py
"""Browser-driven attack surface of the unauthenticated local API."""

import json
import os
import sys
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))


def _mock_ollama():
	m = MagicMock()
	m.generate_text.return_value = '{"result": "ok", "status": "success"}'
	return m


def _mock_search():
	s = MagicMock()
	s.search.return_value = [{'title': 'T', 'body': 'B', 'href': 'https://ex.com'}]
	return s


def _create_test_app():
	with patch('interfaces.web_app.OllamaModel', return_value=_mock_ollama()), \
	     patch('interfaces.web_app.DuckDuckGoSearch', return_value=_mock_search()), \
	     patch('interfaces.web_app.DatabaseHandler'), \
	     patch('interfaces.web_app.KnowledgeGraphManager'), \
	     patch('interfaces.web_app.RAGEngine'), \
	     patch('interfaces.web_app.TemplateManager'):
		from interfaces.web_app import create_app
		app = create_app()
		app.config['TESTING'] = True
		return app


class TestSameOriginGuard:
	def test_cross_origin_post_rejected(self):
		client = _create_test_app().test_client()
		resp = client.post(
			'/api/calculator',
			data=json.dumps({'expression': '1 + 1'}),
			content_type='text/plain',
			headers={'Origin': 'http://evil.example'},
		)
		assert resp.status_code == 403

	def test_same_origin_post_allowed(self):
		client = _create_test_app().test_client()
		resp = client.post(
			'/api/calculator',
			json={'expression': '1 + 1'},
			headers={'Origin': 'http://localhost'},
		)
		assert resp.status_code == 200
		assert resp.get_json()['result'] == 2

	def test_no_origin_allowed_for_non_browser_clients(self):
		client = _create_test_app().test_client()
		resp = client.post('/api/calculator', json={'expression': '2 * 3'})
		assert resp.status_code == 200

	def test_foreign_host_rejected(self):
		client = _create_test_app().test_client()
		resp = client.get('/health', headers={'Host': 'evil.example'})
		assert resp.status_code == 403

	def test_loopback_host_allowed(self):
		client = _create_test_app().test_client()
		assert client.get('/health').status_code == 200

	def test_ephemeral_secret_when_unconfigured(self):
		app = _create_test_app()
		assert app.secret_key
		assert app.secret_key != 'thuon-dev-secret-key'


class TestCompanyProfileTraversal:
	def test_get_file_rejects_parent_traversal(self, tmp_path):
		from core.company_profile import CompanyProfile

		profile_dir = tmp_path / 'company'
		profile_dir.mkdir()
		(profile_dir / 'profile.md').write_text('company profile', encoding='utf-8')
		(tmp_path / 'secret.md').write_text('top secret', encoding='utf-8')

		profile = CompanyProfile(profile_dir=profile_dir)
		assert profile.get_file('../secret') == f'[../secret.md not found in {profile_dir}]'
		assert profile.get_file('profile') == 'company profile'

	def test_settings_page_ignores_unknown_file(self):
		client = _create_test_app().test_client()
		resp = client.get('/settings/company?file=../../etc/passwd')
		assert resp.status_code == 200
		assert b'root:' not in resp.data
