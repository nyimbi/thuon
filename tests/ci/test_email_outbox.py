# tests/ci/test_email_outbox.py
"""Scheduled email (outbox): queue/cancel/flush semantics, retry cap;
SQLite + PG parity; scheduler registration."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _past(minutes=5):
	return (_dt.datetime.now(_dt.timezone.utc)
			- _dt.timedelta(minutes=minutes)).isoformat()


def _future(minutes=60):
	return (_dt.datetime.now(_dt.timezone.utc)
			+ _dt.timedelta(minutes=minutes)).isoformat()


def _exercise(store):
	from core.email_outbox import EmailOutboxStore

	assert isinstance(store, EmailOutboxStore)
	due = store.queue_email('a@example.com', 'Due now', 'body', _past())
	later = store.queue_email('b@example.com', 'Later', 'body', _future())
	assert due['status'] == 'queued' and due['attempts'] == 0
	sent_ids = []

	def ok_sender(row):
		sent_ids.append(row['id'])
		return {'status': 'success'}

	out = store.flush_due(ok_sender)
	assert out == {'sent': 1, 'failed': 0, 'retried': 0}
	assert sent_ids == [due['id']]
	done = store.list_queued(status='sent')
	assert len(done) == 1 and done[0]['sent_at']
	# Cancelled mail never flushes.
	cancelled = store.cancel(later['id'])
	assert cancelled['status'] == 'cancelled'
	out2 = store.flush_due(ok_sender)
	assert out2['sent'] == 0 and sent_ids == [due['id']]
	return store


class TestOutboxStore:
	def test_sqlite(self, tmp_path):
		import pytest

		from core.email_outbox import EmailOutboxStore

		store = _exercise(EmailOutboxStore(db_path=tmp_path / 'ob.db'))
		with pytest.raises(ValueError):
			store.queue_email('a@example.com', 's', 'b', 'not-a-date')
		with pytest.raises(ValueError):
			store.cancel('nope')
		with pytest.raises(ValueError):
			store.cancel(store.list_queued(status='sent')[0]['id'])

	def test_pg_parity(self, pg_uri):
		from core.email_outbox import EmailOutboxStore

		_exercise(EmailOutboxStore(pg_uri=pg_uri))

	def test_retry_then_failed(self, tmp_path):
		from core.email_outbox import EmailOutboxStore

		store = EmailOutboxStore(db_path=tmp_path / 'ob.db')
		store.queue_email('a@example.com', 'Flaky', 'body', _past())

		def boom(row):
			raise RuntimeError('smtp down')

		for expect in ('retried', 'retried', 'failed'):
			out = store.flush_due(boom)
			assert out[expect] == 1, out
		row = store.list_queued(status='failed')[0]
		assert row['attempts'] == 3 and 'smtp down' in row['last_error']
		# Parked: further flushes skip it.
		assert store.flush_due(boom) == {'sent': 0, 'failed': 0, 'retried': 0}


class TestEmailSenderScheduling:
	def test_schedule_list_cancel(self, tmp_path):
		from core.email_outbox import EmailOutboxStore
		from tools.email_sender import EmailSender

		sender = EmailSender(outbox_store=EmailOutboxStore(
			db_path=tmp_path / 'ob.db'))
		out = sender.schedule_send('a@example.com', 'Hi', 'body', _future())
		assert out['status'] == 'success' and out['queued'] is True
		bad = sender.schedule_send('not-an-email', 'Hi', 'body', _future())
		assert bad['status'] == 'error'
		bad2 = sender.schedule_send('a@example.com', 'Hi', 'body', 'soon-ish')
		assert bad2['status'] == 'error'
		lst = sender.list_scheduled()
		assert lst['count'] == 1
		done = sender.cancel_scheduled(out['email']['id'])
		assert done['status'] == 'success'
		assert sender.list_scheduled()['count'] == 0

	def test_scheduler_registration(self):
		from core import scheduler

		assert 'email_outbox_flush' in scheduler._BUILTIN_JOBS
		from core.settings_manager import get_settings

		specs = dict(scheduler._builtin_specs(get_settings()))
		assert specs.get('email_outbox_flush') == 'every:5m'
