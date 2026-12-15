# tests/ci/test_strategy_capabilities.py
"""Corporate strategy, market entry and strategic planning capabilities."""

import json

import pytest

from core.capability_support import CapabilityInputError
from capabilities._strategy_catalog import (
	application_context,
	framework_context,
	framework_questions,
	framework_requirements,
	framework_steps,
	load_catalog,
	resolve_framework,
	when_to_recommend,
)
from capabilities.corporate_strategy import CorporateStrategyAnalyst
from capabilities.market_entry import MarketEntryAnalyst
from capabilities.strategic_planning import StrategicPlanner


class _AI:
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


# ── catalog ─────────────────────────────────────────────────────────────

class TestStrategyCatalog:
	def test_catalog_loaded(self):
		catalog = load_catalog()
		assert len(catalog) >= 100
		assert 'ansoff' in catalog
		assert catalog['ansoff']['name']

	def test_unknown_framework_falls_back_with_warning(self):
		warnings: list[str] = []
		entry = resolve_framework('not-a-framework', 'swot', warnings)
		assert entry['id'] == 'swot'
		assert any('unknown framework' in w for w in warnings)

	def test_short_name_resolves(self):
		warnings: list[str] = []
		entry = resolve_framework('BCG', 'swot', warnings)
		assert entry['id'] == 'bcg'
		assert warnings == []

	def test_v2_application_layer_present(self):
		catalog = load_catalog()
		bcg = catalog['bcg']
		assert len(framework_steps(bcg)) >= 5
		assert any('Market share' in r or 'market share' in r.lower()
				   for r in framework_requirements(bcg))
		assert framework_questions(bcg)
		triggers = when_to_recommend(bcg)
		assert triggers['when'] and triggers['questions']
		assert bcg.get('archetype')
		ctx = application_context(bcg)
		assert 'Required inputs' in ctx and 'Steps to walk' in ctx
		# v1 grounding unchanged for existing consumers
		assert 'Framework: Boston' in framework_context(bcg) or 'BCG' in framework_context(bcg)
		# every catalogued framework carries the application layer
		assert all(framework_steps(e) for e in catalog.values())
		assert all(framework_requirements(e) for e in catalog.values())


# ── strategy engine ─────────────────────────────────────────────────────

class TestStrategyEngine:
	def test_recommender_ranks_ansoff_for_market_entry(self):
		from core.strategy_engine import recommend_frameworks

		results = recommend_frameworks(
			context_text='Should we enter the Kenyan market with a new product?',
			decision_type='market_entry')
		assert results and results[0]['framework_id'] == 'ansoff'
		assert results[0]['reasons']

	def test_deterministic_scorers(self):
		from core.strategy_engine import run_framework

		bcg = run_framework('bcg', inputs={'units': [
			{'name': 'Core', 'market_growth_pct': 4, 'relative_share': 2.1},
			{'name': 'New', 'market_growth_pct': 22, 'relative_share': 0.6}]})
		assert bcg['status'] == 'success' and bcg['mode'] == 'deterministic'
		assert bcg['result']['counts'] == {'stars': 0, 'cash_cows': 1,
										   'question_marks': 1, 'dogs': 0}
		porter = run_framework('porter', inputs={'forces': {'competitive_rivalry': 4}})
		assert porter['result']['forces'] == {'competitive_rivalry': 4}
		ansoff = run_framework('ansoff', inputs={'strategy': 'diversification'})
		assert ansoff['result']['risk'].startswith('highest risk')
		swot = run_framework('swot', inputs={'strengths': ['brand']})
		assert swot['result']['counts']['strengths'] == 1

	def test_missing_inputs_reported_not_invented(self):
		from core.strategy_engine import run_framework

		out = run_framework('swot', inputs={})
		assert out['status'] == 'success'
		assert out['missing_inputs']
		# judgemental framework without an engine refuses cleanly
		out2 = run_framework('blue-ocean', inputs={})
		assert out2['status'] == 'error' and 'ai_engine' in out2['error']
		# ...and runs narratively when an engine is supplied
		out3 = run_framework('blue-ocean', subject='saas',
							 ai_engine=lambda prompt: 'ERRC grid...')
		assert out3['status'] == 'success' and out3['mode'] == 'narrative'

	def test_recommend_cap_registered(self):
		from core.registry import CAPABILITY_REGISTRY

		assert 'recommend_framework' in CAPABILITY_REGISTRY


class TestBigDecision:
	def _cap(self, tmp_path, pg_uri=None):
		from capabilities.big_decision import BigDecisionCap
		from capabilities.decision_log import DecisionStore
		from core.obligations import ObligationStore

		if pg_uri:
			return BigDecisionCap(decision_store=DecisionStore(pg_uri=pg_uri),
								  obligation_store=ObligationStore(pg_uri=pg_uri))
		return BigDecisionCap(
			decision_store=DecisionStore(db_path=tmp_path / 'dec.db'),
			obligation_store=ObligationStore(db_path=tmp_path / 'obl.db'))

	def test_frame_records_decision_and_obligations(self, tmp_path):
		cap = self._cap(tmp_path)
		out = cap.frame(
			decision='Enter the Kenyan market?',
			deadline='2027-06-01', reversibility='irreversible',
			decision_type='market_entry',
			options='["enter now", "wait"]',
			inputs='{"units": [{"name": "Core", "market_growth_pct": 4, "relative_share": 2.0}]}',
			forecast_pct='65', expected_outcome='First revenue within 6 months',
			obligations='[{"title": "Sign distributor", "due_date": "2027-01-15"}]')
		assert out['status'] == 'success'
		assert out['decision_id']
		assert out['decision']['review_at'] == '2027-06-01'
		assert out['decision']['expected_outcome'] == 'First revenue within 6 months'
		assert 'bcg' in out['decision']['framework_ids'] or out['framework_runs']
		assert out['obligations_created'][0]['title'] == 'Sign distributor'
		assert out['obligations_created'][0]['decision_id'] == out['decision_id']

	def test_frame_spawns_execution(self, tmp_path, monkeypatch):
		import core.calendar_store as cal_mod
		import core.task_store as task_mod

		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		monkeypatch.setattr(cal_mod, '_DB_PATH', tmp_path / 'cal.db')
		monkeypatch.setattr(cal_mod, '_store', None)
		monkeypatch.setattr(task_mod, '_DB_PATH', tmp_path / 'tasks.db')
		monkeypatch.setattr(task_mod, '_store', None)
		cap = self._cap(tmp_path)
		out = cap.frame(decision='Enter market?', deadline='2027-06-01',
						kill_criteria='churn above 10% for 2 months',
						obligations='[{"title": "Sign distributor"}]')
		assert out['status'] == 'success', out
		spawned = out['spawned']
		assert spawned.get('calendar_event_id')
		assert spawned.get('task_ids')
		assert spawned.get('watch_id')
		assert out['spawn_errors'] == []
		# calendar/task/watch really persisted in the isolated stores
		assert cal_mod.CalendarStore(db_path=tmp_path / 'cal.db').get(
			spawned['calendar_event_id']) is not None
		assert task_mod.TaskStore(db_path=tmp_path / 'tasks.db').get(
			spawned['task_ids'][0]) is not None
		from core.watches import WatchStore

		assert WatchStore(db_path=tmp_path / 'watches.db').get_by_name(
			f"decision-{out['decision_id']}") is not None

	def test_frame_pg_roundtrip(self, pg_uri, tmp_path):
		cap = self._cap(tmp_path, pg_uri=pg_uri)
		out = cap.frame(decision='Launch pricing experiment?', deadline='2027-03-01',
						inputs='{}', forecast_pct='70')
		assert out['status'] == 'success'
		assert out['obligations_created']
		# Decision persisted with review date + frameworks in PG
		listed = cap._get_decisions().list(status='open')
		assert any(d['id'] == out['decision_id'] for d in listed)
		found = [d for d in listed if d['id'] == out['decision_id']][0]
		assert found['review_at'] == '2027-03-01'
		assert found['framework_ids'] == out['decision']['framework_ids']

	def test_frame_rejects_bad_json(self, tmp_path):
		cap = self._cap(tmp_path)
		assert cap.frame(decision='x', options='not json')['status'] == 'error'
		assert cap.frame(decision='x', inputs='[1]')['status'] == 'error'


class TestStrategySurfacing:
	def test_strategy_page_and_apis(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		from tests.ci.test_core_nodes import _create_test_app

		client = _create_test_app().test_client()
		page = client.get('/strategy')
		assert page.status_code == 200
		body = page.get_data(as_text=True)
		assert 'Boston Consulting Group' in body or 'BCG' in body
		assert 'Decisions board' in body

		board = client.get('/api/strategy/board')
		assert board.status_code == 200
		data = board.get_json()
		assert 'compliance' in data and 'decisions' in data

		run = client.post('/api/strategy/run', json={
			'framework': 'bcg', 'subject': 'portfolio',
			'inputs': {'units': [{'name': 'Core', 'market_growth_pct': 4,
								  'relative_share': 2.0}]}})
		assert run.status_code == 200
		out = run.get_json()
		assert out['status'] == 'success' and out['result']['counts']['cash_cows'] == 1

		rec = client.post('/api/strategy/recommend', json={
			'context': 'enter a new market', 'decision_type': 'market_entry'})
		assert rec.status_code == 200
		assert rec.get_json()['frameworks']

	def test_situation_signals_include_decisions(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_PGDATA_DIR', str(tmp_path / 'pgdata'))
		monkeypatch.delenv('THUON_DATA_DIR', raising=False)
		monkeypatch.delenv('THUON_CHAT_DATA_DIR', raising=False)
		monkeypatch.delenv('THUON_DECISIONS_DB', raising=False)
		from capabilities.decision_log import DecisionStore
		from capabilities.situation_picture import _signals
		from core.obligations import ObligationStore

		DecisionStore().log('Launch pricing test', forecast_pct=60,
							review_at='2020-01-01')
		obl = ObligationStore()
		obl.create('Ship report', due_date='2020-01-01', grace_until='2020-01-05')
		candidates, _wm = _signals(24)
		kinds = {c['kind'] for c in candidates}
		assert 'decision_review_due' in kinds
		assert 'obligation_lapsed' in kinds

	def test_weekly_review_decisions_context(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_PGDATA_DIR', str(tmp_path / 'pgdata2'))
		monkeypatch.delenv('THUON_DATA_DIR', raising=False)
		monkeypatch.delenv('THUON_CHAT_DATA_DIR', raising=False)
		monkeypatch.delenv('THUON_DECISIONS_DB', raising=False)
		from capabilities.weekly_review_generator import WeeklyReviewGenerator
		from core.obligations import ObligationStore

		ObligationStore().create('Finish audit', due_date='2020-01-01',
								 grace_until='2020-01-02')
		gen = WeeklyReviewGenerator(ai_engine=None)
		ctx = gen._gather_decisions_context()
		assert 'compliance' in ctx.lower() or 'lapsed' in ctx.lower()


# ── corporate_strategy ──────────────────────────────────────────────────

class TestCorporateStrategy:
	def test_findings_normalised_and_sorted(self):
		out = CorporateStrategyAnalyst(_AI({
			'summary': 's',
			'findings': [
				{'finding': 'low', 'importance': 2},
				{'finding': 'high', 'importance': 99},
				{'evidence': 'no finding text'},
			],
			'strategic_options': [{'option': 'expand', 'risk': 'r'}],
		}), _Search()).analyse('We are a mid-size IT services firm', framework='porter')
		assert out['framework'] == 'porter'
		assert [f['finding'] for f in out['findings']] == ['high', 'low']
		assert out['findings'][0]['importance'] == 5
		assert any('no text' in w for w in out['warnings'])
		assert out['catalog_size'] >= 100

	def test_unknown_framework_warns_and_horizon_clamped(self):
		out = CorporateStrategyAnalyst(_AI({'summary': 's', 'findings': []})).analyse(
			'context', framework='bogus', horizon_years=999,
		)
		assert out['framework'] == 'swot'
		assert out['horizon_years'] == 10
		assert any('unknown framework' in w for w in out['warnings'])

	def test_empty_context_rejected(self):
		with pytest.raises(CapabilityInputError):
			CorporateStrategyAnalyst(_AI('x')).analyse('')

	def test_degraded_labelled(self):
		out = CorporateStrategyAnalyst(_AI('garbage')).analyse('context')
		assert out['status'] == 'degraded'
		assert out['raw_response'] == 'garbage'


# ── market_entry ────────────────────────────────────────────────────────

class TestMarketEntry:
	def test_modes_ranked_and_recommendation_derived(self):
		out = MarketEntryAnalyst(_AI({
			'summary': 's',
			'entry_options': [
				{'mode': 'JV', 'attractiveness': 3, 'risk': 5},
				{'mode': 'Export', 'attractiveness': 9, 'risk': 9},
				{'mode': 'Export', 'attractiveness': 5, 'risk': 1},
			],
			'phased_plan': [{'phase': 'Pilot', 'actions': 'test', 'timeframe': 'Q1'}],
		})).assess('Kenya', 'We sell SME lending software', framework='cage-distance')
		assert out['entry_options'][0]['mode'] == 'Export'
		assert out['entry_options'][0]['attractiveness'] == 5.0
		assert out['recommended_entry'] == 'Export'
		assert out['phased_plan'][0]['actions'] == ['test']
		assert any('duplicate entry mode' in w for w in out['warnings'])

	def test_empty_target_rejected(self):
		with pytest.raises(CapabilityInputError):
			MarketEntryAnalyst(_AI('x')).assess('', 'context')

	def test_framework_context_in_prompt(self):
		ai = _AI({'entry_options': []})
		MarketEntryAnalyst(ai).assess('Kenya', 'context', framework='ansoff')
		# The prompt is built by generate_text; assert via a capturing fake instead.
		captured: list[str] = []

		class _Cap:
			def generate_text(self, prompt, generation_parameters=None):
				captured.append(prompt)
				return '{"entry_options": []}'

		MarketEntryAnalyst(_Cap()).assess('Kenya', 'context', framework='ansoff')
		assert 'Ansoff' in captured[0]


# ── strategic_planning ──────────────────────────────────────────────────

class TestStrategicPlanning:
	def test_objectives_normalised_and_cadence_validated(self):
		out = StrategicPlanner(_AI({
			'vision': 'v',
			'objectives': [
				{'objective': 'Grow revenue', 'level': 'company',
				 'kpis': [{'name': 'ARR', 'target': 2_000_000, 'unit': 'USD'}],
				 'initiatives': ['hire AEs']},
				{'objective': 'Grow revenue'},
				{'kpis': []},
			],
			'review_cadence': 'daily-ish',
		})).plan('Expand into East Africa', framework='balanced-scorecard', horizon_months=999)
		assert out['objective_count'] == 1
		assert out['objectives'][0]['kpis'][0]['target'] == 2_000_000.0
		assert out['review_cadence'] == 'monthly'
		assert out['horizon_months'] == 60
		assert any('unknown review_cadence' in w for w in out['warnings'])
		assert any('duplicate objective' in w for w in out['warnings'])

	def test_empty_context_rejected(self):
		with pytest.raises(CapabilityInputError):
			StrategicPlanner(_AI('x')).plan('')

	def test_degraded_labelled(self):
		out = StrategicPlanner(_AI('garbage')).plan('context')
		assert out['status'] == 'degraded'
		assert out['objective_count'] == 0
