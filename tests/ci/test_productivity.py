"""P0/P1 productivity capabilities adopted from PersonalOS concepts:
situation picture + advisory learning, action compiler, decision log,
news/subscription radars, vault export, usage stats, hybrid search,
terminal goal scoring, unified inbox."""

import json
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))


@pytest.fixture(autouse=True)
def _isolated_dbs(tmp_path, monkeypatch):
	monkeypatch.setenv('THUON_SITUATION_DB', str(tmp_path / 'situation.db'))
	monkeypatch.setenv('THUON_DECISIONS_DB', str(tmp_path / 'decisions.db'))


class TestSituationPicture:
	def test_store_dedupe_decide_and_rate(self, tmp_path):
		from capabilities.situation_picture import SituationStore

		store = SituationStore(tmp_path / 's.db')
		a1 = store.suggest('run_failed', 'run:1', 'Pipeline x failed', 80)
		a2 = store.suggest('run_failed', 'run:1', 'Pipeline x failed again', 80)
		assert a1['id'] == a2['id']
		assert len(store.list_suggestions('proposed')) == 1
		assert store.decide(a1['id'], True) is True
		assert store.decide(a1['id'], True) is False  # already decided
		rows = store.list_suggestions('accepted')
		assert rows and rows[0]['id'] == a1['id']

	def test_build_aggregates_signals(self, monkeypatch):
		import core.approvals as appr_mod
		import core.job_scheduler as sched_mod
		import core.pipeline_checkpoint_store as ckpt_mod
		import core.task_store as task_mod

		class _FakeApprovals:
			def pending(self):
				return [{'id': 'appr-1', 'message': 'Release?', 'created_at': time.time() - 7200}]

		class _FakeCkpt:
			def list_runs(self, status=None, limit=10):
				return [{'id': 'run-9', 'pipeline_name': 'demo', 'status': 'failed',
						 'error': 'kaput', 'updated_at': time.time()}]

		class _FakeJobs:
			def list(self):
				return [{'id': 'job-1', 'name': 'nightly', 'schedule': 'daily:08:00',
						 'enabled': True, 'next_run_at': time.time() + 3600}]

		class _FakeTasks:
			def overdue(self):
				return [{'id': 't1', 'title': 'Pay invoice', 'updated_at': time.time()}]

			def due_today(self):
				return []

		monkeypatch.setattr(appr_mod, 'get_approval_store', lambda: _FakeApprovals())
		monkeypatch.setattr(ckpt_mod, 'get_checkpoint_store', lambda: _FakeCkpt())
		monkeypatch.setattr(sched_mod, 'JobStore', _FakeJobs)
		monkeypatch.setattr(task_mod, 'get_task_store', lambda: _FakeTasks())

		from capabilities.situation_picture import SituationPictureCap

		out = SituationPictureCap().build(window_hours=24)
		assert out['status'] == 'success'
		kinds = {a['kind'] for a in out['advisories']}
		assert {'approval_waiting', 'run_failed', 'schedule_soon', 'tasks_overdue'} <= kinds
		assert 'Situation:' in out['summary']
		top = out['advisories'][0]
		assert top['action']['url'] in ('/approvals', '/pipelines/runs/run-9')
		decided = SituationPictureCap().decide(top['id'], 'true')
		assert decided['decided'] is True


class TestActionExtract:
	def test_llm_extraction(self):
		class _Engine:
			def generate_text(self, prompt):
				return json.dumps({
					'actions': [{'text': 'Book venue', 'owner': 'sam', 'due': '2026-12-20'}],
					'decisions': [{'text': 'Launch in January', 'context': 'budget approved'}],
					'commitments': [{'text': 'Send draft', 'owner': 'me', 'due': ''}],
				})

		from capabilities.action_extract import ActionExtractCap

		out = ActionExtractCap(ai_engine=_Engine()).extract('transcript here', assignees='sam')
		assert out['source'] == 'llm'
		assert out['actions'][0]['owner'] == 'sam'
		assert out['decisions'][0]['text'] == 'Launch in January'

	def test_heuristic_fallback(self):
		from capabilities.action_extract import ActionExtractCap

		text = '- [ ] @sam Book the venue by 2026-12-20\nWe decided to launch in January.\nI will send the draft tomorrow.'
		out = ActionExtractCap().extract(text)
		assert out['source'] == 'heuristic'
		assert out['actions'] and 'Book the venue' in out['actions'][0]['text']
		assert out['actions'][0]['due'] == '2026-12-20'
		assert out['decisions'] and out['commitments']


class TestDecisionLog:
	def test_log_resolve_calibration(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_DECISIONS_DB', str(tmp_path / 'd.db'))
		from capabilities.decision_log import DecisionLogCap

		cap = DecisionLogCap()
		logged = cap.log(decision='Launch in Jan', forecast_pct=80, rationale='pipeline ready')
		assert logged['status'] == 'success'
		resolved = cap.resolve(decision_id=logged['id'], outcome='yes')
		assert resolved['brier'] == 0.04
		stats = cap.stats()
		assert stats['resolved'] == 1 and stats['mean_brier'] == 0.04
		assert stats['buckets'][3]['observed_rate'] == 1.0
		assert cap.resolve(decision_id='dec-nope', outcome='yes')['status'] == 'error'


class TestRadars:
	def test_news_digest_parses_rss(self, monkeypatch):
		rss = (b'<?xml version="1.0"?><rss version="2.0"><channel>'
			   b'<item><title>Alpha ships</title><link>https://x.test/a</link>'
			   b'<pubDate>Mon, 01 Dec 2026 09:00:00 GMT</pubDate><description>Alpha &lt;b&gt;news&lt;/b&gt;</description></item>'
			   b'<item><title>Beta launches</title><link>https://x.test/b</link>'
			   b'<pubDate>Tue, 02 Dec 2026 09:00:00 GMT</pubDate><description>Beta</description></item>'
			   b'</channel></rss>')

		class _Resp:
			def __enter__(self):
				return self

			def __exit__(self, *a):
				return False

			def read(self, _n=-1):
				return rss

		monkeypatch.setattr('urllib.request.urlopen', lambda req, timeout=None: _Resp())
		from capabilities.radars import NewsRadarCap

		out = NewsRadarCap().digest(feeds='https://x.test/feed.xml', max_items=10)
		assert out['status'] == 'success' and out['count'] == 2
		assert out['items'][0]['title'] == 'Beta launches'  # newest first

	def test_subscription_scan(self, monkeypatch):
		class _FakeGoogle:
			def status(self):
				return {'configured': True}

			def gmail_list(self, query='', max_results=10):
				return {'status': 'success', 'message_ids': ['m1']}

			def gmail_get(self, mid, fmt='full'):
				return {'status': 'success', 'message': {
					'snippet': 'Your Pro subscription renews 2027-01-15 for $20.00',
					'payload': {'headers': [
						{'name': 'Subject', 'value': 'Your subscription renews'},
						{'name': 'From', 'value': 'Acme Billing <billing@acme.test>'},
					]}}}

		import core.connectors as conn_mod

		monkeypatch.setattr(conn_mod, 'GoogleWorkspace', _FakeGoogle)
		from capabilities.radars import SubscriptionRadarCap

		out = SubscriptionRadarCap().scan()
		assert out['configured'] is True and out['count'] == 1
		sub = out['subscriptions'][0]
		assert 'Acme' in sub['vendor'] and sub['amount'] == '$20.00' and sub['date'] == '2027-01-15'


class TestProductivityCaps:
	def test_vault_export_writes_notes(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_DECISIONS_DB', str(tmp_path / 'd.db'))
		from capabilities.decision_log import DecisionLogCap
		from capabilities.productivity import VaultExportCap

		DecisionLogCap().log(decision='Launch in Jan', forecast_pct=70)
		out = VaultExportCap().export(vault_path=str(tmp_path / 'vault'))
		assert out['status'] == 'success' and out['count'] == 2
		text = (tmp_path / 'vault' / 'Thuon' / 'Decisions.md').read_text()
		assert 'Launch in Jan' in text and '[[Runs Recent]]' in text

	def test_usage_summary(self, monkeypatch):
		import core.chat_store as chat_mod

		class _FakeStore:
			def list_capability_runs(self, capability=None, limit=50):
				now = time.time()
				return [
					{'capability': 'calculator', 'status': 'success', 'elapsed': 0.5, 'created_at': now},
					{'capability': 'calculator', 'status': 'error', 'elapsed': 1.5, 'created_at': now},
					{'capability': 'calculator', 'status': 'success', 'elapsed': 1.0, 'created_at': now - 40 * 86400},
				]

		monkeypatch.setattr(chat_mod, 'get_chat_store', lambda: _FakeStore())
		from capabilities.productivity import UsageStatsCap

		out = UsageStatsCap().summary(window_days=30)
		assert out['total'] == 2 and out['errors'] == 1
		assert out['by_capability'][0]['capability'] == 'calculator'

	def test_hybrid_search_fuses(self, monkeypatch):
		import core.knowledge_ingestion as ki_mod
		import tools.vector_search as vs_mod

		class _FakePipe:
			def __init__(self, store_path=None):
				pass

			def search(self, query, top_k=5):
				return [{'score': 2.0, 'source': 'doc1', 'text': 'alpha beta'}]

		class _FakeVec:
			def search(self, query, collection='default', max_results=10):
				return {'status': 'success', 'results': [
					{'text': 'alpha beta', 'score': 0.9, 'metadata': {'source': 'doc1'}, 'id': 'v1'},
					{'text': 'gamma only', 'score': 0.5, 'metadata': {'source': 'doc2'}, 'id': 'v2'},
				]}

		monkeypatch.setattr(ki_mod, 'KnowledgeIngestionPipeline', _FakePipe)
		monkeypatch.setattr(vs_mod, 'VectorSearchTool', _FakeVec)
		from capabilities.productivity import HybridSearchCap

		out = HybridSearchCap().search(query='alpha', top_k=5)
		assert out['status'] == 'success'
		top = out['results'][0]
		assert top['text'] == 'alpha beta' and set(top['sources']) == {'bm25', 'vector'}


class TestInboxAndTerminalGoals:
	def test_inbox_page(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		from tests.ci.test_core_nodes import _create_test_app

		client = _create_test_app().test_client()
		resp = client.get('/inbox')
		assert resp.status_code == 200
		body = resp.get_data(as_text=True)
		assert 'Pending approvals' in body and 'Failed runs' in body and 'Open decisions' in body

	def test_rank_sessions_orders_waiting_first(self):
		from capabilities.agent_terminal import AgentTerminal

		cap = AgentTerminal.__new__(AgentTerminal)
		now = time.time()

		class _Mgr:
			def list_sessions(self, project_id=None):
				return [
					{'id': 's-idle', 'state': 'idle', 'label': 'Idle one', 'updated_at': now - 3600},
					{'id': 's-run', 'state': 'running', 'label': 'Runner', 'updated_at': now - 600},
					{'id': 's-wait', 'state': 'waiting_user', 'label': 'Needs you', 'updated_at': now - 60},
				]

		cap.manager = _Mgr()
		out = cap.rank_sessions()
		assert out['status'] == 'success' and out['count'] == 3
		assert out['sessions'][0]['id'] == 's-wait'
		assert all('goal_score' in s for s in out['sessions'])
