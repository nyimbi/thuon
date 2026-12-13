# core/approvals.py
"""Pending human approvals for pipelines (Wait/human-in-the-loop).

A pipeline step (HumanApprovalCap.request) registers an approval and
blocks its worker thread until a person decides via
POST /api/approvals/<id>/decision (or the request times out). Pending
approvals are listed at GET /api/approvals and pinged onto the
notification bus so the operator sees them in the UI tray.
"""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field


@dataclass
class Approval:
	id: str
	message: str
	created_at: float
	decision: bool | None = None  # None=pending, True=approved, False=rejected
	decided_at: float | None = None
	_event: threading.Event = field(default_factory=threading.Event, repr=False)


class ApprovalStore:
	def __init__(self):
		self._lock = threading.Lock()
		self._pending: dict[str, Approval] = {}
		self._decided: dict[str, Approval] = {}

	def request(self, message: str, timeout_s: float = 0) -> dict:
		approval = Approval(
			id='appr-' + uuid.uuid4().hex[:12],
			message=str(message or 'Approval required'),
			created_at=time.time(),
		)
		with self._lock:
			self._pending[approval.id] = approval
		try:
			from core.notification_bus import get_notification_bus

			get_notification_bus().publish(
				'approval_requested', approval.message,
				body=f'Approval {approval.id} — decide at /api/approvals',
				url='/connectors',
			)
		except Exception:
			pass  # notifications are best-effort; the wait still works
		timeout = float(timeout_s or 0)
		if timeout > 7 * 86400:
			timeout = 7 * 86400
		finished = approval._event.wait(timeout=timeout if timeout > 0 else None)
		with self._lock:
			self._pending.pop(approval.id, None)
			self._decided[approval.id] = approval
		return {
			'status': 'success',
			'approval_id': approval.id,
			'message': approval.message,
			'approved': bool(approval.decision) if finished else None,
			'timed_out': not finished,
			'waited_s': round(time.time() - approval.created_at, 3),
		}

	def decide(self, approval_id: str, approve: bool) -> bool:
		with self._lock:
			approval = self._pending.get(str(approval_id or ''))
		if approval is None:
			return False
		approval.decision = bool(approve)
		approval.decided_at = time.time()
		approval._event.set()
		return True

	def pending(self) -> list[dict]:
		now = time.time()
		with self._lock:
			items = list(self._pending.values())
		return [
			{'id': a.id, 'message': a.message, 'created_at': a.created_at,
			 'age_s': round(now - a.created_at, 1)}
			for a in items
		]


def get_approval_store() -> ApprovalStore:
	store = getattr(get_approval_store, '_instance', None)
	if store is None:
		store = ApprovalStore()
		get_approval_store._instance = store  # type: ignore[attr-defined]
	return store
