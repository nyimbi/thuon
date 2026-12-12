# tests/ci/test_capability_tranche13_upgrade.py
"""Tranche-13 upgrades: bid calendar, judge, win probability, consulting engine."""

import json
import re
from datetime import date, timedelta

import pytest

from core.capability_support import CapabilityInputError
from capabilities.bid_calendar_builder import BidCalendarBuilder
from capabilities.capability_judge import CapabilityJudge, _parse_judge_response
from capabilities.proposal_win_probability import ProposalWinProbability
from capabilities.consulting_research_engine import ConsultingResearchEngine


class _AI:
	def __init__(self, response: str):
		self.response = response
		self.calls = 0

	def generate_text(self, prompt: str, generation_parameters: dict | None = None) -> str:
		self.calls += 1
		return self.response


class _Store:
	def __init__(self, fail: bool = False):
		self.fail = fail
		self.trials: list[tuple] = []

	def record_trial(self, experiment_id, variant, input_text, score, judge_notes):
		if self.fail:
			raise RuntimeError('store down')
		self.trials.append((experiment_id, variant, score))

	def check_and_promote(self, experiment_id):
		return None


def _award(days_ahead: int, award_id: str = 'A1') -> dict:
	return {
		'Award ID': award_id,
		'Recipient Name': 'Acme',
		'Award Amount': 1_000_000,
		'Description': 'IT support',
		'NAICS Code': '541512',
		'NAICS Description': 'Computer Systems',
		'Awarding Agency': 'Agency',
		'Place of Performance City Code': 'Washington',
		'Place of Performance State Code': 'DC',
		'Period of Performance Current End Date': (
			date.today() + timedelta(days=days_ahead)
		).isoformat(),
	}


def _builder(awards: list[dict], payload: dict | None = None) -> BidCalendarBuilder:
	builder = BidCalendarBuilder(_AI(json.dumps(payload or {
		'recompete_likelihood': 2.5,
		'estimated_value_min': -50,
		'estimated_value_max': 200,
		'rationale': 'r',
		'action_items': ['a', 'b'],
	})))
	builder._fetch_awards = lambda codes, kws, warnings=None: awards
	return builder


# ── bid_calendar_builder ───────────────────────────────────────────────

class TestBidCalendarBuilder:
	def test_empty_naics_rejected(self):
		with pytest.raises(CapabilityInputError):
			BidCalendarBuilder(_AI('x')).build_calendar([])

	def test_enrichment_clamped(self):
		out = _builder([_award(10)]).build_calendar(['541512'])
		opp = out['opportunities'][0]
		assert opp['recompete_likelihood'] == 1.0
		assert opp['estimated_value_min'] == 0
		assert opp['estimated_value_max'] == 200
		assert out['status'] == 'success'

	def test_no_opportunities_is_degraded_sample(self):
		out = _builder([]).build_calendar(['541512'])
		assert out['status'] == 'degraded'
		assert out['opportunities'][0]['award_id'] == 'SAMPLE-0001'

	def test_bad_dates_reported(self):
		bad = _award(10, award_id='BAD')
		bad['Period of Performance Current End Date'] = 'not-a-date'
		out = _builder([bad]).build_calendar(['541512'])
		assert out['status'] == 'degraded'
		assert any('unparseable end date' in w for w in out['warnings'])

	def test_months_ahead_clamped(self):
		out = _builder([_award(400)]).build_calendar(['541512'], months_ahead=999)
		assert out['months_ahead'] == 60
		assert out['opportunities']


# ── capability_judge ───────────────────────────────────────────────────

class TestCapabilityJudge:
	def test_scores_clamped_and_strengths_capped(self):
		parsed = _parse_judge_response(json.dumps({
			'scores_a': {'relevance': 99, 'clarity': 'high'},
			'scores_b': {'relevance': 5},
			'winner': 'BOGUS',
			'strengths_a': [f's{i}' for i in range(7)],
		}), ['relevance', 'clarity'])
		assert parsed['scores_a'] == {'relevance': 10.0, 'clarity': 0.0}
		assert parsed['scores_b'] == {'relevance': 5.0, 'clarity': 0.0}
		assert parsed['winner'] == 'a'
		assert len(parsed['strengths_a']) == 5
		assert parsed['parse_failed'] is False

	def test_unparseable_response_flagged(self):
		parsed = _parse_judge_response('garbage', ['relevance'])
		assert parsed['parse_failed'] is True
		assert parsed['scores_a'] == {'relevance': 0.0}

	def test_empty_inputs_rejected(self, monkeypatch):
		monkeypatch.setattr('capabilities.capability_judge.get_ab_test_store', lambda: _Store())
		with pytest.raises(CapabilityInputError):
			CapabilityJudge(_AI('x')).judge('exp', '', 'a', 'b')

	def test_trial_failure_surfaces_warning(self, monkeypatch):
		monkeypatch.setattr('capabilities.capability_judge.get_ab_test_store', lambda: _Store(fail=True))
		ai = _AI(json.dumps({
			'scores_a': {'relevance': 8}, 'scores_b': {'relevance': 2}, 'winner': 'a',
			'rationale': 'r', 'strengths_a': ['x'], 'strengths_b': [],
		}))
		out = CapabilityJudge(ai).judge('exp', 'input', 'A', 'B', criteria='relevance')
		assert out['winner'] == 'a'
		assert out['score_a'] == 8.0
		assert any('failed to record trials' in w for w in out['warnings'])
		assert out['status'] == 'success'

	def test_ai_failure_is_degraded(self, monkeypatch):
		monkeypatch.setattr('capabilities.capability_judge.get_ab_test_store', lambda: _Store())

		class _Broken:
			def generate_text(self, prompt, generation_parameters=None):
				raise RuntimeError('down')
		out = CapabilityJudge(_Broken()).judge('exp', 'in', 'A', 'B')
		assert out['status'] == 'degraded'
		assert out['promoted'] is False


# ── proposal_win_probability ───────────────────────────────────────────

class TestWinProbability:
	def _predict(self, payload, monkeypatch, **kw):
		import capabilities.proposal_win_probability as pwp
		monkeypatch.setattr(pwp, '_load_historical', lambda **k: ({'win_rate': None, 'sample_size': 0, 'similar_outcomes': [], 'best_win_themes': []}, False))
		ai = payload if isinstance(payload, _AI) else _AI(json.dumps(payload))
		return ProposalWinProbability(ai).predict(
			scope_summary=kw.pop('scope_summary', 'scope'),
			issuer=kw.pop('issuer', 'NASA'),
			**kw,
		)

	def test_output_clamped_and_capped(self, monkeypatch):
		out = self._predict({
			'predicted_win_pct': 250, 'confidence': 'high', 'recommendation': 'ship',
			'risk_factors': [f'r{i}' for i in range(9)],
			'suggested_win_themes': [f't{i}' for i in range(9)],
			'historical_context': {'win_rate': 0.99},
		}, monkeypatch)

		assert out['predicted_win_pct'] == 100
		assert out['confidence'] == 'low'       # no history caps confidence
		assert out['recommendation'] in ('go', 'conditional-go', 'no-go')
		assert len(out['risk_factors']) == 6
		assert len(out['suggested_win_themes']) == 6
		# The DB history wins over the model rewriting it.
		assert out['historical_context']['win_rate'] is None
		assert out['status'] == 'success'

	def test_empty_scope_rejected(self, monkeypatch):
		with pytest.raises(CapabilityInputError):
			self._predict({}, monkeypatch, scope_summary='')

	def test_no_issuer_or_naics_rejected(self, monkeypatch):
		with pytest.raises(CapabilityInputError):
			self._predict({}, monkeypatch, issuer='')

	def test_unparseable_is_degraded_with_fallback_estimate(self, monkeypatch):
		out = self._predict('garbage', monkeypatch, bid_score=80)
		assert out['status'] == 'degraded'
		assert out['predicted_win_pct'] == 51     # 80 * 0.7 - 5
		assert any('could not be parsed' in w for w in out['warnings'])

	def test_non_ai_engine_rejected(self):
		with pytest.raises(TypeError):
			ProposalWinProbability(object())


# ── consulting_research_engine ─────────────────────────────────────────

class _Search:
	def search(self, query: str, num_results: int = 5):
		return [{'title': 'T', 'body': 'B'}]


class TestConsultingEngine:
	def test_empty_question_rejected(self):
		with pytest.raises(CapabilityInputError):
			ConsultingResearchEngine(_AI('x'), _Search()).research('')

	def test_invalid_report_type_and_format_fall_back(self, monkeypatch):
		engine = ConsultingResearchEngine(_AI('{"x": 1}'), _Search())
		seen = {}
		original = ConsultingResearchEngine._build_context_header

		def _capture(self, question, industry, company_context, framework):
			seen['framework'] = framework
			return original(self, question, industry, company_context, framework)

		monkeypatch.setattr(ConsultingResearchEngine, '_build_context_header', _capture)
		monkeypatch.setattr(engine, '_frame_scqa', lambda q, c: {})
		monkeypatch.setattr(engine, '_build_issue_tree', lambda q, s, c: [])
		monkeypatch.setattr(engine, '_gather_evidence', lambda b, c, i: {})
		monkeypatch.setattr(engine, '_test_hypotheses', lambda b, e, c: [])
		monkeypatch.setattr(engine, '_mece_validate', lambda b, h, c: {})
		monkeypatch.setattr(engine, '_pyramid_synthesize', lambda *a: {})
		monkeypatch.setattr(engine, '_generate_action_titles', lambda *a: [])
		monkeypatch.setattr(engine, '_quality_gate', lambda *a: {'total_score': 0})
		monkeypatch.setattr(engine, '_assemble_markdown', lambda *a: '# report')

		out = engine.research('What next?', report_type='bogus', output_format='bogus')
		assert out['status'] == 'ok'
		assert out['report_type'] == 'strategy'
		assert 'executive_summary' in out or 'full_report' in out
