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

	def test_hybrid_search_fuses(self, monkeypatch, tmp_path):
		import core.company_profile as cp_mod
		import tools.vector_search as vs_mod

		class _FakePipe:
			def __init__(self, store_path=None):
				pass

			def search(self, query, top_k=5):
				return [{'score': 2.0, 'source': 'doc1', 'text': 'alpha beta'}]

			def all_chunks(self):
				return []

		class _FakeVec:
			def search(self, query, collection='default', max_results=10):
				return {'status': 'success', 'results': [
					{'text': 'alpha beta', 'score': 0.9, 'metadata': {'source': 'doc1'}, 'id': 'v1'},
					{'text': 'gamma only', 'score': 0.5, 'metadata': {'source': 'doc2'}, 'id': 'v2'},
				]}

			def add_documents(self, texts, metadata=None, collection='default'):
				return {'status': 'success', 'added': len(texts)}

		# BM25 now reads through the CompanyProfile singleton: patch its
		# pipeline class and isolate the profile to a tmp data dir.
		monkeypatch.setattr(cp_mod, 'KnowledgeIngestionPipeline', _FakePipe)
		monkeypatch.setattr(vs_mod, 'VectorSearchTool', _FakeVec)
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		cp_mod.reset_company_profile()
		from capabilities.productivity import HybridSearchCap

		out = HybridSearchCap().search(query='alpha', top_k=5)
		cp_mod.reset_company_profile()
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


class TestTelegramAndClip:
	def test_send_message_payload(self, monkeypatch):
		seen = {}

		class _Resp:
			status_code = 200

			def json(self):
				return {'ok': True, 'result': {'message_id': 42}}

		def fake_post(url, json=None, timeout=None):
			seen.update(url=url, json=json)
			return _Resp()

		monkeypatch.setenv('THUON_TELEGRAM_BOT_TOKEN', 'TESTTOKEN')
		monkeypatch.setattr('core.telegram.requests.post', fake_post)
		from core.telegram import approval_keyboard, send_message

		out = send_message('Approve?', chat_id='123', reply_markup=approval_keyboard('appr-1'))
		assert out['status'] == 'success'
		assert seen['url'].endswith('/sendMessage') and 'TESTTOKEN' in seen['url']
		kb = seen['json']['reply_markup']
		assert kb['inline_keyboard'][0][0]['callback_data'] == 'appr:appr-1:approve'

	def test_telegram_webhook_decides_approval(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_TELEGRAM_CHAT_ID', '123')
		monkeypatch.setenv('THUON_TELEGRAM_WEBHOOK_SECRET', 's3cr3t')
		monkeypatch.setattr('core.telegram.requests.post',
							lambda *a, **kw: type('R', (), {'status_code': 200, 'json': lambda self: {'ok': True}})())
		from tests.ci.test_core_nodes import _create_test_app

		client = _create_test_app().test_client()
		from core.approvals import get_approval_store

		approval = get_approval_store().create('Ship it?', timeout_s=600)
		update = {'callback_query': {
			'id': 'cb1', 'data': f'appr:{approval.id}:approve',
			'from': {'id': 123},
			'message': {'message_id': 9, 'chat': {'id': 123}, 'text': 'Approval needed: Ship it?'}}}
		resp = client.post('/api/telegram/webhook', json=update, headers={'X-Telegram-Bot-Api-Secret-Token': 's3cr3t'})
		assert resp.status_code == 200, resp.get_data(as_text=True)
		assert resp.get_json()['decided'] is True
		assert get_approval_store().get(approval.id)['status'] == 'approved'
		# wrong chat is not allow-listed once a chat id is configured
		approval2 = get_approval_store().create('Second?', timeout_s=600)
		update['callback_query']['data'] = f'appr:{approval2.id}:approve'
		update['callback_query']['from'] = {'id': 999}
		update['callback_query']['message']['chat'] = {'id': 999}
		denied = client.post('/api/telegram/webhook', json=update, headers={'X-Telegram-Bot-Api-Secret-Token': 's3cr3t'})
		assert denied.status_code == 403
		assert get_approval_store().get(approval2.id)['status'] == 'pending'

	def test_clip_endpoint_ingests(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		from core.company_profile import reset_company_profile

		reset_company_profile()
		from tests.ci.test_core_nodes import _create_test_app

		client = _create_test_app().test_client()
		resp = client.post('/api/clip', json={'url': 'https://example.com/a', 'title': 'Alpha',
											  'text': ('alpha beta gamma ' * 20) + f'unique-{time.time_ns()}'})
		assert resp.status_code == 200, resp.get_data(as_text=True)
		body = resp.get_json()
		assert body['chunks_added'] >= 1 and body['clip_file'].endswith('.md')
		assert client.post('/api/clip', json={'text': ''}).status_code == 400
		assert client.post('/api/clip', json={'url': 'ftp://x', 'text': 'hello'}).status_code == 400
		reset_company_profile()  # teardown: singleton must not leak tmp-bound profile

	def test_hotkey_once_posts_capture(self, tmp_path):
		import subprocess
		import threading
		from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

		seen = {}

		class _Handler(BaseHTTPRequestHandler):
			def do_POST(self):
				import json as _json

				length = int(self.headers.get('Content-Length') or 0)
				seen['body'] = _json.loads(self.rfile.read(length) or b'{}')
				payload = b'{"status": "success", "chunks_added": 1}'
				self.send_response(200)
				self.send_header('Content-Type', 'application/json')
				self.send_header('Content-Length', str(len(payload)))
				self.end_headers()
				self.wfile.write(payload)

			def log_message(self, *a):
				pass

		server = ThreadingHTTPServer(('127.0.0.1', 0), _Handler)
		port = server.server_address[1]
		threading.Thread(target=server.serve_forever, daemon=True).start()
		try:
			proc = subprocess.run(
				[sys.executable, 'scripts/hotkey_capture.py', '--once'],
				input='quick note text\n', capture_output=True, text=True, timeout=60,
				cwd=os.path.join(os.path.dirname(__file__), '..', '..'),
				env={**os.environ, 'THUON_BASE_URL': f'http://127.0.0.1:{port}'})
			assert proc.returncode == 0, proc.stderr[-400:]
			assert seen['body']['text'] == 'quick note text'
		finally:
			server.shutdown()

	def test_travel_brief_groups_by_day(self):
		import json as _json

		from capabilities.productivity import TravelBriefCap

		events = _json.dumps([
			{'title': 'Flight to Nairobi', 'start': '2026-12-15T08:00', 'end': '2026-12-15T11:00', 'location': 'JFK'},
			{'title': 'Client meeting', 'start': '2026-12-15T14:00', 'end': '2026-12-15T15:00', 'location': 'Office'},
			{'title': 'Workshop', 'start': '2026-12-16T09:00', 'end': '2026-12-16T12:00'},
		])
		out = TravelBriefCap().compile(title='Dec trip', events=events, notes='Bring slides')
		assert out['status'] == 'success' and out['days'] == 2
		assert '## 2026-12-15' in out['markdown'] and 'Flight to Nairobi' in out['markdown']
		assert 'Bring slides' in out['markdown']


class TestTravelBriefGather:
	def _fake_checked(self, monkeypatch, fail_weather=False):
		class _Resp:
			def __init__(self, payload):
				self._payload = payload
				self.headers = {}

			def json(self):
				return self._payload

		def fake(method, url, headers, data, timeout, allow_private=False):
			if 'geocoding-api' in url:
				return _Resp({'results': [{'name': 'London', 'latitude': 51.5, 'longitude': -0.12,
										   'country': 'United Kingdom', 'country_code': 'GB',
										   'timezone': 'Europe/London'}]}), url
			if 'api.open-meteo.com' in url:
				if fail_weather:
					raise RuntimeError('weather down')
				return _Resp({'daily': {'time': ['2026-12-20', '2026-12-21'],
										'temperature_2m_max': [12.0, 9.0],
										'temperature_2m_min': [5.0, 4.0],
										'precipitation_probability_max': [40, 70]}}), url
			if 'countriesnow' in url:
				if url.endswith('/capital'):
					return _Resp({'data': [{'name': 'United Kingdom', 'capital': 'London', 'iso2': 'GB', 'iso3': 'GBR'}]}), url
				if url.endswith('/currency'):
					return _Resp({'data': [{'name': 'United Kingdom', 'currency': 'GBP', 'iso2': 'GB', 'iso3': 'GBR'}]}), url
				if url.endswith('/population'):
					return _Resp({'data': [{'country': 'United Kingdom', 'code': 'GB', 'iso3': 'GBR', 'populationCounts': [{'year': 2024, 'value': 67000000}]}]}), url
				if url.endswith('/iso'):
					return _Resp({'data': [{'name': 'Kenya', 'Iso2': 'KE', 'Iso3': 'KEN'}]}), url
			if 'nominatim' in url:
				return _Resp([{'display_name': 'Big Ben, London', 'type': 'clock_tower'}]), url
			if 'en.wikipedia.org/api/rest_v1' in url:
				return _Resp({'extract': 'London is the capital of England.'}), url
			if 'en.wikipedia.org/w/api.php' in url:
				return _Resp({'query': {'search': [{'title': 'Visa requirements for British citizens'}]}}), url
			raise AssertionError(f'unexpected url {url}')

		monkeypatch.setattr('capabilities.core_nodes._checked_request', fake)

	def test_brief_gathers_weather_currency_sites_visa(self, monkeypatch, tmp_path):
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		self._fake_checked(monkeypatch)
		from capabilities.productivity import TravelBriefCap

		out = TravelBriefCap().brief(place='London', days=2, passport='GBR')
		assert out['status'] == 'success'
		assert out['currency']['code'] == 'GBP'
		assert out['weather'][0]['max_c'] == 12.0
		assert out['sites'] and 'Big Ben' in out['sites'][0]['name']
		assert 'Weather' in out['markdown'] and 'GBP' in out['markdown']
		assert out['sources_errors'] == []

	def test_brief_degrades_when_weather_source_fails(self, monkeypatch, tmp_path):
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		self._fake_checked(monkeypatch, fail_weather=True)
		from capabilities.productivity import TravelBriefCap

		out = TravelBriefCap().brief(place='London', days=2)
		assert out['status'] == 'success'
		assert any(e['source'] == 'weather' for e in out['sources_errors'])
		assert 'Weather' not in out['markdown']


class TestP2RegressionFixes:
	def _tg_client(self, tmp_path, monkeypatch, secret='s3cr3t'):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_TELEGRAM_CHAT_ID', '123')
		if secret is None:
			monkeypatch.delenv('THUON_TELEGRAM_WEBHOOK_SECRET', raising=False)
		else:
			monkeypatch.setenv('THUON_TELEGRAM_WEBHOOK_SECRET', secret)
		monkeypatch.setattr('core.telegram.requests.post',
							lambda *a, **kw: type('R', (), {'status_code': 200, 'json': lambda self: {'ok': True}})())
		from tests.ci.test_core_nodes import _create_test_app

		return _create_test_app().test_client()

	def _hdr(self, secret='s3cr3t'):
		return {'X-Telegram-Bot-Api-Secret-Token': secret} if secret else {}

	def test_webhook_fails_closed_without_secret(self, tmp_path, monkeypatch):
		client = self._tg_client(tmp_path, monkeypatch, secret=None)
		from core.approvals import get_approval_store

		approval = get_approval_store().create('No secret?', timeout_s=600)
		update = {'callback_query': {'id': 'c1', 'data': f'appr:{approval.id}:approve',
									   'from': {'id': 123}, 'message': {'message_id': 1, 'chat': {'id': 123}}}}
		resp = client.post('/api/telegram/webhook', json=update)
		assert resp.status_code == 503
		assert get_approval_store().get(approval.id)['status'] == 'pending'

	def test_webhook_rejects_wrong_secret(self, tmp_path, monkeypatch):
		client = self._tg_client(tmp_path, monkeypatch)
		from core.approvals import get_approval_store

		approval = get_approval_store().create('Wrong secret?', timeout_s=600)
		update = {'callback_query': {'id': 'c1', 'data': f'appr:{approval.id}:approve',
									   'from': {'id': 123}, 'message': {'message_id': 1, 'chat': {'id': 123}}}}
		resp = client.post('/api/telegram/webhook', json=update, headers=self._hdr('nope'))
		assert resp.status_code == 401
		assert get_approval_store().get(approval.id)['status'] == 'pending'

	def test_webhook_malformed_shapes_do_not_500(self, tmp_path, monkeypatch):
		client = self._tg_client(tmp_path, monkeypatch)
		for bad in ({'callback_query': 'nope'}, {'callback_query': {'data': 42, 'message': ['x']}},
					{'callback_query': {'data': 'appr:x:approve', 'message': 'str', 'from': 'str'}}):
			resp = client.post('/api/telegram/webhook', json=bad, headers=self._hdr())
			assert resp.status_code < 500, resp.get_data(as_text=True)

	def test_telegram_token_redacted_from_errors(self, monkeypatch):
		monkeypatch.setenv('THUON_TELEGRAM_BOT_TOKEN', 'SECRETTOKEN123')

		def boom(*a, **kw):
			raise RuntimeError('failed https://api.telegram.org/botSECRETTOKEN123/sendMessage')

		monkeypatch.setattr('core.telegram.requests.post', boom)
		from core.telegram import send_message

		out = send_message('hi', chat_id='1')
		assert out['status'] == 'error'
		assert 'SECRETTOKEN123' not in out['error']

	def test_approval_keyboard_rejects_colon_id(self, monkeypatch):
		monkeypatch.setenv('THUON_TELEGRAM_BOT_TOKEN', 'T')
		from capabilities.telegram_notify import TelegramNotifyCap

		out = TelegramNotifyCap().approval(approval_id='bad:id', message='x', chat_id='1')
		assert out['status'] == 'error'

	def test_approval_method_validates_pending(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_TELEGRAM_BOT_TOKEN', 'T')
		monkeypatch.setenv('THUON_TELEGRAM_CHAT_ID', '123')
		monkeypatch.setattr('core.telegram.requests.post',
							lambda *a, **kw: type('R', (), {'status_code': 200, 'json': lambda self: {'ok': True}})())
		from capabilities.telegram_notify import TelegramNotifyCap

		out = TelegramNotifyCap().approval(approval_id='appr-doesnotexist', message='x')
		assert out['status'] == 'error'

	def test_approval_create_notify_is_async(self, tmp_path, monkeypatch):
		import time as _time

		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_TELEGRAM_BOT_TOKEN', 'T')
		monkeypatch.setenv('THUON_TELEGRAM_CHAT_ID', '123')
		called = []

		def slow_post(url, json=None, timeout=None):
			_time.sleep(1.0)
			called.append(url)
			return type('R', (), {'status_code': 200, 'json': lambda self: {'ok': True}})()

		monkeypatch.setattr('core.telegram.requests.post', slow_post)
		from core.approvals import get_approval_store

		start = _time.time()
		get_approval_store().create('async notify?', timeout_s=600)
		assert _time.time() - start < 0.5
		for _ in range(40):
			if called:
				break
			_time.sleep(0.1)
		assert called

	def test_clip_rejects_non_string_text_and_extension_origin_ok(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		from core.company_profile import reset_company_profile

		reset_company_profile()
		from tests.ci.test_core_nodes import _create_test_app

		client = _create_test_app().test_client()
		assert client.post('/api/clip', json={'text': {'a': 1}}).status_code == 400
		assert client.post('/api/clip', json={'text': 'x' * 20, 'title': 5}).status_code == 400
		resp = client.post('/api/clip', json={'url': 'https://e.com', 'title': 'Ext',
											  'text': f'extension origin body {time.time_ns()}'},
					    headers={'Origin': 'chrome-extension://abcdef'})
		assert resp.status_code == 200, resp.get_data(as_text=True)
		assert '/' not in resp.get_json()['clip_file']
		reset_company_profile()

	def test_clip_survives_kb_reload(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		from core.company_profile import CompanyProfile

		profile = CompanyProfile(profile_dir=tmp_path / 'company')
		res = profile.ingest_clip('Survivor', 'https://e.com/s', f'unique clip body {time.time_ns()} zeta')
		assert res['chunks_added'] >= 1
		profile.reload()
		# Survival = the reload (which wipes the JSON store and re-ingests
		# company/*.md) still sees the chunk, because ingest_clip wrote it
		# as a company markdown file. (Single-doc BM25 scores degenerate
		# to 0, so assert counts/files rather than search hits.)
		assert profile.chunk_count >= 1
		assert list((tmp_path / 'company').glob('clip-*.md'))

	def test_travel_brief_codes_and_passport_alpha2(self, monkeypatch, tmp_path):
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		seen = {}

		class _Resp:
			def __init__(self, payload):
				self._payload = payload
				self.headers = {}

			def json(self):
				return self._payload

		def fake(method, url, headers, data, timeout, allow_private=False):
			seen.setdefault('urls', []).append(url)
			if 'geocoding-api' in url:
				return _Resp({'results': [{'name': 'London', 'latitude': 51.5, 'longitude': -0.12,
										   'country': 'United Kingdom', 'country_code': 'GB',
										   'timezone': 'Europe/London'}]}), url
			if 'api.open-meteo' in url:
				return _Resp({'daily': {'time': ['2026-12-20'], 'temperature_2m_max': [1.0],
										'temperature_2m_min': [0.0], 'precipitation_probability_max': [1]}}), url
			if 'countriesnow' in url:
				if url.endswith('/capital'):
					return _Resp({'data': [{'name': 'United Kingdom', 'capital': 'London', 'iso2': 'GB', 'iso3': 'GBR'}]}), url
				if url.endswith('/currency'):
					return _Resp({'data': [{'name': 'United Kingdom', 'currency': 'GBP', 'iso2': 'GB', 'iso3': 'GBR'}]}), url
				if url.endswith('/population'):
					return _Resp({'data': [{'country': 'United Kingdom', 'code': 'GBR', 'iso3': 'GBR',
											'populationCounts': [{'year': 2024, 'value': 1}]}]}), url
				if url.endswith('/iso'):
					return _Resp({'data': [{'name': 'United Kingdom', 'Iso2': 'GB', 'Iso3': 'GBR'},
										 {'name': 'Kenya', 'Iso2': 'KE', 'Iso3': 'KEN'}]}), url
			if 'nominatim' in url:
				return _Resp([{'display_name': 'Big Ben, London', 'type': 'tower'}]), url
			if 'en.wikipedia.org/api/rest_v1' in url:
				return _Resp({'extract': 'London.'}), url
			if 'en.wikipedia.org/w/api.php' in url:
				return _Resp({'query': {'search': [{'title': 'Visa requirements for Kenyan citizens'}]}}), url
			raise AssertionError(url)

		monkeypatch.setattr('capabilities.core_nodes._checked_request', fake)
		from capabilities.productivity import TravelBriefCap

		out = TravelBriefCap().brief(place='London', days=1, passport='KE')
		assert out['status'] == 'success'
		assert out['cca3'] == 'GBR'
		assert out['country_code'] == 'GB'
		assert 'Kenyan' in out['visa_note']
		assert any('Kenyan' in u for u in seen['urls'])

	def test_clip_token_is_scoped(self, monkeypatch, tmp_path):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_AUTH_TOKEN', 'full-token')
		monkeypatch.setenv('THUON_CLIP_TOKEN', 'clip-token')
		from core.company_profile import reset_company_profile

		reset_company_profile()
		from tests.ci.test_core_nodes import _create_test_app

		client = _create_test_app().test_client()
		payload = {'url': 'https://e.com', 'title': 'Scoped', 'text': f'scoped clip body {time.time_ns()}'}
		assert client.post('/api/clip', json=payload).status_code == 401
		assert client.post('/api/clip', json=payload, headers={'X-API-Token': 'clip-token'}).status_code == 200
		assert client.post('/api/clip', json=payload, headers={'X-API-Token': 'full-token'}).status_code == 200
		# The clip token must not work anywhere else.
		assert client.get('/api/approvals', headers={'X-API-Token': 'clip-token'}).status_code == 401
		reset_company_profile()

	def test_travel_legs_run_concurrently(self, monkeypatch, tmp_path):
		import threading as _threading
		import time as _time

		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		from tests.ci.test_productivity import TestTravelBriefGather

		state = {'in_flight': 0, 'max_in_flight': 0}
		lock = _threading.Lock()

		TestTravelBriefGather()._fake_checked(monkeypatch)
		import capabilities.core_nodes as _cn

		inner = _cn._checked_request

		def tracking(method, url, headers, data, timeout, allow_private=False):
			with lock:
				state['in_flight'] += 1
				state['max_in_flight'] = max(state['max_in_flight'], state['in_flight'])
			try:
				_time.sleep(0.25)
				return inner(method, url, headers, data, timeout, allow_private)
			finally:
				with lock:
					state['in_flight'] -= 1

		monkeypatch.setattr('capabilities.core_nodes._checked_request', tracking)
		from capabilities.productivity import TravelBriefCap

		out = TravelBriefCap().brief(place='London', days=1, passport='GBR')
		assert out['status'] == 'success'
		assert state['max_in_flight'] >= 2

	def test_telegram_polling_decides_and_gates(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_TELEGRAM_BOT_TOKEN', 'T')
		monkeypatch.setenv('THUON_TELEGRAM_CHAT_ID', '123')
		monkeypatch.delenv('THUON_TELEGRAM_POLLING', raising=False)
		import core.telegram as tg

		assert tg.polling_wanted() is False  # opt-in env not set
		monkeypatch.setenv('THUON_TELEGRAM_POLLING', '1')
		assert tg.polling_wanted() is True
		monkeypatch.delenv('THUON_TELEGRAM_CHAT_ID', raising=False)
		monkeypatch.delenv('THUON_TELEGRAM_USER_ID', raising=False)
		assert tg.polling_wanted() is False  # no allow-list: never starts
		monkeypatch.setenv('THUON_TELEGRAM_CHAT_ID', '123')

		from core.approvals import get_approval_store

		approval = get_approval_store().create('Poll decide?', timeout_s=600)
		calls = []

		class _Resp:
			def __init__(self, payload):
				self._payload = payload
				self.status_code = 200

			def json(self):
				return self._payload

		def fake_post(url, json=None, timeout=None):
			calls.append(url)
			if url.endswith('/getUpdates'):
				return _Resp({'ok': True, 'result': [{'update_id': 41, 'callback_query': {
					'id': 'cb9', 'data': f'appr:{approval.id}:approve', 'from': {'id': 123},
					'message': {'message_id': 3, 'chat': {'id': 123}, 'text': 'Approval needed'}}}]})
			return _Resp({'ok': True, 'result': True})

		monkeypatch.setattr('core.telegram.requests.post', fake_post)
		offset, results = tg.poll_once(offset=0, timeout_s=1)
		assert offset == 42
		assert results and results[0]['decided'] is True
		assert get_approval_store().get(approval.id)['status'] == 'approved'
		assert any(u.endswith('/answerCallbackQuery') for u in calls)

	def test_builder_dispatches_nondefault_method(self, monkeypatch, tmp_path):
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		from tests.ci.test_productivity import TestTravelBriefGather

		TestTravelBriefGather()._fake_checked(monkeypatch)
		from core.bundle import app_root

		pipe_file = app_root() / 'data' / 'pipelines' / '_test_brief_dispatch.yaml'
		pipe_file.write_text(
			"name: _test_brief_dispatch\nsteps:\n  - capability: travel_brief\n    method: brief\n    params:\n      place: London\n      days: 2\n", encoding='utf-8')
		try:
			from tests.ci.test_core_nodes import _create_test_app

			client = _create_test_app().test_client()
			resp = client.post('/api/pipeline/_test_brief_dispatch', json={})
			assert resp.status_code == 200, resp.get_data(as_text=True)
			body = resp.get_json()
			text = str(body)
			assert 'GBP' in text or 'success' in text.lower()
		finally:
			pipe_file.unlink(missing_ok=True)
