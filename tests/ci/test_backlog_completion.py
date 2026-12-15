"""Completion evidence for the final UX-backlog tranches (goal round 2).

Covers the server behaviours behind the last audit items: calendar
recurrence expansion, the daily task-reminder job, the usage-stats
day window, and the company-KB read log. Marker-level UI coverage for
these screens lives in test_ux_affordances.py.
"""
import os
import sys
import time
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))


class TestCalendarRecurrence:
	def _store(self, tmp_path):
		from core.calendar_store import CalendarStore
		return CalendarStore(tmp_path / 'cal.db')

	def test_weekly_expands_into_month_and_upcoming(self, tmp_path):
		store = self._store(tmp_path)
		base = date.today() - timedelta(days=14)
		store.create('Weekly sync', base.isoformat(), 'meeting', recurrence='weekly')
		month = store.for_month(date.today().year, date.today().month)
		occ = [e['date'] for e in month if e['title'] == 'Weekly sync']
		assert len(occ) >= 3
		assert occ == sorted(occ)
		up = store.upcoming(days=30)
		assert any(e['title'] == 'Weekly sync' for e in up)

	def test_monthly_clamps_day(self, tmp_path):
		store = self._store(tmp_path)
		# Jan 31 monthly -> Feb 28 (2026 not a leap year), then Mar 28... anchored monthly on 31st clamps per-step
		store.create('Month-end', '2026-01-31', 'review', recurrence='monthly')
		rows = store._expand(
			[{'title': 'Month-end', 'date': '2026-01-31', 'recurrence': 'monthly', 'event_type': 'review', '_type_meta': {}}],
			'2026-01-01', '2026-04-30')
		dates = [r['date'] for r in rows]
		assert dates[0] == '2026-01-31'
		assert '2026-02-28' in dates

	def test_non_recurring_unchanged(self, tmp_path):
		store = self._store(tmp_path)
		store.create('One-off', date.today().isoformat(), 'milestone')
		month = store.for_month(date.today().year, date.today().month)
		assert [e['title'] for e in month] == ['One-off']


class TestCalendarOccurrences:
	def test_detach_and_delete_single_occurrence(self, tmp_path):
		from core.calendar_store import CalendarStore

		store = CalendarStore(tmp_path / 'cal.db')
		ev = store.create('Month-end', '2026-01-31', 'review', recurrence='monthly')
		detached = store.detach_occurrence(ev['id'], '2026-03-31', title='Special edition')
		assert detached['title'] == 'Special edition'
		assert detached['date'] == '2026-03-31'
		assert not detached.get('recurrence')
		dates = [r['date'] for r in store._expand([store.get(ev['id'])], '2026-01-01', '2026-04-30')]
		assert dates == ['2026-01-31', '2026-02-28', '2026-04-30']
		assert store.delete_occurrence(ev['id'], '2026-02-28') is True
		dates = [r['date'] for r in store._expand([store.get(ev['id'])], '2026-01-01', '2026-04-30')]
		assert dates == ['2026-01-31', '2026-04-30']

	def test_monthly_anchor_does_not_drift(self, tmp_path):
		from core.calendar_store import CalendarStore

		store = CalendarStore(tmp_path / 'cal.db')
		ev = store.create('Month-end', '2026-01-31', 'review', recurrence='monthly')
		dates = [r['date'] for r in store._expand([ev], '2026-01-01', '2026-05-31')]
		assert dates == ['2026-01-31', '2026-02-28', '2026-03-31', '2026-04-30', '2026-05-31']

	def test_old_recurring_series_still_expands_into_current_window(self, tmp_path):
		from core.calendar_store import CalendarStore

		store = CalendarStore(tmp_path / 'cal.db')
		today = date.today()
		old = (today - timedelta(days=800)).isoformat()
		ev = store.create('Ancient daily', old, 'other', recurrence='daily')
		mon = store.for_month(today.year, today.month)
		occ = [e for e in mon if e['title'] == 'Ancient daily']
		assert len(occ) >= 25  # full current month, not truncated by iteration guard
		assert all(e['date'].startswith(f'{today.year:04d}-{today.month:02d}') for e in occ)
		assert len([e for e in store.upcoming(days=7) if e['title'] == 'Ancient daily']) == 8  # today through +7d inclusive

	def test_recurring_alerts_fire_per_occurrence(self, tmp_path):
		from core.calendar_store import CalendarStore

		store = CalendarStore(tmp_path / 'cal.db')
		soon = (date.today() + timedelta(days=3)).isoformat()
		ev = store.create('Weekly check-in', soon, 'meeting', recurrence='weekly', alert_days='7')
		alerts = [a for a in store.due_alerts() if a['title'] == 'Weekly check-in']
		assert len(alerts) == 1 and alerts[0]['_threshold'] == 7
		store.mark_alerted(alerts[0]['id'], 7, occ_date=alerts[0]['date'])
		assert [a for a in store.due_alerts() if a['title'] == 'Weekly check-in'] == []


class TestGeneratorPreview:
	def test_preview_writes_nothing(self, tmp_path):
		from capabilities.company_profile_generator import CompanyProfileGenerator

		class FakeAI:
			def generate_text(self, prompt):
				return '# Preview doc\n\nHello.'

		class StubProfile:
			profile_dir = tmp_path

			def reload(self):
				pass

		(tmp_path / 'profile.md').write_text('old content\n')
		gen = CompanyProfileGenerator(FakeAI(), StubProfile())
		out = gen.generate({'company_name': 'Acme', 'services': 'Widgets'}, preview=True)
		assert out['preview'] is True
		assert len(out['files']) == 9
		assert (tmp_path / 'profile.md').read_text().strip() == 'old content'


class TestPasskeyAuth:
	@pytest.fixture(autouse=True)
	def _pk_db(self, tmp_path, monkeypatch):
		from core import passkey_auth

		monkeypatch.setenv('THUON_PASSKEY_DB_PATH', str(tmp_path / 'pk.db'))
		monkeypatch.setenv('THUON_PASSKEY_ENABLED', '1')
		passkey_auth.reset_for_tests()
		yield
		passkey_auth.reset_for_tests()

	def _client(self):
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

	def test_login_options_and_verify_sets_session(self, monkeypatch):
		from core import passkey_auth
		from types import SimpleNamespace

		passkey_auth.add_credential('cred-1', 'user-1', 'cHVi', sign_count=3, name='Key')
		monkeypatch.setattr(passkey_auth, 'gen_authentication_options',
		                    lambda rp_id, allow: {'challenge': 'ch-1', 'rpId': rp_id, 'allowCredentials': allow})
		monkeypatch.setattr(passkey_auth, 'verify_authentication',
		                    lambda *a, **k: SimpleNamespace(new_sign_count=4))
		client = self._client()
		r = client.post('/api/auth/passkey/login/options', json={})
		assert r.status_code == 200
		assert r.get_json()['challenge'] == 'ch-1'
		r = client.post('/api/auth/passkey/login/verify', json={'credential': {'id': 'cred-1'}})
		assert r.status_code == 200 and r.get_json()['ok'] is True
		with client.session_transaction() as s:
			assert s.get('thuon_passkey_user') == 'user-1'
		assert passkey_auth.get_credential('cred-1')['sign_count'] == 4

	def test_login_verify_unknown_credential_404(self, monkeypatch):
		from core import passkey_auth

		monkeypatch.setattr(passkey_auth, 'gen_authentication_options',
		                    lambda rp_id, allow: {'challenge': 'ch-1'})
		client = self._client()
		client.post('/api/auth/passkey/login/options', json={})
		r = client.post('/api/auth/passkey/login/verify', json={'credential': {'id': 'nope'}})
		assert r.status_code == 404

	def test_register_flow_stores_credential(self, monkeypatch):
		from core import passkey_auth
		from types import SimpleNamespace

		def fake_gen(rp_id, rp_name, user_handle, user_name, exclude):
			import base64

			ch = base64.urlsafe_b64encode(b'challenge-bytes').decode().rstrip('=')
			return {'challenge': ch, 'rp': {'id': rp_id, 'name': rp_name}}

		monkeypatch.setattr(passkey_auth, 'gen_registration_options', fake_gen)
		monkeypatch.setattr(passkey_auth, 'verify_registration',
		                    lambda *a, **k: SimpleNamespace(credential_id=b'cred-9', credential_public_key=b'pubkey', sign_count=0))
		client = self._client()
		r = client.post('/api/auth/passkey/register/options', json={'name': 'Laptop'})
		assert r.status_code == 200
		r = client.post('/api/auth/passkey/register/verify', json={'credential': {'id': 'cred-9'}})
		assert r.status_code == 201
		creds = passkey_auth.list_credentials()
		assert len(creds) == 1 and creds[0]['name'] == 'Laptop'


class TestSsoCallback:
	def _client(self):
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
			return app

	def test_sso_login_and_callback(self, monkeypatch):
		monkeypatch.setenv('THUON_SSO_ISSUER', 'https://idp.example.com')
		monkeypatch.setenv('THUON_SSO_CLIENT_ID', 'cid')
		monkeypatch.setenv('THUON_SSO_CLIENT_SECRET', 'secret')

		class Resp:
			def __init__(self, payload):
				self._p = payload
				self.ok = True

			def json(self):
				return self._p

			def raise_for_status(self):
				pass

		def fake_get(url, **kw):
			if 'openid-configuration' in url:
				return Resp({'authorization_endpoint': 'https://idp.example.com/authorize',
				             'token_endpoint': 'https://idp.example.com/token',
				             'userinfo_endpoint': 'https://idp.example.com/userinfo'})
			return Resp({'email': 'jane@example.com', 'sub': '42'})

		monkeypatch.setattr('requests.get', fake_get)
		monkeypatch.setattr('requests.post', lambda url, **kw: Resp({'access_token': 'tok-1'}))
		app = self._client()
		client = app.test_client()
		r = client.get('/login/sso?next=/tasks')
		assert r.status_code == 302
		assert 'idp.example.com/authorize' in r.headers['Location']
		with client.session_transaction() as s:
			state = s.get('sso_state')
			assert state
		r = client.get(f'/login/sso/callback?code=abc&state={state}')
		assert r.status_code == 302
		assert r.headers['Location'].endswith('/tasks')
		with client.session_transaction() as s:
			assert s.get('thuon_sso_user') == 'jane@example.com'


class TestTaskReminderJob:
	def test_publishes_when_due_or_overdue(self, tmp_path, monkeypatch):
		from core import scheduler
		from core.task_store import TaskStore

		store = TaskStore(tmp_path / 'tasks.db')
		today = date.today().isoformat()
		yesterday = (date.today() - timedelta(days=1)).isoformat()
		store.create('Due today task', due_date=today)
		store.create('Overdue task', due_date=yesterday)

		published = []
		fake_bus = MagicMock()
		fake_bus.publish.side_effect = lambda **kw: published.append(kw)

		with patch.dict(sys.modules, {}), \
		     patch('core.task_store.get_task_store', return_value=store), \
		     patch('core.notification_bus.get_notification_bus', return_value=fake_bus):
			scheduler._job_task_reminders()

		assert len(published) == 1
		assert published[0]['event'] == 'tasks_due'
		assert '1 today' in published[0]['title']
		assert '1 overdue' in published[0]['title']

	def test_silent_when_nothing_due(self, tmp_path):
		from core import scheduler
		from core.task_store import TaskStore

		store = TaskStore(tmp_path / 'tasks.db')
		store.create('Future task', due_date=(date.today() + timedelta(days=5)).isoformat())
		fake_bus = MagicMock()
		with patch('core.task_store.get_task_store', return_value=store), \
		     patch('core.notification_bus.get_notification_bus', return_value=fake_bus):
			scheduler._job_task_reminders()
		fake_bus.publish.assert_not_called()


class TestUsageWindow:
	def test_days_window_restricts_aggregates(self, tmp_path):
		from core.chat_store import ChatStore

		store = ChatStore(tmp_path / 'chat.db', tmp_path / 'atts')
		conn = store._connect()
		old_ts = time.time() - 20 * 86400
		with conn:
			conn.execute(
				"INSERT INTO ollama_usage_events (model, cloud, prompt_eval_count, eval_count, ts) VALUES (?,0,10,5,?)",
				('m-old', old_ts))
			conn.execute(
				"INSERT INTO ollama_usage_events (model, cloud, prompt_eval_count, eval_count, ts) VALUES (?,0,100,50,?)",
				('m-new', time.time()))
		all_stats = store.ollama_usage_stats()
		assert all_stats['events'] == 2
		week = store.ollama_usage_stats(days=7)
		assert week['events'] == 1
		assert week['prompt_tokens'] == 100
		assert [m['model'] for m in week['by_model']] == ['m-new']


class TestCrmUpdateById:
	def test_org_rename_updates_in_place_without_duplicating(self, tmp_path):
		from core.crm_store import CRMStore

		store = CRMStore(tmp_path / 'crm.db')
		cid = store.upsert_contact('Jane Mwangi', 'Director', 'Old Org', email='jane@old.example')
		updated = store.update_contact(cid, organization='New Org', email='jane@new.example')
		assert updated is not None
		assert updated['organization'] == 'New Org'
		assert updated['email'] == 'jane@new.example'
		# exactly one contact row for Jane — org rename must not duplicate
		assert len(store.search_contacts(query='Jane')) == 1
		assert store.update_contact('missing-id', organization='X') is None
		updated2 = store.update_contact(cid, tags=['vip', 'q1'])
		assert updated2['tags'] == ['vip', 'q1']


class TestKbUsageLog:
	def test_get_file_logs_and_counts(self, tmp_path):
		from core.company_profile import CompanyProfile

		(tmp_path / 'profile.md').write_text('# Acme\nDetailed profile content here.\n')
		profile = CompanyProfile(tmp_path)
		content = profile.get_file('profile.md')
		assert 'Acme' in content
		profile.get_file('profile.md')
		counts = profile.kb_usage_counts(days=7)
		assert counts.get('profile.md') == 2
		assert (tmp_path / '.kb_usage.jsonl').is_file()
		# log=False reads (settings-page stats, wizard diffs) must not inflate counts
		profile.get_file('profile.md', log=False)
		profile.get_file('profile.md', log=False)
		assert profile.kb_usage_counts(days=7).get('profile.md') == 2
