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

	def request(self, message: str = '', timeout_s: int = 0, on_timeout: str = 'reject') -> dict:
		"""Pause until a human approves/rejects at /api/approvals.

		timeout_s=0 waits indefinitely; on timeout the outcome follows
		on_timeout ('approve'|'reject')."""
		outcome = get_approval_store().request(
			message or 'Approval required to continue',
			timeout_s=float(clamp(timeout_s, 0, 7 * 86400, default=0)),
		)
		if outcome.get('timed_out'):
			outcome['approved'] = str(on_timeout or 'reject').lower() == 'approve'
			outcome['on_timeout'] = str(on_timeout or 'reject')
		return outcome
