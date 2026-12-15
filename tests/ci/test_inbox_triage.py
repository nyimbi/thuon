# tests/ci/test_inbox_triage.py
"""Inbox triage cap: scoring buckets, dedupe, drafts, lifecycle."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))

_MSGS = [
	{'id': 'm1', 'subject': 'URGENT: invoice overdue — action required',
	 'from': 'Accounts <billing@corp.example>', 'snippet': 'Please pay today.'},
	{'id': 'm2', 'subject': 'Lunch Friday?', 'from': 'Ama <ama@x.com>',
	 'snippet': 'Could you confirm the venue?'},
	{'id': 'm3', 'subject': 'Weekly deals: 50% off everything',
	 'from': 'Deals <deals@shop.example>',
	 'snippet': 'Sale ends soon. Unsubscribe anytime.'},
	{'id': 'm4', 'subject': 'Board pack ready', 'from': 'Boss <boss@corp.example>',
	 'snippet': 'Attached for your review.'},
]


def _cap(tmp_path, source=None):
	from capabilities.inbox_triage import InboxTriageCap
	from core.inbox_triage import InboxTriageStore

	return InboxTriageCap(
		store=InboxTriageStore(db_path=tmp_path / 'inbox.db'),
		mail_source=source or (lambda limit: list(_MSGS)))


class TestInboxTriageCap:
	def test_scoring_buckets_and_order(self, tmp_path):
		cap = _cap(tmp_path)
		out = cap.ingest_inbox(limit='10', vip_senders='boss@corp.example')
		assert out['added'] == 4
		items = cap.list_items(limit='10')['items']
		assert items[0]['msg_key'] == 'm1'  # urgent first
		assert items[0]['bucket'] == 'high'
		assert 'urgency language' in items[0]['reasons']
		by_key = {i['msg_key']: i for i in items}
		assert by_key['m3']['bucket'] == 'newsletter'
		assert by_key['m3']['score'] < by_key['m2']['score']
		assert by_key['m4']['score'] >= 35  # VIP boost lands it mid/high

	def test_dedupe_on_reingest(self, tmp_path):
		cap = _cap(tmp_path)
		cap.ingest_inbox()
		out = cap.ingest_inbox()
		assert out['added'] == 0 and out['skipped_duplicates'] == 4
		assert cap.stats()['total'] == 4

	def test_draft_replies(self, tmp_path):
		cap = _cap(tmp_path)
		cap.ingest_inbox()
		high = cap.list_items(bucket='high')['items'][0]
		draft = cap.draft_reply(item_id=high['id'])
		assert 'noted' in draft['draft'] and 'today' in draft['draft']
		news = cap.list_items(bucket='newsletter')['items'][0]
		assert cap.draft_reply(item_id=news['id'])['draft'] == ''
		assert cap.draft_reply(item_id='nope')['status'] == 'error'

	def test_lifecycle(self, tmp_path):
		cap = _cap(tmp_path)
		cap.ingest_inbox()
		item = cap.list_items(limit='1')['items'][0]
		assert cap.set_status(item_id=item['id'], status='done')['item'][
			'status'] == 'done'
		assert cap.list_items(status='new')['count'] == 3
		assert cap.set_status(item_id=item['id'],
							  status='pending')['status'] == 'error'

	def test_mail_source_failure(self, tmp_path):
		def boom(limit):
			raise RuntimeError('connector offline')

		cap = _cap(tmp_path, source=boom)
		assert cap.ingest_inbox()['status'] == 'error'
