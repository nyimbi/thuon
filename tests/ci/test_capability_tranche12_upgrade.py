# tests/ci/test_capability_tranche12_upgrade.py
"""Tranche-12 upgrades: company profile gen, red team, daily brief date/LLM handling."""

import json

import pytest

from core.capability_support import CapabilityInputError
from capabilities.company_profile_generator import CompanyProfileGenerator
from capabilities.proposal_red_team import ProposalRedTeam
from capabilities.daily_brief import DailyBrief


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


_FakeAI = _AI


class _LegacyAI:
	def __init__(self, response: str):
		self.response = response

	def generate(self, prompt: str) -> str:
		return self.response


class _Profile:
	def __init__(self, fail: bool = False):
		self.fail = fail
		self.reloaded = False

	def reload(self) -> None:
		if self.fail:
			raise RuntimeError('reload failed')
		self.reloaded = True


# ── company_profile_generator ───────────────────────────────────────────

class TestCompanyProfileGenerator:
	def test_empty_answers_rejected(self):
		with pytest.raises(CapabilityInputError):
			CompanyProfileGenerator(_AI('x')).generate({})

	def test_non_mapping_rejected(self):
		with pytest.raises(CapabilityInputError):
			CompanyProfileGenerator(_AI('x')).generate('not a dict')

	def test_empty_model_output_is_skipped_not_written(self, tmp_path):
		profile = _Profile()
		gen = CompanyProfileGenerator(_AI('   '), company_profile=profile)
		# point the generator at a temp dir through the profile object
		import pathlib
		profile._dir = tmp_path  # type: ignore[attr-defined]
		out = gen.generate({'company_name': 'Acme'})
		assert out['files_written'] == []
		assert len(out['skipped']) == 9
		assert out['status'] == 'error'
		assert list(tmp_path.glob('*.md')) == []

	def test_content_written_and_reload_reported(self, tmp_path):
		profile = _Profile()
		profile._dir = tmp_path  # type: ignore[attr-defined]
		out = CompanyProfileGenerator(_AI('```markdown\n# Profile\nbody\n```'), company_profile=profile).generate(
			{'company_name': 'Acme'},
		)
		assert out['total'] == 9
		assert out['status'] == 'success'
		assert profile.reloaded is True
		text = (tmp_path / 'profile.md').read_text(encoding='utf-8')
		assert text.startswith('# Profile')
		assert '```' not in text

	def test_reload_failure_is_warned(self, tmp_path):
		profile = _Profile(fail=True)
		profile._dir = tmp_path  # type: ignore[attr-defined]
		out = CompanyProfileGenerator(_AI('# X'), company_profile=profile).generate({'company': 'A'})
		assert any('reload failed' in w for w in out['warnings'])


# ── proposal_red_team ───────────────────────────────────────────────────

class TestProposalRedTeam:
	def test_criteria_and_scores_normalised(self):
		ai = _FakeAI(json.dumps({
			'criterion_scores': [
				{'criterion': 'Technical Approach', 'score': 9, 'improvement_suggestions': 'fix'},
				{'criterion': 'Price/Cost', 'score': 3},
			],
			'critical_weaknesses': 'one weakness',
			'submit_recommendation': 'ship it',
		}))
		out = ProposalRedTeam(ai).evaluate(
			{'technical_approach': 'content'},
			[{'criterion': 'Technical Approach', 'weight_pct': 60},
			 {'criterion': 'Price/Cost', 'weight_pct': 40}],
		)
		assert out['criterion_scores'][0]['score'] == 5
		assert out['criterion_scores'][0]['improvement_suggestions'] == ['fix']
		assert out['critical_weaknesses'] == ['one weakness']
		assert out['submit_recommendation'] == 'revise'
		assert out['overall_score'] == round(5 * 0.6 + 3 * 0.4, 2)
		assert out['status'] == 'success'

	def test_missing_criterion_scored_warns(self):
		out = ProposalRedTeam(_FakeAI(json.dumps({
			'criterion_scores': [{'criterion': 'Technical Approach', 'score': 4}],
		}))).evaluate({'a': 'b'}, [{'criterion': 'Technical Approach', 'weight_pct': 50},
		                            {'criterion': 'Price/Cost', 'weight_pct': 50}])
		assert any('not scored' in w for w in out['warnings'])

	def test_unparseable_evaluation_is_degraded(self):
		out = ProposalRedTeam(_FakeAI('garbage')).evaluate({'a': 'b'}, [])
		assert out['status'] == 'degraded'
		assert out['submit_recommendation'] == 'major_revision'
		assert out['raw_response'] == 'garbage'

	def test_empty_sections_rejected(self):
		with pytest.raises(ValueError):
			ProposalRedTeam(_FakeAI({})).evaluate({}, [{'criterion': 'x'}])

	def test_quick_check_validates_before_calling(self):
		ai = _FakeAI('unused')
		with pytest.raises(ValueError):
			ProposalRedTeam(ai).quick_check('   ', 'section')
		assert ai.calls == 0

	def test_quick_check_degraded(self):
		out = ProposalRedTeam(_FakeAI('garbage')).quick_check('content', 'section')
		assert out['status'] == 'degraded'
		assert out['raw_response'] == 'garbage'


# ── daily_brief ─────────────────────────────────────────────────────────

class TestDailyBrief:
	def _brief(self, ai=None) -> DailyBrief:
		return DailyBrief(ai_engine=ai or _AI('summary'))

	def test_invalid_date_rejected(self):
		with pytest.raises(CapabilityInputError):
			self._brief().generate(date_str='last friday')

	def test_generated_at_is_timezone_aware(self):
		out = self._brief().generate(include_sections=set())
		assert '+' in out['generated_at'] or out['generated_at'].endswith('+00:00')
		assert out['date']

	def test_llm_supports_generate_only_engine(self):
		brief = DailyBrief(ai_engine=_LegacyAI('{"priorities": ["ship"]}'))
		assert brief._llm('prompt') == '{"priorities": ["ship"]}'

	def test_llm_swallows_engine_errors(self):
		class _Broken:
			def generate_text(self, prompt, generation_parameters=None):
				raise RuntimeError('down')
		brief = DailyBrief(ai_engine=_Broken())
		assert brief._llm('prompt') == ''
