# tests/ci/test_capability_tranche4_upgrade.py
"""Tranche-4 upgrades: seven score-5 capabilities."""

import json

import pytest

from core.capability_support import CapabilityInputError
from capabilities.crisis_simulation_response_architect import CrisisSimulationResponseArchitect
from capabilities.website_creator import WebsiteCreator
from capabilities.cultural_transformation_designer import CulturalTransformationDesigner
from capabilities.sustainability_impact_simulator import SustainabilityImpactSimulator
from capabilities.brand_sentiment_orchestrator import BrandSentimentOrchestrator
from capabilities.customer_support_chatbot_builder import CustomerSupportChatbotBuilder
from capabilities.regulatory_change_manager import RegulatoryChangeManager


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


# ── crisis_simulation_response_architect ──────────────────────────────────

class TestCrisisArchitect:
	def test_phases_and_severity_normalised(self):
		ai = _FakeAI({
			'response_phases': [
				{'phase': 'Contain', 'actions': ['isolate', 'isolate', ' '], 'responsible_parties': 'Security'},
				'not-a-phase',
			],
			'impact_assessment': {'severity_level': 'APOCALYPTIC'},
			'external_factors': [],
		})
		out = CrisisSimulationResponseArchitect(ai).simulate_crisis_scenario('outage', 'SaaS company', [])
		assert out['external_factors'] == ['economic_downturn']
		assert len(out['response_phases']) == 1
		assert out['response_phases'][0]['actions'] == ['isolate']
		assert out['response_phases'][0]['responsible_parties'] == ['Security']
		assert out['immediate_actions'] == ['isolate']
		assert out['impact_assessment']['severity_level'] == 'medium'
		assert any('severity_level' in w for w in out['warnings'])

	def test_empty_crisis_type_rejected(self):
		with pytest.raises(CapabilityInputError):
			CrisisSimulationResponseArchitect(_FakeAI({})).simulate_crisis_scenario('', 'org')


# ── website_creator ───────────────────────────────────────────────────────

class TestWebsiteCreator:
	def test_requested_pages_are_all_present(self):
		ai = _FakeAI({
			'pages': {'homepage': {'headline': 'H', 'seo_keywords': 'a, b'}},
			'navigation_structure': 'Home',
		})
		out = WebsiteCreator(ai).generate_website_content(
			'Sell consulting', 'CTOs', ['homepage', 'about_us'],
		)
		assert set(out['pages']) == {'homepage', 'about_us'}
		assert out['pages']['homepage']['seo_keywords'] == ['a', 'b']
		assert out['missing_pages'] == ['about_us']
		assert out['navigation_structure'] == ['Home']
		assert any('about_us' in w for w in out['warnings'])

	def test_empty_purpose_rejected(self):
		with pytest.raises(CapabilityInputError):
			WebsiteCreator(_FakeAI({})).generate_website_content('', 'audience')


# ── cultural_transformation_designer ──────────────────────────────────────

class TestCulturalTransformation:
	def test_phases_normalised_and_timeline_clamped(self):
		ai = _FakeAI({
			'transformation_phases': [
				{'key_initiatives': 'town halls', 'success_metrics': ['trust'], 'change_agents': ['CEO']},
			],
			'timeline_months': 999,
		})
		out = CulturalTransformationDesigner(ai).design_cultural_transformation_plan(
			'siloed', 'collaborative',
		)
		assert out['transformation_phases'][0]['phase_name'] == 'Phase 1'
		assert out['transformation_phases'][0]['key_initiatives'] == ['town halls']
		assert out['timeline_months'] == 60

	def test_empty_descriptions_rejected(self):
		with pytest.raises(CapabilityInputError):
			CulturalTransformationDesigner(_FakeAI({})).design_cultural_transformation_plan('', 'x')


# ── sustainability_impact_simulator ───────────────────────────────────────

class TestSustainabilitySimulator:
	def test_impacts_normalised_and_missing_category_reported(self):
		ai = _FakeAI({
			'impact_assessment': {
				'carbon_footprint': {'estimated_value': '12.5', 'severity': 'CATASTROPHIC', 'unit': 'tCO2e'},
			},
			'overall_sustainability_score': 500,
			'improvement_opportunities': [
				{'action': 'solar', 'estimated_reduction_percent': 150},
				{'action': ''},
			],
		})
		out = SustainabilityImpactSimulator(ai).simulate_environmental_impact(
			'cradle to grave', ['carbon_footprint', 'water_usage'],
		)
		assert out['impact_assessment']['carbon_footprint']['estimated_value'] == 12.5
		assert out['impact_assessment']['carbon_footprint']['severity'] == 'medium'
		assert out['impact_assessment']['water_usage']['estimated_value'] is None
		assert out['overall_sustainability_score'] == 100.0
		assert out['improvement_opportunities'] == [
			{'action': 'solar', 'estimated_reduction_percent': 100.0, 'implementation_cost': ''},
		]
		assert any('water_usage' in w for w in out['warnings'])

	def test_empty_lifecycle_rejected(self):
		with pytest.raises(CapabilityInputError):
			SustainabilityImpactSimulator(_FakeAI({})).simulate_environmental_impact(' ')


# ── brand_sentiment_orchestrator ──────────────────────────────────────────

class TestBrandSentiment:
	def test_sentiment_and_sources_normalised(self):
		ai = _FakeAI({
			'overall_sentiment': 'glowing',
			'sentiment_score': 5,
			'source_breakdown': {'social_media': {'sentiment': 'ECSTATIC', 'key_themes': 'speed'}},
		})
		out = BrandSentimentOrchestrator(ai, _Search(fail=True)).analyze_brand_sentiment(
			'Acme', ['social_media', 'news_articles'],
		)
		assert out['overall_sentiment'] == 'mixed'
		assert out['sentiment_score'] == 1.0
		assert out['source_breakdown']['social_media']['sentiment'] == 'neutral'
		assert out['source_breakdown']['social_media']['key_themes'] == ['speed']
		assert out['source_breakdown']['news_articles']['sentiment'] == 'neutral'
		assert any('search unavailable' in w for w in out['warnings'])
		assert any('news_articles' in w for w in out['warnings'])

	def test_empty_brand_rejected(self):
		with pytest.raises(CapabilityInputError):
			BrandSentimentOrchestrator(_FakeAI({}), _Search()).analyze_brand_sentiment('')


# ── customer_support_chatbot_builder ──────────────────────────────────────

class TestChatbotBuilder:
	def test_intents_deduped_and_flows_normalised(self):
		ai = _FakeAI({
			'intents': [
				{'intent_name': 'reset', 'example_utterances': 'password', 'follow_up_actions': ['email']},
				{'intent_name': 'reset', 'example_utterances': ['dupe']},
				{'intent_name': ''},
			],
			'conversation_flows': [
				{'trigger': 'reset', 'steps': [{'message': 'Where?', 'user_options': 'portal'}]},
			],
		})
		out = CustomerSupportChatbotBuilder(ai).design_chatbot_flow(
			'account access', ['forgot password'], 'friendly',
		)
		assert len(out['intents']) == 1
		assert out['intents'][0]['example_utterances'] == ['password']
		assert out['intents'][0]['follow_up_actions'] == ['email']
		assert out['conversation_flows'][0]['steps'] == [
			{'message': 'Where?', 'user_options': ['portal']},
		]

	def test_empty_queries_rejected(self):
		with pytest.raises(CapabilityInputError):
			CustomerSupportChatbotBuilder(_FakeAI({})).design_chatbot_flow('area', [], 'persona')


# ── regulatory_change_manager ─────────────────────────────────────────────

class TestRegulatoryChangeManager:
	def test_changes_normalised_sorted_and_deadlines_derived(self):
		ai = _FakeAI({
			'recent_changes': [
				{'regulation_name': 'GDPR-2', 'effective_date': 'not-a-date', 'impact_level': 'SEVERE'},
				{'regulation_name': 'AI Act', 'effective_date': '2027-08-02', 'impact_level': 'high',
				 'required_actions': 'document'},
				{'regulation_name': ''},
			],
		})
		out = RegulatoryChangeManager(ai, _Search(fail=True)).monitor_regulatory_changes(
			'fintech', 'EU',
		)
		changes = out['recent_changes']
		assert [c['regulation_name'] for c in changes] == ['AI Act', 'GDPR-2']
		assert changes[1]['effective_date'] == ''
		assert changes[1]['impact_level'] == 'medium'
		assert changes[0]['required_actions'] == ['document']
		assert out['compliance_deadlines'] == [
			{'regulation_name': 'AI Act', 'effective_date': '2027-08-02'},
		]
		assert any('search unavailable' in w for w in out['warnings'])
		assert any('effective_date' in w for w in out['warnings'])

	def test_empty_region_rejected(self):
		with pytest.raises(CapabilityInputError):
			RegulatoryChangeManager(_FakeAI({}), _Search()).monitor_regulatory_changes('fintech', ' ')
