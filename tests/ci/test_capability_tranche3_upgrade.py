# tests/ci/test_capability_tranche3_upgrade.py
"""Tranche-3 upgrades: seven thin capabilities."""

import json

import pytest

from core.capability_support import CapabilityInputError
from core.skill_registry import SkillRegistry
from capabilities.skill_hub import SkillHub
from capabilities.website_section_writer import WebsiteSectionWriter
from capabilities.social_post_writer import SocialPostWriter
from capabilities.blog_section_writer import BlogSectionWriter
from capabilities.rfp_customer_researcher import RFPCustomerResearcher
from capabilities.course_creator import CourseCreator
from capabilities.supply_chain_resilience_planner import SupplyChainResiliencePlanner


class _FakeAI:
	def __init__(self, response: str = ''):
		self.response = response
		self.prompts: list[str] = []

	def generate_text(self, prompt: str, generation_parameters: dict | None = None) -> str:
		self.prompts.append(prompt)
		return self.response


class _ScriptedAI:
	def __init__(self, *responses: str):
		self.responses = list(responses)
		self.calls = 0

	def generate_text(self, prompt: str, generation_parameters: dict | None = None) -> str:
		response = self.responses[min(self.calls, len(self.responses) - 1)]
		self.calls += 1
		return response


class _Search:
	def __init__(self, fail: bool = False):
		self.fail = fail

	def search(self, query: str, num_results: int = 5):
		if self.fail:
			raise RuntimeError('search down')
		return [{'title': 'T', 'body': 'B'}]


# ── skills_run ─────────────────────────────────────────────────────────────

class TestSkillsRun:
	def test_empty_skill_rejected(self):
		with pytest.raises(CapabilityInputError):
			SkillHub().run_skill('  ')

	def test_unknown_skill_without_instruction(self):
		SkillRegistry.reset()
		try:
			out = SkillHub().run_skill('definitely-not-a-skill')
		finally:
			SkillRegistry.reset()
		assert out['status'] == 'error'
		assert 'unknown skill' in out['error']
		assert out['skill'] == 'definitely-not-a-skill'

	def test_runner_error_is_returned_not_raised(self):
		SkillRegistry.reset()
		try:
			out = SkillHub(_FakeAI('x')).run_skill('definitely-not-a-skill', 'do it')
		finally:
			SkillRegistry.reset()
		assert out['status'] == 'error'
		assert 'unknown skill' in out['error'].lower()

	def test_known_skill_runs_and_is_annotated(self):
		SkillRegistry.reset()
		try:
			registry = SkillRegistry.get_instance()
			registry.bootstrap(
				{'demo_skill': {'description': 'demo', 'module': '', 'method': '', 'params': []}},
				{},
			)
			out = SkillHub(_FakeAI('answer text')).run_skill('demo_skill', 'do the thing')
		finally:
			SkillRegistry.reset()
		assert out['skill'] == 'demo_skill'
		assert out['result'] == 'answer text'
		assert out['status'] == 'success'


# ── website_section_writer ─────────────────────────────────────────────────

class TestWebsiteSectionWriter:
	def test_output_normalised(self):
		ai = _FakeAI(json.dumps({
			'new_content': 'hello world foo',
			'seo_keywords': ['#a', 'a', 'b'],
			'change_summary': 'c',
		}))
		out = WebsiteSectionWriter(ai).write('Hero')
		assert out['word_count'] == 3
		assert out['seo_keywords'] == ['a', 'b']
		assert out['status'] == 'success'

	def test_degraded_keeps_raw_content(self):
		out = WebsiteSectionWriter(_FakeAI('raw copy')).write('Hero')
		assert out['new_content'] == 'raw copy'
		assert out['status'] == 'degraded'
		assert out['raw_response'] == 'raw copy'

	def test_empty_section_rejected(self):
		with pytest.raises(CapabilityInputError):
			WebsiteSectionWriter(_FakeAI('{}')).write('')


# ── social_post_writer ─────────────────────────────────────────────────────

class TestSocialPostWriter:
	def test_platform_fallback_and_counts_recomputed(self):
		ai = _FakeAI(json.dumps({
			'post_text': 'x' * 300,
			'hashtags': ['#AI', 'ai', 'ML'],
			'character_count': 1,
			'platform': 'linkedin',
		}))
		out = SocialPostWriter(ai).write('idea', platform='myspace')
		assert out['platform'] == 'linkedin'
		assert out['character_count'] == 300
		assert out['hashtags'] == ['AI', 'ML']
		assert any('unknown platform' in w for w in out['warnings'])

	def test_twitter_over_limit_without_thread_warns(self):
		ai = _FakeAI(json.dumps({'post_text': 'x' * 300}))
		out = SocialPostWriter(ai).write('idea', platform='twitter')
		assert any('exceeds 280' in w for w in out['warnings'])

	def test_empty_idea_rejected(self):
		with pytest.raises(CapabilityInputError):
			SocialPostWriter(_FakeAI('{}')).write('')


# ── blog_section_writer ────────────────────────────────────────────────────

class TestBlogSectionWriter:
	def test_word_target_clamped_and_short_warning(self):
		ai = _FakeAI(json.dumps({'content': 'short', 'sections_written': 'Intro'}))
		out = BlogSectionWriter(ai).write('Intro', word_target=1)
		assert '~50 words' in ai.prompts[0]
		assert out['word_count'] == 1
		assert out['sections_written'] == ['Intro']
		assert any('below the 50-word target' in w for w in out['warnings'])

	def test_heading_required_for_section(self):
		with pytest.raises(CapabilityInputError):
			BlogSectionWriter(_FakeAI('{}')).write('')

	def test_degraded_uses_raw_response(self):
		out = BlogSectionWriter(_FakeAI('raw section')).write('Intro')
		assert out['content'] == 'raw section'
		assert out['status'] == 'degraded'


# ── rfp_customer_researcher ────────────────────────────────────────────────

class _Signal:
	def inject_into_context(self, kind, **kwargs):
		raise RuntimeError('signals down')


class TestRFPCustomerResearcher:
	def test_lists_normalised_and_failures_reported(self, monkeypatch):
		monkeypatch.setattr(
			'core.crm_store.get_crm_store',
			lambda: (_ for _ in ()).throw(RuntimeError('crm down')),
		)
		ai = _FakeAI(json.dumps({
			'strategic_priorities': ['Modernise', 'modernise', ' '],
			'pain_points': ['Slow procurement'],
			'recent_news': 'single item',
		}))
		out = RFPCustomerResearcher(ai, _Search(fail=True), _Signal()).research('NASA')
		assert out['strategic_priorities'] == ['Modernise']
		assert out['recent_news'] == ['single item']
		assert any('search failed' in w for w in out['warnings'])
		assert any('market signals unavailable' in w for w in out['warnings'])
		assert any('CRM lookup unavailable' in w for w in out['warnings'])

	def test_empty_issuer_rejected(self):
		with pytest.raises(CapabilityInputError):
			RFPCustomerResearcher(_FakeAI('{}'), _Search()).research(' ')


# ── course_creator ─────────────────────────────────────────────────────────

class TestCourseCreator:
	def test_modules_renumbered_and_hours_summed(self):
		ai = _ScriptedAI(
			json.dumps({
				'course_title': 'T',
				'modules': [
					{'title': 'M1', 'duration_hours': '2', 'topics': ['a']},
					{'title': '', 'duration_hours': 1},
					{'title': 'M2', 'duration_hours': 3},
				],
			}),
			'[{"module_number": 1, "assessments": [{"type": "quiz"}]}]',
		)
		out = CourseCreator(ai).design_course_outline('Topic', ['obj'], 'Audience', duration_hours=10)
		assert [m['module_number'] for m in out['modules']] == [1, 2]
		assert out['total_duration_hours'] == 5.0
		assert out['module_assessments'][0]['module_number'] == 1

	def test_unparseable_assessments_warn(self):
		ai = _ScriptedAI(json.dumps({'modules': [{'title': 'M1', 'duration_hours': 2}]}), 'garbage')
		out = CourseCreator(ai).design_course_outline('Topic', ['obj'], 'Audience')
		assert out['module_assessments'] == []
		assert any('assessments could not be parsed' in w for w in out['warnings'])

	def test_empty_objectives_rejected(self):
		with pytest.raises(CapabilityInputError):
			CourseCreator(_FakeAI('{}')).design_course_outline('Topic', [], 'Audience')


# ── supply_chain_resilience_planner ────────────────────────────────────────

class TestSupplyChainResiliencePlanner:
	def test_risk_entries_normalised(self):
		ai = _FakeAI(json.dumps({
			'risk_assessment': [
				{'risk_factor': 'geopolitical', 'likelihood': 'EXTREME', 'impact': 'high',
				 'risk_score': 99, 'current_signals': 'x', 'mitigation_strategies': ['m']},
				{'risk_factor': '', 'risk_score': 3},
			],
			'overall_resilience_score': -4,
		}))
		out = SupplyChainResiliencePlanner(ai, _Search()).assess_supply_chain_risks('Ports and suppliers')
		assert len(out['risk_assessment']) == 1
		risk = out['risk_assessment'][0]
		assert risk['likelihood'] == 'medium'
		assert risk['impact'] == 'high'
		assert risk['risk_score'] == 10.0
		assert risk['current_signals'] == []
		assert risk['mitigation_strategies'] == ['m']
		assert out['overall_resilience_score'] == 1.0
		assert any('dropped risk entry' in w for w in out['warnings'])

	def test_search_failure_warns(self):
		out = SupplyChainResiliencePlanner(
			_FakeAI('{"risk_assessment": []}'), _Search(fail=True),
		).assess_supply_chain_risks('Ports')
		assert any('search' in w for w in out['warnings'])

	def test_empty_description_rejected(self):
		with pytest.raises(CapabilityInputError):
			SupplyChainResiliencePlanner(_FakeAI('{}'), _Search()).assess_supply_chain_risks('')
