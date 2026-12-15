# capabilities/inbox_triage.py
"""Inbox triage: priority scoring + draft replies over email.

Messages arrive via an injected mail source (default: the Google
Workspace connector's gmail_list, normalized) or manual add.
Scoring is deterministic (core/inbox_triage); drafts are stored
templates — sending stays with connectors caps.
"""

from core.capability_support import clamp, require_text
from core.inbox_triage import InboxTriageStore


def _default_mail_source(limit: int) -> list[dict]:
	from capabilities.connectors import GoogleWorkspaceCap

	out = GoogleWorkspaceCap().gmail_list(max_results=limit)
	if isinstance(out, dict):
		msgs = out.get('messages') or out.get('results') or []
	else:
		msgs = out or []
	return [m for m in msgs if isinstance(m, dict)]


class InboxTriageCap:
	def __init__(self, store: InboxTriageStore | None = None, mail_source=None):
		self._store = store or InboxTriageStore()
		self._mail_source = mail_source or _default_mail_source

	def ingest_inbox(self, limit: str = '20', vip_senders: str = '') -> dict:
		try:
			messages = self._mail_source(int(clamp(limit, 1, 100, default=20)))
		except Exception as exc:
			return {'status': 'error', 'error': f'mail source failed: {exc}'}
		vips = [v.strip() for v in str(vip_senders or '').split(',') if v.strip()]
		out = self._store.ingest(messages or [], vip_senders=vips)
		return {'status': 'success', **out}

	def add_message(self, subject: str = '', sender: str = '', snippet: str = '',
					message_id: str = '', vip_senders: str = '') -> dict:
		require_text(subject=subject)
		vips = [v.strip() for v in str(vip_senders or '').split(',') if v.strip()]
		out = self._store.ingest(
			[{'id': message_id, 'subject': subject, 'from': sender,
			  'snippet': snippet}], vip_senders=vips)
		items = self._store.items(status='new', limit=1)
		return {'status': 'success', **out,
				'item': items[0] if items and out['added'] else None}

	def list_items(self, bucket: str = '', status: str = 'new',
				   limit: str = '50') -> dict:
		items = self._store.items(
			bucket=bucket, status=status,
			limit=int(clamp(limit, 1, 10000, default=50)))
		return {'status': 'success', 'count': len(items), 'items': items}

	def draft_reply(self, item_id: str = '') -> dict:
		require_text(item_id=item_id)
		row = self._store.get_item(item_id)
		if row is None:
			return {'status': 'error', 'error': f'unknown item_id: {item_id}'}
		return {'status': 'success', 'item_id': item_id,
				'draft': row.get('draft') or '',
				'score': row.get('score'), 'bucket': row.get('bucket')}

	def set_status(self, item_id: str = '', status: str = '') -> dict:
		require_text(item_id=item_id, status=status)
		try:
			row = self._store.set_status(item_id, status)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'item': row}

	def stats(self) -> dict:
		return {'status': 'success', **self._store.stats()}


CAPABILITIES: dict[str, dict] = {
	'inbox_triage': {
		'description': 'Inbox triage: deterministic priority scoring (urgency, questions, VIP senders, newsletter markers, age) with buckets and stored reasons, template draft replies, and connector-mailbox ingestion.',
		'method': 'list_items',
		'params': [{'name': 'bucket', 'type': 'str', 'required': False, 'default': ''},
				   {'name': 'status', 'type': 'str', 'required': False, 'default': 'new'},
				   {'name': 'limit', 'type': 'str', 'required': False, 'default': '50'}],
		'deps': [],
		'module': 'capabilities.inbox_triage',
		'class': 'InboxTriageCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'ingest_inbox': 'write', 'add_message': 'write',
						   'set_status': 'write'},
	},
}
