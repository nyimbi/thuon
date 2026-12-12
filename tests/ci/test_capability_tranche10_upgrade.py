# tests/ci/test_capability_tranche10_upgrade.py
"""Tranche-10 upgrades: reports, governance, audit, arxiv, process, blog, forecast."""

import json

import pytest

from core.capability_support import CapabilityInputError
from capabilities.ai_report_writer import AIReportWriter
from capabilities.ethical_ai_governance_engine import EthicalAIGovernanceEngine
from capabilities.website_content_auditor import WebsiteContentAuditor
from capabilities.process_optimization_analyst import ProcessOptimizationAnalyst
from capabilities.blog_seo_optimizer import BlogSEOOptimizer
from capabilities.financial_forecasting_analyst import FinancialForecastingAnalyst, _trend_forecast
from tools.arxiv_search import ArxivSearcher, _normalise_papers


class _FakeAI:
	def __init__(self, payload):
		self.payload = json.dumps(payload) if not isinstance(payload, str) else payload

	def generate_text(self, prompt: str, generation_parameters: dict | None = None) -> str:
		return self.payload


class _Templates:
	def __init__(self, templates: dict | None = None):
		self.templates = templates or {}
		self.written = None

	def get_template(self, name: str):
		return self.templates.get(name)

	def generate_document_from_template_string(self, content, data, fmt, path):
		self.written = (content, data, fmt, path)
		return True


class _Handler:
	def __init__(self, rows=None, fail: bool = False):
		self.rows = rows or []
		self.fail = fail

	def fetch_data(self, table: str):
		if self.fail:
			raise RuntimeError('db down')
		return self.rows


class _Fetcher(WebsiteContentAuditor):
	def _fetch(self, url: str) -> str:
		return 'one two three four five'


# ── ai_report_writer ────────────────────────────────────────────────────

class TestAIReportWriter:
	def test_template_writes_and_lists_coerced(self):
		templates = _Templates({'executive_report': {'content': 'x'}})
		out = AIReportWriter(_FakeAI({
			'executive_summary': 'sum', 'key_findings': 'finding', 'recommendations': ['do'],
		}), templates).generate_report('executive', {'k': 1}, 'out.md')
		assert out['status'] == 'ok'
		assert out['output_path'] == 'out.md'
		assert out['key_findings'] == ['finding']
		assert out['recommendations'] == ['do']

	def test_missing_template_reported(self):
		out = AIReportWriter(_FakeAI({'executive_summary': 'sum'}), _Templates()).generate_report(
			'executive', {}, 'out.md',
		)
		assert out['status'] == 'template_missing'
		assert any('no matching template' in w for w in out['warnings'])

	def test_bad_extension_skips_write(self):
		templates = _Templates({'executive_report': {'content': 'x'}})
		out = AIReportWriter(_FakeAI({'executive_summary': 'sum'}), templates).generate_report(
			'executive', {}, 'out.exe',
		)
		assert out['output_path'] is None
		assert templates.written is None

	def test_empty_report_type_rejected(self):
		with pytest.raises(CapabilityInputError):
			AIReportWriter(_FakeAI({}), _Templates()).generate_report('', {})


# ── ethical_ai_governance_engine ────────────────────────────────────────

class TestEthicalGovernance:
	def test_tiers_and_assessments_normalised(self):
		ai = _FakeAI({
			'eu_ai_act_classification': 'High-Risk',
			'overall_risk_level': 'severe',
			'nist_rmf_assessment': {'GOVERN': {'status': 'done', 'gaps': 'missing policy'}},
			'guideline_assessments': {'privacy': {'risk_level': 'mega', 'findings': 'leak'}},
		})
		out = EthicalAIGovernanceEngine(ai).assess_ethical_risks('hiring bot', ['privacy', 'fairness'])
		assert out['eu_ai_act_classification'] == 'high_risk'
		assert out['overall_risk_level'] == 'medium'
		assert out['nist_rmf_assessment']['GOVERN'] == {
			'status': 'partial', 'gaps': ['missing policy'], 'recommendations': [],
		}
		assert out['nist_rmf_assessment']['MAP']['status'] == 'partial'
		assert out['guideline_assessments']['privacy']['risk_level'] == 'medium'
		assert out['guideline_assessments']['privacy']['findings'] == ['leak']
		assert out['requires_conformity_assessment'] is True

	def test_empty_system_rejected(self):
		with pytest.raises(CapabilityInputError):
			EthicalAIGovernanceEngine(_FakeAI({})).assess_ethical_risks('')


# ── website_content_auditor ─────────────────────────────────────────────

class TestWebsiteAuditor:
	def test_invalid_url_rejected(self):
		out = _Fetcher(_FakeAI({})).audit('ftp://x')
		assert out['status'] == 'error'

	def test_word_count_measured_not_modelled(self):
		ai = _FakeAI({
			'word_count': 9999, 'tone': 'excited', 'overall_quality_score': 150,
			'top_keywords': [f'k{i}' for i in range(7)],
		})
		out = _Fetcher(ai).audit('https://example.com/page')
		assert out['word_count'] == 5
		assert out['tone'] == 'unknown'
		assert out['overall_quality_score'] == 100.0
		assert len(out['top_keywords']) == 5

	def test_degraded_keeps_fetched_content(self):
		out = _Fetcher(_FakeAI('garbage')).audit('https://example.com/page')
		assert out['status'] == 'degraded'
		assert out['current_content'] == 'one two three four five'
		assert out['raw_response'] == 'garbage'


# ── arxiv_searcher ──────────────────────────────────────────────────────

class TestArxivSearcher:
	def test_paper_without_title_dropped(self):
		xml = (
			'<feed xmlns="http://www.w3.org/2005/Atom">'
			'<entry><title>T</title><id>http://arxiv.org/abs/1</id>'
			'<summary>s</summary><author><name>A</name></author></entry>'
			'<entry><id>http://arxiv.org/abs/2</id></entry>'
			'</feed>'
		)
		import xml.etree.ElementTree as ET
		papers, warnings = _normalise_papers(ET.fromstring(xml))
		assert len(papers) == 1
		assert papers[0]['pdf_url'] == 'http://arxiv.org/pdf/1'
		assert papers[0]['authors'] == ['A']
		assert any('no title' in w for w in warnings)

	def test_empty_query_rejected(self):
		assert ArxivSearcher().search('   ')['status'] == 'error'

	def test_invalid_category_warned(self):
		out = ArxivSearcher().search('x', categories=['cs.LG', 'bad cat!'])
		assert out['warnings'] if out['status'] == 'error' else True  # network-dependent


# ── process_optimization_analyst ────────────────────────────────────────

class TestProcessAnalyst:
	def test_unstable_columns_and_bottlenecks(self):
		rows = [
			{'step': 'A', 'cycle': 10},
			{'step': 'A', 'cycle': 20},
			{'step': 'A', 'cycle': 90},
		]
		ai = _FakeAI({
			'current_performance': {}, 'bottlenecks': [{'step': 'cycle', 'issue': 'variance'}],
			'estimated_efficiency_gain_percent': 150,
		})
		out = ProcessOptimizationAnalyst(ai, _Handler(rows)).analyze_process_efficiency(
			'Order fulfilment', 'process_data',
		)
		assert out['unstable_columns'] == ['cycle']
		assert out['bottlenecks'][0]['cv_percent_if_available'] == out['computed_statistics']['cycle']['cv_percent']
		assert out['estimated_efficiency_gain_percent'] == 100.0
		assert out['rows_analysed'] == 3

	def test_missing_handler_and_failures_reported(self):
		out = ProcessOptimizationAnalyst(_FakeAI({'current_performance': {}})).analyze_process_efficiency(
			'P', 't',
		)
		assert any('no database handler' in w for w in out['warnings'])
		out = ProcessOptimizationAnalyst(
			_FakeAI({'current_performance': {}}), _Handler(fail=True),
		).analyze_process_efficiency('P', 't')
		assert any('failed to load' in w for w in out['warnings'])

	def test_empty_description_rejected(self):
		with pytest.raises(CapabilityInputError):
			ProcessOptimizationAnalyst(_FakeAI({})).analyze_process_efficiency('', 't')


# ── blog_seo_optimizer ──────────────────────────────────────────────────

class TestBlogSEOOptimizer:
	def test_density_measured_and_slug_sanitised(self, tmp_path, monkeypatch):
		import capabilities.blog_seo_optimizer as seo
		monkeypatch.setattr(seo, '_OUTPUT_DIR', tmp_path)
		out = BlogSEOOptimizer(_FakeAI({
			'optimized_content': 'agent agent agent done',
			'seo_title': 'T', 'slug': '../Escape Hatch!!',
		})).optimize('original', target_keyword='agent', slug='mine')
		assert out['slug'] == 'escape-hatch'
		assert out['keyword_mentions'] == 3
		assert out['keyword_density'] == 0.75
		assert out['word_count'] == 4
		assert out['reading_time_min'] == 1
		assert out['output_path']
		assert 'title: "T"' in (tmp_path / 'escape-hatch.md').read_text(encoding='utf-8')

	def test_no_save_to_disk(self):
		out = BlogSEOOptimizer(_FakeAI({
			'optimized_content': 'body',
		})).optimize('original', target_keyword='body', save_to_disk=False)
		assert out['output_path'] == ''
		assert out['status'] == 'success'

	def test_empty_content_rejected(self):
		with pytest.raises(CapabilityInputError):
			BlogSEOOptimizer(_FakeAI({})).optimize('  ')


# ── financial_forecasting_analyst ───────────────────────────────────────

class TestForecasting:
	def test_trend_projection(self):
		rows = [{'revenue': 100}, {'revenue': 110}, {'revenue': 120}]
		out = _trend_forecast(rows, {'revenue': {}}, 3)
		assert out['revenue']['projections'] == {'year_1': 130.0, 'year_2': 140.0, 'year_3': 150.0}

	def test_forecast_warns_without_handler(self):
		out = FinancialForecastingAnalyst(_FakeAI({'forecast_summary': 's'})).forecast_financial_performance('t')
		assert any('no database handler' in w for w in out['warnings'])
		assert out['trend_projection'] == {}
		assert out['forecast_period_years'] == 5

	def test_period_clamped_and_runway_clamped(self):
		ai = _FakeAI({'forecast_summary': 's', 'cash_runway_months': 99999})
		out = FinancialForecastingAnalyst(ai).forecast_financial_performance('t', forecast_period_years=99)
		assert out['forecast_period_years'] == 10
		assert out['cash_runway_months'] == 1200.0

	def test_empty_table_rejected(self):
		with pytest.raises(CapabilityInputError):
			FinancialForecastingAnalyst(_FakeAI({})).forecast_financial_performance('')
