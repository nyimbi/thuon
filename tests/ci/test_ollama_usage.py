# tests/ci/test_ollama_usage.py
"""Ollama usage metrics (docs.ollama.com/api/usage): extraction, recording, surfaces."""

import os
import sys
from unittest.mock import MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))

from core.chat_store import ChatStore
from core.ollama_usage import aggregate_usage, extract_usage, is_cloud_model, normalize_usage

DOCS_EXAMPLE = {
	'model': 'gemma4',
	'response': 'Hello! How can I help you today?',
	'done': True, 'done_reason': 'stop',
	'total_duration': 174560334, 'load_duration': 101397084,
	'prompt_eval_count': 11, 'prompt_eval_cached_count': 8,
	'prompt_eval_duration': 13074791,
	'eval_count': 18, 'eval_duration': 52479709,
}


class TestNormalize:
	def test_docs_example(self):
		u = normalize_usage(DOCS_EXAMPLE, source='test')
		assert u['prompt_eval_count'] == 11
		assert u['prompt_eval_cached_count'] == 8
		assert u['eval_count'] == 18
		assert u['total_tokens'] == 29
		assert u['output_tok_per_sec'] == 342.99
		assert u['cache_hit_ratio'] == round(8 / 11, 4)
		assert u['cloud'] is False

	def test_cloud_detection(self):
		assert is_cloud_model('deepseek-v4.1-flash:cloud')
		assert is_cloud_model('qwen3:8b', endpoint='https://ollama.com')
		assert not is_cloud_model('granite4.2:8b', endpoint='http://localhost:11434')
		u = normalize_usage({**DOCS_EXAMPLE, 'model': 'x:cloud'})
		assert u['cloud'] is True

	def test_cloud_zero_eval_duration_falls_back_to_total(self):
		# Live Ollama Cloud responses carry total_duration but zero sub-durations.
		u = normalize_usage({**DOCS_EXAMPLE, 'model': 'x:cloud', 'eval_duration': 0,
		                     'prompt_eval_duration': 0, 'total_duration': 2_000_000_000,
		                     'eval_count': 20, 'prompt_eval_count': 100})
		assert u['output_tok_per_sec'] == 10.0
		assert u['prompt_tok_per_sec'] == 50.0

	def test_empty_payload_is_none(self):
		assert normalize_usage({'response': 'hi', 'done': True}) is None
		assert normalize_usage(None) is None


class AIMessage:
	"""LangChain-shaped stub: usage_metadata with cache details."""
	usage_metadata = {
		'input_tokens': 100, 'output_tokens': 25, 'total_tokens': 125,
		'input_token_details': {'cache_read': 40},
	}
	response_metadata = {'model': 'deepseek-v4.1-flash:cloud', 'done_reason': 'stop'}


class LLMResult:
	"""LangChain-shaped stub for OllamaLLM.generate()."""
	generations = [[type('Generation', (), {'text': 'hello'})()]]
	llm_output = {'token_usage': {'prompt_tokens': 50, 'completion_tokens': 10}}


class TestExtract:
	def test_native_dict(self):
		u = extract_usage(DOCS_EXAMPLE)
		assert u['eval_count'] == 18 and u['prompt_eval_count'] == 11

	def test_langchain_chat_message(self):
		u = extract_usage(AIMessage(), source='agent_loop')
		assert u['prompt_eval_count'] == 100
		assert u['eval_count'] == 25
		assert u['prompt_eval_cached_count'] == 40
		assert u['model'] == 'deepseek-v4.1-flash:cloud'
		assert u['cloud'] is True

	def test_langchain_llm_result(self):
		u = extract_usage(LLMResult())
		assert u['prompt_eval_count'] == 50 and u['eval_count'] == 10

	def test_generation_chunk_info(self):
		# Real OllamaLLM.generate() shape: counts live in
		# GenerationChunk.generation_info (langchain_core.outputs.generation).
		class GenerationChunk:
			text = 'Hi'
			generation_info = {'model': 'deepseek-v4.1-flash', 'total_duration': 356104218,
			                   'prompt_eval_count': 36, 'eval_count': 32}
		class LLMResult:
			generations = [[GenerationChunk()]]
			llm_output = None
		u = extract_usage(LLMResult())
		assert u is not None
		assert u['prompt_eval_count'] == 36 and u['eval_count'] == 32
		assert u['total_duration'] == 356104218

	def test_mock_and_plain_objects_yield_none(self):
		assert extract_usage(MagicMock()) is None
		assert extract_usage('just a string') is None
		assert extract_usage(None) is None

	def test_aggregate(self):
		a = normalize_usage(DOCS_EXAMPLE)
		b = normalize_usage({**DOCS_EXAMPLE, 'eval_count': 2, 'prompt_eval_count': 1})
		total = aggregate_usage([a, b])
		assert total['calls'] == 2
		assert total['eval_count'] == 20
		assert total['prompt_eval_count'] == 12
		assert aggregate_usage([]) is None


class TestStore:
	def test_record_and_stats_split_cloud_local(self, tmp_path):
		store = ChatStore(tmp_path / 'db.sqlite')
		assert store.ollama_usage_stats()['events'] == 0
		store.record_ollama_usage(normalize_usage({**DOCS_EXAMPLE, 'model': 'm:cloud'}, source='chat_tools'))
		store.record_ollama_usage(normalize_usage(DOCS_EXAMPLE, source='ollama_generate'))
		stats = store.ollama_usage_stats()
		assert stats['events'] == 2
		assert stats['cloud_events'] == 1 and stats['cloud_output_tokens'] == 18
		assert stats['local_events'] == 1
		assert stats['total_tokens'] == 58
		assert stats['avg_output_tok_per_sec'] == 342.99
		assert {m['model'] for m in stats['by_model']} == {'gemma4', 'm:cloud'}
		assert stats['last_event'] is not None
		usage = store.usage_stats()
		assert usage['ollama']['events'] == 2


class TestTransports:
	def test_ollama_model_generate_records_usage(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		from core.ai_engine import OllamaModel

		m = OllamaModel.__new__(OllamaModel)
		m.model_name = 'deepseek-v4.1-flash:cloud'
		m.base_url = 'http://localhost:11434'
		fake_llm = MagicMock()
		fake_llm.generate.return_value = LLMResult()
		m.llm = fake_llm
		out = m.generate_text('say hi')
		assert out == 'hello'
		assert m.last_usage['cloud'] is True
		assert m.last_usage['eval_count'] == 10
		from core.chat_store import get_chat_store
		assert get_chat_store().ollama_usage_stats()['cloud_events'] == 1

	def test_ollama_model_invoke_fallback_for_fakes(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		from core.ai_engine import OllamaModel

		m = OllamaModel.__new__(OllamaModel)
		m.model_name = 'deepseek-r1'
		m.llm = MagicMock()
		m.llm.invoke.return_value = 'plain invoke result'
		assert m.generate_text('say hi') == 'plain invoke result'
		m.llm.invoke.assert_called_once_with('say hi')

	def test_chat_tools_records_and_aggregates(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		import core.chat_tools as ct

		class _Resp:
			def raise_for_status(self):
				pass

			def json(self):
				return {**DOCS_EXAMPLE, 'model': 'deepseek-v4.1-flash:cloud',
				        'message': {'role': 'assistant', 'content': 'answer'}}

		monkeypatch.setattr(ct.requests, 'post', lambda *a, **k: _Resp())
		payload = ct._ollama_chat('http://localhost:11434', 'deepseek-v4.1-flash:cloud', [], [])
		assert payload['_usage']['eval_count'] == 18
		assert payload['_usage']['cloud'] is True
		from core.chat_store import get_chat_store
		assert get_chat_store().ollama_usage_stats()['events'] == 1

		def fake_post(endpoint, model, messages, tools):
			return {**DOCS_EXAMPLE, 'model': model,
			        'message': {'role': 'assistant', 'content': 'answer'}}

		events = list(ct.stream_chat([{'role': 'user', 'content': 'hi'}], {}, None,
		                             'http://localhost:11434', 'deepseek-v4.1-flash:cloud', post=fake_post))
		done = events[-1]
		assert done['type'] == 'done'
		assert done['usage']['eval_count'] == 18
		assert done['usage']['cloud'] is True


class TestSurfaces:
	def _client(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		from unittest.mock import patch
		with patch('interfaces.web_app.OllamaModel', return_value=MagicMock(generate_text=lambda *a, **k: '{}')), \
		     patch('interfaces.web_app.DuckDuckGoSearch', return_value=MagicMock(search=lambda *a, **k: [])), \
		     patch('interfaces.web_app.DatabaseHandler'), \
		     patch('interfaces.web_app.KnowledgeGraphManager'), \
		     patch('interfaces.web_app.RAGEngine'), \
		     patch('interfaces.web_app.TemplateManager'):
			from interfaces.web_app import create_app
			app = create_app()
			app.config['TESTING'] = True
			return app.test_client()

	def test_usage_endpoint_includes_ollama(self, tmp_path, monkeypatch):
		client = self._client(tmp_path, monkeypatch)
		from core.chat_store import get_chat_store
		get_chat_store().record_ollama_usage(normalize_usage({**DOCS_EXAMPLE, 'model': 'x:cloud'}))
		body = client.get('/api/usage').get_json()
		assert body['ollama']['cloud_events'] == 1
		assert body['model_cloud'] in (True, False)
		health = client.get('/health', headers={'Accept': 'application/json'}).get_json()
		assert health['ollama_usage']['cloud_output_tokens'] == 18
		assert 'model_cloud' in health

	def test_settings_page_has_usage_markers(self, tmp_path, monkeypatch):
		html = self._client(tmp_path, monkeypatch).get('/settings').get_data(as_text=True)
		for marker in ('id="usageModels"', 'Ollama tokens (all time)', 'cache_hit_ratio', 'output_tok_per_sec'):
			assert marker in html, marker
