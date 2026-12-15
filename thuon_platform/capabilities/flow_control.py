# capabilities/flow_control.py
"""Flow-control nodes: webhook trigger placeholder + human approval.

The webhook trigger's payload is injected by the pipeline runner
(step `trigger: webhook` / capability `webhook_trigger`) from the
workflow inputs — normally populated by POST /api/webhooks/<pipeline>.
HumanApprovalCap blocks the run thread until a person decides via
/api/approvals (or times out per on_timeout).
"""

from core.approvals import get_approval_store
from core.capability_support import clamp


class WebhookTriggerCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def receive(self, secret: str = '', respond: str = 'result') -> dict:
		# In a pipeline the runner replaces this result with the actual
		# webhook payload merged over this shape. Direct calls (form/API)
		# just acknowledge and document the contract.
		return {
			'status': 'success', 'trigger': 'webhook',
			'respond': str(respond or 'result'),
			'note': 'Payload is injected by the runner from workflow inputs; '
					'in production it arrives via POST /api/webhooks/<pipeline>.',
		}


class HumanApprovalCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def request(self, message: str = '', timeout_s: int = 0, on_timeout: str = 'reject',
	            approvers: str = '', policy: str = 'single') -> dict:
		"""Pause until a human approves/rejects at /approvals.

		timeout_s=0 waits indefinitely; on timeout the outcome follows
		on_timeout ('approve'|'reject'). With approvers (JSON list or
		comma-separated names) + policy (sequential|parallel|
		first_response) this becomes a multi-approver request."""
		import json as _json

		names: list[str] = []
		raw = str(approvers or '').strip()
		if raw:
			try:
				parsed = _json.loads(raw)
				names = [str(x).strip() for x in parsed if str(x).strip()] if isinstance(parsed, list) else [raw]
			except Exception:
				names = [x.strip() for x in raw.split(',') if x.strip()]
		timeout = float(clamp(timeout_s, 0, 7 * 86400, default=0))
		store = get_approval_store()
		if not names:
			outcome = store.request(message or 'Approval required to continue',
			                        timeout_s=timeout, on_timeout=on_timeout)
			if outcome.get('timed_out'):
				outcome['approved'] = str(on_timeout or 'reject').lower() == 'approve'
				outcome['on_timeout'] = str(on_timeout or 'reject')
			return outcome
		items = [{'approver': n, 'message': (f'{message} ({n})' if message else f'Approval requested: {n}')} for n in names]
		return store.request_many(items, policy=str(policy or 'sequential').lower(),
		                          timeout_s=timeout, on_timeout=on_timeout)

class ChatTriggerCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def receive(self, message: str = '') -> dict:
		return {
			'status': 'success', 'trigger': 'chat',
			'note': 'Payload is injected by the runner from workflow inputs; '
			        'in production it arrives via POST /api/chat-triggers/<pipeline>.',
		}


class FormTriggerCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def receive(self, form_id: str = '') -> dict:
		return {
			'status': 'success', 'trigger': 'form',
			'note': 'Payload is injected by the runner from workflow inputs; '
			        'in production it arrives via the generated form at /api/forms/<pipeline>.',
		}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'webhook_trigger': {'description': 'Webhook trigger node: in a pipeline the runner injects the incoming payload '
	                '(workflow inputs, populated by POST /api/webhooks/<pipeline>) as this step '
	                'result. Params: secret (optional X-Thuon-Webhook-Secret header check), respond '
	                '(result|immediate).',
	 'method': 'receive',
	 'params': [{'name': 'secret',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Optional shared secret required in X-Thuon-Webhook-Secret header'},
	            {'name': 'respond',
	             'type': 'str',
	             'required': False,
	             'default': 'result',
	             'description': 'result = respond with run output; immediate = 202 ack, run in '
	                            'background'}],
	 'deps': [],
	 'module': 'capabilities.flow_control',
	 'class': 'WebhookTriggerCap',
	 'category': 'dev',
	 'builder': True,
	 'effects': 'write'},
	'human_approval': {'description': 'Human-in-the-loop approval node: pauses the flow until a person approves/rejects '
	                'at /api/approvals (timeout_s=0 waits indefinitely; on_timeout decides after a '
	                'timeout).',
	 'method': 'request',
	 'params': [{'name': 'message',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Shown to the approver'},
	            {'name': 'timeout_s',
	             'type': 'int',
	             'required': False,
	             'default': 0,
	             'description': 'Seconds to wait (0 = indefinitely, max 7 days)'},
	            {'name': 'on_timeout',
	             'type': 'str',
	             'required': False,
	             'default': 'reject',
	             'description': 'reject|approve'},
	            {'name': 'approvers',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Comma-separated approver names for multi-approval'},
	            {'name': 'policy',
	             'type': 'str',
	             'required': False,
	             'default': 'single',
	             'description': 'single|sequential|parallel|first_response'}],
	 'deps': [],
	 'module': 'capabilities.flow_control',
	 'class': 'HumanApprovalCap',
	 'category': 'dev',
	 'builder': True,
	 'effects': 'write'},
	'chat_trigger': {'description': 'Chat trigger node: payload injected by the runner from workflow inputs; in '
	                'production POST /api/chat-triggers/<pipeline> with {message} starts the flow.',
	 'method': 'receive',
	 'params': [{'name': 'message',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Seed message (usually overridden by the POST body)'}],
	 'deps': [],
	 'module': 'capabilities.flow_control',
	 'class': 'ChatTriggerCap',
	 'category': 'dev',
	 'builder': True,
	 'effects': 'write'},
	'form_trigger': {'description': 'Form trigger node: payload injected by the runner from workflow inputs; a '
	                'generated form at /api/forms/<pipeline> collects {input.*} fields and submits '
	                'them.',
	 'method': 'receive',
	 'params': [{'name': 'form_id',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Optional form identifier label'}],
	 'deps': [],
	 'module': 'capabilities.flow_control',
	 'class': 'FormTriggerCap',
	 'category': 'dev',
	 'builder': True,
	 'effects': 'write'},
}
