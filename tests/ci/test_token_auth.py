# tests/ci/test_token_auth.py
"""Opt-in token auth for the web API."""

import json
import os
import sys
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))

TOKEN = 's3cret-token'


class _Settings:
	def __init__(self, overrides: dict):
		self._overrides = overrides

	def get_setting(self, key: str, default=None):
		return self._overrides.get(key, default)


def _create_token_app(token: str = TOKEN):
	with patch('interfaces.web_app.get_settings', return_value=_Settings({'flask.auth_token': token})), \
	     patch('interfaces.web_app.OllamaModel', return_value=MagicMock()), \
	     patch('interfaces.web_app.DuckDuckGoSearch', return_value=MagicMock()), \
	     patch('interfaces.web_app.DatabaseHandler'), \
	     patch('interfaces.web_app.KnowledgeGraphManager'), \
	     patch('interfaces.web_app.RAGEngine'), \
	     patch('interfaces.web_app.TemplateManager'):
		from interfaces.web_app import create_app
		app = create_app()
		app.config['TESTING'] = True
		return app


class TestTokenAuth:
	def test_api_requires_token(self):
		client = _create_token_app().test_client()
		resp = client.post('/api/calculator', json={'expression': '1 + 1'})
		assert resp.status_code == 401

	def test_api_accepts_header_token(self):
		client = _create_token_app().test_client()
		resp = client.post(
			'/api/calculator',
			json={'expression': '1 + 1'},
			headers={'X-API-Token': TOKEN},
		)
		assert resp.status_code == 200
		assert resp.get_json()['result'] == 2

	def test_api_accepts_bearer_token(self):
		client = _create_token_app().test_client()
		resp = client.post(
			'/api/calculator',
			json={'expression': '2 + 2'},
			headers={'Authorization': f'Bearer {TOKEN}'},
		)
		assert resp.status_code == 200

	def test_bad_token_rejected(self):
		client = _create_token_app().test_client()
		resp = client.post(
			'/api/calculator',
			json={'expression': '1 + 1'},
			headers={'X-API-Token': 'wrong'},
		)
		assert resp.status_code == 401

	def test_health_is_exempt(self):
		client = _create_token_app().test_client()
		assert client.get('/health').status_code == 200

	def test_html_page_redirects_to_login(self):
		client = _create_token_app().test_client()
		resp = client.get('/', headers={'Accept': 'text/html'})
		assert resp.status_code == 302
		assert '/login' in resp.headers['Location']

	def test_login_sets_session(self):
		client = _create_token_app().test_client()
		resp = client.post('/login', data={'token': TOKEN})
		assert resp.status_code == 302
		assert client.get('/api/capabilities').status_code == 200

	def test_login_rejects_bad_token(self):
		client = _create_token_app().test_client()
		resp = client.post('/login', data={'token': 'nope'})
		assert resp.status_code == 200
		assert b'Invalid token' in resp.data

	def test_login_redirect_stays_local(self):
		client = _create_token_app().test_client()
		resp = client.post('/login?next=//evil.example', data={'token': TOKEN})
		assert resp.status_code == 302
		assert resp.headers['Location'] == '/'

	def test_no_token_configured_means_open(self):
		from tests.ci.test_web_security import _create_test_app

		client = _create_test_app().test_client()
		resp = client.post('/api/calculator', json={'expression': '1 + 1'})
		assert resp.status_code == 200
