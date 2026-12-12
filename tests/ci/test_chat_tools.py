# tests/ci/test_chat_tools.py
"""Model tool-calling chat: loop semantics + /api/chat endpoints."""

import json
import os
import sys
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))

from core.chat_tools import build_tools, shortlist_names, stream_chat

REGISTRY = {
	'lead_discovery': {
		'description': 'Prospect lead discovery',
		'params': [
			{'name': 'offer_description', 'type': 'str', 'required': True},
			{'name': 'target_segments', 'type': 'list', 'required': True},
			{'name': 'max_candidates', 'type': 'int', 'required': False, 'default': 10},
		],
	},
	'calculator': {
		'description': 'Evaluate an arithmetic expression',
		'params': [{'name': 'expression', 'type': 'str', 'required': True}],
	},
}


def _tool_call(name, args):
	return {'message': {'role': 'assistant', 'content': '', 'tool_calls': [
		{'function': {'name': name, 'arguments': args}},
	]}}


def _final(text):
	return {'message': {'role': 'assistant', 'content': text, 'tool_calls': []}}


class _FakePost:
	def __init__(self, *payloads):
		self.payloads = list(payloads)
		self.calls = []

	def __call__(self, endpoint, model, messages, tools):
		self.calls.append({'endpoint': endpoint, 'model': model, 'messages': messages, 'tools': tools})
		return self.payloads.pop(0)


class TestToolDefinitions:
	def test_schema_types_and_required(self):
		tools = build_tools(REGISTRY, ['lead_discovery'])
		fn = tools[0]['function']
		assert fn['name'] == 'lead_discovery'
		params = fn['parameters']
		assert params['properties']['offer_description']['type'] == 'string'
		assert params['properties']['target_segments']['type'] == 'array'
		assert params['properties']['max_candidates']['type'] == 'integer'
		assert set(params['required']) == {'offer_description', 'target_segments'}
		assert any(t['function']['name'] == 'thuon_search_tools' for t in tools)

	def test_shortlist_prefers_matching_capability(self):
		from interfaces.web_app import CAPABILITY_REGISTRY
		names = shortlist_names(CAPABILITY_REGISTRY, 'find prospects lead generation for clinics', top_k=14)
		assert 'lead_discovery' in names


class TestChatLoop:
	def test_no_tool_call_returns_reply(self):
		post = _FakePost(_final('Hello **there**.'))
		events = list(stream_chat([{'role': 'user', 'content': 'hi'}], REGISTRY, lambda n, a: {}, 'http://x', 'm', post=post))
		assert events[-1]['type'] == 'done'
		assert 'Hello' in events[-1]['reply']
		assert events[-1]['calls'] == []

	def test_tool_call_then_final_answer(self):
		post = _FakePost(
			_tool_call('calculator', {'expression': '1 + 1'}),
			_final('The answer is **2**.'),
		)
		executor = lambda n, a: {'result': 2}  # noqa: E731
		events = list(stream_chat([{'role': 'user', 'content': 'what is 1+1?'}], REGISTRY, executor, 'http://x', 'm', post=post))
		kinds = [e['type'] for e in events]
		assert kinds == ['tool_start', 'tool_end', 'done']
		done = events[-1]
		assert done['calls'][0]['name'] == 'calculator'
		assert done['calls'][0]['result'] == {'result': 2}
		# Second model call saw the tool result as a tool message.
		tool_msgs = [m for m in post.calls[1]['messages'] if m.get('role') == 'tool']
		assert tool_msgs and tool_msgs[0]['tool_name'] == 'calculator'

	def test_meta_search_expands_tool_set(self):
		post = _FakePost(
			_tool_call('thuon_search_tools', {'query': 'lead generation prospects'}),
			_tool_call('lead_discovery', {'offer_description': 'Invoicing', 'target_segments': ['clinics']}),
			_final('Found leads.'),
		)
		executor = lambda n, a: {'candidates': []}  # noqa: E731
		events = list(stream_chat([{'role': 'user', 'content': 'something vague'}], REGISTRY, executor, 'http://x', 'm', post=post))
		done = events[-1]
		assert done['calls'][0]['meta'] is True
		assert done['calls'][1]['name'] == 'lead_discovery'
		tool_names_second = [t['function']['name'] for t in post.calls[1]['tools']]
		assert 'lead_discovery' in tool_names_second

	def test_unknown_and_failing_tools_become_data(self):
		post = _FakePost(
			_tool_call('nonexistent_tool', {}),
			_tool_call('calculator', {'expression': 'boom'}),
			_final('Handled failures.'),
		)

		def boom(name, args):
			raise RuntimeError('kaboom')

		events = list(stream_chat([{'role': 'user', 'content': 'go'}], REGISTRY, boom, 'http://x', 'm', post=post))
		done = events[-1]
		assert done['calls'][0]['status'] == 'error'
		assert 'Unknown capability' in done['calls'][0]['result']['error']
		assert done['calls'][1]['status'] == 'error'
		assert 'kaboom' in done['calls'][1]['result']['error']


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


class TestChatEndpoints:
	def _sequence(self):
		return iter([
			_FakeResp(_tool_call('calculator', {'expression': '1 + 1'})),
			_FakeResp(_final('The answer is **2**.')),
		])

	def test_chat_endpoint_executes_tool_and_replies(self):
		resps = self._sequence()
		with patch('core.chat_tools.requests.post', side_effect=lambda *a, **k: next(resps)):
			resp = _create_test_app().test_client().post(
				'/api/chat', json={'messages': [{'role': 'user', 'content': 'what is 1+1?'}]},
			)
		assert resp.status_code == 200
		body = resp.get_json()
		assert '2' in body['reply']
		assert body['calls'][0]['name'] == 'calculator'
		assert body['calls'][0]['result'].get('result') == 2

	def test_chat_stream_endpoint_emits_events(self):
		resps = self._sequence()
		with patch('core.chat_tools.requests.post', side_effect=lambda *a, **k: next(resps)):
			resp = _create_test_app().test_client().post(
				'/api/chat/stream', json={'messages': [{'role': 'user', 'content': 'what is 1+1?'}]},
			)
			data = resp.get_data(as_text=True)
		assert resp.status_code == 200
		assert '"type": "tool_start"' in data
		assert '"type": "done"' in data
		assert json.loads(data.strip().splitlines()[-1][6:])['reply'].startswith('The answer')
