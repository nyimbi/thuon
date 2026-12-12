# tests/ci/test_capability_tranche17_upgrade.py
"""Tranche-17 upgrades: deep_researcher and long_form_document_engine honesty/bounds."""

import json

import pytest

from core.capability_support import CapabilityInputError
from capabilities.deep_researcher import DeepResearcher
from capabilities.long_form_document_engine import LongFormDocumentEngine


class _AI:
	def __init__(self, response: str):
		self.response = response
		self.calls = 0

	def generate_text(self, prompt: str, generation_parameters: dict | None = None) -> str:
		self.calls += 1
		return self.response

	def generate(self, prompt: str) -> str:
		self.calls += 1
		return self.response


class _Search:
	def search(self, query: str, num_results: int = 5):
		return [{'url': 'https://example.com/a', 'href': 'https://example.com/a',
		         'title': 'T', 'body': 'B'}]


# ── deep_researcher ─────────────────────────────────────────────────────

class TestDeepResearcher:
	def test_empty_query_rejected_without_llm_calls(self):
		ai = _AI('x')
		with pytest.raises(CapabilityInputError):
			DeepResearcher(ai, _Search()).research('   ')
		assert ai.calls == 0

	def test_unknown_level_returns_error_contract(self):
		out = DeepResearcher(_AI('x'), _Search()).research('q', level='ludicrous')
		assert out['status'] == 'error'
		assert 'Unknown level' in out['error']
		assert out['level'] == 'ludicrous'
		assert out['warnings'] == []

	def test_level_is_normalised(self):
		with pytest.raises(CapabilityInputError):
			DeepResearcher(_AI('x'), _Search()).research('', level='QUICK')

	def test_parse_failure_is_degraded_not_success(self):
		researcher = DeepResearcher(_AI('not json'), _Search())
		out = researcher._llm_json('prompt')
		assert out['status'] == 'degraded'
		assert out['warnings']
		assert out['result'] == 'not json'

	def test_quick_result_carries_status(self):
		researcher = DeepResearcher(_AI(json.dumps({
			'summary': 's', 'key_points': ['a'], 'confidence_level': 'high',
		})), _Search())
		out = researcher.research('What is X?', level='quick')
		assert out['status'] == 'success'
		assert out['level'] == 'quick'
		assert out['warnings'] == []
		assert out['elapsed_seconds'] >= 0


# ── long_form_document_engine ───────────────────────────────────────────

class TestLongFormEngine:
	def test_empty_topic_rejected_without_planning(self):
		engine = LongFormDocumentEngine(_AI('x'))
		with pytest.raises(CapabilityInputError):
			engine.generate('', target_pages=5)

	def test_target_pages_clamped_before_planning(self, monkeypatch):
		engine = LongFormDocumentEngine(_AI('x'))
		seen = {}

		class _Plan:
			sections = []

		def _fake_plan(topic, document_type, audience, context, word_target, hint):
			seen['word_target'] = word_target
			return _Plan()

		monkeypatch.setattr(engine, '_plan_document', _fake_plan)
		out = engine.generate('Topic', target_pages=99999)
		# 500 pages * 250 words is the cap; planning then fails cleanly.
		assert seen['word_target'] == 500 * 250
		assert out['status'] == 'error'

	def test_negative_pages_clamped_to_one(self, monkeypatch):
		engine = LongFormDocumentEngine(_AI('x'))
		seen = {}

		class _Plan:
			sections = []

		monkeypatch.setattr(
			engine, '_plan_document',
			lambda topic, dt, aud, ctx, wt, hint: seen.update(wt=wt) or _Plan(),
		)
		engine.generate('Topic', target_pages=-3)
		assert seen['wt'] == 250
