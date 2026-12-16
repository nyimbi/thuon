# tests/ci/test_untested_caps_batch2.py
"""Tests for formerly-untested caps: fx_rates_tool, http_request,
poll_source and wearable_events (all network/store access faked)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


class _Resp:
	def __init__(self, text='', status_code=200, headers=None):
		self.text = text
		self.status_code = status_code
		self.headers = headers or {}


class TestHttpRequest:
	def test_success_parses_json(self, monkeypatch):
		import capabilities.core_nodes as cn
		from capabilities.core_nodes import HttpRequestCap

		def fake(method, url, headers, data, timeout, allow_private=False):
			return _Resp(text='{"ok": true}', status_code=201,
						 headers={'x-test': '1'}), 'https://final.example/x'

		monkeypatch.setattr(cn, '_checked_request', fake)
		out = HttpRequestCap().request(method='POST', url='https://api.example/x',
									   body='{}')
		assert out['status'] == 'success' and out['status_code'] == 201
		assert out['ok'] is True and out['json'] == {'ok': True}
		assert out['final_url'] == 'https://final.example/x'

	def test_bad_method_and_request_failure(self, monkeypatch):
		import capabilities.core_nodes as cn
		from capabilities.core_nodes import HttpRequestCap

		cap = HttpRequestCap()
		assert 'unsupported HTTP method' in cap.request(
			method='FETCH', url='https://x.example')['error']
		monkeypatch.setattr(cn, '_checked_request',
							lambda *a, **k: (_ for _ in ()).throw(
								RuntimeError('conn refused')))
		assert 'request failed' in cap.request(url='https://x.example')['error']


class TestPollSource:
	def test_detects_change_by_hash(self, monkeypatch):
		import capabilities.core_nodes as cn
		from capabilities.core_nodes import PollSourceCap

		state = {'text': 'v1'}

		def fake(method, url, headers, data, timeout, allow_private=False):
			return _Resp(text=state['text']), url

		monkeypatch.setattr(cn, '_checked_request', fake)
		cap = PollSourceCap()
		first = cap.poll(url='https://x.example/feed')
		assert first['changed'] is True and first['hash']
		again = cap.poll(url='https://x.example/feed', last_hash=first['hash'])
		assert again['changed'] is False
		state['text'] = 'v2'
		third = cap.poll(url='https://x.example/feed', last_hash=first['hash'])
		assert third['changed'] is True and third['hash'] != first['hash']


_ECB_XML = (
	'<gesmes:Envelope xmlns:gesmes="http://www.ecb.int/vocabulary/2002-08-01/eurofxref" '
	'xmlns="http://www.ecb.int/vocabulary/2002-08-01/eurofxref">'
	'<Cube><Cube time="2026-12-16">'
	'<Cube currency="USD" rate="1.08"/><Cube currency="KES" rate="129.0"/>'
	'<Cube currency="GBP" rate="0.85"/>'
	'</Cube></Cube></gesmes:Envelope>'
)


class _FxResp:
	def __init__(self, content=b'', payload=None):
		self.content = content
		self._payload = payload or {}

	def raise_for_status(self):
		return None

	def json(self):
		return self._payload


class TestFxRatesTool:
	def test_ecb_cross_rates(self, monkeypatch):
		import tools.fx_rates as fx
		from tools.fx_rates import FXRatesTool

		def fake_get(url, timeout=None):
			assert 'ecb.europa.eu' in url
			return _FxResp(content=_ECB_XML.encode())

		monkeypatch.setattr(fx, 'requests', type('R', (), {'get': staticmethod(fake_get)})())
		out = FXRatesTool().get_rates(base='USD', currencies=['KES', 'XXX'])
		assert out['status'] == 'success' and out['source'] == 'ECB'
		assert out['timestamp'] == '2026-12-16'
		assert out['rates']['KES'] == round(129.0 / 1.08, 6)
		assert any('XXX' in w for w in out['warnings'])

	def test_fallback_when_ecb_fails(self, monkeypatch):
		import tools.fx_rates as fx
		from tools.fx_rates import FXRatesTool

		def fake_get(url, timeout=None):
			if 'ecb.europa.eu' in url:
				raise RuntimeError('ecb down')
			return _FxResp(payload={'rates': {'EUR': 0.9, 'KES': 120.0},
									'date': '2026-12-16'})

		monkeypatch.setattr(fx, 'requests', type('R', (), {'get': staticmethod(fake_get)})())
		out = FXRatesTool().get_rates(base='USD')
		assert out['status'] == 'success' and out['source'] == 'exchangerate-api'
		assert out['rates']['KES'] == 120.0

	def test_invalid_base(self):
		from tools.fx_rates import FXRatesTool

		assert 'invalid base currency' in FXRatesTool().get_rates(base='US')['error']


class TestWearableEvents:
	def test_list_clear_status(self, tmp_path, monkeypatch):
		import core.wearables as w_mod
		from capabilities.wearables import WearableEventsCap
		from core.wearables import WearableStore

		store = WearableStore(db_path=tmp_path / 'wearables.db')
		store.record('note', text='hello watch')
		monkeypatch.setattr(w_mod, 'get_wearable_store', lambda: store)
		cap = WearableEventsCap()
		out = cap.list_events(limit=10)
		assert out['count'] == 1 and out['events'][0]['text'] == 'hello watch'
		status = cap.status()
		assert status['events_stored'] == 1 and status['configured'] is True
		assert cap.clear()['removed'] == 1
		assert cap.list_events()['count'] == 0
