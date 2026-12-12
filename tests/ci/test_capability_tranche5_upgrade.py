# tests/ci/test_capability_tranche5_upgrade.py
"""Tranche-5 upgrades: six score-5 capabilities."""

import json

import pytest

from core.capability_support import CapabilityInputError
from capabilities.social_media_manager import SocialMediaManager
from capabilities.psychographic_profile_generator_analyzer import PsychographicProfileGeneratorAnalyzer
from capabilities.accessibility_compliance_verifier import AccessibilityComplianceVerifier
from capabilities.competitive_intelligence_operative import CompetitiveIntelligenceOperative
from capabilities.market_sales_research import MarketSalesResearch
from capabilities.negotiation_strategy_builder import NegotiationStrategyBuilder


class _FakeAI:
	def __init__(self, payload):
		self.payload = json.dumps(payload) if not isinstance(payload, str) else payload
		self.prompts: list[str] = []

	def generate_text(self, prompt: str, generation_parameters: dict | None = None) -> str:
		self.prompts.append(prompt)
		return self.payload


class _Search:
	def __init__(self, fail: bool = False):
		self.fail = fail

	def search(self, query: str, num_results: int = 5):
		if self.fail:
			raise RuntimeError('search down')
		return [{'title': 'T', 'body': 'B'}]


# ── social_media_manager ──────────────────────────────────────────────────

class TestSocialMediaManager:
	def test_platforms_normalised_and_missing_reported(self):
		ai = _FakeAI({
			'platform_breakdown': {
				'twitter': {'sentiment': 'ECSTATIC', 'top_topics': 'speed',
				            'engagement_level': 'EXTREME', 'recommended_content_types': ['video']},
			},
			'trending_hashtags': ['#AI', 'ai', ''],
		})
		out = SocialMediaManager(ai, _Search()).analyze_social_trends(
			['agents'], ['Twitter', 'LinkedIn'],
		)
		assert set(out['platform_breakdown']) == {'Twitter', 'LinkedIn'}
		assert out['platform_breakdown']['Twitter'] == {
			'sentiment': 'neutral', 'top_topics': ['speed'],
			'engagement_level': 'medium', 'recommended_content_types': ['video'],
		}
		assert out['platform_breakdown']['LinkedIn']['sentiment'] == 'neutral'
		assert out['trending_hashtags'] == ['AI']
		assert any('LinkedIn' in w for w in out['warnings'])

	def test_empty_keywords_rejected(self):
		with pytest.raises(CapabilityInputError):
			SocialMediaManager(_FakeAI({}), _Search()).analyze_social_trends([])


# ── psychographic_profile_generator_analyzer ─────────────────────────────

class TestPsychographicProfile:
	def test_requested_dimensions_always_present(self):
		ai = _FakeAI({'psychographic_profile': {'values': 'detail', 'extra': 'kept'}})
		out = PsychographicProfileGeneratorAnalyzer(ai, _Search()).generate_customer_psychographic_profile(
			'urban renters', ['values', 'interests'],
		)
		assert out['psychographic_profile'] == {'values': 'detail', 'interests': '', 'extra': 'kept'}
		assert any('interests' in w for w in out['warnings'])

	def test_empty_segment_rejected(self):
		with pytest.raises(CapabilityInputError):
			PsychographicProfileGeneratorAnalyzer(_FakeAI({}), _Search()).generate_customer_psychographic_profile('  ')


# ── accessibility_compliance_verifier ────────────────────────────────────

class TestAccessibilityVerifier:
	def test_scores_clamped_and_standards_normalised(self):
		ai = _FakeAI({
			'overall_compliance_score': 150,
			'standards_compliance': {
				'WCAG': {
					'score': -5,
					'status': 'MEH',
					'violations': [
						{'criterion': '1.4.3', 'severity': 'BLOCKER'},
						'not-a-violation',
					],
				},
			},
			'legal_risk_level': 'CATASTROPHIC',
			'priority_violations': [],
		})
		out = AccessibilityComplianceVerifier(ai, _Search()).verify_accessibility_compliance(
			'marketing site', ['WCAG', 'ADA'],
		)
		assert out['overall_compliance_score'] == 100.0
		assert out['standards_compliance']['WCAG']['score'] == 0.0
		assert out['standards_compliance']['WCAG']['status'] == 'partial'
		assert out['standards_compliance']['WCAG']['violations'] == [
			{'criterion': '1.4.3', 'description': '', 'severity': 'medium', 'remediation': ''},
			{'criterion': 'not-a-violation', 'description': '', 'severity': 'medium', 'remediation': ''},
		]
		assert out['standards_compliance']['ADA']['status'] == 'partial'
		assert out['legal_risk_level'] == 'medium'
		assert len(out['priority_violations']) == 2

	def test_empty_asset_rejected(self):
		with pytest.raises(CapabilityInputError):
			AccessibilityComplianceVerifier(_FakeAI({}), _Search()).verify_accessibility_compliance('')


# ── competitive_intelligence_operative ───────────────────────────────────

class TestCompetitiveIntelligence:
	def test_competitors_normalised_and_search_errors_reported(self):
		ai = _FakeAI({'competitors': {'Acme': 'profile text'}})
		out = CompetitiveIntelligenceOperative(ai, _Search(fail=True)).analyze_competitor_landscape(
			['Acme', 'Globex'],
		)
		assert out['competitors'] == {
			'Acme': {'profile': 'profile text'},
			'Globex': {'profile': ''},
		}
		assert any('Globex' in w and 'not profiled' in w for w in out['warnings'])
		assert sum(1 for w in out['warnings'] if 'search failed' in w) == 2

	def test_empty_competitors_rejected(self):
		with pytest.raises(CapabilityInputError):
			CompetitiveIntelligenceOperative(_FakeAI({}), _Search()).analyze_competitor_landscape([])


# ── market_sales_research ────────────────────────────────────────────────

class TestMarketSalesResearch:
	def test_quantities_and_segments_normalised(self):
		ai = _FakeAI({
			'market_overview': 'overview',
			'market_size': 'about $2B',
			'growth_rate': '12.5%',
			'customer_segments': [
				{'segment_name': 'SMB', 'size_percentage': 150},
				'Enterprise',
			],
			'competitive_landscape': [
				{'name': 'Acme', 'market_share': '30%'},
				'Globex',
			],
		})
		out = MarketSalesResearch(ai, _Search(fail=True)).analyze_market_trends('EV charging', 'KE')
		assert out['market_size'] == {
			'value': None, 'unit': '', 'year': '', 'reported': 'about $2B',
		}
		assert out['growth_rate'] == 12.5
		assert out['customer_segments'][0]['size_percentage'] == 100.0
		assert out['customer_segments'][1]['segment_name'] == 'Enterprise'
		assert out['competitive_landscape'][0]['market_share'] == 30.0
		assert out['competitive_landscape'][1]['market_share'] is None
		assert any('search unavailable' in w for w in out['warnings'])

	def test_empty_region_rejected(self):
		with pytest.raises(CapabilityInputError):
			MarketSalesResearch(_FakeAI({}), _Search()).analyze_market_trends('EV', ' ')


# ── negotiation_strategy_builder ─────────────────────────────────────────

class TestNegotiationStrategy:
	def test_concessions_and_objections_normalised(self):
		ai = _FakeAI({
			'key_arguments': ['value'],
			'concessions_to_offer': [
				{'concession': 'free month', 'value_to_us': 'low'},
				'free support',
				{'value_to_us': 'no text'},
			],
			'anticipated_objections': [
				{'objection': 'price', 'counter_response': 'value'},
				'timeline',
			],
		})
		out = NegotiationStrategyBuilder(ai, _Search()).develop_negotiation_strategy(
			'renewal', ['20% discount'], 'procurement-led',
		)
		assert out['concessions_to_offer'] == [
			{'concession': 'free month', 'value_to_us': 'low', 'value_to_them': ''},
			{'concession': 'free support', 'value_to_us': '', 'value_to_them': ''},
		]
		assert out['anticipated_objections'] == [
			{'objection': 'price', 'counter_response': 'value'},
			{'objection': 'timeline', 'counter_response': ''},
		]
		assert out['key_arguments'] == ['value']

	def test_empty_outcomes_rejected(self):
		with pytest.raises(CapabilityInputError):
			NegotiationStrategyBuilder(_FakeAI({})).develop_negotiation_strategy('ctx', [], 'profile')
