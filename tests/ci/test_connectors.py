"""Two-way connectors: Google Workspace, Microsoft Graph, Slack (faked transports)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))


class FakeResp:
    def __init__(self, status_code=200, payload=None, headers=None):
        self.status_code = status_code
        self._payload = payload or {}
        self.headers = headers or {}

    def json(self):
        return self._payload

    @property
    def text(self):
        return str(self._payload)


class FakeSession:
    def __init__(self, handler):
        self.handler = handler
        self.calls = []
        self.headers = {}

    def post(self, url, **kw):
        self.calls.append(('POST', url, kw))
        return self.handler('POST', url, kw)

    def get(self, url, **kw):
        self.calls.append(('GET', url, kw))
        return self.handler('GET', url, kw)

    def request(self, method, url, **kw):
        self.calls.append((method, url, kw))
        return self.handler(method, url, kw)


def _google_env(monkeypatch):
    monkeypatch.setenv('THUON_GOOGLE_CLIENT_ID', 'cid')
    monkeypatch.setenv('THUON_GOOGLE_CLIENT_SECRET', 'csecret')
    monkeypatch.setenv('THUON_GOOGLE_REFRESH_TOKEN', 'rtok')


class TestGoogleWorkspace:
    def test_unconfigured_errors_cleanly(self, monkeypatch):
        for var in ('THUON_GOOGLE_CLIENT_ID', 'THUON_GOOGLE_CLIENT_SECRET', 'THUON_GOOGLE_REFRESH_TOKEN'):
            monkeypatch.delenv(var, raising=False)
        from core.connectors import GoogleWorkspace

        out = GoogleWorkspace(session=FakeSession(lambda *a: FakeResp())).gmail_list()
        assert out['status'] == 'error' and 'not configured' in out['error']

    def test_gmail_list_and_send_roundtrip(self, monkeypatch):
        _google_env(monkeypatch)
        from core.connectors import GoogleWorkspace

        def handler(method, url, kw):
            if 'oauth2.googleapis.com/token' in url:
                return FakeResp(200, {'access_token': 'tok-1', 'expires_in': 3600})
            if method == 'GET' and url.endswith('/messages'):
                return FakeResp(200, {'messages': [{'id': 'm1'}], 'resultSizeEstimate': 1})
            if method == 'POST' and url.endswith('/messages/send'):
                assert kw['json']['raw']
                return FakeResp(200, {'id': 'sent-1', 'labelIds': ['SENT']})
            raise AssertionError(f'unexpected {method} {url}')

        client = GoogleWorkspace(session=FakeSession(handler))
        listed = client.gmail_list(query='invoices')
        assert listed['status'] == 'success' and listed['message_ids'] == ['m1']
        sent = client.gmail_send('a@example.com', 'Hello', 'Body text')
        assert sent['status'] == 'success' and sent['id'] == 'sent-1'

    def test_calendar_create_and_delete(self, monkeypatch):
        _google_env(monkeypatch)
        from core.connectors import GoogleWorkspace

        seen = []

        def handler(method, url, kw):
            if 'oauth2.googleapis.com/token' in url:
                return FakeResp(200, {'access_token': 'tok-1', 'expires_in': 3600})
            seen.append((method, url))
            if method == 'POST':
                return FakeResp(200, {'id': 'ev-9', 'summary': kw['json']['summary']})
            return FakeResp(204, {})

        client = GoogleWorkspace(session=FakeSession(handler))
        created = client.calendar_create_event('Standup', '2026-12-14T09:00:00Z', '2026-12-14T09:30:00Z')
        assert created['status'] == 'success' and created['id'] == 'ev-9'
        deleted = client.calendar_delete_event('ev-9')
        assert deleted == {'status': 'success', 'deleted': 'ev-9'}
        assert [m for m, _ in seen] == ['POST', 'DELETE']

    def test_quota_429_surfaces_retry_after(self, monkeypatch):
        _google_env(monkeypatch)
        from core.connectors import GoogleWorkspace

        def handler(method, url, kw):
            if 'oauth2' in url:
                return FakeResp(200, {'access_token': 't', 'expires_in': 3600})
            return FakeResp(429, {}, headers={'Retry-After': '30'})

        out = GoogleWorkspace(session=FakeSession(handler)).gmail_list()
        assert out['status'] == 'error' and out['retry_after'] == '30'


class TestMicrosoftGraph:
    def test_mail_list_and_send_with_preset_token(self, monkeypatch):
        monkeypatch.setenv('THUON_MS_ACCESS_TOKEN', 'ms-tok')

        def handler(method, url, kw):
            if method == 'GET' and '/mailFolders/inbox/messages' in url:
                return FakeResp(200, {'value': [{'id': 'x1', 'subject': 'Hi'}]})
            if method == 'POST' and url.endswith('/me/sendMail'):
                assert kw['json']['message']['toRecipients'][0]['emailAddress']['address'] == 'b@example.com'
                return FakeResp(202, {})
            raise AssertionError(f'unexpected {method} {url}')

        from core.connectors import MicrosoftGraph

        client = MicrosoftGraph(session=FakeSession(handler))
        listed = client.mail_list(top=5)
        assert listed['status'] == 'success' and listed['value'][0]['subject'] == 'Hi'
        sent = client.mail_send('b@example.com', 'Yo', 'body')
        assert sent['status'] == 'success'

    def test_unconfigured_errors_cleanly(self, monkeypatch):
        for var in ('THUON_MS_CLIENT_ID', 'THUON_MS_CLIENT_SECRET', 'THUON_MS_TENANT_ID', 'THUON_MS_ACCESS_TOKEN'):
            monkeypatch.delenv(var, raising=False)
        from core.connectors import MicrosoftGraph

        out = MicrosoftGraph(session=FakeSession(lambda *a: FakeResp())).mail_list()
        assert out['status'] == 'error' and 'not configured' in out['error']


class TestSlackApi:
    def test_channels_and_history(self, monkeypatch):
        monkeypatch.setenv('THUON_SLACK_BOT_TOKEN', 'xoxb-test')

        def handler(method, url, kw):
            if 'conversations.list' in url:
                return FakeResp(200, {'ok': True, 'channels': [{'id': 'C1', 'name': 'ops', 'is_private': False, 'num_members': 3}]})
            return FakeResp(200, {'ok': True, 'messages': [{'user': 'U1', 'text': 'hello team', 'ts': '1.2'}]})

        from core.connectors import SlackApi

        client = SlackApi(session=FakeSession(handler))
        chans = client.channels_list()
        assert chans['channels'][0]['name'] == 'ops'
        hist = client.channel_history('C1')
        assert hist['messages'][0]['text'] == 'hello team'


class TestGoogleOAuthFlow:
    def _client(self, monkeypatch, tmp_path):
        monkeypatch.setenv('THUON_GOOGLE_CLIENT_ID', 'cid-123')
        monkeypatch.setenv('THUON_GOOGLE_CLIENT_SECRET', 'csecret')
        monkeypatch.delenv('THUON_GOOGLE_REFRESH_TOKEN', raising=False)
        monkeypatch.setenv('THUON_PASSKEY_DB_PATH', str(tmp_path / 'pk.db'))
        from core import connectors as conn_mod

        token_file = tmp_path / 'google_refresh_token.txt'
        monkeypatch.setattr(conn_mod, 'google_token_path', lambda: token_file)
        from unittest.mock import MagicMock, patch

        with patch('interfaces.web_app.OllamaModel', return_value=MagicMock(generate_text=lambda *a, **k: '{}')), \
             patch('interfaces.web_app.DuckDuckGoSearch', return_value=MagicMock(search=lambda *a, **k: [])), \
             patch('interfaces.web_app.DatabaseHandler'), \
             patch('interfaces.web_app.KnowledgeGraphManager'), \
             patch('interfaces.web_app.RAGEngine'), \
             patch('interfaces.web_app.TemplateManager'):
            from interfaces.web_app import create_app
            app = create_app()
            app.config['TESTING'] = True
            return app.test_client(), token_file, conn_mod

    def test_login_redirects_to_google_with_offline_access(self, monkeypatch, tmp_path):
        client, token_file, _ = self._client(monkeypatch, tmp_path)
        r = client.get('/api/connectors/google/login?next=/connectors')
        assert r.status_code == 302
        loc = r.headers['Location']
        assert 'accounts.google.com/o/oauth2/v2/auth' in loc
        assert 'access_type=offline' in loc and 'prompt=consent' in loc
        assert 'gmail.modify' in loc and 'calendar.events' in loc
        assert 'state=' in loc

    def test_callback_exchanges_and_persists_token(self, monkeypatch, tmp_path):
        client, token_file, conn_mod = self._client(monkeypatch, tmp_path)

        class Resp:
            status_code = 200

            def json(self):
                return {'access_token': 'at-1', 'refresh_token': 'rt-xyz', 'expires_in': 3600}

            text = '{}'

        monkeypatch.setattr('requests.sessions.Session.post', lambda self, url, **kw: Resp())
        with client.session_transaction() as s:
            s['google_oauth_state'] = 'st-1'
            s['google_oauth_next'] = '/connectors'
        r = client.get('/api/connectors/google/callback?code=abc&state=st-1')
        assert r.status_code == 302
        assert token_file.read_text().strip() == 'rt-xyz'
        # and the connector now reports configured without env refresh token
        assert conn_mod.GoogleWorkspace().auth.configured() is True

    def test_callback_state_mismatch_400(self, monkeypatch, tmp_path):
        client, token_file, _ = self._client(monkeypatch, tmp_path)
        r = client.get('/api/connectors/google/callback?code=abc&state=wrong')
        assert r.status_code == 400
        assert not token_file.exists()

    def test_login_without_client_config_503(self, monkeypatch, tmp_path):
        monkeypatch.delenv('THUON_GOOGLE_CLIENT_ID', raising=False)
        monkeypatch.delenv('THUON_GOOGLE_CLIENT_SECRET', raising=False)
        from unittest.mock import MagicMock, patch

        with patch('interfaces.web_app.OllamaModel', return_value=MagicMock(generate_text=lambda *a, **k: '{}')), \
             patch('interfaces.web_app.DuckDuckGoSearch', return_value=MagicMock(search=lambda *a, **k: [])), \
             patch('interfaces.web_app.DatabaseHandler'), \
             patch('interfaces.web_app.KnowledgeGraphManager'), \
             patch('interfaces.web_app.RAGEngine'), \
             patch('interfaces.web_app.TemplateManager'):
            from interfaces.web_app import create_app
            app = create_app()
            app.config['TESTING'] = True
            r = app.test_client().get('/api/connectors/google/login')
        assert r.status_code == 503
        assert 'THUON_GOOGLE_CLIENT_ID' in r.get_json()['error']


class TestMicrosoftOAuthFlow:
    def _client(self, monkeypatch, tmp_path):
        monkeypatch.setenv('THUON_MS_CLIENT_ID', 'ms-cid')
        monkeypatch.setenv('THUON_MS_CLIENT_SECRET', 'ms-secret')
        monkeypatch.setenv('THUON_MS_TENANT_ID', 'contoso-tenant')
        monkeypatch.delenv('THUON_MS_REFRESH_TOKEN', raising=False)
        monkeypatch.delenv('THUON_MS_ACCESS_TOKEN', raising=False)
        from core import connectors as conn_mod

        token_file = tmp_path / 'microsoft_refresh_token.txt'
        monkeypatch.setattr(conn_mod, 'microsoft_token_path', lambda: token_file)
        from unittest.mock import MagicMock, patch

        with patch('interfaces.web_app.OllamaModel', return_value=MagicMock(generate_text=lambda *a, **k: '{}')), \
             patch('interfaces.web_app.DuckDuckGoSearch', return_value=MagicMock(search=lambda *a, **k: [])), \
             patch('interfaces.web_app.DatabaseHandler'), \
             patch('interfaces.web_app.KnowledgeGraphManager'), \
             patch('interfaces.web_app.RAGEngine'), \
             patch('interfaces.web_app.TemplateManager'):
            from interfaces.web_app import create_app
            app = create_app()
            app.config['TESTING'] = True
            return app.test_client(), token_file, conn_mod

    def test_login_redirects_to_microsoft_with_offline_scope(self, monkeypatch, tmp_path):
        client, token_file, _ = self._client(monkeypatch, tmp_path)
        r = client.get('/api/connectors/microsoft/login?next=/connectors')
        assert r.status_code == 302
        loc = r.headers['Location']
        assert 'login.microsoftonline.com/contoso-tenant/oauth2/v2.0/authorize' in loc
        assert 'offline_access' in loc and 'Mail.ReadWrite' in loc and 'Calendars.ReadWrite' in loc
        assert 'state=' in loc

    def test_callback_exchanges_and_persists_token(self, monkeypatch, tmp_path):
        client, token_file, conn_mod = self._client(monkeypatch, tmp_path)

        class Resp:
            status_code = 200

            def json(self):
                return {'access_token': 'at-1', 'refresh_token': 'ms-rt-xyz', 'expires_in': 3600}

            text = '{}'

        monkeypatch.setattr('requests.sessions.Session.post', lambda self, url, **kw: Resp())
        with client.session_transaction() as s:
            s['microsoft_oauth_state'] = 'mst-1'
            s['microsoft_oauth_next'] = '/connectors'
        r = client.get('/api/connectors/microsoft/callback?code=abc&state=mst-1')
        assert r.status_code == 302
        assert token_file.read_text().strip() == 'ms-rt-xyz'
        assert conn_mod.MicrosoftGraph().configured() is True

    def test_callback_state_mismatch_400(self, monkeypatch, tmp_path):
        client, token_file, _ = self._client(monkeypatch, tmp_path)
        r = client.get('/api/connectors/microsoft/callback?code=abc&state=wrong')
        assert r.status_code == 400
        assert not token_file.exists()

    def test_disconnect_deletes_token(self, monkeypatch, tmp_path):
        client, token_file, _ = self._client(monkeypatch, tmp_path)
        token_file.write_text('ms-rt-xyz')
        r = client.post('/api/connectors/microsoft/disconnect')
        assert r.status_code == 200
        assert not token_file.exists()


class TestTtsEngines:
    def test_available_engines_shape(self):
        from core.tts import available_engines

        engines = available_engines()
        assert [e['engine'] for e in engines] == ['edge-tts', 'gtts', 'pyttsx3', 'say', 'espeak-ng', 'espeak']
        for e in engines:
            assert isinstance(e['available'], bool)
            if not e['available']:
                assert e['install_hint']

    def test_bogus_engine_rejected_cleanly(self):
        from core.tts import synthesize

        out = synthesize('hello', engine='nope-not-real')
        assert out['status'] == 'error' and 'unknown TTS engine' in out['error']

    def test_env_override_picks_engine(self, monkeypatch):
        monkeypatch.setenv('THUON_TTS_ENGINE', 'say')
        from core.tts import synthesize

        out = synthesize('Engine override check.', engine='')
        if out.get('engine') == 'say':
            assert out['status'] == 'success'
            import os

            os.unlink(out['path'])
        else:
            # say unavailable on this platform: honest error, still structured
            assert out['status'] == 'error'


class TestZoomMeetings:
    def test_create_and_list_with_account_credentials(self, monkeypatch):
        monkeypatch.setenv('THUON_ZOOM_ACCOUNT_ID', 'acc-1')
        monkeypatch.setenv('THUON_ZOOM_CLIENT_ID', 'cid')
        monkeypatch.setenv('THUON_ZOOM_CLIENT_SECRET', 'csecret')
        monkeypatch.delenv('THUON_ZOOM_ACCESS_TOKEN', raising=False)
        from core.connectors import ZoomClient

        seen = []

        def handler(method, url, kw):
            seen.append((method, url))
            if 'zoom.us/oauth/token' in url:
                assert kw['data']['grant_type'] == 'account_credentials'
                return FakeResp(200, {'access_token': 'ztok', 'expires_in': 3600})
            if method == 'POST' and '/meetings' in url:
                assert kw['json']['topic'] == 'Board review'
                return FakeResp(201, {'id': 123456789, 'join_url': 'https://zoom.us/j/123456789'})
            if method == 'GET' and '/recordings' in url:
                return FakeResp(200, {'meetings': [{'uuid': 'r1'}]})
            raise AssertionError(f'unexpected {method} {url}')

        client = ZoomClient(session=FakeSession(handler))
        created = client.create_meeting('Board review', start_time='2026-12-20T09:00:00Z', duration_min=45)
        assert created['status'] == 'success' and created['join_url'].endswith('123456789')
        recs = client.list_recordings()
        assert recs['meetings'][0]['uuid'] == 'r1'

    def test_unconfigured_errors_cleanly(self, monkeypatch):
        for var in ('THUON_ZOOM_ACCOUNT_ID', 'THUON_ZOOM_CLIENT_ID', 'THUON_ZOOM_CLIENT_SECRET', 'THUON_ZOOM_ACCESS_TOKEN'):
            monkeypatch.delenv(var, raising=False)
        from core.connectors import ZoomClient

        out = ZoomClient(session=FakeSession(lambda *a: FakeResp())).list_meetings()
        assert out['status'] == 'error' and 'not configured' in out['error']


class TestMeetAndTeamsMeetings:
    def test_google_meet_conference_payload(self, monkeypatch):
        _google_env(monkeypatch)
        from core.connectors import GoogleWorkspace

        captured = {}

        def handler(method, url, kw):
            if 'oauth2' in url:
                return FakeResp(200, {'access_token': 't', 'expires_in': 3600})
            captured['method'] = method
            captured['params'] = kw.get('params') or {}
            captured['json'] = kw.get('json') or {}
            return FakeResp(200, {'id': 'ev1', 'hangoutLink': 'https://meet.google.com/abc-defg-hij',
                                  'conferenceData': {'entryPoints': [{'uri': 'https://meet.google.com/abc-defg-hij'}]}})

        client = GoogleWorkspace(session=FakeSession(handler))
        out = client.calendar_create_meeting('Sprint review', '2026-12-20T09:00:00Z', '2026-12-20T09:30:00Z')
        assert out['meet_link'] == 'https://meet.google.com/abc-defg-hij'
        assert captured['params'].get('conferenceDataVersion') == '1'
        assert captured['json']['conferenceData']['createRequest']['conferenceSolutionKey'] == {'type': 'hangoutMeet'}

    def test_ms_online_meeting_create(self, monkeypatch):
        monkeypatch.setenv('THUON_MS_ACCESS_TOKEN', 'ms-tok')

        def handler(method, url, kw):
            assert kw['json']['subject'] == 'Quarterly review'
            assert kw['json']['attendees'][0]['emailAddress']['address'] == 'a@example.com'
            return FakeResp(201, {'id': 'om-1', 'joinWebUrl': 'https://teams.microsoft.com/om-1'})

        from core.connectors import MicrosoftGraph

        out = MicrosoftGraph(session=FakeSession(handler)).online_meeting_create(
            'Quarterly review', '2026-12-20T09:00:00Z', '2026-12-20T10:00:00Z', attendees='a@example.com')
        assert out['status'] == 'success' and out['joinWebUrl'].endswith('om-1')


class TestCatalogMerge:
    def test_capability_status_overrides_catalog(self):
        from core.connectors import build_connector_catalog

        entries = [
            {'id': 'gmail', 'name': 'Gmail', 'thuon_status': 'catalogued'},
            {'id': 'netsuite', 'name': 'NetSuite', 'thuon_status': 'catalogued'},
        ]
        merged = build_connector_catalog(entries, {'google_workspace': {'configured': True}, 'singer_tap': {'configured': True}})
        by_id = {e['id']: e for e in merged}
        assert by_id['gmail']['thuon_status'] == 'available'
        assert by_id['gmail']['configured'] is True
        assert by_id['gmail']['capability'] == 'google_workspace'
        assert by_id['netsuite']['thuon_status'] == 'catalogued'
        assert by_id['netsuite']['configured'] is False  # tap-only: no credentials present
        assert by_id['singer-taps-runner']['capability'] == 'singer_tap'

    def test_unconfigured_capability_still_available_unconfigured(self):
        from core.connectors import build_connector_catalog

        merged = build_connector_catalog(
            [{'id': 'zoom-meetings', 'name': 'Zoom', 'thuon_status': 'catalogued'}],
            {'zoom_meetings': {'configured': False}})
        assert merged[0]['thuon_status'] == 'available'
        assert merged[0]['configured'] is False


# ── Graphical configuration: GUI-entered credentials (0600 store) ──
# Every test in this file is isolated from any real saved credentials on
# the developer machine: the store path is redirected to a per-test tmp
# file that starts absent.
import pytest as _pytest


@_pytest.fixture(autouse=True)
def _isolated_credentials_file(tmp_path, monkeypatch):
    monkeypatch.setenv('THUON_CONNECTOR_CREDENTIALS_FILE', str(tmp_path / 'creds.json'))
    return tmp_path / 'creds.json'


class TestStoredCredentials:
    def test_roundtrip_and_env_wins(self, monkeypatch):
        monkeypatch.delenv('THUON_SLACK_BOT_TOKEN', raising=False)
        from core import connectors as conn

        assert conn.credential_source('THUON_SLACK_BOT_TOKEN') == ''
        assert conn.set_stored_credentials({'THUON_SLACK_BOT_TOKEN': 'xoxb-gui'}) == ['THUON_SLACK_BOT_TOKEN']
        assert conn.credential_source('THUON_SLACK_BOT_TOKEN') == 'stored'
        assert conn._env('THUON_SLACK_BOT_TOKEN') == 'xoxb-gui'
        assert conn.SlackApi().status()['configured'] is True
        # Environment always wins over the stored value.
        monkeypatch.setenv('THUON_SLACK_BOT_TOKEN', 'xoxb-env')
        assert conn._env('THUON_SLACK_BOT_TOKEN') == 'xoxb-env'
        assert conn.credential_source('THUON_SLACK_BOT_TOKEN') == 'env'

    def test_file_is_0600_and_clear_removes(self, _isolated_credentials_file, monkeypatch):
        monkeypatch.delenv('THUON_ZOOM_CLIENT_ID', raising=False)
        from core import connectors as conn

        conn.set_stored_credentials({'THUON_ZOOM_CLIENT_ID': 'gui-cid'})
        mode = _isolated_credentials_file.stat().st_mode & 0o777
        assert mode == 0o600
        conn.clear_stored_credentials(['THUON_ZOOM_CLIENT_ID'])
        assert conn.credential_source('THUON_ZOOM_CLIENT_ID') == ''

    def test_invalid_names_rejected(self):
        from core import connectors as conn

        with _pytest.raises(ValueError):
            conn.set_stored_credentials({'DROP TABLE': 'x'})


class TestConnectorConfigApi:
    def _client(self, monkeypatch, tmp_path):
        for var in ('THUON_ZOOM_ACCOUNT_ID', 'THUON_ZOOM_CLIENT_ID', 'THUON_ZOOM_CLIENT_SECRET', 'THUON_ZOOM_ACCESS_TOKEN'):
            monkeypatch.delenv(var, raising=False)
        from unittest.mock import MagicMock, patch

        with patch('interfaces.web_app.OllamaModel', return_value=MagicMock(generate_text=lambda *a, **k: '{}')), \
             patch('interfaces.web_app.DuckDuckGoSearch', return_value=MagicMock(search=lambda *a, **k: [])), \
             patch('interfaces.web_app.DatabaseHandler'), \
             patch('interfaces.web_app.KnowledgeGraphManager'), \
             patch('interfaces.web_app.RAGEngine'), \
             patch('interfaces.web_app.TemplateManager'):
            from interfaces.web_app import create_app

            app = create_app()
            app.config['TESTING'] = True
            return app.test_client()

    def test_configure_zoom_graphically(self, monkeypatch, tmp_path):
        client = self._client(monkeypatch, tmp_path)
        from core.connectors import ZoomClient

        assert ZoomClient().configured() is False
        r = client.get('/api/connectors/zoom-meetings/config')
        assert r.status_code == 200
        body = r.get_json()
        assert body['configured'] is False
        assert [f['name'] for f in body['fields']] == [
            'THUON_ZOOM_ACCOUNT_ID', 'THUON_ZOOM_CLIENT_ID', 'THUON_ZOOM_CLIENT_SECRET', 'THUON_ZOOM_ACCESS_TOKEN']
        assert all(f['source'] == '' for f in body['fields'])

        r = client.post('/api/connectors/zoom-meetings/config', json={'values': {
            'THUON_ZOOM_ACCOUNT_ID': 'acc-9', 'THUON_ZOOM_CLIENT_ID': 'cid-9', 'THUON_ZOOM_CLIENT_SECRET': 'shh-secret'}})
        assert r.status_code == 200, r.get_json()
        body = r.get_json()
        assert body['configured'] is True
        assert 'shh-secret' not in r.get_data(as_text=True)  # values never echoed back
        assert ZoomClient().configured() is True

        r = client.get('/api/connectors/zoom-meetings/config')
        fields = {f['name']: f['source'] for f in r.get_json()['fields']}
        assert fields['THUON_ZOOM_CLIENT_SECRET'] == 'stored'
        assert fields['THUON_ZOOM_ACCESS_TOKEN'] == ''

        r = client.delete('/api/connectors/zoom-meetings/config')
        assert r.status_code == 200
        assert ZoomClient().configured() is False

    def test_unknown_connector_and_field_400(self, monkeypatch, tmp_path):
        client = self._client(monkeypatch, tmp_path)
        assert client.get('/api/connectors/nope/config').status_code == 404
        r = client.post('/api/connectors/zoom-meetings/config', json={'values': {'THUON_SLACK_BOT_TOKEN': 'x'}})
        assert r.status_code == 400

    def test_google_fields_are_the_oauth_client_fields(self, monkeypatch, tmp_path):
        client = self._client(monkeypatch, tmp_path)
        body = client.get('/api/connectors/gmail/config').get_json()
        assert [f['name'] for f in body['fields']] == [
            'THUON_GOOGLE_CLIENT_ID', 'THUON_GOOGLE_CLIENT_SECRET', 'THUON_GOOGLE_REFRESH_TOKEN']
        assert body['capability'] == 'google_workspace'


class TestCatalogConfigFields:
    def test_capability_entries_carry_fields_tap_only_parsed(self):
        from core.connectors import build_connector_catalog

        merged = build_connector_catalog(
            [{'id': 'gmail', 'name': 'Gmail', 'thuon_status': 'catalogued', 'auth_env': []},
             {'id': 'netsuite', 'name': 'NetSuite', 'thuon_status': 'catalogued',
              'auth_env': ['THUON_NS_ACCOUNT_ID']},
             {'id': 'singer-taps-runner', 'name': 'x', 'thuon_status': 'catalogued'}],
            {'google_workspace': {'configured': False}, 'singer_tap': {'configured': True}})
        by_id = {e['id']: e for e in merged}
        assert any(f['name'] == 'THUON_GOOGLE_CLIENT_ID' for f in by_id['gmail']['config_fields'])
        assert by_id['netsuite']['config_fields'][0]['name'] == 'THUON_NS_ACCOUNT_ID'
        assert by_id['netsuite']['configured'] is False  # credential not present yet
        assert by_id['singer-taps-runner']['config_fields'] == []


class TestConnectorAffordances:
    def test_help_links_and_install_hints_in_merge(self):
        import json

        from core.connectors import build_connector_catalog

        entries = json.load(open(os.path.join(
            os.path.dirname(__file__), '..', '..', 'thuon_platform', 'data', 'connectors.json')))
        merged = build_connector_catalog(entries, {
            'google_workspace': {'configured': False}, 'microsoft_graph': {'configured': False},
            'slack_api': {'configured': False}, 'zoom_meetings': {'configured': False},
            'singer_tap': {'configured': True}})
        by_id = {e['id']: e for e in merged}
        google_urls = ' '.join(l['url'] for l in by_id['gmail']['help_links'])
        assert 'console.cloud.google.com/apis/credentials' in google_urls
        assert 'gmail.googleapis.com' in google_urls
        assert any('portal.azure.com' in l['url'] for l in by_id['microsoft-graph-mail']['help_links'])
        assert by_id['salesforce']['install_hint'] == 'pip install tap-salesforce'
        assert any('hub.meltano.com/extractors/tap-salesforce' in l['url'] for l in by_id['salesforce']['help_links'])
        assert any('api.slack.com/apps/new' in l['url'] for l in by_id['slack-api']['help_links'])
        assert any('marketplace.zoom.us' in l['url'] for l in by_id['zoom-meetings']['help_links'])

    def _client(self, monkeypatch, tmp_path):
        for var in ('THUON_ZOOM_ACCOUNT_ID', 'THUON_ZOOM_CLIENT_ID', 'THUON_ZOOM_CLIENT_SECRET',
                    'THUON_ZOOM_ACCESS_TOKEN', 'THUON_SF_CLIENT_ID', 'THUON_SF_CLIENT_SECRET',
                    'THUON_SF_REFRESH_TOKEN', 'THUON_SF_INSTANCE_URL'):
            monkeypatch.delenv(var, raising=False)
        from unittest.mock import MagicMock, patch

        with patch('interfaces.web_app.OllamaModel', return_value=MagicMock(generate_text=lambda *a, **k: '{}')), \
             patch('interfaces.web_app.DuckDuckGoSearch', return_value=MagicMock(search=lambda *a, **k: [])), \
             patch('interfaces.web_app.DatabaseHandler'), \
             patch('interfaces.web_app.KnowledgeGraphManager'), \
             patch('interfaces.web_app.RAGEngine'), \
             patch('interfaces.web_app.TemplateManager'):
            from interfaces.web_app import create_app

            app = create_app()
            app.config['TESTING'] = True
            return app.test_client()

    def test_verify_unconfigured_guides_without_network(self, monkeypatch, tmp_path):
        client = self._client(monkeypatch, tmp_path)
        body = client.post('/api/connectors/zoom-meetings/verify').get_json()
        assert body['configured'] is False
        assert body['ok'] is False
        assert 'Configure' in body['detail']
        assert client.post('/api/connectors/nope/verify').status_code == 404

    def test_verify_tap_only_with_credentials_needs_no_network(self, monkeypatch, tmp_path):
        client = self._client(monkeypatch, tmp_path)
        for var in ('THUON_SF_CLIENT_ID', 'THUON_SF_CLIENT_SECRET', 'THUON_SF_REFRESH_TOKEN', 'THUON_SF_INSTANCE_URL'):
            monkeypatch.setenv(var, 'x')
        body = client.post('/api/connectors/salesforce/verify').get_json()
        assert body['configured'] is True
        assert body['ok'] is True
        assert 'tap-salesforce' in body['detail']  # tells the operator to install the tap

    def test_config_get_carries_help_and_connect_url(self, monkeypatch, tmp_path):
        client = self._client(monkeypatch, tmp_path)
        body = client.get('/api/connectors/gmail/config').get_json()
        assert any('console.cloud.google.com' in l['url'] for l in body['help_links'])
        assert body['connect_url'] == '/api/connectors/google/login?next=/connectors'
        assert body['redirect_path'] == '/api/connectors/google/callback'
        body = client.get('/api/connectors/salesforce/config').get_json()
        assert body['install_hint'] == 'pip install tap-salesforce'
        assert body['connect_url'] == ''


class TestGoogleSaveThenSignInChain:
    """The Configure dialog's promise, backend-half: saving a Google OAuth
    client through the config API must make the login route redirect to
    Google (the dialog then navigates there — pinned in the template)."""

    def test_saved_client_makes_login_redirect(self, monkeypatch, tmp_path):
        for var in ('THUON_GOOGLE_CLIENT_ID', 'THUON_GOOGLE_CLIENT_SECRET', 'THUON_GOOGLE_REFRESH_TOKEN'):
            monkeypatch.delenv(var, raising=False)
        from unittest.mock import MagicMock, patch

        with patch('interfaces.web_app.OllamaModel', return_value=MagicMock(generate_text=lambda *a, **k: '{}')), \
             patch('interfaces.web_app.DuckDuckGoSearch', return_value=MagicMock(search=lambda *a, **k: [])), \
             patch('interfaces.web_app.DatabaseHandler'), \
             patch('interfaces.web_app.KnowledgeGraphManager'), \
             patch('interfaces.web_app.RAGEngine'), \
             patch('interfaces.web_app.TemplateManager'):
            from interfaces.web_app import create_app

            app = create_app()
            app.config['TESTING'] = True
            client = app.test_client()
            r = client.post('/api/connectors/google-calendar/config', json={'values': {
                'THUON_GOOGLE_CLIENT_ID': 'gui-client-id', 'THUON_GOOGLE_CLIENT_SECRET': 'gui-secret'}})
            assert r.status_code == 200, r.get_json()
            r = client.get('/api/connectors/google/login?next=/connectors')
            assert r.status_code == 302
            loc = r.headers['Location']
            assert 'accounts.google.com/o/oauth2/v2/auth' in loc
            assert 'client_id=gui-client-id' in loc
            assert 'gui-secret' not in loc

    def test_connectors_page_wires_save_to_signin(self, monkeypatch, tmp_path):
        from unittest.mock import MagicMock, patch

        with patch('interfaces.web_app.OllamaModel', return_value=MagicMock(generate_text=lambda *a, **k: '{}')), \
             patch('interfaces.web_app.DuckDuckGoSearch', return_value=MagicMock(search=lambda *a, **k: [])), \
             patch('interfaces.web_app.DatabaseHandler'), \
             patch('interfaces.web_app.KnowledgeGraphManager'), \
             patch('interfaces.web_app.RAGEngine'), \
             patch('interfaces.web_app.TemplateManager'):
            from interfaces.web_app import create_app

            app = create_app()
            app.config['TESTING'] = True
            html = app.test_client().get('/connectors').get_data(as_text=True)
        assert "Save & sign in to " in html
        assert "window.location.assign('/api/connectors/' + provider + '/login?next=/connectors')" in html
