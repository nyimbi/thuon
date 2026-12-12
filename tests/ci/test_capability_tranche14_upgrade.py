# tests/ci/test_capability_tranche14_upgrade.py
"""Tranche-14 upgrades: talent, logs, code, section writer, ingester, planner."""

import json

import pytest

from core.capability_support import CapabilityInputError
from capabilities.talent_analytics_succession_forecaster import TalentAnalyticsSuccessionForecaster
from capabilities.log_analyzer import LogAnalyzer, _build_log_cmd
from capabilities.code_writer import CodeWriter
from capabilities.rfp_section_writer import RFPSectionWriter
from capabilities.rfp_ingester import RFPIngester
from capabilities.pipeline_planner import PipelinePlanner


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


class _Handler:
	def __init__(self, rows=None, fail: bool = False):
		self.rows = rows or []
		self.fail = fail

	def fetch_data(self, table: str):
		if self.fail:
			raise RuntimeError('db down')
		return self.rows


# ── talent_analytics ────────────────────────────────────────────────────

class TestTalentAnalytics:
	def _run(self, payload, handler=None):
		return TalentAnalyticsSuccessionForecaster(
			_AI(json.dumps(payload)), data_handler=handler,
		).predict_succession_candidates('VP Engineering', 'employees')

	def test_candidates_ranked_and_normalised(self):
		out = self._run({
			'top_candidates': [
				{'name': 'B', 'overall_score': 40, 'readiness_level': 'alien'},
				{'name': 'A', 'overall_score': 90, 'readiness_level': 'ready now'},
				{'name': 'A'},
			],
			'succession_risk_level': 'doom',
		}, _Handler([{'name': 'A'}]))
		assert [c['name'] for c in out['top_candidates']] == ['A', 'B']
		assert out['top_candidates'][0]['readiness_level'] == 'ready_now'
		assert out['top_candidates'][1]['readiness_level'] == 'not_ready'
		assert out['ready_now_count'] == 1
		assert out['succession_risk_level'] == 'medium'
		assert any('duplicate candidate' in w for w in out['warnings'])

	def test_missing_handler_and_failures_reported(self):
		out = self._run({'top_candidates': []})
		assert any('no database handler' in w for w in out['warnings'])
		out = self._run({'top_candidates': []}, _Handler(fail=True))
		assert any('failed to load' in w for w in out['warnings'])

	def test_empty_role_rejected(self):
		with pytest.raises(CapabilityInputError):
			TalentAnalyticsSuccessionForecaster(_AI('x')).predict_succession_candidates('', 'employees')


# ── log_analyzer ────────────────────────────────────────────────────────

class TestLogAnalyzer:
	def test_unit_with_shell_metacharacter_rejected(self):
		with pytest.raises(ValueError, match='invalid journal unit'):
			_build_log_cmd('journald:caddy; rm -rf /', 10, None)

	def test_path_with_traversal_rejected(self):
		with pytest.raises(ValueError, match='invalid log file path'):
			_build_log_cmd('file:/var/log/../../etc/passwd', 10, None)

	def test_grep_pattern_is_quoted(self):
		import shlex
		cmd = _build_log_cmd('journald:caddy', 10, "error'; rm -rf /")
		assert shlex.quote("error'; rm -rf /") in cmd
		# The raw payload must not survive as an unquoted command separator.
		unquoted = cmd.replace(shlex.quote("error'; rm -rf /"), '')
		assert '; rm' not in unquoted

	def test_lines_clamped(self):
		assert '-n 200' in _build_log_cmd('journald:caddy', 9999, None)

	def test_invalid_source_reported_not_executed(self, monkeypatch):
		import capabilities.log_analyzer as la

		class _Srv:
			hostname = 'web-1'
			ip = '10.0.0.1'

		class _Inv:
			def resolve(self, host):
				return [_Srv()]

		monkeypatch.setattr(la, 'get_fleet_inventory', lambda: _Inv())
		out = LogAnalyzer(_AI('x')).analyze('web-1', source='journald:bad unit;id')
		assert out['status'] == 'error'
		assert 'invalid journal unit' in out['error']


# ── code_writer ────────────────────────────────────────────────────────

class TestCodeWriter:
	def test_empty_task_rejected(self, monkeypatch):
		monkeypatch.setattr('core.agent_loop.code_agent', lambda: _ExplodingAgent())
		with pytest.raises(CapabilityInputError):
			CodeWriter(_AI('x')).write_and_run('')

	def test_unsupported_language_rejected(self, monkeypatch):
		monkeypatch.setattr('core.agent_loop.code_agent', lambda: _ExplodingAgent())
		with pytest.raises(ValueError, match='unsupported language'):
			CodeWriter(_AI('x')).write_and_run('task', language='cobol')

	def test_explain_code_normalised(self):
		ai = _AI(json.dumps({
			'summary': 'does things', 'time_complexity': 'O(n)',
			'line_by_line': [{'line_range': '1-2', 'explanation': 'setup'}, 'bad'],
			'potential_bugs': 'none',
		}))
		out = CodeWriter(ai).explain_code('x = 1')
		assert out['summary'] == 'does things'
		assert out['line_by_line'] == [{'line_range': '1-2', 'explanation': 'setup'}]
		assert out['potential_bugs'] == ['none']
		assert out['status'] == 'success'

	def test_explain_code_degraded(self):
		out = CodeWriter(_AI('raw explanation')).explain_code('x = 1')
		assert out['status'] == 'degraded'
		assert out['raw_response'] == 'raw explanation'

	def test_extract_code_variants(self):
		assert CodeWriter._extract_code('```python\nx=1\n```') == 'x=1'
		assert CodeWriter._extract_code('no fence') == ''


class _ExplodingAgent:
	def run(self, prompt):
		raise AssertionError('agent must not be called for invalid input')


# ── rfp_section_writer ─────────────────────────────────────────────────

class _Memory:
	def search_episodes(self, query, limit=3):
		raise RuntimeError('memory down')

	def log_episode(self, *args, **kwargs):
		pass


class TestRFPSectionWriter:
	def test_word_count_measured_and_lists_normalised(self):
		ai = _AI(json.dumps({
			'content': 'one two three',
			'word_count': 999,
			'requirements_addressed': 'R-1',
			'placeholders': ['[PLACEHOLDER] pricing'],
			'notes': 'n',
		}))
		out = RFPSectionWriter(ai).write_section('technical_approach', page_limit=99)
		assert out['word_count'] == 3
		assert out['requirements_addressed'] == ['R-1']
		assert out['placeholders'] == ['[PLACEHOLDER] pricing']
		assert out['status'] == 'success'

	def test_empty_section_rejected(self):
		with pytest.raises(CapabilityInputError):
			RFPSectionWriter(_AI('x')).write_section('')

	def test_unknown_section_warns(self):
		out = RFPSectionWriter(_AI(json.dumps({'content': 'body'}))).write_section('appendix_x')
		assert any('unknown section' in w for w in out['warnings'])

	def test_degraded_fallback_labelled(self):
		out = RFPSectionWriter(_AI('raw prose')).write_section('personnel')
		assert out['status'] == 'degraded'
		assert out['content'] == 'raw prose'
		assert any('could not be parsed' in w for w in out['warnings'])

	def test_memory_failure_does_not_break_writing(self):
		writer = RFPSectionWriter(_AI(json.dumps({'content': 'body'})), memory_store=_Memory())
		out = writer.write_section('pricing_narrative')
		assert out['status'] == 'success'


# ── rfp_ingester ───────────────────────────────────────────────────────

class TestRFPIngester:
	def test_empty_source_rejected(self):
		with pytest.raises(CapabilityInputError):
			RFPIngester(_AI('x')).ingest('')

	def test_missing_path_like_source_warns(self):
		out = RFPIngester(_AI(json.dumps({
			'title': 'T', 'issuer': 'I', 'deadline': '2027-01-01', 'scope_summary': 's',
			'evaluation_criteria': [{'criterion': 'Technical', 'weight_pct': '40'}],
			'requirements': [{'text': 'shall do X', 'type': 'SHALL'}],
			'page_limits': {},
		}))).ingest('/definitely/missing/rfp.pdf')
		assert out['status'] == 'success'
		assert any('does not exist' in w for w in out['warnings'])
		assert out['evaluation_criteria'][0]['weight_pct'] == 40.0
		assert out['requirements'][0]['req_id']

	def test_criteria_and_requirements_normalised(self):
		out = RFPIngester(_AI(json.dumps({
			'title': 'T', 'issuer': 'I',
			'evaluation_criteria': [{'weight_pct': 10}, {'criterion': 'Price', 'weight_pct': 'bogus'}],
			'requirements': [{'type': 'shall'}, {'text': 'must do Y'}],
		}))).ingest('pasted rfp text about widgets')
		assert out['evaluation_criteria'] == [
			{'criterion': 'Price', 'weight_pct': 0.0, 'description': ''},
		]
		assert len(out['requirements']) == 1
		assert out['requirements'][0]['req_id'] == 'R-1'

	def test_degraded_when_unparseable(self):
		out = RFPIngester(_AI('garbage output')).ingest('some rfp text')
		assert out['status'] == 'degraded'
		assert out['title'] == 'Unknown RFP'
		assert out['requirements'] == []


# ── pipeline_planner ───────────────────────────────────────────────────

class TestPipelinePlanner:
	def test_empty_task_rejected(self):
		with pytest.raises(CapabilityInputError):
			PipelinePlanner(_AI('x')).plan('')

	def test_generate_only_engine_supported(self, monkeypatch):
		class _Legacy:
			def generate(self, prompt):
				return '{"steps": [], "pipeline_name": "p"}'
		plan = PipelinePlanner(_Legacy()).plan('do a thing')
		assert plan['pipeline_name'] == 'p'

	def test_clamped_max_steps(self):
		ai = _AI(json.dumps({'steps': [{'name': 'a', 'capability': 'nope'}]}))
		captured: list[str] = []
		original = ai.generate_text

		def _capture(prompt, generation_parameters=None):
			captured.append(prompt)
			return original(prompt)

		ai.generate_text = _capture
		plan = PipelinePlanner(ai).plan('task', max_steps=999)
		assert 'Maximum 20 steps' in captured[0]
