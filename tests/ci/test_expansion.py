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
