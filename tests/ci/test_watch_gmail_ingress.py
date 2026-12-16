# tests/ci/test_watch_gmail_ingress.py
"""Scoped email ingress for watches: gmail filter source, baseline safety."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path, mail_source):
	from capabilities.watch import WatchCap
	from core.watches import WatchStore

	return WatchCap(
		store=WatchStore(db_path=tmp_path / 'watches.db'),
		mail_source=mail_source)


class TestWatchGmailIngress:
	def test_create_validation(self, tmp_path):
		cap = _cap(tmp_path, mail_source=lambda q, n: [])
		assert cap.create_watch(name='G', mandate='m',
								source_kind='gmail')['status'] == 'error'
		assert cap.create_watch(name='G', mandate='m', source_kind='rss',
								gmail_query='x')['status'] == 'error'
		ok = cap.create_watch(name='G', mandate='m', source_kind='gmail',
							  gmail_query='from:billing')
		assert ok['status'] == 'success'
		assert ok['watch']['source_kind'] == 'gmail'

	def test_run_watch_diffs_mail_ids(self, tmp_path):
		batch = {'items': [{'id': 'a1', 'subject': 'Invoice due',
							'snippet': 'Pay by Friday'}]}

		def source(query, limit):
			assert query == 'from:billing'
			return list(batch['items'])

		cap = _cap(tmp_path, mail_source=source)
		cap.create_watch(name='Billing watch', mandate='invoices',
						 source_kind='gmail', gmail_query='from:billing')
		first = cap.run_watch(name='Billing watch')
		assert first['first_run'] is True and first['alert'] is False
		again = cap.run_watch(name='Billing watch')
		assert again['changed'] is False and again['alert'] is False
		batch['items'].append({'id': 'a2', 'subject': 'Payment reminder',
							   'snippet': 'Second notice'})
		third = cap.run_watch(name='Billing watch')
		assert third['changed'] is True and third['alert'] is True
		assert 'Second notice' in third['summary']

	def test_source_failure_preserves_baseline(self, tmp_path):
		state = {'fail': False}

		def flaky(query, limit):
			if state['fail']:
				raise RuntimeError('connector offline')
			return [{'id': 'a1', 'subject': 'Invoice', 'snippet': 'x'}]

		cap = _cap(tmp_path, mail_source=flaky)
		cap.create_watch(name='Billing watch', mandate='invoices',
						 source_kind='gmail', gmail_query='from:billing')
		cap.run_watch(name='Billing watch')
		before = cap._store.get_by_name('Billing watch')
		state['fail'] = True
		out = cap.run_watch(name='Billing watch')
		assert out['status'] == 'error'
		after = cap._store.get_by_name('Billing watch')
		assert after['last_hash'] == before['last_hash']
		assert after['last_run_at'] == before['last_run_at']

	def test_watch_checks_job_registered_and_due_selection(self):
		from core import scheduler
		from core.settings_manager import get_settings

		assert 'watch_checks' in scheduler._BUILTIN_JOBS
		specs = dict(scheduler._builtin_specs(get_settings()))
		assert specs['watch_checks'] == 'every:1h'
		now = 1_700_000_000.0
		watches = [
			{'name': 'never', 'cadence_minutes': 60, 'created_at': now - 7200},
			{'name': 'fresh', 'cadence_minutes': 60,
			 'last_run_at': now - 60, 'created_at': now - 7200},
			{'name': 'overdue', 'cadence_minutes': 60,
			 'last_run_at': now - 7200, 'created_at': now - 99000},
		]
		due = {w['name'] for w in scheduler._due_watches(watches, now)}
		assert due == {'never', 'overdue'}

	def test_kb_watch_unaffected(self, tmp_path):
		cap = _cap(tmp_path, mail_source=lambda q, n: [])
		row = cap.create_watch(name='KB watch', mandate='local news')
		assert row['watch']['source_kind'] == 'kb'
