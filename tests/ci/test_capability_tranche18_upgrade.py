# tests/ci/test_capability_tranche18_upgrade.py
"""Tranche-18 upgrades: research assistant, niche finder, bid evaluator, win strategy."""

import json

import pytest

from core.capability_support import CapabilityInputError
from capabilities.research_assistant import ResearchAssistant
from capabilities.niche_finder import NicheFinder
from capabilities.rfp_bid_evaluator import RFPBidEvaluator
from capabilities.rfp_win_strategy_builder import RFPWinStrategyBuilder


class _AI:
	def __init__(self, response: str):
		self.response = response
		self.calls = 0

	def generate_text(self, prompt: str, generation_parameters: dict | None = None) -> str:
		self.calls += 1
		return self.response


class _Search:
	def search(self, query: str, num_results: int = 5):
		return [{'title': 'T', 'body': 'B', 'url': 'https://example.com'}]


class _Store:
	def __init__(self, fail: bool = False):
		self.fail = fail

	def win_rate(self, naics='', issuer=''):
		if self.fail:
			raise RuntimeError('store down')
		return {'win_pct': 40.0, 'sample_size': 10}

	def best_win_themes(self, naics=''):
		return ['compliance excellence']


# ── research_assistant ──────────────────────────────────────────────────

class TestResearchAssistant:
	def test_empty_query_rejected(self):
		ai = _AI('x')
		with pytest.raises(CapabilityInputError):
			ResearchAssistant(ai, _Search()).perform_research('')
		assert ai.calls == 0

	def test_unknown_depth_warns_and_falls_back(self, monkeypatch):
		assistant = ResearchAssistant(_AI(json.dumps({
			'summary': 's', 'key_points': [],
		})), _Search())
		monkeypatch.setattr(assistant, '_direct_agentic', lambda q, depth: {'summary': 's'})
		monkeypatch.setattr(assistant, '_verify_citations', lambda r: r)
		out = assistant.perform_research('query', depth='LUDICROUS')
		assert out['status'] == 'success'
		assert out['depth'] == 'medium'
		assert any('unknown depth' in w for w in out['warnings'])


# ── niche_finder ────────────────────────────────────────────────────────

class TestNicheFinder:
	def test_empty_industry_rejected(self):
		with pytest.raises(CapabilityInputError):
			NicheFinder(_AI('x'), _Search()).find_niches('', mode='quick')

	def test_unknown_mode_warns(self, monkeypatch):
		finder = NicheFinder(_AI('x'), _Search())
		monkeypatch.setattr(finder, '_research_analysis', lambda i, n, f: {'niches': []})
		out = finder.find_niches('fintech', mode='bogus')
		assert out['mode'] == 'research'
		assert any('unknown mode' in w for w in out['warnings'])

	def test_niches_cleaned_and_capped(self, monkeypatch):
		finder = NicheFinder(_AI('x'), _Search())
		payload = {'niches': [
			{'hypothesis': f'h{i}', 'risks': [{'risk': 'r'}]} for i in range(5)
		] + [{'hypothesis': ''}]}
		monkeypatch.setattr(finder, '_quick_analysis', lambda *a: payload)
		out = finder.find_niches('fintech', mode='quick', num_niches=3)
		assert out['niche_count'] == 3
		assert out['niches'][0]['risks'] == [{'risk': 'r', 'mitigation': ''}]

	def test_parse_failure_is_degraded(self, monkeypatch):
		finder = NicheFinder(_AI('garbage'), _Search())
		monkeypatch.setattr(finder, '_quick_analysis', lambda *a: finder._llm_json('p'))
		out = finder.find_niches('fintech', mode='quick')
		assert out['status'] == 'degraded'
		assert out['niche_count'] == 0


# ── rfp_bid_evaluator ───────────────────────────────────────────────────

class TestBidEvaluator:
	def test_empty_scope_rejected(self):
		with pytest.raises(CapabilityInputError):
			RFPBidEvaluator(_AI('x')).evaluate('')

	def test_parse_failure_never_invents_a_score(self):
		out = RFPBidEvaluator(_AI('garbage')).evaluate('build X')
		assert out['status'] == 'degraded'
		assert out['bid_score'] is None
		assert out['bid_recommendation'] == 'review'

	def test_scores_clamped_and_recommendation_whitelisted(self):
		out = RFPBidEvaluator(_AI(json.dumps({
			'bid_score': 150, 'bid_recommendation': 'ship it', 'rationale': 'r',
			'estimated_win_probability': 250,
			'risks': [{'risk': 'price', 'severity': 'fatal'}],
			'scoring_breakdown': {'strategic_fit': 99},
		}))).evaluate('build X')
		assert out['bid_score'] == 100
		assert out['bid_recommendation'] == 'go'
		assert out['estimated_win_probability'] == 100
		assert out['risks'][0]['severity'] == 'medium'
		assert out['scoring_breakdown']['strategic_fit'] == 5
		assert 'relationship' not in out['scoring_breakdown']

	def test_history_failure_warns(self):
		out = RFPBidEvaluator(_AI(json.dumps({
			'bid_score': 60, 'bid_recommendation': 'conditional_go', 'rationale': 'r',
		})), feedback_store=_Store(fail=True)).evaluate('build X', naics='541511')
		assert any('historical context unavailable' in w for w in out['warnings'])


# ── rfp_win_strategy_builder ────────────────────────────────────────────

class TestWinStrategyBuilder:
	def test_empty_inputs_rejected(self):
		with pytest.raises(ValueError, match='at least one of'):
			RFPWinStrategyBuilder(_AI('x')).build_strategy()

	def test_themes_normalised(self):
		out = RFPWinStrategyBuilder(_AI(json.dumps({
			'win_themes': [
				{'theme': 'Compliance', 'headline': 'h', 'proof_points': 'proof'},
				{'headline': 'no name'},
				'plain theme',
			],
			'discriminators': 'one',
		}))).build_strategy(evaluation_criteria=['technical'])
		assert out['status'] == 'success'
		assert out['win_themes'][0]['proof_points'] == ['proof']
		assert out['win_themes'][1]['theme'] == 'plain theme'
		assert out['win_themes'][1]['proof_points'] == []
		assert out['discriminators'] == ['one']
		assert any('no theme name' in w for w in out['warnings'])

	def test_parse_failure_is_degraded(self):
		out = RFPWinStrategyBuilder(_AI('garbage')).build_strategy(evaluation_criteria=['x'])
		assert out['status'] == 'degraded'
		assert out['win_themes'] == []
		assert any('could not be parsed' in w for w in out['warnings'])
