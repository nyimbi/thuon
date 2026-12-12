# tests/ci/test_capability_tranche9_upgrade.py
"""Tranche-9 upgrades: topic, IP, consistency, comms, M&A, FX, proposals."""

import json

import pytest

from core.capability_support import CapabilityInputError
from capabilities.blog_topic_researcher import BlogTopicResearcher
from capabilities.intellectual_property_strategist import IntellectualPropertyStrategist
from capabilities.rfp_consistency_checker import RFPConsistencyChecker
from capabilities.internal_communications_automator import InternalCommunicationsAutomator
from capabilities.ma_target_profiler import MATargetProfiler
from capabilities.proposal_compositor import ProposalCompositor
from tools.fx_rates import FXRatesTool, _cross_rates, _filter_rates


class _FakeAI:
	def __init__(self, payload):
		self.payload = json.dumps(payload) if not isinstance(payload, str) else payload

	def generate_text(self, prompt: str, generation_parameters: dict | None = None) -> str:
		return self.payload


class _Search:
	def __init__(self, fail: bool = False):
		self.fail = fail

	def search(self, query: str, num_results: int = 5):
		if self.fail:
			raise RuntimeError('search down')
		return [{'title': 'T', 'body': 'B'}]


class _Templates:
	def __init__(self, templates: dict | None = None):
		self.templates = templates or {}
		self.written: tuple | None = None

	def get_template(self, name: str):
		return self.templates.get(name)

	def generate_document_from_template_string(self, content, data, fmt, path):
		self.written = (content, data, fmt, path)
		return True


# ── blog_topic_researcher ────────────────────────────────────────────────

class TestBlogTopicResearcher:
	def test_topics_normalised_and_capped(self):
		ai = _FakeAI({'topics': [
			{'title': 'A', 'competition_level': 'EXTREME', 'search_intent': 'weird'},
			{'title': 'a'},
			{'title': ''},
		]})
		out = BlogTopicResearcher(ai, _Search(fail=True)).research('AI agents', num_topics=1)
		assert len(out['topics']) == 1
		assert out['topics'][0]['competition_level'] == 'medium'
		assert out['topics'][0]['search_intent'] == 'informational'
		assert any('duplicate topic' in w for w in out['warnings'])
		assert any('search unavailable' in w for w in out['warnings'])

	def test_empty_domain_rejected(self):
		with pytest.raises(CapabilityInputError):
			BlogTopicResearcher(_FakeAI({}), _Search()).research(' ')


# ── intellectual_property_strategist ────────────────────────────────────

class TestIPStrategist:
	def test_jurisdictions_normalised_and_failures_reported(self, monkeypatch):
		monkeypatch.setattr(
			'core.data_sources.patents.search_patents',
			lambda *a, **k: (_ for _ in ()).throw(RuntimeError('patent api down')),
		)
		ai = _FakeAI({
			'landscape_summary': 'summary',
			'jurisdiction_analysis': {'US': {'activity_level': 'high', 'key_players': 'Acme'}},
		})
		out = IntellectualPropertyStrategist(ai, _Search(fail=True)).conduct_patent_landscape_analysis(
			['battery'], ['us', 'EP'],
		)
		assert out['jurisdictions'] == ['US', 'EP']
		assert out['jurisdiction_analysis']['US']['key_players'] == ['Acme']
		assert out['jurisdiction_analysis']['EP'] == {
			'activity_level': '', 'key_players': [], 'notable_patents': [],
		}
		assert out['patents_retrieved'] == 0
		assert any('patent data source unavailable' in w for w in out['warnings'])
		assert any('search unavailable' in w for w in out['warnings'])

	def test_empty_keywords_rejected(self):
		with pytest.raises(CapabilityInputError):
			IntellectualPropertyStrategist(_FakeAI({}), _Search()).conduct_patent_landscape_analysis([])


# ── rfp_consistency_checker ─────────────────────────────────────────────

class TestConsistencyChecker:
	def test_issues_normalised_and_scores_clamped(self):
		ai = _FakeAI({
			'issues': [
				{'description': 'gap', 'type': 'ALIEN', 'severity': 'URGENT'},
				{'type': 'coverage_gap'},
			],
			'coverage_pct': 150,
			'red_team_score': -5,
			'improvement_priorities': ['a', 'b', 'c', 'd'],
		})
		out = RFPConsistencyChecker(ai).check({'Technical': 'text'}, 'matrix')
		assert len(out['issues']) == 1
		assert out['issues'][0]['type'] == 'weak_argument'
		assert out['issues'][0]['severity'] == 'medium'
		assert out['coverage_pct'] == 100.0
		assert out['red_team_score'] == 0.0
		assert out['improvement_priorities'] == ['a', 'b', 'c']

	def test_empty_sections_rejected(self):
		with pytest.raises(ValueError):
			RFPConsistencyChecker(_FakeAI({})).check({})


# ── internal_communications_automator ───────────────────────────────────

class TestInternalComms:
	def test_missing_template_warns_and_skips_write(self):
		templates = _Templates()
		out = InternalCommunicationsAutomator(_FakeAI({
			'body': 'hello', 'key_messages': 'k', 'follow_up_date': 'not-a-date',
		}), templates).draft_internal_communication('announcement', {'x': 1}, 'staff')
		assert out['status'] == 'template_missing'
		assert out['output_path'] is None
		assert out['follow_up_date'] == ''
		assert templates.written is None
		assert any('no matching template' in w for w in out['warnings'])
		assert any('follow_up_date' in w for w in out['warnings'])

	def test_template_writes_document(self):
		templates = _Templates({'internal_memo': {'content': '# {{ subject }}'}})
		out = InternalCommunicationsAutomator(_FakeAI({'body': 'hello'}), templates).draft_internal_communication(
			'memo', {}, 'staff', output_path='out.md',
		)
		assert out['status'] == 'ok'
		assert out['output_path'] == 'out.md'
		assert templates.written[2] == 'md'

	def test_bad_extension_skips_write(self):
		templates = _Templates({'internal_memo': {'content': 'x'}})
		out = InternalCommunicationsAutomator(_FakeAI({'body': 'hello'}), templates).draft_internal_communication(
			'memo', {}, 'staff', output_path='out.exe',
		)
		assert out['output_path'] is None
		assert any('unsupported output extension' in w for w in out['warnings'])


# ── ma_target_profiler ──────────────────────────────────────────────────

class TestMATargetProfiler:
	def test_fields_normalised_and_failures_reported(self, monkeypatch):
		monkeypatch.setattr(
			'core.data_sources.sec_edgar.search_company_cik',
			lambda *a, **k: (_ for _ in ()).throw(RuntimeError('edgar down')),
		)
		ai = _FakeAI({
			'executive_summary': 'summary',
			'financials': 'not a dict',
			'synergy_opportunities': 'one synergy',
		})
		out = MATargetProfiler(ai, _Search(fail=True)).profile_ma_target('Acme')
		assert out['financials'] == {}
		assert out['synergy_opportunities'] == ['one synergy']
		assert out['edgar_enrichment'] == 'unavailable'
		assert any('SEC EDGAR unavailable' in w for w in out['warnings'])
		assert any('search unavailable' in w for w in out['warnings'])

	def test_empty_target_rejected(self):
		with pytest.raises(CapabilityInputError):
			MATargetProfiler(_FakeAI({}), _Search()).profile_ma_target('')


# ── fx_rates ────────────────────────────────────────────────────────────

class TestFXRates:
	def test_invalid_base_rejected_without_network(self):
		out = FXRatesTool().get_rates(base='U$D')
		assert out['status'] == 'error'
		assert 'invalid base currency' in out['error']

	def test_cross_rates(self):
		rates = _cross_rates({'EUR': 1.0, 'USD': 1.1, 'KES': 150.0}, 'USD')
		assert 'USD' not in rates
		assert rates['EUR'] == round(1 / 1.1, 6)
		assert rates['KES'] == round(150 / 1.1, 6)

	def test_filter_reports_unknown(self):
		filtered, unknown = _filter_rates({'USD': 1.0, 'KES': 2.0}, ['usd', 'GBP'])
		assert filtered == {'USD': 1.0}
		assert unknown == ['GBP']


# ── proposal_compositor ────────────────────────────────────────────────

class TestProposalCompositor:
	def test_sections_rendered_and_written(self):
		templates = _Templates({'business_proposal': {'content': '# {{ proposal_title }}'}})
		out = ProposalCompositor(_FakeAI({
			'executive_summary': 'sum', 'timeline': 'Q1-Q2',
		}), templates).compose_proposal('business', {'client_name': 'Acme'})
		assert out['status'] == 'ok'
		assert out['output_path'] == 'ai_proposal.docx'
		assert 'executive_summary' in out['sections_written']
		assert '## Executive Summary\nsum' in out['content']
		assert out['proposal_title'] == 'Business Proposal'

	def test_missing_template_is_reported(self):
		out = ProposalCompositor(_FakeAI({'executive_summary': 'sum'}), _Templates()).compose_proposal(
			'business', {}, output_path='out.md',
		)
		assert out['status'] == 'template_missing'
		assert out['output_path'] is None
		assert any('no matching template' in w for w in out['warnings'])

	def test_empty_proposal_type_rejected(self):
		with pytest.raises(CapabilityInputError):
			ProposalCompositor(_FakeAI({}), _Templates()).compose_proposal('', {})
