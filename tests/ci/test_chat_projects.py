# tests/ci/test_chat_projects.py
"""Chat projects, conversations and attachments: store + endpoints."""

import io
import os
import sys
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))

from core.chat_store import ChatStore


class TestChatStore:
	def test_project_conversation_lifecycle(self, tmp_path):
		store = ChatStore(tmp_path / 'chat.db', tmp_path / 'atts')
		project = store.create_project('Alpha', 'Be terse.')
		assert project['name'] == 'Alpha'
		conv = store.create_conversation(project['id'])
		assert conv['messages'] == []
		store.append_message(conv['id'], 'user', 'Find leads in Kenya please')
		loaded = store.get_conversation(conv['id'])
		assert loaded['title'] == 'Find leads in Kenya please'
		store.append_message(conv['id'], 'assistant', 'Here are leads.', tool_calls=[
			{'name': 'lead_discovery', 'status': 'success', 'result': {'candidates': []}},
		])
		loaded = store.get_conversation(conv['id'])
		assert [m['role'] for m in loaded['messages']] == ['user', 'assistant']
		assert loaded['messages'][1]['tool_calls'][0]['name'] == 'lead_discovery'
		assert store.list_conversations(project['id'])[0]['id'] == conv['id']
		assert store.delete_conversation(conv['id']) is True
		assert store.get_conversation(conv['id']) is None

	def test_unknown_project_rejected(self, tmp_path):
		store = ChatStore(tmp_path / 'chat.db', tmp_path / 'atts')
		assert store.create_conversation('p-missing') is None
		assert store.add_attachment('p-missing', 'x.txt', 'text/plain', b'hi') is None

	def test_attachment_extract_dedupe_delete(self, tmp_path):
		store = ChatStore(tmp_path / 'chat.db', tmp_path / 'atts')
		project = store.create_project('Files')
		att = store.add_attachment(project['id'], 'notes.txt', 'text/plain', b'quarterly numbers look good')
		assert att['extracted'] == 1
		assert 'quarterly numbers' in store.get_attachment(att['id'], include_text=True)['extracted_text']
		assert Path(att['stored_path']).exists()
		dup = store.add_attachment(project['id'], 'notes.txt', 'text/plain', b'quarterly numbers look good')
		assert dup['duplicate'] is True
		assert dup['id'] == att['id']
		context = store.project_context_text(project['id'])
		assert 'notes.txt' in context and 'quarterly numbers' in context
		assert store.delete_attachment(att['id']) is True
		assert not Path(att['stored_path']).exists()


from pathlib import Path  # noqa: E402


def _tool_call(name, args):
	return {'message': {'role': 'assistant', 'content': '', 'tool_calls': [
		{'function': {'name': name, 'arguments': args}},
	]}}


def _final(text):
	return {'message': {'role': 'assistant', 'content': text, 'tool_calls': []}}


class _FakeResp:
	def __init__(self, payload):
		self._payload = payload

	def raise_for_status(self):
		return None

	def json(self):
		return self._payload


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


class TestProjectEndpoints:
	def test_full_flow_project_upload_chat_persists(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()

		project = client.post('/api/chat/projects', json={'name': 'Leads', 'instructions': 'Focus on Kenya.'}).get_json()
		assert project['name'] == 'Leads'

		up = client.post(
			'/api/chat/attachments',
			data={'project_id': project['id'], 'file': (io.BytesIO(b'Prospect list: Acme Clinics'), 'prospects.txt')},
			content_type='multipart/form-data',
		)
		assert up.status_code == 201
		assert up.get_json()['text_length'] > 0

		conv = client.post('/api/chat/conversations', json={'project_id': project['id']}).get_json()

		resps = iter([
			_FakeResp(_tool_call('calculator', {'expression': '2 + 3'})),
			_FakeResp(_final('The total is **5**.')),
		])
		with patch('core.chat_tools.requests.post', side_effect=lambda *a, **k: next(resps)):
			resp = client.post('/api/chat', json={
				'conversation_id': conv['id'],
				'messages': [{'role': 'user', 'content': 'Add 2 and 3, using my prospects file context.'}],
			})
			assert resp.status_code == 200
			assert '5' in resp.get_json()['reply']

		saved = client.get(f"/api/chat/conversations/{conv['id']}").get_json()
		assert [m['role'] for m in saved['messages']] == ['user', 'assistant']
		assert saved['messages'][1]['tool_calls'][0]['name'] == 'calculator'
		assert saved['title']

		listed = client.get('/api/chat/projects').get_json()['projects']
		assert listed[0]['attachment_count'] == 1
		assert listed[0]['conversation_count'] == 1

	def test_unknown_project_404(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		assert client.get('/api/chat/projects/p-nope').status_code == 404
		assert client.post('/api/chat/conversations', json={'project_id': 'p-nope'}).status_code == 404
