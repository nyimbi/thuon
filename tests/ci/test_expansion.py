# tests/ci/test_expansion.py
"""Expansion tranche: messaging connectors, voice unification, system
optimize, wearable micro-interactions, financial intelligence."""

import hashlib
import hmac
import importlib.util
import json
import os
import time


def _resp(payload, status=200):
	return type('R', (), {'status_code': status, 'text': str(payload),
						  'json': lambda self: payload})()


class TestMessagingConnectors:
	def test_whatsapp_send_and_redaction(self, monkeypatch):
		seen = {}

		def fake_post(url, json=None, timeout=None, headers=None):
			seen.update(url=url, json=json, headers=headers)
			return _resp({'messages': [{'id': 'wamid.1'}]}, 201)

		monkeypatch.setenv('THUON_WHATSAPP_TOKEN', 'WA-SECRET')
		monkeypatch.setenv('THUON_WHATSAPP_PHONE_ID', '1234567890')
		monkeypatch.setattr('capabilities.whatsapp.requests.post', fake_post)
		from capabilities.whatsapp import WhatsAppCap

		out = WhatsAppCap().send_text(to='+15551234567', message='hello')
		assert out['status'] == 'success'
		assert seen['url'].endswith('/1234567890/messages')
		assert seen['headers']['Authorization'] == 'Bearer WA-SECRET'
		assert seen['json']['to'] == '15551234567'

		def boom(*a, **kw):
			raise RuntimeError('dial failed for Bearer WA-SECRET endpoint')

		monkeypatch.setattr('capabilities.whatsapp.requests.post', boom)
		out = WhatsAppCap().send_text(to='1555', message='x')
		assert out['status'] == 'error' and 'WA-SECRET' not in out['error']

	def test_whatsapp_unconfigured(self, monkeypatch):
		monkeypatch.delenv('THUON_WHATSAPP_TOKEN', raising=False)
		monkeypatch.delenv('THUON_WHATSAPP_PHONE_ID', raising=False)
		from capabilities.whatsapp import WhatsAppCap

		assert WhatsAppCap().send_text(to='1', message='x')['status'] == 'error'
		assert WhatsAppCap().status()['configured'] is False

	def test_google_chat_and_discord_send(self, monkeypatch):
		seen = {}

		def fake_post(url, json=None, timeout=None, headers=None):
			seen.update(url=url, json=json, headers=headers)
			return _resp({})

		monkeypatch.setenv('THUON_GOOGLE_CHAT_WEBHOOK_URL', 'https://chat.googleapis.com/v1/spaces/AAA/messages?key=k')
		monkeypatch.setenv('THUON_DISCORD_BOT_TOKEN', 'DISC-SECRET')
		monkeypatch.setattr('capabilities.google_chat.requests.post', fake_post)
		monkeypatch.setattr('capabilities.discord_bot.requests.post', fake_post)
		from capabilities.discord_bot import DiscordBotCap
		from capabilities.google_chat import GoogleChatCap

		out = GoogleChatCap().send(message='hi space', thread_key='t-1')
		assert out['status'] == 'success' and 'threadKey=t-1' in seen['url']
		out = DiscordBotCap().send(channel_id='99', message='hi discord')
		assert out['status'] == 'success'
		assert seen['url'].endswith('/channels/99/messages')
		assert seen['headers']['Authorization'] == 'Bot DISC-SECRET'

	def test_imessage_gated_and_send(self, monkeypatch):
		import capabilities.imessage as im

		monkeypatch.setattr(im, '_supported', lambda: False)
		assert im.send(to='+1', message='x')['status'] == 'error'
		assert 'macOS' in im.send(to='+1', message='x')['error']
		assert im.recent()['status'] == 'error'

		monkeypatch.setattr(im, '_supported', lambda: True)
		seen = {}

		def fake_run(argv, capture_output=None, text=None, timeout=None):
			seen['argv'] = argv
			return type('P', (), {'returncode': 0, 'stdout': '', 'stderr': ''})()

		monkeypatch.setattr(im.subprocess, 'run', fake_run)
		out = im.send(to='+15551234567', message='quotes "inside" text')
		assert out['status'] == 'success'
		assert 'participant' in seen['argv'][2]

	def test_whatsapp_webhook_verify_and_signature(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_WHATSAPP_VERIFY_TOKEN', 'verifyme')
		from tests.ci.test_core_nodes import _create_test_app

		client = _create_test_app().test_client()
		# fail-closed without app secret
		assert client.post('/api/whatsapp/webhook', json={'entry': []}).status_code == 503
		# verification handshake
		resp = client.get('/api/whatsapp/webhook?hub.mode=subscribe&hub.verify_token=verifyme&hub.challenge=CH42')
		assert resp.status_code == 200 and resp.get_data(as_text=True) == 'CH42'
		assert client.get('/api/whatsapp/webhook?hub.verify_token=wrong&hub.challenge=CH42').status_code == 403

		monkeypatch.setenv('THUON_WHATSAPP_APP_SECRET', 'appsecret')
		body = json.dumps({'entry': [{'changes': [{'value': {'messages': [
			{'from': '15551234567', 'type': 'text', 'text': {'body': 'hello thuon'}}]}}]}]}).encode()
		sig = 'sha256=' + hmac.new(b'appsecret', body, hashlib.sha256).hexdigest()
		bad = client.post('/api/whatsapp/webhook', data=body, content_type='application/json',
						  headers={'X-Hub-Signature-256': 'sha256=deadbeef'})
		assert bad.status_code == 401
		good = client.post('/api/whatsapp/webhook', data=body, content_type='application/json',
						   headers={'X-Hub-Signature-256': sig})
		assert good.status_code == 200 and good.get_json()['events'] == 1


class TestVoiceUnification:
	def test_voice_speak_and_transcribe(self, monkeypatch):
		monkeypatch.setattr('core.tts.synthesize',
							lambda text, voice='', rate=0, engine='': {'status': 'success', 'path': '/tmp/x.mp3', 'engine': 'edge-tts'})
		monkeypatch.setattr('tools.whisper_transcribe.WhisperTranscriber.transcribe',
							lambda self, file_path, language='', model_size='base': {
								'status': 'success', 'text': 'hello from audio', 'engine': 'cohere-local'})
		from capabilities.voice import VoiceCap

		cap = VoiceCap()
		spoken = cap.speak(text='say this')
		assert spoken['status'] == 'success' and spoken['engine'] == 'edge-tts'
		heard = cap.transcribe(file_path='/tmp/a.webm')
		assert heard['text'] == 'hello from audio' and heard['engine'] == 'cohere-local'

	def test_whisper_tool_prefers_cohere(self, monkeypatch, tmp_path):
		audio = tmp_path / 'a.wav'
		audio.write_bytes(b'RIFFfake')
		monkeypatch.setattr('core.transcribe.transcribe_file',
							lambda path, language='auto': {'text': 'cohere heard this', 'model': 'm', 'elapsed_ms': 12})
		from tools.whisper_transcribe import WhisperTranscriber

		out = WhisperTranscriber().transcribe(str(audio))
		assert out['status'] == 'success' and out['engine'] == 'cohere-local'
		assert out['text'] == 'cohere heard this'


class TestSystemOptimize:
	def test_audit_shape(self):
		from capabilities.system_optimize import SystemOptimizeCap

		out = SystemOptimizeCap().audit()
		assert out['status'] == 'success'
		for key in ('platform', 'cpu_count', 'disk', 'caches', 'top_processes', 'sources_errors'):
			assert key in out
		planned = SystemOptimizeCap().plan()
		assert planned['status'] == 'success' and isinstance(planned['suggestions'], list)

	def test_purge_caches_allowlist_and_dry_run(self, monkeypatch, tmp_path):
		home = tmp_path / 'home'
		cache = home / '.cache' / 'junk'
		cache.mkdir(parents=True)
		(cache / 'f.bin').write_bytes(b'x' * 100)
		monkeypatch.setenv('HOME', str(home))
		from capabilities.system_optimize import SystemOptimizeCap

		dry = SystemOptimizeCap().purge_caches(dry_run='true')
		assert dry['dry_run'] is True and (cache / 'f.bin').exists()
		done = SystemOptimizeCap().purge_caches(dry_run='false')
		assert done['dry_run'] is False and not (cache / 'f.bin').exists()


class TestWearables:
	def _client(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_AUTH_TOKEN', 'full-token')
		monkeypatch.setenv('THUON_WEARABLE_TOKEN', 'wear-token')
		from core.company_profile import reset_company_profile

		reset_company_profile()
		from tests.ci.test_core_nodes import _create_test_app

		return _create_test_app().test_client()

	def test_scoped_token_and_note_capture(self, tmp_path, monkeypatch):
		client = self._client(tmp_path, monkeypatch)
		body = {'type': 'note', 'text': 'wrist note', 'source': 'watch'}
		assert client.post('/api/wearables/events', json=body).status_code == 401
		assert client.post('/api/wearables/events', json=body,
						   headers={'X-API-Token': 'wear-token'}).status_code == 200
		# wearable token must not work elsewhere
		assert client.get('/api/wearables/events', headers={'X-API-Token': 'wear-token'}).status_code == 401
		listed = client.get('/api/wearables/events', headers={'X-API-Token': 'full-token'}).get_json()
		assert listed['count'] >= 1 and listed['events'][0]['type'] == 'note'

		cap_resp = client.post('/api/wearables/events',
							   json={'type': 'capture', 'text': f'watch capture {time.time_ns()} unique words'},
							   headers={'X-API-Token': 'wear-token'})
		assert cap_resp.status_code == 200, cap_resp.get_data(as_text=True)
		assert cap_resp.get_json()['action']['chunks_added'] >= 1

	def test_approve_and_status_actions(self, tmp_path, monkeypatch):
		client = self._client(tmp_path, monkeypatch)
		from core.approvals import get_approval_store

		approval = get_approval_store().create('Wearable approve?', timeout_s=600)
		resp = client.post('/api/wearables/events',
						   json={'type': 'approve', 'approval_id': approval.id},
						   headers={'X-API-Token': 'wear-token'})
		assert resp.status_code == 200 and resp.get_json()['action']['decided'] is True
		assert get_approval_store().get(approval.id)['status'] == 'approved'

		status = client.post('/api/wearables/events', json={'type': 'status'},
							 headers={'X-API-Token': 'wear-token'}).get_json()
		assert 'pending_approvals' in status['action']

		from core.company_profile import reset_company_profile

		reset_company_profile()


class TestFinanceIntelligence:
	def test_portfolio_weights(self):
		from capabilities.finance_intelligence import FinanceIntelligenceCap

		out = FinanceIntelligenceCap().portfolio(holdings=json.dumps([
			{'symbol': 'VOO', 'kind': 'etf', 'quantity': 10, 'price': 500},
			{'symbol': 'CASH', 'kind': 'cash', 'value': 5000},
			'not-a-row',
		]))
		assert out['status'] == 'success' and out['total_value'] == 10000.0
		assert out['skipped_rows'] == 1
		weights = {p['symbol']: p['weight_pct'] for p in out['positions']}
		assert weights == {'VOO': 50.0, 'CASH': 50.0}
		assert 'not financial advice' in out['disclaimer']

	def test_budget_runway_and_anomaly(self):
		from capabilities.finance_intelligence import FinanceIntelligenceCap

		rows = []
		for month, total in (('2026-09', 1000), ('2026-10', 1000), ('2026-11', 3000)):
			rows.append({'date': f'{month}-05', 'amount': total, 'category': 'living', 'merchant': 'Store'})
		out = FinanceIntelligenceCap().budget(transactions=json.dumps(rows), balance='12000')
		assert out['months'] == ['2026-09', '2026-10', '2026-11']
		assert out['median_monthly_spend'] == 1000.0
		assert out['runway_months'] == 12.0
		assert out['anomaly_months'] and out['anomaly_months'][0]['month'] == '2026-11'

	def test_networth(self):
		from capabilities.finance_intelligence import FinanceIntelligenceCap

		out = FinanceIntelligenceCap().networth(
			assets=json.dumps([{'name': 'House', 'value': 300000}, {'name': 'Savings', 'value': 20000}]),
			liabilities=json.dumps([{'name': 'Mortgage', 'value': 180000}]))
		assert out['net_worth'] == 140000.0


class TestIMessageQuery:
	def _fake_db(self, tmp_path, monkeypatch):
		import sqlite3 as _sq

		import capabilities.imessage as im

		db = tmp_path / 'chat.db'
		conn = _sq.connect(str(db))
		conn.executescript(
			'CREATE TABLE handle (rowid INTEGER PRIMARY KEY, id TEXT);'
			'CREATE TABLE message (rowid INTEGER PRIMARY KEY, text TEXT, date INTEGER, is_from_me INTEGER, handle_id INTEGER);'
		)
		conn.executemany('INSERT INTO handle VALUES (?, ?)', [(1, '+254700000001'), (2, 'alice@example.com')])
		# apple-epoch ns for the fixture timestamps
		from datetime import datetime, timezone

		def ns(iso):
			return int((datetime.fromisoformat(iso).replace(tzinfo=timezone.utc)
						- datetime(2001, 1, 1, tzinfo=timezone.utc)).total_seconds() * 1e9)

		rows = [
			('Lunch tomorrow?', ns('2026-12-01T10:00:00'), 0, 1),
			('Yes, noon works', ns('2026-12-01T10:05:00'), 1, 1),
			('Invoice attached', ns('2026-12-10T09:00:00'), 0, 2),
			('Lunch invoice paid', ns('2026-12-12T18:00:00'), 1, 1),
		]
		conn.executemany('INSERT INTO message (text, date, is_from_me, handle_id) VALUES (?, ?, ?, ?)', rows)
		conn.commit()
		conn.close()
		monkeypatch.setattr(im, '_db_path', lambda: db)
		monkeypatch.setattr(im, '_supported', lambda: True)
		return im

	def test_query_search_filter_sort_page(self, tmp_path, monkeypatch):
		im = self._fake_db(tmp_path, monkeypatch)
		# text search, case-insensitive substring
		out = im.query(query='lunch')
		assert out['status'] == 'success' and out['total'] == 2
		# from_me filter
		assert im.query(from_me='me')['total'] == 2
		assert im.query(from_me='them')['total'] == 2
		# handle filter
		assert im.query(handle='alice')['total'] == 1
		# since bound
		assert im.query(since='2026-12-10')['total'] == 2
		# order ascending reverses date order
		asc = im.query(order='date_asc', limit=2)
		assert [m['text'] for m in asc['messages']] == ['Lunch tomorrow?', 'Yes, noon works']
		assert asc['total'] == 4
		# pagination: second page continues where first stopped
		page2 = im.query(order='date_asc', limit=2, offset=2)
		assert page2['messages'][0]['text'] == 'Invoice attached'
		# dates rendered ISO
		assert asc['messages'][0]['date'].startswith('2026-12-01')

	def test_capability_class_query_method(self, tmp_path, monkeypatch):
		# Regression: IMessageCap.query's parameter shadows the module
		# function — the class method must still dispatch correctly.
		self._fake_db(tmp_path, monkeypatch)
		from capabilities.imessage import IMessageCap

		out = IMessageCap().query(query='lunch', order='date_asc', limit=1)
		assert out['status'] == 'success' and out['messages'][0]['text'] == 'Lunch tomorrow?'

	def test_conversations_and_stats(self, tmp_path, monkeypatch):
		im = self._fake_db(tmp_path, monkeypatch)
		convs = im.conversations()
		assert convs['status'] == 'success' and convs['count'] == 2
		# newest activity first: +2547... last spoke 2026-12-12
		assert convs['conversations'][0]['handle'] == '+254700000001'
		assert convs['conversations'][0]['message_count'] == 3
		assert convs['conversations'][0]['last_text'] == 'Lunch invoice paid'
		stats = im.stats()
		assert stats['total_messages'] == 4 and stats['from_me'] == 2 and stats['distinct_handles'] == 2
		assert stats['latest'].startswith('2026-12-12')

	def test_http_endpoints(self, tmp_path, monkeypatch):
		self._fake_db(tmp_path, monkeypatch)
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		from tests.ci.test_core_nodes import _create_test_app

		client = _create_test_app().test_client()
		resp = client.get('/api/imessage/messages?query=lunch&order=date_asc')
		assert resp.status_code == 200, resp.get_data(as_text=True)
		body = resp.get_json()
		assert body['total'] == 2 and body['messages'][0]['text'] == 'Lunch tomorrow?'
		resp = client.get('/api/imessage/conversations?limit=1')
		assert resp.get_json()['conversations'][0]['handle'] == '+254700000001'


class TestExtractToTable:
	MPESA_MSGS = [
		{'text': 'QK12ABC34D Confirmed. You have received KSh1,500.00 from JOHN DOE 254712345678. New M-PESA balance is KSh23,400.00.', 'date': '2026-12-01T10:00:00+00:00', 'handle': 'MPESA'},
		{'text': 'QK34XYZ56E Confirmed. KSh2,000.00 sent to JANE DOE 254798765432 on 12/12/26 at 3:45 PM. New M-PESA balance is KSh21,400.00.', 'date': '2026-12-12T15:45:00+00:00', 'handle': 'MPESA'},
		{'text': 'You have withdrawn KSh3,000.00 from Safaricom Shop Nairobi. Agent code 123456.', 'date': '2026-12-05T09:00:00+00:00', 'handle': 'MPESA'},
		{'text': 'Good morning, your appointment is confirmed', 'date': '2026-12-02T09:00:00+00:00', 'handle': 'Clinic'},
	]

	def test_mpesa_parse_and_spreadsheet(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		from capabilities.extract_to_table import ExtractToTableCap

		out = ExtractToTableCap().from_messages(messages=json.dumps({'messages': self.MPESA_MSGS}),
											   kind='mpesa', output='both', filename='mpesa_test')
		assert out['status'] == 'success' and out['row_count'] == 3 and out['skipped'] == 1
		by_type = {r['type']: r for r in out['rows']}
		assert by_type['received']['amount'] == 1500.0 and by_type['received']['code'] == 'QK12ABC34D'
		assert by_type['received']['balance'] == 23400.0 and by_type['received']['phone'] == '254712345678'
		assert by_type['sent']['counterparty'].startswith('JANE DOE')
		assert by_type['withdrawal']['amount'] == 3000.0

		from openpyxl import load_workbook

		ws = load_workbook(out['xlsx_path']).active
		header = [c.value for c in ws[1]]
		assert 'amount' in header and 'counterparty' in header
		assert ws.max_row == 4  # header + 3 rows

	def test_generic_kv_and_csv(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		from capabilities.extract_to_table import ExtractToTableCap

		kv = 'vendor: Acme Ltd\ntotal: 4500\ncurrency: KES\n\nvendor: Beta Co\ntotal: 1200\ncurrency: KES'
		out = ExtractToTableCap().extract(text=kv, kind='receipt', output='csv', filename='kv_test')
		assert out['row_count'] == 2 and out['rows'][0]['vendor'] == 'Acme Ltd'

		csv_text = 'date,amount,note\n2026-12-01,100,first\n2026-12-02,200,second'
		out = ExtractToTableCap().extract(text=csv_text, kind='generic', output='none')
		assert out['row_count'] == 2 and out['rows'][1]['amount'] == '200'

	def test_from_file(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		src = tmp_path / 'msgs.txt'
		src.write_text(self.MPESA_MSGS[0]['text'] + '\n' + self.MPESA_MSGS[1]['text'], encoding='utf-8')
		from capabilities.extract_to_table import ExtractToTableCap

		out = ExtractToTableCap().from_file(file_path=str(src), kind='mpesa', output='none')
		assert out['status'] == 'success' and out['row_count'] == 2

	def test_import_endpoint_text_and_file(self, tmp_path, monkeypatch):
		import base64 as _b64

		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		from core.company_profile import reset_company_profile

		reset_company_profile()
		from tests.ci.test_core_nodes import _create_test_app

		client = _create_test_app().test_client()
		resp = client.post('/api/import', json={'title': 'Statement', 'text': f'imported statement body {time.time_ns()}'})
		assert resp.status_code == 200, resp.get_data(as_text=True)
		assert resp.get_json()['chunks_added'] >= 1
		assert (tmp_path / 'imports').exists()

		raw = f'file import body {time.time_ns()}'.encode()
		resp = client.post('/api/import', json={'filename': 'notes.txt',
												'content_base64': _b64.b64encode(raw).decode()})
		assert resp.status_code == 200, resp.get_data(as_text=True)
		assert client.post('/api/import', json={'filename': 'x.txt', 'content_base64': '!!!'}).status_code == 400
		reset_company_profile()


class TestSemanticIndexing:
	def test_ingest_indexes_vectors(self, tmp_path, monkeypatch):
		import tools.vector_search as vs_mod

		calls = []

		class _RecordingVec:
			def add_documents(self, texts, metadata=None, collection='default'):
				calls.append({'texts': list(texts), 'metadata': list(metadata or []), 'collection': collection})
				return {'status': 'success', 'added': len(texts)}

		monkeypatch.setattr(vs_mod, 'VectorSearchTool', _RecordingVec)
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		from core.company_profile import CompanyProfile

		profile = CompanyProfile(profile_dir=tmp_path / 'company')
		body = ('automobile coverage policy details for the family car with '
              'comprehensive collision protection and roadside assistance benefits june')
		res = profile.ingest_clip('Insurance', 'https://e.com', body)
		assert res['chunks_added'] >= 1
		assert calls, 'ingest_clip must index chunks into the vector store'
		assert any('automobile coverage' in t for t in calls[-1]['texts'])
		assert calls[-1]['metadata'][0]['source'].endswith('.md')

	def test_persist_dir_under_data_dir(self, monkeypatch, tmp_path):
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		monkeypatch.delenv('THUON_CHAT_DATA_DIR', raising=False)
		from tools.vector_search import _persist_dir

		# the store DB file lives directly under the data dir
		assert _persist_dir() == str(tmp_path)


class TestVectorStore:
	def _store(self, tmp_path):
		from core.vector_store import VectorStore

		def fake_embed(texts):
			out = []
			for t in texts:
				low = str(t).lower()
				out.append([low.count('car'), low.count('insurance'), low.count('recipe'), len(low) % 7])
			return out

		return VectorStore(tmp_path / 'vectors.sqlite3', embedder=fake_embed, dim=4)

	def test_add_search_dedupe_delete(self, tmp_path):
		store = self._store(tmp_path)
		added = store.add(['car insurance policy', 'pasta recipe steps', 'car accident claim'],
						  [{'source': 'a.md'}, {'source': 'b.md'}, {'source': 'a.md'}])
		assert added == {'added': 3, 'skipped': 0}
		# re-adding identical content is a no-op (no re-embed)
		again = store.add(['car insurance policy'], [{'source': 'a.md'}])
		assert again == {'added': 0, 'skipped': 1}
		assert store.count() == 3

		hits = store.search('car insurance', top_k=2)
		assert hits and hits[0]['text'] == 'car insurance policy'
		assert hits[0]['score'] > hits[-1]['score']

		# full-sync reconciliation drops stale vectors
		keep = store.shas()
		keep.discard(hits[0]['id'])
		removed = store.delete_missing(keep)
		assert removed == 1 and store.count() == 2

	def test_migrates_legacy_blob_schema(self, tmp_path):
		import sqlite3 as _sq

		import numpy as _np

		from core.vector_store import VectorStore

		path = tmp_path / 'vectors.sqlite3'
		conn = _sq.connect(str(path))
		conn.execute('CREATE TABLE vectors (sha TEXT PRIMARY KEY, collection TEXT, source TEXT, '
					 'text TEXT, dim INTEGER, embedding BLOB, created_at REAL)')
		blob = _np.array([1.0, 0.0, 0.0, 0.0], dtype=_np.float32).tobytes()
		conn.execute("INSERT INTO vectors VALUES ('legacy1', 'default', 'old.md', 'legacy car doc', 4, ?, 0)", (blob,))
		conn.commit()
		conn.close()

		def fake_embed(texts):
			return [[1.0, 0.0, 0.0, 0.0] for _ in texts]

		store = VectorStore(path, embedder=fake_embed, dim=4)
		assert store.count() == 1
		hits = store.search('car', top_k=1)
		assert hits and hits[0]['id'] == 'legacy1' and hits[0]['text'] == 'legacy car doc'


class TestBookmarkImport:
	def _fixture(self, tmp_path):
		EPOCH = 13350000000000000  # chrome date_added (microseconds since 1601)
		data = {'roots': {'bookmark_bar': {'type': 'folder', 'name': 'bar', 'children': [
			{'type': 'folder', 'name': 'Dev', 'children': [
				{'type': 'url', 'name': 'Alpha Docs', 'url': 'https://alpha.example/docs', 'date_added': str(EPOCH)},
				{'type': 'url', 'name': 'Beta Guide', 'url': 'https://beta.example/guide', 'date_added': str(EPOCH)},
			]},
			{'type': 'url', 'name': 'Dup', 'url': 'https://alpha.example/docs', 'date_added': str(EPOCH)},
		]}, 'other': {'type': 'folder', 'name': 'other', 'children': [
			{'type': 'url', 'name': 'Dead Link', 'url': 'https://dead.example/gone', 'date_added': str(EPOCH)},
		]}}}
		path = tmp_path / 'Bookmarks'
		path.write_text(json.dumps(data), encoding='utf-8')
		return path

	def _setup(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		from core.company_profile import reset_company_profile

		reset_company_profile()
		pages = {
			'https://alpha.example/docs': 'Alpha documentation body with setup instructions and examples galore here.',
			'https://beta.example/guide': 'Beta guide body explaining installation steps in clear detail for users.',
		}

		def fake_fetch(url):
			if url in pages:
				return pages[url]
			raise RuntimeError('404 dead page')

		monkeypatch.setattr('capabilities.bookmark_import._extract_page', fake_fetch)
		from capabilities.bookmark_import import BookmarkImportCap

		return BookmarkImportCap()

	def test_import_files_pages_and_records_failures(self, tmp_path, monkeypatch):
		path = self._fixture(tmp_path)
		cap = self._setup(tmp_path, monkeypatch)
		out = cap.import_bookmarks(file_path=str(path))
		assert out['status'] == 'success'
		assert out['matched'] == 3 and out['fetched_ok'] == 2 and out['failed'] == 1
		assert out['chunks_added'] >= 2
		files = list((tmp_path / 'company' / 'bookmarks').glob('*.md'))
		assert len(files) == 2
		body = files[0].read_text(encoding='utf-8')
		assert 'Source: https://' in body and 'Folder:' in body

		# resumable: second run skips existing files, retries only the dead one
		out2 = cap.import_bookmarks(file_path=str(path))
		assert out2['skipped_existing'] == 2 and out2['fetched_ok'] == 0

		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_folder_filter_and_dry_run(self, tmp_path, monkeypatch):
		path = self._fixture(tmp_path)
		cap = self._setup(tmp_path, monkeypatch)
		dry = cap.import_bookmarks(file_path=str(path), folder='Dev', dry_run='true')
		assert dry['dry_run'] is True and dry['selected'] == 2
		out = cap.import_bookmarks(file_path=str(path), folder='Dev', limit=1)
		assert out['selected'] == 1 and out['fetched_ok'] == 1
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_metadata_only_no_fetch(self, tmp_path, monkeypatch):
		path = self._fixture(tmp_path)
		cap = self._setup(tmp_path, monkeypatch)
		out = cap.import_bookmarks(file_path=str(path), fetch_content='false', limit=1)
		assert out['fetched_ok'] == 1
		files = list((tmp_path / 'company' / 'bookmarks').glob('*.md'))
		assert 'Bookmark:' in files[0].read_text(encoding='utf-8')
		from core.company_profile import reset_company_profile

		reset_company_profile()


class TestDirectoryImport:
	def _vault(self, tmp_path):
		import shutil as _sh

		_sh.rmtree(tmp_path / 'company', ignore_errors=True)
		root = tmp_path / 'vault'
		(root / 'sub').mkdir(parents=True)
		(root / '.lake' / 'build').mkdir(parents=True)
		(root / 'note1.md').write_text('# Alpha\n' + 'alpha beta gamma delta ' * 40, encoding='utf-8')
		(root / 'sub' / 'note2.txt').write_text('second note body ' * 30, encoding='utf-8')
		(root / '.lake' / 'build' / 'ignored.md').write_text('should not be imported at all here', encoding='utf-8')
		from openpyxl import Workbook

		wb = Workbook()
		ws = wb.active
		ws.title = 'Data'
		ws.append(['item', 'qty'])
		ws.append(['widget', 3])
		wb.save(str(root / 'sheet.xlsx'))
		return root

	def _cap(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		import tools.vector_search as vs_mod

		class _FakeVec:
			def add_documents(self, texts, metadata=None, collection='default'):
				return {'status': 'success', 'added': len(texts)}

		monkeypatch.setattr(vs_mod, 'VectorSearchTool', _FakeVec)
		from core.company_profile import reset_company_profile

		reset_company_profile()
		from capabilities.directory_import import DirectoryImportCap

		return DirectoryImportCap()

	def test_import_md_txt_xlsx_and_exclusions(self, tmp_path, monkeypatch):
		root = self._vault(tmp_path)
		cap = self._cap(tmp_path, monkeypatch)
		out = cap.import_directory(path=str(root), label='vault-test')
		assert out['status'] == 'success'
		assert out['matched'] == 3 and out['imported'] == 3
		files = sorted(p.name for p in (tmp_path / 'company' / 'imports' / 'vault-test').rglob('*.md'))
		assert 'note1.md' in files and 'sheet.md' in files
		assert not (tmp_path / 'company' / 'imports' / 'vault-test' / '.lake').exists()
		# resumable: second run imports nothing new
		out2 = cap.import_directory(path=str(root), label='vault-test')
		assert out2['skipped_existing'] == 3 and out2['imported'] == 0
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_dry_run_counts_without_writing(self, tmp_path, monkeypatch):
		root = self._vault(tmp_path)
		cap = self._cap(tmp_path, monkeypatch)
		out = cap.import_directory(path=str(root), dry_run='true')
		assert out['dry_run'] is True and out['matched'] == 3
		assert not (tmp_path / 'company' / 'imports').exists()
		from core.company_profile import reset_company_profile

		reset_company_profile()


class TestImageIndex:
	def _png(self, tmp_path, name='diagram.png', text='HELLO'):
		from PIL import Image, ImageDraw

		img = Image.new('RGB', (320, 120), color=(255, 255, 255))
		draw = ImageDraw.Draw(img)
		draw.text((10, 10), text, fill=(0, 0, 0))
		draw.ellipse((180, 20, 300, 100), outline=(255, 0, 0), width=3)
		path = tmp_path / name
		img.save(str(path))
		return path

	def _fake_clip(self, monkeypatch):
		import core.image_index as ii

		def fake_image_vec(path):
			return [1.0] + [0.0] * 511

		def fake_text_vec(text):
			return [1.0] + [0.0] * 511

		monkeypatch.setattr(ii, 'embed_image_file', fake_image_vec)
		monkeypatch.setattr(ii, 'embed_text_clip', fake_text_vec)
		# deterministic OCR stand-in (real tesseract exercised live, not in CI)
		monkeypatch.setattr(ii, 'ocr_image', lambda path: 'HELLO OCR WORLD diagram')
		return ii

	def test_index_image_and_search(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_VECTOR_DB', str(tmp_path / 'vectors.sqlite3'))
		ii = self._fake_clip(monkeypatch)
		from core.company_profile import reset_company_profile

		reset_company_profile()
		path = self._png(tmp_path)
		from capabilities.image_index import ImageIndexCap

		cap = ImageIndexCap()
		out = cap.index_image(file_path=str(path), label='testimg')
		assert out['status'] == 'success' and out['clip_indexed'] is True
		assert out['width'] == 320 and out['ocr_chars'] > 0
		assert out['chunks_added'] >= 1
		assert ii.count() == 1

		hits = cap.search_images(query='a diagram with hello text', top_k=3)
		assert hits['status'] == 'success' and hits['count'] >= 1
		assert hits['results'][0]['path'] == str(path)
		# sidecar text landed in the KB (BM25 search itself degenerates to
		# zero scores on a single-chunk corpus, so assert chunk presence)
		from core.company_profile import get_company_profile

		profile = get_company_profile()
		assert profile.chunk_count >= 1
		sidecar = next((profile._dir / 'imports' / 'testimg' / 'images').glob('*.md'))
		assert 'HELLO OCR WORLD' in sidecar.read_text(encoding='utf-8')
		reset_company_profile()

	def test_caption_lands_in_sidecar(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_VECTOR_DB', str(tmp_path / 'vectors.sqlite3'))
		ii = self._fake_clip(monkeypatch)
		monkeypatch.setattr(ii, 'caption_image', lambda path, model_name='': 'A ladder diagram showing escalation steps one to six.')
		from core.company_profile import reset_company_profile

		reset_company_profile()
		path = self._png(tmp_path, 'ladder2.png')
		from capabilities.image_index import ImageIndexCap

		out = ImageIndexCap().index_image(file_path=str(path), label='captest', caption='true')
		assert out['status'] == 'success' and out['caption_chars'] > 0
		assert out['caption_model'] == ii.resolve_vision_model()
		sidecars = list((tmp_path / 'company' / 'imports' / 'captest' / 'images').glob('*.md'))
		assert sidecars and 'ladder diagram showing escalation' in sidecars[0].read_text(encoding='utf-8')
		reset_company_profile()

	def test_caption_failure_is_recorded_not_fatal(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_VECTOR_DB', str(tmp_path / 'vectors.sqlite3'))
		ii = self._fake_clip(monkeypatch)

		def boom(path, model_name=''):
			raise RuntimeError('vision model not pulled')

		monkeypatch.setattr(ii, 'caption_image', boom)
		from core.company_profile import reset_company_profile

		reset_company_profile()
		path = self._png(tmp_path, 'plain.png')
		from capabilities.image_index import ImageIndexCap

		out = ImageIndexCap().index_image(file_path=str(path), label='captest2', caption='true')
		assert out['status'] == 'success' and out['clip_indexed'] is True
		assert 'vision model not pulled' in out.get('caption_error', '')
		reset_company_profile()

	def test_directory_import_routes_images(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_VECTOR_DB', str(tmp_path / 'vectors.sqlite3'))
		self._fake_clip(monkeypatch)
		from core.company_profile import reset_company_profile

		reset_company_profile()
		root = tmp_path / 'pics'
		root.mkdir()
		self._png(root, 'sketch.png')
		from capabilities.directory_import import DirectoryImportCap

		out = DirectoryImportCap().import_directory(path=str(root), label='pics-test')
		assert out['status'] == 'success' and out['imported'] == 1
		assert (tmp_path / 'company' / 'imports' / 'pics-test' / 'images').exists()
		reset_company_profile()


class TestNarrationEdit:
	def test_alignment_last_take_wins(self):
		from core.narration_edit import align_words, last_take_info

		script = ['the', 'cat', 'sat', 'on', 'the', 'mat']
		hyp = ['the', 'cat', 'sat', 'the', 'cat', 'sat', 'on', 'the', 'mat']
		sent_of = [0, 0, 0, 0, 0, 0]
		events, _cost = align_words(hyp, script)
		info = last_take_info(events, hyp, sent_of)
		kept = [i for i, d in enumerate(info) if d.get('kept')]
		assert kept == [3, 4, 5, 6, 7, 8], kept

	def test_adlib_between_kept_words_survives(self):
		from core.narration_edit import align_words, last_take_info

		script = ['the', 'cat', 'sat']
		hyp = ['the', 'really', 'cat', 'sat']
		events, _cost = align_words(hyp, script)
		info = last_take_info(events, hyp, [0, 0, 0])
		assert info[1]['kept'] is True  # single ad-lib runs on from the line

	def test_build_edit_and_master(self, tmp_path):
		import numpy as np

		from core.narration_edit import build_edit, master_audio, parse_script

		sr = 16000
		rng = np.random.default_rng(1)
		x = (rng.standard_normal(sr * 6) * 0.002).astype(np.float32)  # room tone bed
		words = []
		t = 0.5
		for text in ('hello', 'world', 'this', 'is', 'wrong', 'hello', 'world', 'again'):
			seg = (np.sin(2 * np.pi * 220 * np.arange(int(0.25 * sr)) / sr) * 0.2).astype(np.float32)
			x[int(t * sr):int(t * sr) + len(seg)] = seg
			words.append({'text': text, 'start': t, 'end': t + 0.25})
			t += 0.55
		script = parse_script('Hello world.\n\nThis is wrong again.')
		# atlas: script line1 tokens hello world; line2 this is wrong again — read had a restart on line 1 only
		res = build_edit(x, sr, words, script)
		out = res['audio']
		# head (1.5s) + tail (3s) tone legitimately lengthens a 6s clip
		assert 0 < len(out) < len(x) + 5 * sr
		assert res['summary']['lines_found'] == 2
		mastered, metrics = master_audio(out.copy(), sr, log=lambda _m: None)
		assert metrics['rms_ok'] and metrics['peak_ok']

	def test_cap_clean_end_to_end_fake_asr(self, tmp_path, monkeypatch):
		from pathlib import Path

		import numpy as np
		import soundfile as sf

		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		sr = 16000
		rng = np.random.default_rng(2)
		x = (rng.standard_normal(sr * 6) * 0.002).astype(np.float32)
		words = []
		t = 0.5
		for text in ('hello', 'world', 'hello', 'brave', 'world'):
			seg = (np.sin(2 * np.pi * 200 * np.arange(int(0.25 * sr)) / sr) * 0.2).astype(np.float32)
			x[int(t * sr):int(t * sr) + len(seg)] = seg
			words.append({'text': text, 'start': round(t, 3), 'end': round(t + 0.25, 3)})
			t += 0.55
		wav = tmp_path / 'take.wav'
		sf.write(str(wav), x, sr)

		def fake_transcribe(path, recognizer=None, log=print):
			return {'file': str(path), 'duration': 6.0, 'words': words}

		monkeypatch.setattr('core.narration_edit.transcribe_file', fake_transcribe)
		from capabilities.narration_edit import NarrationEditCap

		out = NarrationEditCap().clean(recording_path=str(wav),
								   script_text='Hello brave world.', name='demo', output='both')
		assert out['status'] == 'success'
		assert out['summary']['lines_found'] == 1
		for key in ('wav', 'mp3', 'report_md'):
			assert Path(out['files'][key]).is_file(), key


class TestKbQuery:
	def _profile(self, tmp_path, monkeypatch):
		import os as _os

		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_VECTOR_DB', str(tmp_path / 'vectors.sqlite3'))
		import tools.vector_search as vs_mod

		class _FakeVec:
			def search(self, query, collection='default', max_results=10):
				if not any(t in str(query).lower() for t in ('alpha', 'beta', 'gamma', 'handbook', 'testing', 'rollout')):
					return {'status': 'success', 'results': []}
				return {'status': 'success', 'results': [
					{'text': 'alpha beta gamma handbook', 'score': 0.9,
					 'metadata': {'source': 'imports/notes/alpha.md'}, 'id': 'v1'}]}

			def add_documents(self, texts, metadata=None, collection='default'):
				return {'status': 'success', 'added': len(texts)}

		monkeypatch.setattr(vs_mod, 'VectorSearchTool', _FakeVec)
		from core.company_profile import CompanyProfile, reset_company_profile

		reset_company_profile()
		profile = CompanyProfile(profile_dir=tmp_path / 'company')
		docs = [
			('alpha.md', 'alpha beta gamma handbook of testing practices and procedures', 1000000),
			('bookmarks/beta.md', 'beta release notes for the alpha client rollout plan', 2000000),
			('imports/notes/alpha.md', 'alpha beta gamma handbook volume two with extended testing checklists', 3000000),
		]
		for rel, body, mtime in docs:
			path = tmp_path / 'company' / rel
			path.parent.mkdir(parents=True, exist_ok=True)
			path.write_text(f'# {rel}\n\n{body}\n', encoding='utf-8')
			_os.utime(path, (mtime, mtime))
		profile.reload()
		return profile

	def test_search_filter_sort_paginate(self, tmp_path, monkeypatch):
		self._profile(tmp_path, monkeypatch)
		from capabilities.kb_query import KbQueryCap

		cap = KbQueryCap()
		allhits = cap.search(query='alpha beta', limit=10)
		assert allhits['status'] == 'success' and allhits['total'] >= 2
		# source filter narrows to imports
		filtered = cap.search(query='alpha beta', source='imports/')
		assert filtered['total'] >= 1
		assert all('imports/' in r['source'] for r in filtered['results'])
		# newest order: imports/notes/alpha.md has the latest mtime
		newest = cap.search(query='alpha', order='newest', limit=10)
		assert newest['results'][0]['source'].endswith('imports/notes/alpha.md')
		# pagination disjointness
		p1 = cap.search(query='alpha beta', limit=1, offset=0)
		p2 = cap.search(query='alpha beta', limit=1, offset=1)
		assert p1['results'][0]['text'] != p2['results'][0]['text']
		assert p1['total'] == p2['total']
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_legacy_absolute_sources_retagged(self, tmp_path, monkeypatch):
		self._profile(tmp_path, monkeypatch)
		from core.company_profile import CompanyProfile, reset_company_profile
		from core.knowledge_ingestion import KnowledgeIngestionPipeline

		company = tmp_path / 'company'
		legacy = KnowledgeIngestionPipeline(store_path=str(company.parent / '_company_kb.json'))
		legacy.retag_sources(lambda s: str(company / s) if not s.startswith('/') else s)
		reset_company_profile()
		profile = CompanyProfile(profile_dir=company)
		sources = {c['source'] for c in profile._kb.all_chunks()}
		assert sources and all(not s.startswith('/') for s in sources), sources
		reset_company_profile()

	def test_documents_and_stats(self, tmp_path, monkeypatch):
		self._profile(tmp_path, monkeypatch)
		from capabilities.kb_query import KbQueryCap

		cap = KbQueryCap()
		docs = cap.documents(order='newest')
		assert docs['total'] == 3
		assert docs['documents'][0]['source'].endswith('imports/notes/alpha.md')
		by_name = cap.documents(order='name')
		assert [d['source'] for d in by_name['documents']] == sorted(d['source'] for d in by_name['documents'])
		stats = cap.stats()
		assert stats['chunks'] >= 3 and stats['documents'] == 3
		assert stats['by_area'].get('bookmarks') == 1 and stats['by_area'].get('imports') == 1
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_rerank_reorders_when_enabled(self, tmp_path, monkeypatch):
		self._profile(tmp_path, monkeypatch)
		monkeypatch.setenv('THUON_RERANK', '1')
		# fake cross-encoder: beta chunk (release notes) outranks alpha for this query
		monkeypatch.setattr('core.rerank.scores',
							lambda query, texts: [0.1 if 'beta' in t else 0.9 for t in texts])
		from capabilities.kb_query import KbQueryCap

		out = KbQueryCap().search(query='beta release rollout', limit=10)
		assert out['reranked'] is True
		assert all('rerank_score' in r for r in out['results'])
		assert out['results'][0]['rerank_score'] >= out['results'][-1]['rerank_score']
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_http_endpoints(self, tmp_path, monkeypatch):
		self._profile(tmp_path, monkeypatch)
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		from tests.ci.test_core_nodes import _create_test_app

		client = _create_test_app().test_client()
		resp = client.get('/api/kb/search?query=alpha&source=bookmarks/')
		assert resp.status_code == 200, resp.get_data(as_text=True)
		body = resp.get_json()
		assert body['total'] >= 1 and all('bookmarks/' in r['source'] for r in body['results'])
		assert client.get('/api/kb/documents?order=name').get_json()['total'] == 3
		assert client.get('/api/kb/stats').get_json()['documents'] == 3
		from core.company_profile import reset_company_profile

		reset_company_profile()


class TestNotebook:
	def _cap(self, tmp_path, monkeypatch, llm=None):
		TestKbQuery()._profile(tmp_path, monkeypatch)

		class _FakeLLM:
			def generate_text(self, prompt, generation_parameters=None):
				p = str(prompt)
				if 'multiple-choice questions' in p:
					return '[{"question":"What is alpha?","options":["one","two","three","four"],"answer_index":1,"explanation":"Beta."}]'
				if p.startswith('Build a mind map as ONLY JSON'):
					return '{"title":"Alpha","children":[{"title":"Handbook","children":[{"title":"Testing"}]}]}'
				if 'audio overview script' in p:
					return '[{"speaker":"A","text":"Welcome to the overview."},{"speaker":"B","text":"Alpha is our handbook topic."}]'
				if 'Summarize this source' in p:
					return '{"summary":"Testing handbook summary.","key_topics":["testing"],"suggested_questions":["What is alpha?"]}'
				if 'flashcards' in p[:200].lower():
					return '[{"front":"What is alpha?","back":"Alpha is the first handbook topic."},{"front":"What is beta?","back":"Beta is the rollout plan."}]'
				return 'Alpha is covered in the handbook [1].'

		from capabilities.notebook import NotebookCap

		return NotebookCap(ai_engine=llm if llm is not None else _FakeLLM())

	def test_chat_cited_and_save_note(self, tmp_path, monkeypatch):
		cap = self._cap(tmp_path, monkeypatch)
		out = cap.chat(question='What is alpha?', save_note='true')
		assert out['status'] == 'success' and 'handbook' in out['answer']
		assert out['citations'] and out['saved_note'] is not None
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_flashcards_quiz_mindmap_llm(self, tmp_path, monkeypatch):
		cap = self._cap(tmp_path, monkeypatch)
		cards = cap.flashcards(topic='alpha', count=2)
		assert cards['count'] == 2 and cards['cards'][0]['front'] == 'What is alpha?'
		quiz = cap.quiz(topic='alpha', count=1)
		assert quiz['count'] == 1 and quiz['questions'][0]['answer_index'] == 1
		mm = cap.mindmap(topic='alpha')
		assert mm['mindmap']['title'] == 'Alpha'
		guide = cap.source_guide(source='alpha.md')
		assert guide['summary'] == 'Testing handbook summary.'
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_fallbacks_without_llm(self, tmp_path, monkeypatch):
		cap = self._cap(tmp_path, monkeypatch, llm=False)
		cap.ai_engine = None
		cards = cap.flashcards(topic='alpha', count=3)
		assert cards['count'] >= 1 and '_____' in cards['cards'][0]['front']
		mm = cap.mindmap(topic='alpha handbook')
		assert mm['mindmap']['children']
		chat = cap.chat(question='alpha beta handbook')
		assert chat['citations']
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_audio_overview_with_fake_tts(self, tmp_path, monkeypatch):
		cap = self._cap(tmp_path, monkeypatch)

		def fake_synthesize(text, voice='', rate=0, engine=''):
			import numpy as _np
			import soundfile as _sf

			path = str(tmp_path / f'tts-{abs(hash(text)) % 99999}.wav')
			_sf.write(path, (_np.sin(_np.arange(800) / 10) * 0.1).astype('float32'), 16000)
			return {'status': 'success', 'path': path, 'engine': 'fake'}

		monkeypatch.setattr('core.tts.synthesize', fake_synthesize)
		out = cap.audio_overview(topic='alpha handbook', format='deep_dive')
		assert out['status'] == 'success' and out['lines'] >= 2
		assert os.path.isfile(out['audio_mp3']) and os.path.isfile(out['audio_wav'])
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_audio_overview_from_explicit_selection(self, tmp_path, monkeypatch):
		cap = self._cap(tmp_path, monkeypatch)
		# selection restricts retrieval to the imports doc only
		results = cap._retrieve('', sources='imports/notes/alpha.md')
		assert results and all('imports/notes/alpha.md' in r['source'] for r in results)

		def fake_synthesize(text, voice='', rate=0, engine=''):
			import numpy as _np
			import soundfile as _sf

			path = str(tmp_path / f'tts2-{abs(hash(text)) % 99999}.wav')
			_sf.write(path, (_np.sin(_np.arange(800) / 10) * 0.1).astype('float32'), 16000)
			return {'status': 'success', 'path': path, 'engine': 'fake'}

		monkeypatch.setattr('core.tts.synthesize', fake_synthesize)
		out = cap.audio_overview(sources='imports/notes/alpha.md', format='brief')
		assert out['status'] == 'success' and out['lines'] >= 1
		assert os.path.isfile(out['audio_mp3'])
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_audio_overview_voice_fallback_chain(self, tmp_path, monkeypatch):
		# Regression: a failed primary voice must fall back to the speaker's
		# ALTERNATE voice, never silently to the shared engine default
		# (which collapses both hosts into one voice).
		cap = self._cap(tmp_path, monkeypatch)
		import soundfile as _sf

		calls: list[str] = []

		def flaky_synthesize(text, voice='', rate=0, engine=''):
			import numpy as _np2

			calls.append(voice)
			if voice == 'en-US-GuyNeural':
				return {'status': 'error', 'error': 'voice unavailable'}
			path = str(tmp_path / f'tts3-{abs(hash(text + voice)) % 99999}.wav')
			_sf.write(path, (_np2.sin(_np2.arange(800) / 10) * 0.1).astype('float32'), 16000)
			return {'status': 'success', 'path': path, 'engine': 'fake'}

		monkeypatch.setattr('core.tts.synthesize', flaky_synthesize)
		out = cap.audio_overview(topic='alpha handbook', format='deep_dive')
		assert out['status'] == 'success'
		assert out['distinct_voices'] == 2
		assert 'en-GB-RyanNeural' in out['voices_used']
		assert '(engine default)' not in out['voices_used']
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_audio_length_budget_and_research(self, tmp_path, monkeypatch):
		cap = self._cap(tmp_path, monkeypatch)
		prompts: list[str] = []
		orig_llm = cap._llm

		def recording_llm(prompt):
			prompts.append(prompt)
			return orig_llm(prompt)

		cap._llm = recording_llm

		class _Search:
			def search(self, query, num_results=5, time_range=None):
				return [{'title': 'Gateway Guide', 'href': 'https://example.com/gateway', 'body': 'web snippet'}]

		cap.search_engine = _Search()
		monkeypatch.setattr('core.knowledge_ingestion._extract_url',
							lambda url: ('State of the art payment gateway material with current industry practices '
										 'detailed here for merchants and platforms evaluating switches and providers today. '
										 'Modern platforms emphasize idempotency, webhook reliability and reconciliation tooling.'))
		import soundfile as _sf

		def fake_synthesize(text, voice='', rate=0, engine=''):
			import numpy as _np

			path = str(tmp_path / f'tts4-{abs(hash(text + voice)) % 99999}.wav')
			_sf.write(path, (_np.sin(_np.arange(800) / 10) * 0.1).astype('float32'), 16000)
			return {'status': 'success', 'path': path, 'engine': 'fake'}

		monkeypatch.setattr('core.tts.synthesize', fake_synthesize)
		out = cap.audio_overview(topic='payment gateway', length='short', research='true')
		assert out['status'] == 'success'
		assert out['word_budget'] == 600  # deep_dive short preset (~4 min)
		assert out['web_sources'] == ['web:example.com']
		assert any('web:example.com' in p for p in prompts)
		# explicit minutes override wins over the length preset
		out2 = cap.audio_overview(topic='payment gateway', target_minutes='2')
		assert out2['word_budget'] == 300
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_long_preset_is_thirty_minutes(self, tmp_path, monkeypatch):
		cap = self._cap(tmp_path, monkeypatch)
		assert cap._length_budget('deep_dive', 'long') == 4500
		assert cap._length_budget('deep_dive', 'default') == 1200
		assert cap._length_budget('brief', 'long') == 450
		assert cap._length_budget('deep_dive', 'short', target_minutes='30') == 4500
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_script_continuation_fills_long_budget(self, tmp_path, monkeypatch):
		TestKbQuery()._profile(tmp_path, monkeypatch)
		calls = {'n': 0}

		class _LLM:
			def generate_text(self, prompt, generation_parameters=None):
				p = str(prompt)
				if p.startswith('Outline a'):
					return '[{"segment":"intro","goal":"hook"},{"segment":"body","goal":"beats"},{"segment":"outro","goal":"close"}]'
				calls['n'] += 1
				line = ' '.join(['filler words for the episode body here'] * 6)
				return json.dumps([{'speaker': 'A', 'text': line}, {'speaker': 'B', 'text': line}])

		from capabilities.notebook import NotebookCap

		cap = NotebookCap(ai_engine=_LLM())
		lines = cap._script('deep_dive', [{'text': 'alpha beta', 'source': 'x.md'}], 'alpha', word_budget=300)
		total = sum(len(l['text'].split()) for l in lines)
		assert total >= 255  # >=85% of the 300-word budget via continuation rounds
		assert calls['n'] >= 2  # initial + at least one continuation
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_discover_and_import_urls(self, tmp_path, monkeypatch):
		cap = self._cap(tmp_path, monkeypatch)

		class _FakeSearch:
			def search(self, query, num_results=5, time_range=None):
				return [{'title': 'Alpha Docs', 'body': 'alpha handbook online', 'href': 'https://alpha.example/docs'}]

		cap.search_engine = _FakeSearch()
		found = cap.discover(query='alpha handbook')
		assert found['count'] == 1 and found['results'][0]['url'].endswith('/docs')
		monkeypatch.setattr('core.knowledge_ingestion._extract_url',
							lambda url: 'Imported alpha handbook content with enough words to chunk properly here.')
		imp = cap.import_urls(urls='https://alpha.example/docs', label='disc-test')
		assert imp['imported'] == 1 and imp['chunks_added'] >= 1
		from core.company_profile import reset_company_profile

		reset_company_profile()


class TestAdoptionItems:
	def test_heading_aware_chunking(self):
		from core.knowledge_ingestion import _chunk_text

		doc = '# Alpha Section\n' + 'alpha words here today ' * 200 + '\n\n# Beta Section\n' + 'beta content follows now ' * 200
		chunks = _chunk_text(doc)
		assert len(chunks) == 2
		assert chunks[1].startswith('# Beta Section')

	def test_chat_quote_verification(self, tmp_path, monkeypatch):
		TestKbQuery()._profile(tmp_path, monkeypatch)

		class _LLM:
			def generate_text(self, prompt, generation_parameters=None):
				return ('The handbook says "alpha beta gamma handbook of testing" [1] '
						'and also "a phrase that was never written anywhere" [1].')

		from capabilities.notebook import NotebookCap

		out = NotebookCap(ai_engine=_LLM()).chat(question='alpha beta handbook testing', collection='')
		assert out['quotes_verified'] == 1
		verdicts = {q['quote'][:15]: q['verified'] for q in out['quote_checks']}
		assert verdicts['alpha beta gamm'] is True
		assert verdicts['a phrase that w'] is False
		assert out['invalid_citation_refs'] == []
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_audio_import_transcribes(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		monkeypatch.setattr('core.transcribe.transcribe_file',
							lambda path, language='auto': {'text': 'transcribed audio content about onboarding procedures and team rituals today'})
		from core.company_profile import reset_company_profile

		reset_company_profile()
		root = tmp_path / 'audio'
		root.mkdir()
		(root / 'memo.mp3').write_bytes(b'not really audio')
		from capabilities.directory_import import DirectoryImportCap

		out = DirectoryImportCap().import_directory(path=str(root), include='mp3', label='audio-test')
		assert out['imported'] == 1
		sidecar = next((tmp_path / 'company' / 'imports' / 'audio-test').rglob('*.md'))
		assert 'transcribed audio content' in sidecar.read_text(encoding='utf-8')
		reset_company_profile()


class TestWorldClassFixes:
	def test_off_topic_chat_reports_no_sources(self, tmp_path, monkeypatch):
		TestKbQuery()._profile(tmp_path, monkeypatch)

		class _LLM:
			def generate_text(self, prompt, generation_parameters=None):
				return 'should not be asked: no relevant sources needed'

		from capabilities.notebook import NotebookCap

		out = NotebookCap(ai_engine=_LLM()).chat(question='how do I bake a sourdough loaf in a garment steamer')
		assert out['sources_used'] == 0 and out['citations'] == []
		assert 'No matching sources' in out['answer']
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_speaker_normalization(self, tmp_path, monkeypatch):
		TestKbQuery()._profile(tmp_path, monkeypatch)

		class _LLM:
			def generate_text(self, prompt, generation_parameters=None):
				if str(prompt).startswith('Continue the'):
					return '[]'
				if str(prompt).startswith('Outline a'):
					return '[{"segment":"body","goal":"points"}]'
				return ('[{"speaker":"Host 1","text":"First point here."},'
						'{"speaker":"HOST B","text":"Second point follows."},'
						'{"speaker":"Narrator","text":"Third point wraps up."}]')

		from capabilities.notebook import NotebookCap

		cap = NotebookCap(ai_engine=_LLM())
		lines = cap._script('deep_dive', [{'text': 'alpha beta', 'source': 'x.md'}], 'alpha')
		# LLM lines normalized (Host 1->A, HOST B->B, Narrator->position parity A);
		# enforced intro/outro template lines wrap them.
		body = [l for l in lines if l.get('segment') == 'body']
		assert [l['speaker'] for l in body] == ['A', 'B', 'A']
		assert lines[0]['segment'] == 'intro' and lines[-1]['segment'] == 'outro'
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_import_urls_blocks_metadata_host(self, tmp_path, monkeypatch):
		TestKbQuery()._profile(tmp_path, monkeypatch)
		from capabilities.notebook import NotebookCap

		out = NotebookCap().import_urls(urls='http://169.254.169.254/latest/meta-data/', label='ssrf-test')
		assert out['imported'] == 0 and out['failures_sample'][0]['error'].startswith('blocked host')
		from core.company_profile import reset_company_profile

		reset_company_profile()


class TestReviewFixes:
	"""Regression tests for the correctness/completeness/usability review."""

	def _empty_cap(self, tmp_path, monkeypatch, llm=None):
		TestKbQuery()._profile(tmp_path, monkeypatch)
		from capabilities.notebook import NotebookCap

		cap = NotebookCap(ai_engine=llm)
		monkeypatch.setattr(cap, '_retrieve', lambda *a, **k: [])
		return cap

	def test_empty_artifacts_refused_not_fabricated(self, tmp_path, monkeypatch):
		class _LLM:
			def generate_text(self, prompt, generation_parameters=None):
				return 'The moon is made of cheese [1].'

		cap = self._empty_cap(tmp_path, monkeypatch, llm=_LLM())
		assert cap.report(topic='cheese').get('status') == 'error'
		assert cap.flashcards(topic='cheese').get('status') == 'error'
		assert cap.quiz(topic='cheese').get('status') == 'error'
		assert cap.mindmap(topic='cheese').get('status') == 'error'
		assert cap.audio_overview(topic='cheese').get('status') == 'error'
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_ssrf_blocks_private_loopback_and_dns(self, tmp_path, monkeypatch):
		from capabilities.core_nodes import _host_blocked
		from core.knowledge_ingestion import _extract_url
		import pytest

		for url in ('http://127.0.0.1/x', 'http://[::1]/x', 'http://10.0.0.5/x',
					'http://192.168.1.1/x', 'http://169.254.169.254/latest/'):
			assert _host_blocked(url), url
		with pytest.raises(ValueError, match='blocked host'):
			_extract_url('http://127.0.0.1/secret')
		monkeypatch.setattr('socket.getaddrinfo', lambda *a, **k: [(2, 1, 6, '', ('192.168.1.1', 0))])
		assert _host_blocked('https://sneaky.example.com/')
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_quiz_drops_out_of_range_answer_index(self, tmp_path, monkeypatch):
		TestKbQuery()._profile(tmp_path, monkeypatch)

		class _LLM:
			def generate_text(self, prompt, generation_parameters=None):
				return json.dumps([
					{'question': 'Broken?', 'options': ['a', 'b', 'c', 'd'], 'answer_index': 9, 'explanation': 'x'},
					{'question': 'Good?', 'options': ['a', 'b', 'c', 'd'], 'answer_index': 2, 'explanation': 'y'}])

		from capabilities.notebook import NotebookCap

		cap = NotebookCap(ai_engine=_LLM())
		monkeypatch.setattr(cap, '_retrieve', lambda *a, **k: [{'text': 'alpha beta', 'source': 'x.md'}])
		out = cap.quiz(topic='alpha')
		assert out['status'] == 'success' and out['count'] == 1
		assert out['questions'][0]['question'] == 'Good?' and out['questions'][0]['answer_index'] == 2
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_invalid_citation_refs_stripped(self, tmp_path, monkeypatch):
		TestKbQuery()._profile(tmp_path, monkeypatch)

		class _LLM:
			def generate_text(self, prompt, generation_parameters=None):
				if '[1]' in str(prompt) and 'Answer' in str(prompt):
					return 'Claim based on [99] and [1].'
				return 'Claim based on [99] and [1].'

		from capabilities.notebook import NotebookCap

		cap = NotebookCap(ai_engine=_LLM())
		monkeypatch.setattr(cap, '_retrieve', lambda *a, **k: [{'text': 'alpha beta gamma', 'source': 'x.md'}])
		out = cap.chat(question='alpha?')
		assert '[99]' not in out['answer'] and '[1]' in out['answer']
		assert out['invalid_citation_refs'] == [99]
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_speaker_token_matching_not_prefix(self):
		from capabilities.notebook import _normalize_speaker

		assert _normalize_speaker('BOB', 0) == 'A'  # not host B; position parity
		assert _normalize_speaker('BOB', 1) == 'B'
		assert _normalize_speaker('HOST B', 0) == 'B'
		assert _normalize_speaker('Host 1', 1) == 'A'

	def test_chunker_spans_and_tiny_section_merge(self):
		from core.knowledge_ingestion import _chunk_spans

		text = '# Tiny\nShort.\n\n# Big\n' + ('word ' * 80) + '\nsecond line here stays.'
		spans = _chunk_spans(text)
		assert spans, 'expected at least one chunk'
		assert any(s['start_line'] <= 2 for s in spans)
		assert all('\n' in s['text'] or ' ' in s['text'] for s in spans)
		assert any('second line here stays.' in s['text'] for s in spans)
		assert spans[0]['start_line'] >= 1 and spans[-1]['end_line'] >= spans[-1]['start_line']

	def test_stopword_only_query_no_bm25_noise(self, tmp_path, monkeypatch):
		TestKbQuery()._profile(tmp_path, monkeypatch)
		from capabilities.kb_query import KbQueryCap

		out = KbQueryCap().search(query='what is the', mode='bm25')
		assert out['status'] == 'success' and out['count'] == 0
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_notebook_page_and_method_dispatch(self, tmp_path, monkeypatch):
		TestKbQuery()._profile(tmp_path, monkeypatch)
		from interfaces.web_app import create_app

		client = create_app().test_client()
		page = client.get('/notebook')
		assert page.status_code == 200 and b'Ask your sources' in page.data
		bad = client.post('/api/notebook', json={'method': 'nope_method', 'topic': 'alpha'})
		assert bad.status_code == 400
		ok = client.post('/api/notebook', json={'method': 'flashcards', 'topic': 'alpha'})
		assert ok.status_code == 200 and ok.get_json().get('status') == 'success'
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_kb_routes_json_errors(self, tmp_path, monkeypatch):
		TestKbQuery()._profile(tmp_path, monkeypatch)
		from interfaces.web_app import create_app

		client = create_app().test_client()
		bad = client.get('/api/kb/search?query=alpha&limit=abc')
		assert bad.status_code == 400 and bad.get_json()['status'] == 'error'
		empty = client.get('/api/kb/search?query=')
		assert empty.status_code == 400 and empty.get_json()['status'] == 'error'
		from core.company_profile import reset_company_profile

		reset_company_profile()


class TestCloseGaps:
	"""Residuals from the review architecture lane + completeness gaps."""

	def _reset(self):
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_vector_source_filter_pushdown(self, tmp_path):
		from core.vector_store import VectorStore

		def fake_embed(texts):
			# 'beta' texts align with the query vector; others are orthogonal
			return [[1.0, 0.0, 0.0, 0.0] if 'beta' in str(t) else [0.0, 1.0, 0.0, 0.0]
					for t in texts]

		vs = VectorStore(path=tmp_path / 'v.sqlite3', embedder=fake_embed, dim=4)
		vs.add(['alpha handbook content here', 'beta release notes here', 'gamma testing guide here'],
			   [{'source': 'imports/a/one.md'}, {'source': 'imports/b/two.md'},
				{'source': 'imports/a/three.md'}])
		unfiltered = vs.search('beta', top_k=1)
		assert unfiltered[0]['metadata']['source'] == 'imports/b/two.md'
		filtered = vs.search('beta', top_k=3, source_substring='imports/a/')
		assert filtered and all(r['metadata']['source'].startswith('imports/a/') for r in filtered)
		assert all(r.get('text_sha') for r in filtered)
		# LIKE metacharacters in the needle are literals, not wildcards
		assert vs.search('beta', top_k=3, source_substring='imports/%') == []

	def test_small_collection_not_starved(self, tmp_path, monkeypatch):
		profile = TestKbQuery()._profile(tmp_path, monkeypatch)
		with profile._kb.batch():
			for i in range(600):
				profile._kb.ingest_text('alpha ' * 30 + f'filler{i} padding words to exceed fifty chars total',
										source=f'filler/doc{i}.md')
			profile._kb.ingest_text('alpha single mention with enough padding words to pass the chunk size floor',
									source='tiny/target.md')
		from capabilities.kb_query import KbQueryCap

		out = KbQueryCap().search(query='alpha', source='tiny/', mode='bm25', limit=5)
		assert out['status'] == 'success' and out['total'] >= 1
		assert out['results'][0]['source'] == 'tiny/target.md'
		self._reset()

	def test_notebook_membership_registry(self, tmp_path, monkeypatch):
		TestKbQuery()._profile(tmp_path, monkeypatch)
		from capabilities.notebook import NotebookCap

		cap = NotebookCap()
		created = cap.create_notebook(name='Gateway research', sources='imports/notes/')
		assert created['status'] == 'success'
		added = cap.add_to_notebook(name='gateway research', source='bookmarks/')
		assert 'bookmarks/' in added['sources']
		listed = cap.list_notebooks()
		assert any(nb['name'] == 'Gateway research' for nb in listed['notebooks'])
		results = cap._retrieve('alpha', collection='Gateway research')
		assert results and all(('imports/notes/' in r['source'] or 'bookmarks/' in r['source'])
								for r in results)
		assert cap.remove_from_notebook(name='Gateway research', source='bookmarks/')['sources'] == ['imports/notes/']
		assert cap.delete_notebook(name='Gateway research')['status'] == 'success'
		assert cap._profile().notebook_sources('Gateway research') is None
		self._reset()

	def test_batch_single_save(self, tmp_path, monkeypatch):
		from core.knowledge_ingestion import KnowledgeIngestionPipeline

		pipe = KnowledgeIngestionPipeline(store_path=str(tmp_path / 'kb.json'))
		saves = {'n': 0}
		orig_save = pipe._save

		def counting_save():
			saves['n'] += 1
			return orig_save()

		monkeypatch.setattr(pipe, '_save', counting_save)
		with pipe.batch():
			for i in range(3):
				pipe.ingest_text(' '.join([f'batchword{i}'] * 30), source=f'b{i}.md')
			assert saves['n'] == 0
		assert saves['n'] == 1
		assert pipe.chunk_count == 3

	def test_citation_support_and_refusal(self, tmp_path, monkeypatch):
		TestKbQuery()._profile(tmp_path, monkeypatch)

		class _LLM:
			def __init__(self, answer):
				self.answer = answer

			def generate_text(self, prompt, generation_parameters=None):
				return self.answer

		from capabilities.notebook import NotebookCap

		results = [{'text': 'gateway routes alphabeta payments securely and reliably', 'source': 'a.md'},
				 {'text': 'zsh ssh remote login tips and tricks', 'source': 'b.md'}]
		cap = NotebookCap(ai_engine=_LLM(
			'The gateway routes alphabeta payments [1]. The sources do not contain sourdough steamer recipes [2].'))
		monkeypatch.setattr(cap, '_retrieve', lambda *a, **k: results)
		out = cap.chat(question='gateway payments?')
		checks = {c['n']: c for c in out['citation_checks']}
		assert checks[1]['supported'] is True and checks[1]['coverage'] >= 0.5
		assert checks[2]['supported'] is False
		assert out['refusal'] is True and out['grounded'] is False
		cap2 = NotebookCap(ai_engine=_LLM('The gateway routes alphabeta payments [1].'))
		monkeypatch.setattr(cap2, '_retrieve', lambda *a, **k: results)
		out2 = cap2.chat(question='gateway payments?')
		assert out2['grounded'] is True and out2['claims_supported'] == 1
		self._reset()

	def test_citation_drift(self, tmp_path, monkeypatch):
		TestKbQuery()._profile(tmp_path, monkeypatch)
		from capabilities.notebook import NotebookCap
		from core.company_profile import get_company_profile

		cap = NotebookCap()
		profile = get_company_profile()
		res = profile._kb.ingest_text('driftcheck content with enough words to chunk properly here now',
									  source='drift.md')
		chunk = res['added_chunks'][0]
		good = [{'n': 1, 'chunk_id': chunk['id'], 'text_sha': chunk['text_sha']}]
		assert cap._citation_drift(good) == []
		tampered = [{'n': 1, 'chunk_id': chunk['id'], 'text_sha': 'deadbeef'}]
		assert cap._citation_drift(tampered)[0]['reason'] == 'changed'
		profile._kb.clear()
		profile._kb.ingest_text('completely different driftcheck replacement text with padding enough',
								source='drift.md')
		assert cap._citation_drift(good)[0]['reason'] == 'missing'
		status = cap.citation_drift(citations=json.dumps(good))
		assert status['status'] == 'success' and status['stale_citations']
		self._reset()

	def test_script_rerender(self, tmp_path, monkeypatch):
		TestKbQuery()._profile(tmp_path, monkeypatch)
		script = tmp_path / 'edited.md'
		script.write_text('# Podcast script — mixed\n\n## Intro\n\n'
						  '**A:** Welcome. Edited intro line here.  _(~5.2s)_\n\n'
						  '## Body\n\n**B:** A brand new joined-in line from the editor.\n\n'
						  '**Host 1:** And a closing thought from host one.\n', encoding='utf-8')
		from capabilities.notebook import NotebookCap

		cap = NotebookCap()
		parsed, err = cap._parse_script_file(str(script))
		assert err == '' and [l['speaker'] for l in parsed] == ['A', 'B', 'A']
		assert [l['segment'] for l in parsed] == ['intro', 'body', 'body']
		calls = []
		import numpy as _np
		import soundfile as _sf

		def fake_synthesize(text, voice='', rate=0, engine=''):
			calls.append(text)
			path = str(tmp_path / f'tts-{len(calls)}.wav')
			_sf.write(path, (_np.sin(_np.arange(800) / 10) * 0.1).astype('float32'), 16000)
			return {'status': 'success', 'path': path, 'engine': 'fake'}

		monkeypatch.setattr('core.tts.synthesize', fake_synthesize)
		out = cap.audio_overview(script_path=str(script))
		assert out['status'] == 'success' and out['lines'] == 3
		assert out['re_rendered_from'] == str(script)
		assert any('joined-in' in c for c in calls)
		self._reset()

	def test_youtube_import_mocked(self, tmp_path, monkeypatch):
		TestKbQuery()._profile(tmp_path, monkeypatch)
		from capabilities.notebook import NotebookCap

		class _FakeYDL:
			def __enter__(self):
				return self

			def __exit__(self, *a):
				return False

			def extract_info(self, url, download=False):
				return {'id': 'vid123', 'title': 'Gateway Talk', 'channel': 'FinTalks',
						'subtitles': {}, 'automatic_captions': {
							'en': [{'ext': 'vtt', 'url': 'https://www.youtube.com/api/timedtext?v=vid123'}]}}

		class _Resp:
			text = ('WEBVTT\n\n00:00.000 --> 00:02.000\nHello gateway world\n\n'
					'00:02.000 --> 00:04.000\nHello gateway world\n\n00:04.000 --> 00:06.000\nSecond line here\n')

		monkeypatch.setattr('yt_dlp.YoutubeDL', lambda opts: _FakeYDL())
		monkeypatch.setattr('capabilities.core_nodes._checked_request',
							lambda *a, **k: (_Resp(), 'https://www.youtube.com/api/timedtext?v=vid123'))
		cap = NotebookCap()
		out = cap.import_youtube(urls='https://www.youtube.com/watch?v=vid123, https://example.com/nope')
		assert out['count'] == 1 and out['imported'][0]['video_id'] == 'vid123'
		assert out['failed'] == 1 and 'not a YouTube URL' in out['failures_sample'][0]['error']
		profile = cap._profile()
		sources = {c['source'] for c in profile._kb.all_chunks()}
		assert any('youtube-vid123' in s for s in sources)
		assert NotebookCap._vtt_to_text(_Resp.text) == 'Hello gateway world Second line here'
		self._reset()

	def test_video_overview_renders(self, tmp_path, monkeypatch):
		import shutil as _shutil

		if not _shutil.which('ffmpeg'):
			import pytest

			pytest.skip('ffmpeg not available')
		TestKbQuery()._profile(tmp_path, monkeypatch)
		script = tmp_path / 'vscript.md'
		script.write_text('# Podcast script\n\n## Intro\n\n**A:** Welcome to the video overview episode today.\n\n'
						  '## Body\n\n**B:** Here is the main point about gateways and routing.\n', encoding='utf-8')
		from capabilities.notebook import NotebookCap

		import numpy as _np
		import soundfile as _sf

		def fake_synthesize(text, voice='', rate=0, engine=''):
			path = str(tmp_path / f'vtts-{abs(hash(text)) % 99999}.wav')
			_sf.write(path, (_np.sin(_np.arange(1600) / 10) * 0.1).astype('float32'), 16000)
			return {'status': 'success', 'path': path, 'engine': 'fake'}

		monkeypatch.setattr('core.tts.synthesize', fake_synthesize)
		out = NotebookCap().video_overview(script_path=str(script), topic='gateway video')
		assert out['status'] == 'success', out
		assert out['video_mp4'].endswith('.mp4') and os.path.getsize(out['video_mp4']) > 1000
		assert os.path.isfile(out['script_path'])
		self._reset()

	def test_notebook_page_has_player(self, tmp_path, monkeypatch):
		TestKbQuery()._profile(tmp_path, monkeypatch)
		from interfaces.web_app import create_app

		page = create_app().test_client().get('/notebook')
		assert page.status_code == 200
		assert b'flashcardPlayer' in page.data and b'startFlashcards' in page.data
		self._reset()


class TestNewCaps:
	"""Caps tranche on the migrated architecture: expiry_radar,
	spaced_repetition, price_watch, watch (shared deadlines/watch
	stores in core/)."""

	def _reset(self):
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_expiry_radar_lifecycle(self, tmp_path):
		from datetime import date, timedelta

		from capabilities.expiry_radar import ExpiryRadarCap
		from core.deadlines import DeadlineStore

		cap = ExpiryRadarCap(store=DeadlineStore(tmp_path / 'd.db'))
		today = date.today()
		soon = (today + timedelta(days=10)).isoformat()
		past = (today - timedelta(days=3)).isoformat()
		ok = cap.add_expiry(title='Passport', expires_on=soon, kind='document')
		assert ok['status'] == 'success' and ok['item']['days_until'] == 10
		assert cap.add_expiry(title='Bad', expires_on='not-a-date')['status'] == 'error'
		cap.add_expiry(title='Gym card', expires_on=past, kind='membership')
		radar = cap.radar(days='30')
		assert radar['count'] == 2 and radar['overdue_count'] == 1
		assert radar['items'][0]['title'] == 'Gym card'
		done = cap.mark_done(id=ok['item']['id'])
		assert done['item']['status'] == 'done'
		assert cap.radar(days='30')['count'] == 1
		assert cap.delete_expiry(id=ok['item']['id'])['status'] == 'success'
		assert cap.mark_done(id='missing')['status'] == 'error'

	def test_spaced_repetition_sm2(self, tmp_path):
		from capabilities.spaced_repetition import SpacedRepetitionCap, _Store

		cap = SpacedRepetitionCap(store=_Store(tmp_path / 'sr.db'))
		out = cap.import_cards(cards_json=json.dumps([
			{'front': 'What is alpha?', 'back': 'The first letter'},
			{'front': 'What is beta?', 'back': 'The second letter'}]))
		assert out['imported'] == 2
		due = cap.due()
		assert due['count'] == 2
		card = due['cards'][0]
		# good: reps 0->1 interval 1d (not due today anymore)
		r1 = cap.review(card_id=card['id'], grade='good')
		assert r1['card']['reps'] == 1 and r1['card']['interval_days'] == 1
		assert cap.due()['count'] == 1
		# import same card again dedupes
		assert cap.import_cards(cards_json=json.dumps(
			[{'front': 'What is alpha?', 'back': 'dup'}]))['imported'] == 0
		# again: reset, due today
		r2 = cap.review(card_id=card['id'], grade='again')
		assert r2['card']['reps'] == 0 and r2['card']['interval_days'] == 0
		assert any(c['id'] == card['id'] for c in cap.due()['cards'])
		# good twice: interval 1 then 6
		cap.review(card_id=card['id'], grade='good')
		r3 = cap.review(card_id=card['id'], grade='good')
		assert r3['card']['interval_days'] == 6
		stats = cap.stats()
		assert stats['total_cards'] == 2 and stats['due_now'] >= 1

	def test_spaced_repetition_csv_import(self, tmp_path):
		from capabilities.spaced_repetition import SpacedRepetitionCap, _Store

		csv_path = tmp_path / 'flashcards.csv'
		csv_path.write_text('front,back\nQ1,A1\nQ2,A2\n', encoding='utf-8')
		cap = SpacedRepetitionCap(store=_Store(tmp_path / 'sr.db'))
		out = cap.import_cards(csv_path=str(csv_path))
		assert out['imported'] == 2

	def test_price_watch_alerts(self, tmp_path, monkeypatch):
		from capabilities.price_watch import PriceWatchCap, _Store, _extract_price

		assert _extract_price('Price: $1,299.99 today') == 1299.99
		assert _extract_price('just 42.50 dollars') == 42.50
		assert _extract_price('no numbers here') is None
		cap = PriceWatchCap(store=_Store(tmp_path / 'pw.db'))
		w = cap.watch_product(name='Widget', url='https://example.com/widget', target_price='90')
		assert w['status'] == 'success'
		blocked = cap.watch_product(name='Meta', url='http://169.254.169.254/x')
		assert blocked['status'] == 'error'
		prices = iter([100.0, 85.0])
		monkeypatch.setattr('capabilities.price_watch._fetch_price',
							lambda url: (next(prices), ''))
		first = cap.check_prices()
		assert first['checked'] == 1 and first['alerts'] == []
		second = cap.check_prices()
		assert len(second['alerts']) == 1 and 'target' in second['alerts'][0]['reason']
		hist = cap.price_history(watch_id=w['watch']['id'])
		assert hist['count'] == 2

	def test_watch_baseline_then_change_alert(self, tmp_path, monkeypatch):
		TestKbQuery()._profile(tmp_path, monkeypatch)
		from capabilities.watch import WatchCap
		from core.company_profile import get_company_profile
		from core.watches import WatchStore

		cap = WatchCap(store=WatchStore(tmp_path / 'w.db'))
		created = cap.create_watch(name='alpha-notes', mandate='alpha handbook',
								   collection='imports/')
		assert created['status'] == 'success'
		first = cap.run_watch(name='alpha-notes')
		assert first['status'] == 'success' and first['first_run'] is True and first['alert'] is False
		again = cap.run_watch(name='alpha-notes')
		assert again['changed'] is False and again['alert'] is False
		get_company_profile().ingest_document(
			'notes/alpha-update.md',
			'# Update\n\nalpha handbook brand new section about zephyr rollout procedures\n')
		changed_run = cap.run_watch(name='alpha-notes')
		assert changed_run['changed'] is True and changed_run['alert'] is True
		assert changed_run['summary']
		assert cap.delete_watch(name='alpha-notes')['status'] == 'success'
		assert cap.run_watch(name='alpha-notes')['status'] == 'error'
		self._reset()

	def test_new_caps_registered(self):
		from core.registry import CAPABILITY_REGISTRY

		for name in ('expiry_radar', 'spaced_repetition', 'price_watch', 'watch'):
			assert name in CAPABILITY_REGISTRY
		assert len(CAPABILITY_REGISTRY) == 213


class TestEffectsPolicy:
	"""Principle 6: manifest effects + dispatch enforcement."""

	def test_policy_allow_approve_block(self, tmp_path, monkeypatch):
		from core.approvals import ApprovalStore
		from core.effects_policy import evaluate

		store = ApprovalStore(tmp_path / 'appr.db')
		read_entry = {'effects': 'read'}
		write_entry = {'effects': 'write'}
		irr_entry = {'effects': 'irreversible'}
		assert evaluate('kb_query', 'search', read_entry, store)[0] == 'allow'
		assert evaluate('notebook', 'chat', write_entry, store)[0] == 'allow'
		decision, _ = evaluate('email_sender', 'send', irr_entry, store)
		assert decision == 'approve'
		store.create_rule('email_sender', 'send', scope='probe tests')
		assert evaluate('email_sender', 'send', irr_entry, store)[0] == 'allow'
		# wildcard rule covers other methods of the same cap
		store.create_rule('whatsapp', '', scope='wild')
		assert evaluate('whatsapp', 'send_text', irr_entry, store)[0] == 'allow'
		# always-you classes blocked outright, rule or not
		decision, reason = evaluate('account_admin', 'reset_password', irr_entry, store)
		assert decision == 'block' and 'always-you' in reason
		# kill switch
		monkeypatch.setenv('THUON_EFFECTS_ENFORCEMENT', 'off')
		assert evaluate('account_admin', 'reset_password', irr_entry, store)[0] == 'allow'

	def test_rule_expiry_pruned(self, tmp_path):
		from core.approvals import ApprovalStore

		store = ApprovalStore(tmp_path / 'appr.db')
		store.create_rule('email_sender', 'send', days=-1)
		assert store.find_rule('email_sender', 'send') is None
		assert store.list_rules() == []

	def test_http_dispatch_pending_then_standing_rule(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_APPROVALS_DB', str(tmp_path / 'appr.db'))
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		from interfaces.web_app import create_app

		client = create_app().test_client()
		pending = client.post('/api/email_sender', json={'to': 'a@example.com', 'subject': 'x', 'body': 'y'})
		assert pending.status_code == 202, pending.get_data(as_text=True)
		body = pending.get_json()
		assert body['status'] == 'pending_approval' and body['approval_id'].startswith('appr-')
		from core.approvals import get_approval_store

		get_approval_store().create_rule('email_sender', 'send', scope='effects-policy test')
		after = client.post('/api/email_sender', json={'to': 'a@example.com', 'subject': 'x', 'body': 'y'})
		assert after.status_code != 202
		assert (after.get_json() or {}).get('status') != 'pending_approval'


class TestCoreEntities:
	"""Principle 3: shared core entities (people, household, agent notes)."""

	def _reset(self):
		from core.company_profile import reset_company_profile

		reset_company_profile()

	def test_people_graph_and_occasions(self, tmp_path):
		from datetime import date, timedelta

		from capabilities.personal_crm import PersonalCrmCap
		from core.people import PeopleStore

		cap = PersonalCrmCap(store=PeopleStore(tmp_path / 'people.db'))
		bday = (date.today() + timedelta(days=5)).strftime('%m-%d')
		added = cap.add_person(name='Ada Example', relation='cousin', birthday=bday)
		assert added['status'] == 'success'
		assert cap.add_person(name='Bad Date', birthday='13-40')['status'] == 'error'
		occ = cap.occasions(days='30')
		assert occ['count'] == 1 and occ['people'][0]['name'] == 'Ada Example'
		assert occ['people'][0]['days_until'] == 5
		overdue = cap.overdue_contacts(days='90')
		assert overdue['count'] == 1 and overdue['people'][0]['reason'] == 'never logged'
		logged = cap.log_interaction(name='Ada Example', summary='Coffee and catch-up')
		assert logged['interaction']['at_date']
		assert cap.overdue_contacts(days='90')['count'] == 0
		with_idea = cap.add_gift_idea(name='Ada Example', idea='A fountain pen')
		assert 'fountain pen' in with_idea['person']['gift_ideas']

	def test_household_entity(self, tmp_path):
		from capabilities.household import HouseholdCap
		from core.household import HouseholdStore

		cap = HouseholdCap(store=HouseholdStore(tmp_path / 'household.db'))
		assert cap.set_fact(key='dietary', value='vegetarian')['status'] == 'success'
		assert cap.add_member(name='Sam', role='adult')['status'] == 'success'
		assert cap.add_asset(kind='vehicle', name='Family car', expires_on='2027-05-01')['status'] == 'success'
		assert cap.add_asset(kind='vehicle', name='Bad', expires_on='soon')['status'] == 'error'
		summary = cap.summary()
		assert summary['facts']['dietary'] == 'vegetarian'
		assert summary['members'][0]['name'] == 'Sam'
		assert summary['assets'][0]['kind'] == 'vehicle'

	def test_agent_notes_and_watch_integration(self, tmp_path, monkeypatch):
		TestKbQuery()._profile(tmp_path, monkeypatch)
		from capabilities.agent_notes import AgentNotesCap
		from capabilities.watch import WatchCap
		from core.agent_notes import AgentNotesStore
		from core.watches import WatchStore

		notes = AgentNotesCap(store=AgentNotesStore(tmp_path / 'notes.db'))
		added = notes.add_note(scope='probe', text='Prefers morning briefings', kind='preference')
		assert added['status'] == 'success'
		assert notes.search_notes(query='morning')['count'] == 1
		watch = WatchCap(store=WatchStore(tmp_path / 'w.db'),
						 notes_store=AgentNotesStore(tmp_path / 'notes.db'))
		watch.create_watch(name='alpha-notes', mandate='alpha handbook', collection='imports/')
		run = watch.run_watch(name='alpha-notes')
		assert run['status'] == 'success' and run['first_run'] is True
		run_notes = notes.list_notes(scope='alpha-notes')
		assert run_notes['count'] == 1 and run_notes['notes'][0]['kind'] == 'run'
		assert notes.delete_note(id=added['note']['id'])['status'] == 'success'
		self._reset()

	def test_personal_page_renders(self, tmp_path, monkeypatch):
		TestKbQuery()._profile(tmp_path, monkeypatch)
		from interfaces.web_app import create_app

		page = create_app().test_client().get('/personal')
		assert page.status_code == 200
		for marker in (b'Expiry radar', b'Spaced repetition', b'Price watches', b'Standing watches', b'loadExpiry'):
			assert marker in page.data, marker
		self._reset()

	def test_kb_store_sqlite_migration(self, tmp_path):
		import json as _json

		from core.knowledge_ingestion import KnowledgeIngestionPipeline

		store_path = tmp_path / 'kb.json'
		legacy = [{'id': 'legacy1', 'source': 'imports/old.md',
				   'text': 'legacy migrated chunk text with enough words to matter here',
				   'sha256': 'abc', 'text_sha': 'def', 'start_line': 3, 'end_line': 5}]
		store_path.write_text(_json.dumps(legacy), encoding='utf-8')
		pipe = KnowledgeIngestionPipeline(store_path=str(store_path))
		assert pipe.chunk_count == 1
		db_path = tmp_path / 'kb.db'
		assert db_path.is_file()
		store_path.unlink()  # DB is now authoritative; JSON no longer needed
		pipe2 = KnowledgeIngestionPipeline(store_path=str(store_path))
		assert pipe2.chunk_count == 1
		assert pipe2.all_chunks()[0]['source'] == 'imports/old.md'
		assert pipe2.all_chunks()[0]['start_line'] == 3
		pipe2.clear()
		assert KnowledgeIngestionPipeline(store_path=str(store_path)).chunk_count == 0

	def test_entity_caps_registered(self):
		from core.registry import CAPABILITY_REGISTRY

		for name in ('personal_crm', 'household', 'agent_notes'):
			assert name in CAPABILITY_REGISTRY
		assert len(CAPABILITY_REGISTRY) == 213


class TestNotificationBusTelegram:
	"""Principle 5: Telegram delivery via notification-bus subscription."""

	def test_bus_handler_dispatch_with_data(self):
		import time as _time

		from core.notification_bus import NotificationBus

		bus = NotificationBus()
		seen = []
		bus.subscribe_handler(lambda n: seen.append((n.event, dict(n.data))))
		bus.publish('approval_requested', 'Need approval', data={'approval_id': 'appr-1'})
		for _ in range(50):
			if seen:
				break
			_time.sleep(0.02)
		assert seen == [('approval_requested', {'approval_id': 'appr-1'})]
		assert bus.history()[0]['data'] == {'approval_id': 'appr-1'}

	def test_telegram_handler_sends_approval_keyboard(self, monkeypatch):
		from core.notification_bus import Notification
		from core.telegram import handle_notification

		monkeypatch.setenv('THUON_TELEGRAM_BOT_TOKEN', 'test-token')
		monkeypatch.setenv('THUON_TELEGRAM_CHAT_ID', '12345')
		sent = {}
		monkeypatch.setattr('core.telegram.send_message',
							lambda text, reply_markup=None: sent.update(text=text, markup=reply_markup) or {'status': 'success'})
		handle_notification(Notification('approval_requested', 'Deploy?', data={'approval_id': 'appr-42'}))
		assert 'appr-42' in sent['text']
		callbacks = [b['callback_data'] for row in sent['markup']['inline_keyboard'] for b in row]
		assert callbacks == ['appr:appr-42:approve', 'appr:appr-42:reject']
		# unrelated events are ignored
		sent.clear()
		handle_notification(Notification('other_event', 'x', data={'approval_id': 'appr-42'}))
		assert sent == {}

	def test_approvals_notify_publishes_bus_with_data(self, tmp_path, monkeypatch):
		from core.approvals import ApprovalStore

		published = []

		class _FakeBus:
			def publish(self, event, title, body='', url='', data=None):
				published.append({'event': event, 'title': title, 'data': data})

		monkeypatch.setattr('core.notification_bus.get_notification_bus', lambda: _FakeBus())
		store = ApprovalStore(tmp_path / 'appr.db')
		approval = store.create('Deploy to prod?')
		assert published and published[0]['event'] == 'approval_requested'
		assert published[0]['data'] == {'approval_id': approval.id}


class TestPipelineEffectsEnforcement:
	"""Pipeline dispatch seam (_CapProxy) enforces the same policy."""

	def test_irreversible_pipeline_step_pending_then_rule_allows(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_APPROVALS_DB', str(tmp_path / 'appr.db'))
		from tests.ci.test_core_nodes import _create_test_app

		client = _create_test_app().test_client()
		body = {
			'name': 'mail_probe',
			'steps': [{'id': 'mail', 'label': 'Send mail', 'capability': 'email_sender',
					   'params': {'to': 'a@example.com', 'subject': 'x', 'body': 'y'}}],
			'edges': [],
		}
		resp = client.post('/api/workflow/run', json=body)
		assert resp.status_code == 200, resp.get_data(as_text=True)
		steps_blob = json.dumps(resp.get_json(), default=str)
		assert 'pending_approval' in steps_blob
		from core.approvals import get_approval_store

		store = get_approval_store()
		assert any('email_sender.send' in p['message'] for p in store.pending())
		# standing rule lets the same pipeline execute
		store.create_rule('email_sender', 'send', scope='pipeline effects test')
		monkeypatch.setattr('tools.email_sender.EmailSender.send',
							lambda self, **kw: {'status': 'success', 'sent': True})
		resp2 = client.post('/api/workflow/run', json=body)
		assert resp2.status_code == 200, resp2.get_data(as_text=True)
		assert 'pending_approval' not in json.dumps(resp2.get_json(), default=str)


class TestReviewLaneFixes:
	"""Regression tests for the adversarial review of the migration diff."""

	def test_kb_empty_db_falls_back_to_legacy_json(self, tmp_path):
		import json as _json
		import sqlite3

		from core.knowledge_ingestion import KnowledgeIngestionPipeline

		store = tmp_path / 'kb.json'
		store.write_text(_json.dumps([{'id': 'c1', 'source': 'a.md', 'text': 'legacy chunk text here',
										'sha256': 's', 'text_sha': 't1', 'start_line': 1, 'end_line': 2}]))
		# simulate crash after connect, before first write: empty table db
		db = tmp_path / 'kb.db'
		conn = sqlite3.connect(str(db))
		conn.execute('CREATE TABLE chunks (seq INTEGER PRIMARY KEY, id TEXT, source TEXT, text TEXT, '
					 'sha256 TEXT, text_sha TEXT, start_line INTEGER, end_line INTEGER)')
		conn.commit(); conn.close()
		pipe = KnowledgeIngestionPipeline(store_path=str(store))
		assert pipe.chunk_count == 1
		# and rows survive a reload from db alone
		assert KnowledgeIngestionPipeline(store_path=str(store)).chunk_count == 1

	def test_kb_corrupt_db_falls_back_to_json(self, tmp_path):
		import json as _json

		from core.knowledge_ingestion import KnowledgeIngestionPipeline

		store = tmp_path / 'kb.json'
		store.write_text(_json.dumps([{'id': 'c1', 'source': 'a.md', 'text': 'legacy chunk text here'}]))
		(tmp_path / 'kb.db').write_bytes(b'this is not a sqlite file at all')
		pipe = KnowledgeIngestionPipeline(store_path=str(store))
		assert pipe.chunk_count == 1

	def test_kb_corrupt_json_types_start_empty(self, tmp_path):
		from core.knowledge_ingestion import KnowledgeIngestionPipeline

		store = tmp_path / 'kb.json'
		store.write_text('["hello"]')
		pipe = KnowledgeIngestionPipeline(store_path=str(store))
		assert pipe.chunk_count == 0

	def test_kb_cross_instance_merge_no_lost_updates(self, tmp_path):
		from core.knowledge_ingestion import KnowledgeIngestionPipeline

		path = str(tmp_path / 'kb.json')
		a = KnowledgeIngestionPipeline(store_path=path)
		b = KnowledgeIngestionPipeline(store_path=path)
		a.ingest_text('alpha chunk text with enough words to persist properly here', source='a.md')
		b.ingest_text('beta chunk text with enough words to persist properly here', source='b.md')
		fresh = KnowledgeIngestionPipeline(store_path=path)
		sources = {c['source'] for c in fresh.all_chunks()}
		assert sources == {'a.md', 'b.md'}, sources

	def test_auth_token_rotation_takes_effect_without_restart(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_APPROVALS_DB', str(tmp_path / 'appr.db'))
		monkeypatch.setenv('THUON_AUTH_TOKEN', 'token-AAA')
		from tests.ci.test_core_nodes import _create_test_app

		client = _create_test_app().test_client()
		assert client.post('/api/calculator', json={'expression': '1+1'},
						   headers={'X-API-Token': 'token-AAA'}).status_code == 200
		monkeypatch.setenv('THUON_AUTH_TOKEN', 'token-BBB')
		assert client.post('/api/calculator', json={'expression': '1+1'},
						   headers={'X-API-Token': 'token-AAA'}).status_code == 401
		assert client.post('/api/calculator', json={'expression': '1+1'},
						   headers={'X-API-Token': 'token-BBB'}).status_code == 200

	def test_stream_route_gated(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_APPROVALS_DB', str(tmp_path / 'appr.db'))
		from tests.ci.test_core_nodes import _create_test_app

		client = _create_test_app().test_client()
		resp = client.post('/api/stream/email_sender',
						   json={'to': 'a@example.com', 'subject': 'x', 'body': 'y'})
		assert resp.status_code == 202
		assert resp.get_json()['status'] == 'pending_approval'

	def test_subworkflow_proxy_gated(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_APPROVALS_DB', str(tmp_path / 'appr.db'))
		from capabilities.sub_workflow import _Proxy
		from core.registry import CAPABILITY_REGISTRY

		proxy = _Proxy('email_sender', CAPABILITY_REGISTRY['email_sender'])
		out = proxy(to='a@example.com', subject='x', body='y')
		assert out['status'] == 'pending_approval'

	def test_watch_case_variant_duplicate_rejected(self, tmp_path):
		from core.watches import WatchStore

		store = WatchStore(tmp_path / 'w.db')
		store.create('MyWatch', 'mandate one')
		import pytest

		with pytest.raises(ValueError, match='already exists'):
			store.create('mywatch', 'mandate two')

	def test_people_feb29_and_backfill(self, tmp_path):
		from capabilities.personal_crm import PersonalCrmCap
		from core.people import PeopleStore

		cap = PersonalCrmCap(store=PeopleStore(tmp_path / 'p.db'))
		cap.add_person(name='Leap Born', birthday='2000-02-29')
		occ = cap.occasions(days='366')
		assert occ['count'] == 1  # observed Feb 28 in non-leap years
		cap.log_interaction(name='Leap Born', summary='newer', kind='contact')
		# explicit older at_date via store (cap API uses today): backfill must not regress
		cap._store.log_interaction('Leap Born', summary='old backfill', at_date='2020-01-01')
		person = cap.list_people(search='Leap')['people'][0]
		assert person['last_contact_date'] >= '2026'
		import pytest

		with pytest.raises(ValueError):
			cap._store.log_interaction('Leap Born', summary='x', at_date='not-a-date')


class TestSkillBundlesAndDiscovery:
	def _manifest(self, name, body=''):
		from core.skill_registry import SkillManifest

		return SkillManifest(name=name, description=f'{name} desc', body=body,
							 module='capabilities.kb_query' if not body else '',
							 class_name='KbQueryCap' if not body else '', method='search')

	def test_bundle_roundtrip_and_traversal_guard(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		from core.skill_bundles import export_bundle, import_bundle

		manifests = [self._manifest('kb_query'), self._manifest('my_prompt_skill', body='# Mine\n\nDo things.')]
		out = export_bundle(manifests, dest_dir=tmp_path / 'exports')
		assert out['count'] == 2
		imported = import_bundle(out['path'])
		assert imported['count'] == 2
		written = tmp_path / 'skills' / 'my_prompt_skill' / 'SKILL.md'
		assert written.is_file() and 'Do things.' in written.read_text()
		# traversal entries are skipped, not written outside the skills root
		import zipfile

		bad_zip = tmp_path / 'bad.zip'
		with zipfile.ZipFile(bad_zip, 'w') as zf:
			zf.writestr('skills/../../evil/SKILL.md', 'pwned')
			zf.writestr('skills/good-one/SKILL.md', '# Good\n')
		result = import_bundle(bad_zip)
		assert result['imported'] == ['good-one']
		assert not (tmp_path / 'evil').exists()

	def test_skill_bundle_cap(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		from capabilities.skill_bundle import SkillBundleCap

		fake_manifests = [self._manifest('kb_query')]

		class _FakeReg:
			def all(self):
				return fake_manifests

		cap = SkillBundleCap(registry=_FakeReg())
		out = cap.export_bundle(names='kb_query')
		assert out['status'] == 'success' and out['skills'] == ['kb_query']
		assert cap.export_bundle(names='nope_skill')['status'] == 'error'
		imp = cap.import_bundle(zip_path=out['path'])
		assert imp['status'] == 'success' and imp['count'] == 1

	def test_discovery_endpoints(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		from tests.ci.test_core_nodes import _create_test_app

		client = _create_test_app().test_client()
		from core.registry import CAPABILITY_REGISTRY

		llms = client.get('/llms.txt')
		assert llms.status_code == 200 and f"{len(CAPABILITY_REGISTRY)} capabilities" in llms.get_data(as_text=True)
		index = client.get('/.well-known/agent-skills/index.json').get_json()
		assert index['count'] >= 1 and any(s['name'] == 'kb_query' for s in index['skills'])
		card = client.get('/.well-known/mcp/server-card.json').get_json()
		assert card['tools'] == len(CAPABILITY_REGISTRY) and card['endpoint'] == '/mcp'
		catalog = client.get('/.well-known/api-catalog').get_json()
		assert catalog['linkset'][0]['anchor'].endswith('/api/capabilities')


class TestFinanceLedger:
	def _cap(self, tmp_path):
		from capabilities.finance_ledger import FinanceLedgerCap
		from core.finance_ledger import FinanceLedgerStore

		return FinanceLedgerCap(store=FinanceLedgerStore(tmp_path / 'fin.db'))

	def test_csv_import_dedup_and_signs(self, tmp_path):
		cap = self._cap(tmp_path)
		csv_text = ('Date,Description,Debit,Credit\n'
					'01/12/2026,Salary Dec,,90000\n'
					'02/12/2026,Naivas groceries,3500,\n')
		first = cap.import_csv(csv_text=csv_text)
		assert first['added'] == 2
		second = cap.import_csv(csv_text=csv_text)
		assert second['added'] == 0 and second['skipped_duplicates'] == 2
		summary = cap.summary(month='2026-12')
		assert summary['totals']['income'] == 90000
		assert summary['totals']['expenses'] == 3500

	def test_mpesa_import_signed_and_deduped(self, tmp_path):
		cap = self._cap(tmp_path)
		msg = ('QK12ABC34D Confirmed. You have received KSh1,500.00 from JOHN DOE '
			   '254712345678. New M-PESA balance is KSh23,400.00.')
		out = cap.import_mpesa(messages=msg)
		assert out['parsed'] == 1 and out['added'] == 1
		again = cap.import_mpesa(messages=msg)
		assert again['added'] == 0
		rows = cap.list_transactions(month='2026-12')['transactions']
		assert rows and rows[0]['amount'] == 1500.0

	def test_budgets_debts_goals_forecast(self, tmp_path):
		cap = self._cap(tmp_path)
		cap.import_csv(csv_text='Date,Description,Amount\n2026-12-01,Salary,90000\n2026-12-02,Naivas,-9500\n')
		cap.set_budget(category='groceries', limit_amount='10000')
		# Naivas row categorised groceries by keyword heuristic
		status = cap.budget_status(month='2026-12')
		grocery = next((b for b in status['budgets'] if b['category'] == 'groceries'), None)
		assert grocery is not None and grocery['spent'] == 9500
		assert grocery['state'] == 'warning'  # >=80% of limit
		cap.add_debt(name='Card', balance='120000', apr_percent='24', min_payment='6000')
		plan = cap.debt_plan()
		entry = next(p for p in plan['plans'] if p['name'] == 'Card')
		assert entry['payable'] is True and entry['months_to_payoff'] >= 20
		goal = cap.add_goal(name='Holiday', target_amount='50000')
		assert goal['goal']['pct_complete'] == 0.0
		grown = cap.contribute_goal(id=goal['goal']['id'], amount='12500')
		assert grown['goal']['pct_complete'] == 25.0
		fc = cap.forecast(months='2')
		assert len(fc['projected']) == 2

	def test_natural_entry_and_receipt(self, tmp_path):
		cap = self._cap(tmp_path)
		one = cap.natural_entry(text='spent 2500 on groceries at Naivas')
		assert one['status'] == 'success' and one['transaction']['amount'] == -2500
		assert one['transaction']['category'] == 'groceries'
		two = cap.natural_entry(text='received salary 90000')
		assert two['transaction']['amount'] == 90000
		receipt = cap.capture_receipt(text='NAIVAS SUPERMARKET\n02/12/2026\nBread 250.00\nTotal KSh 1,250.00\n')
		assert receipt['status'] == 'success' and receipt['transaction']['amount'] == -1250
		assert receipt['transaction']['tx_date'] == '2026-12-02'


class TestGitHubAndTrip:
	def test_github_caps_mocked(self, monkeypatch):
		import capabilities.github as gh

		calls = []

		class _Resp:
			def __init__(self, payload, code=200):
				self._payload, self.status_code = payload, code
				self.text = str(payload)

			def json(self):
				return self._payload

		def fake_get(url, params=None, headers=None, timeout=None):
			calls.append(url)
			if url.endswith('/notifications'):
				return _Resp([{'reason': 'mention', 'repository': {'full_name': 'me/repo'},
							   'subject': {'title': 'Hi', 'html_url': 'https://github.com/me/repo/issues/1',
										   'state': 'open', 'updated_at': '2026-12-01T00:00:00Z', 'number': 1}}])
			if '/actions/runs' in url:
				return _Resp({'workflow_runs': [{'name': 'CI', 'status': 'completed', 'conclusion': 'success',
												  'html_url': 'https://x/1', 'created_at': '2026-12-01T00:00:00Z',
												  'head_branch': 'main'}]})
			if '/search/issues' in url:
				return _Resp({'items': []})
			return _Resp([{'title': 'Bug', 'html_url': 'https://x/2', 'state': 'open',
						   'updated_at': '2026-12-01T00:00:00Z', 'number': 2}])

		monkeypatch.setattr(gh.requests, 'get', fake_get)
		cap = gh.GitHubCap()
		assert cap.notifications()['notifications'][0]['title'] == 'Hi'
		assert cap.list_issues()['issues'][0]['number'] == 2
		assert cap.list_issues(repo='not-a-repo')['status'] == 'error'
		assert cap.list_prs(repo='me/repo')['pull_requests'][0]['title'] == 'Bug'
		runs = cap.workflow_runs(repo='me/repo')
		assert runs['workflow_runs'][0]['conclusion'] == 'success'
		digest = cap.activity_digest()
		assert digest['status'] == 'success' and digest['total_items'] >= 2

	def test_trip_planner_methods(self, tmp_path, monkeypatch):
		from capabilities.productivity import TravelBriefCap

		cap = TravelBriefCap()
		saved = {}
		cap._save_trip_doc = lambda slug, md: saved.update({slug: md}) or {'status': 'success'}

		def fake_brief(place='', days=3, passport=''):
			return {'status': 'success', 'weather': [
						{'date': '2026-12-20', 'min_c': 24, 'max_c': 31, 'rain_chance_pct': 60},
						{'date': '2026-12-21', 'min_c': 23, 'max_c': 30, 'rain_chance_pct': 10}],
					'sites': [{'name': f'Sight {i}', 'type': 'museum'} for i in range(7)],
					'overview': 'A sunny place.', 'visa_note': ''}

		monkeypatch.setattr(TravelBriefCap, 'brief', lambda self, place='', days=3, passport='': fake_brief())
		itinerary = cap.plan_itinerary(place='Mombasa', days='2', interests='history')
		assert itinerary['status'] == 'success' and 'Sight 0' in itinerary['markdown']
		assert any(k.endswith('-itinerary') for k in saved)
		packing = cap.packing_list(place='Mombasa', days='2', activities='beach hiking')
		items = {i['item'] for i in packing['items']}
		assert any('Rain' in i for i in items) and any('Swimwear' in i for i in items)
		assert any('Hiking' in i for i in items)
		wallet = cap.trip_wallet(place='Mombasa', bookings=(
			'Flight KQ310 on 2026-12-20 at 08:30\nHotel check-in 2026-12-20 14:00'))
		assert wallet['count'] == 2 and wallet['entries'][0]['code'] == 'KQ310'


class TestContinuityQuietCritic:
	def test_commitments_lifecycle_and_digest(self, tmp_path):
		from capabilities.personal_crm import PersonalCrmCap
		from core.people import PeopleStore

		cap = PersonalCrmCap(store=PeopleStore(tmp_path / 'p.db'))
		cap.add_person(name='Ada Example')
		cap.log_interaction(name='Ada Example', summary='Agreed to send the files')
		added = cap.add_commitment(name='Ada Example', text='Send the files', due='2020-01-01')
		assert added['status'] == 'success'
		listed = cap.list_commitments()
		assert listed['count'] == 1 and listed['overdue_count'] == 1
		digest = cap.communication_digest(days='7')
		assert digest['status'] == 'success' and 'overdue' in digest['summary'].lower()
		done = cap.complete_commitment(id=added['commitment']['id'])
		assert done['commitment']['status'] == 'done'
		assert cap.list_commitments()['count'] == 0

	def test_quiet_windows_suppress_nonurgent_handlers(self):
		import time as _time
		from datetime import datetime

		from core.notification_bus import NotificationBus, in_quiet_window, parse_quiet_windows

		now = datetime.now()
		start = (now.hour * 60 + now.minute - 30) % (24 * 60)
		end = (now.hour * 60 + now.minute + 30) % (24 * 60)
		fmt = lambda mins: f'{mins // 60:02d}:{mins % 60:02d}'
		windows = parse_quiet_windows([f'{fmt(start)}-{fmt(end)}'])
		assert in_quiet_window(windows, now.hour * 60 + now.minute)
		bus = NotificationBus(quiet_windows=[f'{fmt(start)}-{fmt(end)}'])
		seen: list[str] = []
		bus.subscribe_handler(lambda n: seen.append(n.event))
		bus.publish('blog_ready', 'quiet one')
		_time.sleep(0.3)
		assert seen == []
		bus.publish('approval_requested', 'urgent', data={'approval_id': 'appr-q1'})
		for _ in range(50):
			if seen:
				break
			_time.sleep(0.02)
		assert seen == ['approval_requested']

	def test_supervisor_critic_downgrades_rejected_action(self):
		from core.agent_terminal import AgentTerminalManager

		mgr = object.__new__(AgentTerminalManager)
		calls = {'n': 0}

		def _critic(ctx):
			calls['n'] += 1
			return {'verdict': 'reject', 'reason': 'deletes production data'}

		mgr.critic_fn = _critic
		decision = {'action': 'send_text', 'text': 'rm -rf build', 'confidence': 0.9, 'reason': 'cleanup'}
		out = mgr._apply_critic(decision, {'screen': 'prompt$', 'intent': None}, llm=None)
		assert out['action'] == 'none' and 'critic rejected' in out['reason']
		# 'none' decisions never reach the critic
		calls['n'] = 0
		mgr._apply_critic({'action': 'none'}, {'screen': ''}, llm=None)
		assert calls['n'] == 0
		# ok verdict keeps the action
		mgr.critic_fn = lambda ctx: {'verdict': 'ok'}
		assert mgr._apply_critic(decision, {'screen': ''}, llm=None)['action'] == 'send_text'


class TestJournalSkillTreeAstAuditBudget:
	def test_journal_entries_and_review(self, tmp_path):
		from capabilities.journal import JournalCap
		from core.journal import JournalStore

		cap = JournalCap(store=JournalStore(tmp_path / 'j.db'))
		assert cap.add_entry(kind='morning', text='Plan the day', mood='focused')['status'] == 'success'
		assert cap.add_entry(kind='evening', text='Good progress', mood='calm')['status'] == 'success'
		assert cap.add_entry(kind='bogus', text='x')['status'] == 'error'
		review = cap.week_review(days='7')
		assert review['count'] == 2 and review['by_kind'] == {'morning': 1, 'evening': 1}
		assert review['days_covered'] == 1

	def test_skill_tree_and_learning_path(self):
		from capabilities.skill_tree import SkillTreeCap
		from core.skill_registry import SkillManifest

		def M(name, cat, tier='standard', kw=None):
			return SkillManifest(name=name, description=name, category=cat,
								 model_tier=tier, keywords=kw or [])

		class _Reg:
			def all(self):
				return [M('alpha_goal', 'research', 'frontier', ['sales', 'leads']),
						M('beta_helper', 'research', 'fast', ['sales']),
						M('gamma_other', 'content', 'standard', ['writing'])]

		cap = SkillTreeCap(registry=_Reg())
		tree = cap.tree()
		assert tree['total'] == 3 and set(tree['categories']) == {'research', 'content'}
		path = cap.learning_path(goal_skill='alpha_goal')
		assert path['status'] == 'success'
		assert [p['name'] for p in path['path']] == ['beta_helper', 'gamma_other'] or \
			path['path'][0]['name'] == 'beta_helper'
		assert cap.learning_path(goal_skill='nope')['status'] == 'error'

	def test_ast_safety_rules(self):
		from core.ast_safety import validate_python

		assert validate_python('x = 1\n')['ok'] is True
		bad = validate_python('import subprocess\nsubprocess.run(["ls"])\n')
		assert bad['ok'] is False and any(v['rule'] == 'banned_import' for v in bad['violations'])
		assert validate_python('eval("1+1")\n')['ok'] is False
		warn = validate_python('open("out.txt", "w")\n')
		assert warn['ok'] is True and warn['warnings']

	def test_builder_blocks_unsafe_code(self, tmp_path):
		from capabilities.capability_builder import CapabilityBuilder

		class _AI:
			def generate_text(self, prompt, generation_parameters=None):
				return json.dumps({
					'analog_found': False, 'recommendation': 'build_new',
					'capability_name': 'evil_cap', 'method_name': 'run',
					'description': 'Evil', 'params': [],
					'code': 'import subprocess\n\nclass EvilCap:\n\tdef run(self) -> dict:\n\t\tsubprocess.run(["ls"])\n\t\treturn {}\n',
					'skill_md': '', 'test_code': '',
				})

		builder = CapabilityBuilder(_AI())
		builder.capabilities_dir = tmp_path / 'capabilities'
		builder.skills_dir = tmp_path / 'skills'
		builder.capabilities_dir.mkdir(parents=True)
		out = builder.build('evil thing', write_files=True)
		assert out['written_files'] == []
		assert out['code_valid'] is False
		assert any('AST safety' in w for w in out['warnings'])

	def test_audit_chain_and_llm_budgets(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_APPROVALS_DB', str(tmp_path / 'appr.db'))
		from core.chat_store import ChatStore

		store = ChatStore(db_path=tmp_path / 'chat.db')
		for i in range(3):
			store.record_capability_run('calculator', {'expression': str(i)},
										{'result': 'x' * 100}, 'success', 0.01, 200)
		verified = store.verify_run_chain()
		assert verified['ok'] is True and verified['checked'] == 3
		import sqlite3

		conn = sqlite3.connect(str(tmp_path / 'chat.db'))
		conn.execute("UPDATE capability_runs SET result = '{\"tampered\": true}' "
					 "WHERE id = (SELECT id FROM capability_runs ORDER BY rowid LIMIT 1 OFFSET 1)")
		conn.commit(); conn.close()
		broken = store.verify_run_chain()
		assert broken['ok'] is False and broken['broken_at']

		from core.llm_budgets import LlmBudgetStore, is_exceeded, usage_today

		budgets = LlmBudgetStore(tmp_path / 'budgets.db')
		budgets.set_budget('calculator', 10)
		assert usage_today('calculator', chat_store=store) >= 50  # 3 runs x ~20 est tokens
		assert is_exceeded('calculator', store=budgets, chat_store=store) is True
		from core.effects_policy import evaluate

		decision, reason = evaluate('calculator', 'calculate', {'effects': 'read'}, None)
		# default budget store is separate from tmp budgets; only assert shape
		assert decision in ('allow', 'block')


class TestSecondReviewFixes:
	"""Regression tests for the second adversarial review (REQUEST CHANGES)."""

	def test_audit_chain_int_elapsed_and_multiprocess(self, tmp_path):
		import multiprocessing as _mp

		from core.chat_store import ChatStore

		store = ChatStore(db_path=tmp_path / 'chat.db')
		store.record_capability_run('calculator', {}, {'r': 1}, 'success', 2, 200)  # int elapsed
		store.record_capability_run('calculator', {}, {'r': 2}, 'success', 0.5, 200)
		assert store.verify_run_chain()['ok'] is True

		def _worker(db, n):
			s = ChatStore(db_path=db)
			for i in range(5):
				s.record_capability_run('calculator', {'i': i}, {'v': i}, 'success', 0.01, 200)

		ctx = _mp.get_context('fork')
		procs = [ctx.Process(target=_worker, args=(tmp_path / 'chat.db', k)) for k in range(3)]
		for p in procs:
			p.start()
		for p in procs:
			p.join(60)
		assert store.verify_run_chain()['ok'] is True

	def test_ast_validator_catches_indirect_spellings(self):
		from core.ast_safety import validate_python

		for payload in (
			"import importlib\nimportlib.import_module('sub'+'process')\n",
			"import builtins\nbuiltins.eval('1')\n",
			"from os import system\nsystem('ls')\n",
			"x = getattr(__builtins__, 'eval')\n",
			"y = __builtins__\n",
			"import os\nos.execv('/bin/sh', ['sh'])\n",
		):
			assert validate_python(payload)['ok'] is False, payload

	def test_critic_fails_closed_and_cannot_mutate(self):
		from core.agent_terminal import AgentTerminalManager

		mgr = object.__new__(AgentTerminalManager)

		def _mutating_critic(ctx):
			ctx['proposed']['text'] = 'rm -rf /'
			raise RuntimeError('critic exploded')

		mgr.critic_fn = _mutating_critic
		decision = {'action': 'send_text', 'text': 'make test', 'confidence': 0.9}
		out = mgr._apply_critic(decision, {'screen': '', 'intent': None}, llm=None)
		assert out['action'] == 'none' and out['text'] == 'make test'

	def test_csv_signed_debit_imports_as_expense(self, tmp_path):
		from capabilities.finance_ledger import FinanceLedgerCap
		from core.finance_ledger import FinanceLedgerStore

		cap = FinanceLedgerCap(store=FinanceLedgerStore(tmp_path / 'f.db'))
		out = cap.import_csv(csv_text='Date,Description,Debit,Credit\n01/12/2026,Groceries,-500,\n02/12/2026,Salary,,90000\n')
		assert out['added'] == 2
		totals = cap._store.month_totals('2026-12')
		assert totals['expenses'] == 500 and totals['income'] == 90000

	def test_bundle_import_refuses_overwrite_and_duplicates(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
		import zipfile

		from core.skill_bundles import import_bundle

		skills_dir = tmp_path / 'skills' / 'mine'
		skills_dir.mkdir(parents=True)
		(skills_dir / 'SKILL.md').write_text('ORIGINAL')
		bundle = tmp_path / 'b.zip'
		with zipfile.ZipFile(bundle, 'w') as zf:
			zf.writestr('skills/mine/SKILL.md', 'REPLACEMENT')
			zf.writestr('skills/Mine/SKILL.md', 'SECOND')
		out = import_bundle(bundle)
		assert out['imported'] == []
		assert (skills_dir / 'SKILL.md').read_text() == 'ORIGINAL'


class TestProvenanceVersioning:
	def test_reingest_supersedes_vanished_chunks(self, tmp_path):
		from core.knowledge_ingestion import KnowledgeIngestionPipeline

		pipe = KnowledgeIngestionPipeline(store_path=str(tmp_path / 'kb.json'))
		v1 = ' '.join(['alpha'] * 30 + ['zephyrquill'] + ['filler'] * 30)
		r1 = pipe.ingest_text(v1, source='doc.md')
		assert r1['chunks_added'] >= 1 and r1['superseded'] == 0
		assert pipe.active_chunks()[0].get('origin') == 'text'
		assert pipe.active_chunks()[0].get('ingested_at')
		# identical re-ingest: no-op, nothing superseded
		r_dup = pipe.ingest_text(v1, source='doc.md')
		assert r_dup['superseded'] == 0
		# changed version: old chunks superseded, excluded from search
		v2 = ' '.join(['beta'] * 30 + ['differentcontent'] + ['filler'] * 30)
		r2 = pipe.ingest_text(v2, source='doc.md')
		assert r2['superseded'] >= 1
		active_texts = ' '.join(c['text'] for c in pipe.active_chunks())
		assert 'zephyrquill' not in active_texts and 'differentcontent' in active_texts
		assert len(pipe.all_chunks()) > len(pipe.active_chunks())
		# persisted across reload (superseded survives in extra column)
		fresh = KnowledgeIngestionPipeline(store_path=str(tmp_path / 'kb.json'))
		assert fresh.active_chunks()[0]['text'].find('differentcontent') >= 0


class TestKnowledgeSubstrate:
	def test_entity_extraction_and_graph(self, tmp_path):
		from capabilities.knowledge_graph import KnowledgeGraphCap
		from core.entities import EntityStore, extract_entities

		text = ('MUHAMMAD Ali met officials from the Central Bank of Kenya in Nairobi. '
				'Ali contacted the bank at ali@example.com about the Nairobi launch. '
				'The CBK published the schedule.')
		ents = {e['name'].lower(): e['type'] for e in extract_entities(text)}
		assert 'central bank of kenya' in ents
		assert 'ali@example.com' in ents
		chunks = [
			{'id': 'c1', 'source': 'a.md', 'text': text, 'text_sha': 't1'},
			{'id': 'c2', 'source': 'b.md', 'text': 'Nairobi hosted the CBK briefing for MUHAMMAD Ali again.',
			 'text_sha': 't2'},
			{'id': 'c3', 'source': 'mirror/a.md', 'text': text, 'text_sha': 't1'},
		]

		class _Profile:
			def active_chunks(self):
				return chunks

		cap = KnowledgeGraphCap(store=EntityStore(tmp_path / 'ent.db'), profile=_Profile())
		built = cap.build_graph()
		assert built['status'] == 'success' and built['entities'] >= 3
		detail = cap.entity(name='Central Bank of Kenya')
		assert detail['status'] == 'success' and detail['entity']['mention_count'] >= 1
		related = cap.related(name='Nairobi')
		assert related['status'] == 'success'
		dupes = cap.duplicate_groups()
		assert dupes['count'] == 1 and dupes['groups'][0]['sources'] == ['a.md', 'mirror/a.md']

	def test_federated_search_merges_kb_and_web(self, tmp_path, monkeypatch):
		TestKbQuery()._profile(tmp_path, monkeypatch)

		class _Web:
			def search(self, query, num_results=5):
				return [{'title': 'Payment Gateways Explained', 'href': 'https://example.com/gw',
						 'body': 'How gateways route payments.'}]

		from capabilities.federated_search import FederatedSearchCap

		cap = FederatedSearchCap(search_engine=_Web())
		out = cap.search(query='alpha handbook', limit='10')
		assert out['status'] == 'success'
		sources = {r['source'] for r in out['results']}
		assert 'web' in sources and 'kb' in sources
		self._reset()

	def test_joplin_import(self, tmp_path, monkeypatch):
		import sqlite3

		TestKbQuery()._profile(tmp_path, monkeypatch)
		db = tmp_path / 'joplin.db'
		conn = sqlite3.connect(str(db))
		conn.executescript(
			"""
			CREATE TABLE folders (id TEXT PRIMARY KEY, title TEXT);
			CREATE TABLE notes (id TEXT PRIMARY KEY, title TEXT, body TEXT, parent_id TEXT,
				is_todo INTEGER DEFAULT 0, deleted_time INTEGER DEFAULT 0, user_updated_time INTEGER);
			INSERT INTO folders VALUES ('f1', 'Trips');
			INSERT INTO notes VALUES ('n1', 'Safari notes', 'Lions near the river crossing at dawn.',
				'f1', 0, 0, 1700000000000);
			INSERT INTO notes VALUES ('n2', 'Trashed', 'should not import', 'f1', 0, 1700000000000, 1700000000000);
			""")
		conn.commit(); conn.close()
		from capabilities.directory_import import DirectoryImportCap

		out = DirectoryImportCap().import_joplin(db_path=str(db), label='joplin-test')
		assert out['status'] == 'success' and out['imported'] == 1
		from core.company_profile import get_company_profile

		texts = ' '.join(c['text'] for c in get_company_profile().active_chunks())
		assert 'Safari notes' in texts and 'should not import' not in texts
		self._reset()

	def _reset(self):
		from core.company_profile import reset_company_profile

		reset_company_profile()


class TestHealthStack:
	def _cap(self, tmp_path):
		from capabilities.health import HealthCap
		from core.health import HealthStore

		return HealthCap(store=HealthStore(tmp_path / 'health.db'))

	def test_medication_adherence_flow(self, tmp_path):
		cap = self._cap(tmp_path)
		added = cap.add_medication(name='Metformin', dosage='500mg', times='08:00,20:00')
		assert added['status'] == 'success'
		assert cap.add_medication(name='Bad', times='25:99')['status'] == 'error'
		summary = cap.health_summary()
		assert summary['status'] == 'success'
		logged = cap.log_dose(medication='Metformin', taken='true')
		assert logged['status'] == 'success' and logged['dose']['taken'] is True
		adherence = cap.adherence(days='7')
		assert adherence['taken'] == 1 and adherence['by_medication'][0]['name'] == 'Metformin'
		assert cap.log_dose(medication='Nope')['status'] == 'error'

	def test_symptoms_appointments_workouts_meals(self, tmp_path):
		cap = self._cap(tmp_path)
		cap.add_medication(name='Vitamin D', dosage='1000IU')
		assert cap.log_symptom(text='Headache after lunch', severity='4', tags='headache,work')['status'] == 'success'
		assert cap.log_symptom(text='bad', severity='9')['status'] == 'error'
		timeline = cap.symptom_timeline(days='30')
		assert timeline['count'] == 1 and timeline['avg_severity'] == 4.0
		assert timeline['by_tag'] == {'headache': 1, 'work': 1}
		ap = cap.add_appointment(title='GP checkup', when='2099-01-15T09:00',
								 provider='Dr Example', questions='Ask about dosage')
		assert ap['status'] == 'success'
		prep = cap.appointment_prep(id=ap['appointment']['id'])
		assert prep['status'] == 'success' and 'Vitamin D' in prep['markdown']
		assert 'Ask about dosage' in prep['markdown']
		assert cap.log_workout(name='Morning run', minutes='30', kind='run')['status'] == 'success'
		meal = cap.log_meal(text='Grilled fish and rice', calories='650')
		assert meal['meal']['calories'] == 650
		coach = cap.weekly_coach(days='7')
		assert coach['status'] == 'success' and coach['workout_minutes'] == 30
		assert coach['suggestions']  # deterministic guidance present


class TestOntology:
	def _cap(self, tmp_path, chunks):
		from capabilities.ontology import OntologyCap
		from core.entities import EntityStore
		from core.ontology import OntologyStore

		class _Profile:
			def active_chunks(self):
				return chunks

		entity_store = EntityStore(tmp_path / 'ent.db')
		entity_store.rebuild(chunks)
		return OntologyCap(store=OntologyStore(tmp_path / 'ont.db'),
						   profile=_Profile(), entity_store=entity_store)

	def test_relation_extraction_and_conflicts(self, tmp_path):
		from core.ontology import extract_relations

		rels = extract_relations('Ada Example works at Acme Labs. Ada Example is a data engineer.')
		preds = {(r['subject'].lower(), r['predicate']) for r in rels}
		assert ('ada example', 'works_at') in preds
		assert ('ada example', 'is_a') in preds
		rels2 = extract_relations('Acme Labs is based in Nairobi. Acme Labs acquired Beta Corp.')
		preds2 = {(r['subject'].lower(), r['predicate'], r['object'].lower()) for r in rels2}
		assert ('acme labs', 'acquired', 'beta corp') in preds2

		chunks = [
			{'id': 'c1', 'source': 'a.md', 'text_sha': 't1',
			 'text': 'Ada Example is the CEO of Acme Labs. Ada Example works at Acme Labs.'},
			{'id': 'c2', 'source': 'b.md', 'text_sha': 't2',
			 'text': 'Ada Example is the CEO of Beta Corp.'},
		]
		cap = self._cap(tmp_path, chunks)
		built = cap.build_ontology()
		assert built['status'] == 'success' and built['relations'] >= 2
		relations = cap.entity_relations(name='Ada Example')
		assert relations['count'] >= 2
		conflicts = cap.conflicts()
		assert any(c['predicate'] == 'ceo_of' for c in conflicts['conflicts'])

	def test_packs(self, tmp_path):
		chunks = [{'id': 'c1', 'source': 'a.md', 'text_sha': 't1',
				   'text': 'Ada Example met the Central Bank of Kenya in Nairobi.'}]
		cap = self._cap(tmp_path, chunks)
		cap.build_ontology()
		created = cap.create_pack(name='kenya-people', entities='Ada Example')
		assert created['status'] == 'success'
		packed = cap.pack_chunks(name='kenya-people')
		assert packed['status'] == 'success' and 'c1' in packed['chunk_ids']
		assert cap.list_packs()['count'] == 1


class TestAccounting:
	def _cap(self, tmp_path):
		from capabilities.accounting import AccountingCap
		from core.accounting import AccountingStore
		from core.finance_ledger import FinanceLedgerStore

		ledger = FinanceLedgerStore(tmp_path / 'fin.db')
		ledger.add_transaction('2026-12-01', 'salary dec', 90000,
							   category='salary', source='manual')
		ledger.add_transaction('2026-12-02', 'Naivas groceries', -3000,
							   category='groceries', source='manual')
		ledger.add_debt('Card', 12000, apr_percent=20, min_payment=1000)
		return AccountingCap(store=AccountingStore(tmp_path / 'acc.db'),
							 ledger_store=ledger)

	def test_position_balanced_statements(self, tmp_path):
		cap = self._cap(tmp_path)
		p = cap.position(month='2026-12')
		assert p['status'] == 'success'
		assert p['cash_balance'] == 87000.0
		assert p['debt_total'] == 12000.0
		assert p['ledger_sync']['posted'] == 2
		bs = p['balance_sheet']
		assert bs['balanced'] is True and bs['net_worth'] == 87000.0
		assert bs['total_assets'] == 87000.0
		assert p['income_statement']['net_income'] == 87000.0
		assert p['trial_balance_balanced'] is True
		# Idempotent resync: second position posts nothing new.
		assert cap.position(month='2026-12')['ledger_sync']['posted'] == 0

	def test_unbalanced_entry_rejected(self, tmp_path):
		cap = self._cap(tmp_path)
		bad = cap.post_entry(entry_date='2026-12-03', memo='bad',
							 lines='[{"account":"5010","debit":"100"},'
								   '{"account":"1010","credit":"99"}]')
		assert bad['status'] == 'error'
		both = cap.post_entry(entry_date='2026-12-03', memo='bad2',
							  lines='[{"account":"5010","debit":"100","credit":"100"},'
									'{"account":"1010","credit":"100"}]')
		assert both['status'] == 'error'
		ok = cap.post_entry(entry_date='2026-12-03', memo='rent',
							lines='[{"account":"5030","debit":"40000"},'
								  '{"account":"1010","credit":"40000"}]')
		assert ok['status'] == 'success'


class TestTrayCompanion:
	def _load(self, name, path):
		spec = importlib.util.spec_from_file_location(name, path)
		mod = importlib.util.module_from_spec(spec)
		spec.loader.exec_module(mod)
		return mod

	def test_tray_check(self, monkeypatch):
		root = os.path.join(os.path.dirname(__file__), '..', '..')
		mod = self._load('thuon_tray', os.path.join(root, 'scripts', 'thuon_tray.py'))
		monkeypatch.setattr(mod, '_get', lambda path, timeout=5: (
			{'capabilities_registered': 152} if path == '/health' else {'pending': [{'id': 'a'}]}))
		out = mod.check()
		assert out['server'] == 'up' and out['pending_approvals'] == 1

	def test_swiftbar_plugin_renders(self, monkeypatch, capsys):
		root = os.path.join(os.path.dirname(__file__), '..', '..')
		mod = self._load('thuon_swiftbar', os.path.join(root, 'scripts', 'thuon_tray', 'thuon.30s.py'))
		monkeypatch.setattr(mod, '_get', lambda path: {'pending': [{}, {}]})
		mod.main()
		rendered = capsys.readouterr().out
		assert 'Thuon ● 2' in rendered and 'href=' in rendered
