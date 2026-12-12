# tests/ci/test_system_rag.py
"""System RAG: index over capabilities/code/docs/skills + chat meta-tool."""

import os
import sys
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))

from core.chat_tools import stream_chat
from core.rag_index import _index, search_system


class TestRAGIndex:
	def test_index_covers_all_sources(self):
		stats = _index.stats()
		assert stats['chunks'] > 300
		for source in ('capability', 'code', 'docs', 'skill'):
			assert stats['by_source'].get(source, 0) > 0, source

	def test_search_finds_capability_by_concept(self):
		hits = search_system('lead_discovery Tier-3 push gate customer forces', top_k=5)
		assert hits
		assert any('lead_discovery' in (h['title'] + h['path']) for h in hits)

	def test_search_finds_howto_docs(self):
		hits = search_system('how are capabilities registered created registration', top_k=6)
		assert hits
		assert any('creating-capabilities' in h['path'] or 'capability_builder' in h['path'] for h in hits)

	def test_search_finds_skills(self):
		hits = search_system('executive summary skill bottom line decision', top_k=5)
		assert hits
		assert any(h['source'] == 'skill' for h in hits)

	def test_search_finds_code(self):
		hits = search_system('PipelineRunner run_dynamic checkpoint', top_k=5)
		assert hits
		assert any(h['source'] == 'code' for h in hits)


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
		self.calls.append({'messages': messages, 'tools': tools})
		return self.payloads.pop(0)


class TestChatDocsMetaTool:
	def test_model_can_search_system_docs(self):
		post = _FakePost(
			_tool_call('thuon_search_docs', {'query': 'lead_discovery Tier-3 push gate'}),
			_final('lead_discovery uses a Tier-3 push gate [Capability: lead_discovery].'),
		)
		events = list(stream_chat(
			[{'role': 'user', 'content': 'How does lead_discovery decide Tier 3?'}],
			{}, lambda n, a: {}, 'http://x', 'm', post=post,
		))
		done = events[-1]
		assert done['type'] == 'done'
		assert done['calls'][0]['name'] == 'thuon_search_docs'
		assert done['calls'][0]['meta'] is True
		tool_msgs = [m for m in post.calls[1]['messages'] if m.get('role') == 'tool']
		assert 'lead_discovery' in tool_msgs[0]['content']
		tool_names = [t['function']['name'] for t in post.calls[0]['tools']]
		assert 'thuon_search_docs' in tool_names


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


class TestSystemSearchEndpoint:
	def test_endpoint_returns_ranked_hits(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		resp = _create_test_app().test_client().get('/api/system-search?q=lead_discovery+push+gate')
		assert resp.status_code == 200
		body = resp.get_json()
		assert body['results']
		assert 'lead_discovery' in body['results'][0]['title'] or 'lead_discovery' in body['results'][0]['path']
