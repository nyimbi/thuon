# tests/ci/test_capability_tranche8_upgrade.py
"""Tranche-8 upgrades: transcription, content, matrix, trends, gaps, services."""

import json

import pytest

from core.capability_support import CapabilityInputError
from core.sysadmin_types import CommandResult
from tools.whisper_transcribe import WhisperTranscriber, _normalise_segments
from capabilities.blog_outliner import BlogOutliner
from capabilities.rfp_compliance_matrix_builder import RFPComplianceMatrixBuilder
from capabilities.social_trend_researcher import SocialTrendResearcher
from capabilities.website_gap_analyzer import WebsiteGapAnalyzer
from capabilities.service_manager import ServiceManager
from capabilities.service_status_checker import ServiceStatusChecker, _parse_status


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


class _Server:
	def __init__(self, hostname: str = 'web-1', ip: str = '10.0.0.1'):
		self.hostname = hostname
		self.ip = ip


class _Inventory:
	def __init__(self, servers):
		self.servers = servers

	def resolve(self, host):
		return self.servers


class _Fleet:
	def __init__(self, results):
		self.results = results
		self.calls: list[tuple] = []

	def __call__(self, servers, cmd, timeout=30):
		self.calls.append((servers, cmd, timeout))
		return self.results


# ── whisper_transcriber ──────────────────────────────────────────────────

class TestWhisperTranscriber:
	def test_segments_normalised_and_sorted(self):
		out = _normalise_segments([
			{'start': '2', 'end': '1', 'text': ' b '},
			{'start': 0, 'end': 1, 'text': ''},
			'garbage',
			{'start': '1', 'end': '3', 'text': 'a'},
		])
		assert [s['text'] for s in out] == ['a', 'b']
		assert out[1] == {'start': 2.0, 'end': 2.0, 'text': 'b'}

	def test_empty_path_rejected(self):
		assert WhisperTranscriber().transcribe('')['status'] == 'error'

	def test_missing_file_rejected(self):
		assert WhisperTranscriber().transcribe('/no/such/audio.mp3')['status'] == 'error'

	def test_invalid_language_rejected(self, tmp_path):
		audio = tmp_path / 'a.wav'
		audio.write_bytes(b'x')
		out = WhisperTranscriber().transcribe(str(audio), language='english words')
		assert out['status'] == 'error'
		assert 'language' in out['error']

	def test_unknown_model_rejected(self, tmp_path):
		audio = tmp_path / 'a.wav'
		audio.write_bytes(b'x')
		out = WhisperTranscriber().transcribe(str(audio), model_size='gigantic')
		assert out['status'] == 'error'
		assert 'model_size' in out['error']


# ── blog_outliner ────────────────────────────────────────────────────────

class TestBlogOutliner:
	def test_outline_normalised_and_word_count_summed(self):
		ai = _FakeAI({'outline': [
			{'heading': 'Intro', 'word_target': '100', 'subheadings': 'why'},
			{'subheadings': ['orphan']},
		], 'seo_title': ''})
		out = BlogOutliner(ai).outline('Agents', target_length=500)
		assert len(out['outline']) == 1
		assert out['outline'][0]['subheadings'] == ['why']
		assert out['estimated_word_count'] == 100
		assert out['seo_title'] == 'Agents'

	def test_empty_topic_rejected(self):
		with pytest.raises(CapabilityInputError):
			BlogOutliner(_FakeAI({})).outline('')

	def test_degraded_is_labelled(self):
		out = BlogOutliner(_FakeAI('not json')).outline('Agents')
		assert out['status'] == 'degraded'
		assert out['outline'] == []
		assert out['raw_response'] == 'not json'


# ── rfp_compliance_matrix_builder ────────────────────────────────────────

class TestComplianceMatrix:
	def test_matrix_normalised_and_totals_derived(self):
		ai = _FakeAI({'matrix': [
			{'req_id': 'L-1', 'text': 'Must do X', 'type': 'MUST', 'keywords': 'x'},
			{'req_id': 'L-1', 'text': 'Must do Y'},
			{'text': ''},
		], 'total_shall': 99})
		out = RFPComplianceMatrixBuilder(ai).build_matrix(['req'], 'RFP')
		assert [r['req_id'] for r in out['matrix']] == ['L-1', 'L-1-2']
		assert out['matrix'][0]['type'] == 'shall'
		assert out['matrix'][0]['keywords'] == ['x']
		assert out['matrix'][1]['status'] == 'to_address'
		assert out['total_shall'] == 2
		assert out['total_should'] == 0

	def test_empty_requirements_rejected(self):
		with pytest.raises(ValueError):
			RFPComplianceMatrixBuilder(_FakeAI({})).build_matrix([])
		with pytest.raises(CapabilityInputError):
			RFPComplianceMatrixBuilder(_FakeAI({})).build_matrix('  ')


# ── social_trend_researcher ─────────────────────────────────────────────

class TestSocialTrendResearcher:
	def test_trends_and_hashtags_normalised(self):
		ai = _FakeAI({
			'trends': [
				{'platform': 'LinkedIn', 'hashtags': '#AI, ai', 'engagement_type': 'WILD'},
				'bad',
			],
			'hashtag_suggestions': {'linkedin': '#x', 'other': ['y']},
		})
		out = SocialTrendResearcher(ai, _Search(fail=True)).research('agents', 'linkedin, twitter')
		assert out['platforms'] == ['linkedin', 'twitter']
		assert out['trends'][0]['platform'] == 'linkedin'
		assert out['trends'][0]['hashtags'] == ['AI']
		assert out['trends'][0]['engagement_type'] == 'educational'
		assert out['hashtag_suggestions'] == {'linkedin': ['x'], 'twitter': [], 'other': ['y']}
		assert any('search unavailable' in w for w in out['warnings'])

	def test_empty_idea_rejected(self):
		with pytest.raises(CapabilityInputError):
			SocialTrendResearcher(_FakeAI({}), _Search()).research('')


# ── website_gap_analyzer ────────────────────────────────────────────────

class TestWebsiteGapAnalyzer:
	def test_path_normalised_and_priority_capped(self):
		ai = _FakeAI({
			'missing_topics': 'pricing',
			'improvement_priority': [f'p{i}' for i in range(6)],
		})
		out = WebsiteGapAnalyzer(ai, _Search(fail=True)).analyze(
			'# About', page_path='about/', competitor_urls='https://x.example',
		)
		assert out['page_path'] == '/about'
		assert out['competitor_urls'] == ['https://x.example']
		assert out['missing_topics'] == ['pricing']
		assert len(out['improvement_priority']) == 5
		assert any('top 5' in w for w in out['warnings'])
		assert any('search unavailable' in w for w in out['warnings'])

	def test_empty_content_rejected(self):
		with pytest.raises(CapabilityInputError):
			WebsiteGapAnalyzer(_FakeAI({}), _Search()).analyze('  ')


# ── service_manager ────────────────────────────────────────────────────

class TestServiceManager:
	def test_shell_metacharacters_in_service_rejected(self):
		out = ServiceManager().manage('restart', 'caddy; rm -rf /')
		assert 'invalid service' in out['error']

	def test_dry_run_returns_planned_command(self, monkeypatch):
		import capabilities.service_manager as sm
		monkeypatch.setattr(sm, 'get_fleet_inventory', lambda: _Inventory([_Server()]))
		out = ServiceManager().manage('restart', 'caddy')
		assert out['dry_run'] is True
		assert out['planned_command'] == 'systemctl restart caddy --no-pager 2>/dev/null'
		assert out['target_hosts'] == ['web-1']

	def test_journal_lines_clamped(self, monkeypatch):
		import capabilities.service_manager as sm
		fleet = _Fleet([])
		monkeypatch.setattr(sm, 'get_fleet_inventory', lambda: _Inventory([_Server()]))
		monkeypatch.setattr(sm, 'run_on_fleet', fleet)
		ServiceManager().manage('journal', 'caddy', journal_lines=99999)
		assert '-n 1000' in fleet.calls[0][1]


# ── service_status_checker ─────────────────────────────────────────────

class TestServiceStatusChecker:
	def test_parse_status(self):
		s = _parse_status('h', '1.2.3.4', 'caddy', 'LoadState=loaded\nActiveState=active\nSubState=running')
		assert s.active_state == 'active'
		assert s.sub_state == 'running'
		assert s.load_state == 'loaded'
		assert s.reachable is True

	def test_invalid_service_rejected(self):
		out = ServiceStatusChecker().check('caddy && whoami')
		assert 'invalid service' in out['error']
		assert out['statuses'] == []

	def test_no_servers_matched(self, monkeypatch):
		import capabilities.service_status_checker as sc
		monkeypatch.setattr(sc, 'get_fleet_inventory', lambda: _Inventory([]))
		out = ServiceStatusChecker().check('caddy')
		assert 'No servers matched' in out['error']

	def test_counts_from_fleet_results(self, monkeypatch):
		import capabilities.service_status_checker as sc
		fleet = _Fleet([
			CommandResult(
				hostname='web-1', ip='10.0.0.1', command='c',
				stdout='LoadState=loaded\nActiveState=active\nSubState=running', success=True,
			),
			CommandResult(
				hostname='web-2', ip='10.0.0.2', command='c',
				stdout='', stderr='ssh failed', success=False,
			),
		])
		monkeypatch.setattr(sc, 'get_fleet_inventory', lambda: _Inventory([_Server(), _Server('web-2')]))
		monkeypatch.setattr(sc, 'run_on_fleet', fleet)
		out = ServiceStatusChecker().check('caddy')
		assert out['running_count'] == 1
		assert out['statuses'][1]['reachable'] is False
		assert out['statuses'][1]['error'] == 'ssh failed'
