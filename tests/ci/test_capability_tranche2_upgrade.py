# tests/ci/test_capability_tranche2_upgrade.py
"""Tranche-2 upgrades: seven mid-scoring capabilities."""

import json

import pytest

from core.capability_support import CapabilityInputError, text_engine
from capabilities.pre_meeting_brief import PreMeetingBrief
from capabilities.meeting_notes_extractor import MeetingNotesExtractor
from capabilities.weekly_review_generator import WeeklyReviewGenerator
from capabilities.website_seo_optimizer import WebsiteSEOOptimizer
from capabilities.CybersecurityGuardian import CybersecurityGuardian
from capabilities.LegalComplianceOfficer import LegalComplianceOfficer
from capabilities.rfp_competitor_analyst import RFPCompetitorAnalyst


class _FakeAI:
	def __init__(self, response: str = ''):
		self.response = response
		self.prompts: list[str] = []

	def generate_text(self, prompt: str, generation_parameters: dict | None = None) -> str:
		self.prompts.append(prompt)
		return self.response


class _LegacyAI:
	"""Only exposes `generate`, like some custom engines."""

	def __init__(self, response: str):
		self.response = response

	def generate(self, prompt: str) -> str:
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


# ── P0: the generate_text / generate regression ─────────────────────────────

class TestAICallAdapter:
	def test_adapter_prefers_generate_text(self):
		ai = _FakeAI('x')
		assert text_engine(ai) is ai

	def test_adapter_wraps_generate_only_engine(self):
		adapted = text_engine(_LegacyAI('hello'))
		assert adapted.generate_text('p') == 'hello'

	def test_adapter_rejects_engine_without_generation(self):
		with pytest.raises(TypeError):
			text_engine(object())

	def test_pre_meeting_brief_works_with_generate_only_engine(self, monkeypatch):
		for name in ('get_task_store', 'get_memory_store'):
			monkeypatch.setattr(
				'core.task_store.get_task_store' if name == 'get_task_store' else 'core.memory_store.get_memory_store',
				lambda: (_ for _ in ()).throw(RuntimeError('unavailable')),
			)
		brief = PreMeetingBrief(_LegacyAI('{"talking_points": ["pricing", "timeline"]}')).generate('Ana')
		assert brief['talking_points'] == ['pricing', 'timeline']
		assert brief['_meta']['duration_minutes'] == 60

	def test_meeting_notes_works_with_generate_only_engine(self, monkeypatch):
		monkeypatch.setattr('core.task_store.get_task_store', lambda: (_ for _ in ()).throw(RuntimeError('no db')))
		monkeypatch.setattr('core.calendar_store.get_calendar_store', lambda: (_ for _ in ()).throw(RuntimeError('no db')))
		monkeypatch.setattr('core.memory_store.get_memory_store', lambda: (_ for _ in ()).throw(RuntimeError('no db')))
		data = MeetingNotesExtractor(_LegacyAI(
			'{"summary": "s", "action_items": [{"task": "x"}], "decisions": []}'
		)).extract('transcript text')
		assert data['summary'] == 's'
		assert data['side_effects']['tasks']['errors']

	def test_weekly_review_works_with_generate_only_engine(self, monkeypatch):
		for name in ('_gather_rfp_context', '_gather_task_context', '_gather_calendar_context', '_gather_memory_context'):
			monkeypatch.setattr(WeeklyReviewGenerator, name, lambda self: '')
		review = WeeklyReviewGenerator(_LegacyAI(
			'{"headline": "h", "pipeline": {}, "tasks": {}}'
		)).generate('2026-12-11')
		assert review['headline'] == 'h'
		assert review['week_ending'] == '2026-12-11'


# ── rfp_competitor_analyst ──────────────────────────────────────────────────

class TestRFPCompetitorAnalyst:
	def test_names_deduped_and_graph_updates_reported(self):
		ai = _FakeAI(json.dumps({
			'known_incumbents': ['Acme', 'acme', ' ', 'Globex'],
			'likely_bidders': ['Initech'],
			'competitor_strengths': {'Acme': 'fast'},
			'differentiation_angles': ['speed'],
		}))
		out = RFPCompetitorAnalyst(ai, _Search()).analyze('Cloud RFP', issuer='NASA')
		assert out['known_incumbents'] == ['Acme', 'Globex']
		assert out['competitor_strengths'] == {'Acme': ['fast']}
		assert out['search_sources'] == 2
		assert 'graph_updates' in out
		assert out['status'] == 'success'

	def test_search_failure_becomes_warning(self):
		ai = _FakeAI('{"known_incumbents": [], "likely_bidders": []}')
		out = RFPCompetitorAnalyst(ai, _Search(fail=True)).analyze('Cloud RFP')
		assert any('search failed' in w for w in out['warnings'])

	def test_empty_title_rejected(self):
		with pytest.raises(CapabilityInputError):
			RFPCompetitorAnalyst(_FakeAI('{}'), _Search()).analyze(' ')


# ── CybersecurityGuardian ──────────────────────────────────────────────────

class TestCybersecurityGuardian:
	def test_risk_score_clamped_and_vulns_normalised(self, monkeypatch):
		monkeypatch.setattr('core.data_sources.nvd.search_cves', lambda **kw: [])
		ai = _FakeAI(json.dumps({
			'risk_score': 42,
			'vulnerabilities': [
				{'cve_id': 'CVE-2026-1234', 'severity': 'CRITICAL'},
				{'cve_id': 'CVE-2026-1234', 'severity': 'high'},
				{'cve_id': 'not-a-cve', 'severity': 'weird'},
			],
		}))
		out = CybersecurityGuardian(ai, _Search()).perform_vulnerability_scan('Flask app')
		assert out['risk_score'] == 10.0
		assert out['vulnerabilities'][0]['severity'] == 'critical'
		assert out['vulnerabilities'][1]['severity'] == 'medium'
		assert out['vulnerabilities'][1]['cve_id'] == ''
		assert any('duplicate CVE' in w for w in out['warnings'])
		assert any('malformed CVE' in w for w in out['warnings'])

	def test_invalid_scan_type_falls_back_to_quick(self, monkeypatch):
		monkeypatch.setattr('core.data_sources.nvd.search_cves', lambda **kw: [])
		out = CybersecurityGuardian(_FakeAI('{"vulnerabilities": []}'), _Search()).perform_vulnerability_scan(
			'Flask app', 'bogus',
		)
		assert out['scan_type'] == 'quick'


# ── LegalComplianceOfficer ─────────────────────────────────────────────────

class TestLegalComplianceOfficer:
	def test_failed_chunks_are_reported_and_score_clamped(self):
		scripted = _ScriptedAI(
			'{"gaps": [{"clause": "x"}], "problematic_clauses": [{"clause_excerpt": "y"}]}',
			'not json',
			'{"overall_compliance_score": 150, "standards_analysis": {"GDPR": {"compliant": true}}, "legal_risk_rating": "bogus"}',
		)
		out = LegalComplianceOfficer(scripted, _Search()).review_contract_for_compliance('A' * 2600)
		assert out['chunks_analyzed'] == 2
		assert out['chunks_failed'] == [1]
		assert out['overall_compliance_score'] == 100.0
		assert out['legal_risk_rating'] == 'medium'
		assert any('could not be parsed' in w for w in out['warnings'])

	def test_empty_contract_rejected(self):
		with pytest.raises(CapabilityInputError):
			LegalComplianceOfficer(_FakeAI('{}'), _Search()).review_contract_for_compliance('  ')


# ── website_seo_optimizer ───────────────────────────────────────────────────

class TestWebsiteSEOOptimizer:
	def test_metadata_lengths_warned_and_headings_normalised(self):
		ai = _FakeAI(json.dumps({
			'optimized_content': '# Better',
			'title_tag': 'x' * 100,
			'meta_description': 'short',
			'heading_structure': [{'level': 'h9', 'text': 'Intro'}, 'Body'],
		}))
		out = WebsiteSEOOptimizer(ai).optimize('# Old', page_path='/pricing')
		assert out['canonical_url'] == '/pricing'
		assert out['heading_structure'] == [
			{'level': 'h2', 'text': 'Intro'}, {'level': 'h2', 'text': 'Body'},
		]
		assert any('title_tag' in w for w in out['warnings'])
		assert any('meta_description' in w for w in out['warnings'])

	def test_degraded_keeps_original_content(self):
		out = WebsiteSEOOptimizer(_FakeAI('garbage')).optimize('# Old')
		assert out['optimized_content'] == '# Old'
		assert out['status'] == 'degraded'
		assert out['raw_response'] == 'garbage'

	def test_empty_content_rejected(self):
		with pytest.raises(CapabilityInputError):
			WebsiteSEOOptimizer(_FakeAI('{}')).optimize('')


# ── meeting_notes_extractor ────────────────────────────────────────────────

class _TaskStore:
	def create(self, **kwargs):
		if kwargs['title'] == 'boom':
			raise RuntimeError('task db down')
		if kwargs['title'] == 'null':
			return None
		return {'id': f"id-{kwargs['title']}"}


class _Calendar:
	def create(self, **kwargs):
		if kwargs['date'] == '2026-11-01':
			raise RuntimeError('calendar down')


class _Memory:
	def __init__(self):
		self.logged: list[dict] = []

	def log_episode(self, **kwargs):
		self.logged.append(kwargs)


class TestMeetingNotesExtractor:
	def test_action_items_normalised_and_side_effects_reported(self, monkeypatch):
		monkeypatch.setattr('core.task_store.get_task_store', lambda: _TaskStore())
		monkeypatch.setattr('core.calendar_store.get_calendar_store', lambda: _Calendar())
		memory = _Memory()
		monkeypatch.setattr('core.memory_store.get_memory_store', lambda: memory)

		ai = _FakeAI(json.dumps({
			'summary': 's',
			'decisions': [],
			'action_items': [
				{'task': 'ship it', 'priority': 9, 'deadline': 'not-a-date'},
				{'task': 'boom'},
				{'task': 'null'},
				{'task': ''},
			],
			'follow_up_dates': [
				{'title': 'f1', 'date': '2026-11-01'},
				{'title': 'f2', 'date': '2026-12-20'},
				{'title': 'bad', 'date': 'soon'},
			],
		}))
		data = MeetingNotesExtractor(ai).extract('a transcript', meeting_title='Sync')

		assert data['action_items'][0]['priority'] == 3
		assert data['action_items'][0]['deadline'] == ''
		assert data['task_ids'] == ['id-ship it']
		assert any('boom' in e for e in data['side_effects']['tasks']['errors'])
		assert any('returned None' in e for e in data['side_effects']['tasks']['errors'])
		assert data['side_effects']['calendar']['created'] == ['2026-12-20']
		assert any('calendar down' in e for e in data['side_effects']['calendar']['errors'])
		assert data['side_effects']['memory']['logged'] is True

	def test_empty_transcript_rejected(self):
		with pytest.raises(CapabilityInputError):
			MeetingNotesExtractor(_FakeAI('{}')).extract('   ')


# ── weekly_review_generator ────────────────────────────────────────────────

class TestWeeklyReviewGenerator:
	def _no_stores(self, monkeypatch):
		for name in ('_gather_rfp_context', '_gather_task_context', '_gather_calendar_context', '_gather_memory_context'):
			monkeypatch.setattr(WeeklyReviewGenerator, name, lambda self: '')

	def test_deterministic_fields_are_forced(self, monkeypatch):
		self._no_stores(monkeypatch)
		ai = _FakeAI(json.dumps({
			'week_ending': '1999-01-01',
			'headline': 'Good week',
			'pipeline': {'active_rfps': -3},
			'tasks': {'overdue': 'x'},
			'risks_and_blockers': [{'risk': 'r', 'severity': 'apocalyptic'}],
			'metrics_snapshot': {'rfps_active': -1},
		}))
		out = WeeklyReviewGenerator(ai).generate('2026-12-11')
		assert out['week_ending'] == '2026-12-11'
		assert out['week_start'] == '2026-12-05'
		assert out['pipeline']['active_rfps'] == 0
		assert out['tasks']['overdue'] == 0
		assert out['risks_and_blockers'][0]['severity'] == 'medium'
		assert out['metrics_snapshot']['rfps_active'] == 0

	def test_invalid_week_ending_rejected(self, monkeypatch):
		self._no_stores(monkeypatch)
		with pytest.raises(CapabilityInputError):
			WeeklyReviewGenerator(_FakeAI('{}')).generate('last friday')

	def test_degraded_response_keeps_raw_text(self, monkeypatch):
		self._no_stores(monkeypatch)
		out = WeeklyReviewGenerator(_FakeAI('garbage')).generate('2026-12-11')
		assert out['status'] == 'degraded'
		assert out['raw_response'] == 'garbage'
		assert out['week_ending'] == '2026-12-11'
