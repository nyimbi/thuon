# capabilities/review_evidence.py
"""Review evidence: performance-review packs from decision_log.

Manual evidence items plus bulk import from the decision log
(deduped by decision id); packs render deterministically and
only restate recorded items.
"""

from core.capability_support import clamp, require_text
from core.review_evidence import ReviewEvidenceStore


class ReviewEvidenceCap:
	def __init__(self, store: ReviewEvidenceStore | None = None,
				 decision_store=None):
		self._store = store or ReviewEvidenceStore()
		self._decision_store = decision_store

	def _decisions(self):
		if self._decision_store is not None:
			return self._decision_store
		from capabilities.decision_log import DecisionStore

		return DecisionStore()

	def add_item(self, period: str = '', title: str = '', category: str = 'other',
				 detail: str = '', date: str = '') -> dict:
		require_text(period=period, title=title)
		try:
			row = self._store.add_item(period, title, category=category,
									   detail=detail, evidence_date=date)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'item': row}

	def import_decisions(self, period: str = '', limit: str = '200') -> dict:
		require_text(period=period)
		try:
			decisions = self._decisions().list(
				status='all', limit=int(clamp(limit, 1, 10000, default=200)))
			out = self._store.import_decisions(str(period), decisions or [])
		except Exception as exc:
			return {'status': 'error', 'error': f'decision import failed: {exc}'}
		return {'status': 'success', **out}

	def list_items(self, period: str = '', limit: str = '200') -> dict:
		items = self._store.items(
			period, limit=int(clamp(limit, 1, 10000, default=200)))
		return {'status': 'success', 'count': len(items), 'items': items}

	def list_periods(self) -> dict:
		items = self._store.periods()
		return {'status': 'success', 'count': len(items), 'periods': items}

	def pack(self, period: str = '') -> dict:
		require_text(period=period)
		return {'status': 'success', **self._store.pack(str(period))}


CAPABILITIES: dict[str, dict] = {
	'review_evidence': {
		'description': 'Review evidence: performance-review packs by period — manual evidence items plus deduped imports from decision_log, grouped by category with a deterministic text rendering.',
		'method': 'list_periods',
		'params': [],
		'deps': [],
		'module': 'capabilities.review_evidence',
		'class': 'ReviewEvidenceCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_item': 'write', 'import_decisions': 'write'},
	},
}
