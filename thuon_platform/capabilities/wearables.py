# capabilities/wearables.py
"""Wearable events capability: list/clear stored micro-interactions and
the combined status the wrist endpoint answers with."""

from core.capability_support import clamp


class WearableEventsCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def list_events(self, limit: int = 20) -> dict:
		from core.wearables import get_wearable_store

		events = get_wearable_store().recent(limit=int(clamp(limit, 1, 200, default=20)))
		return {'status': 'success', 'events': events, 'count': len(events)}

	def clear(self) -> dict:
		from core.wearables import get_wearable_store

		removed = get_wearable_store().clear()
		return {'status': 'success', 'removed': removed}

	def status(self) -> dict:
		from core.approvals import get_approval_store
		from core.wearables import get_wearable_store

		store = get_wearable_store()
		try:
			pending = len(get_approval_store().pending())
		except Exception:
			pending = None
		return {'status': 'success', 'configured': True,
				'events_stored': store.count(), 'pending_approvals': pending}
