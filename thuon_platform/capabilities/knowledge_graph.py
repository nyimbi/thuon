# capabilities/knowledge_graph.py
"""Knowledge graph over the KB: entity extraction, mentions,
co-occurrence relatedness, and cross-source duplicate groups.
Design adapted from PersonalOS knowledge/entity services —
deterministic subset (no ontology service, no LLM NER).
"""

from collections import defaultdict

from core.capability_support import clamp, require_text
from core.entities import EntityStore


class KnowledgeGraphCap:
	def __init__(self, store: EntityStore | None = None, profile=None, events_store=None):
		self._store = store or EntityStore()
		self._profile = profile
		self._events_store = events_store

	def _get_events_store(self):
		if self._events_store is not None:
			return self._events_store
		from core.events import EventsStore

		return EventsStore()

	def _get_profile(self):
		if self._profile is not None:
			return self._profile
		from core.company_profile import get_company_profile

		return get_company_profile()

	def build_graph(self, limit: str = '0') -> dict:
		"""(Re)build entities+mentions from active KB chunks."""
		chunks = self._get_profile().active_chunks()
		lim = int(clamp(limit, 0, 100000, default=0))
		if lim:
			chunks = chunks[:lim]
		out = self._store.rebuild(chunks)
		return {'status': 'success', 'chunks_scanned': len(chunks), **out}

	def entity(self, name: str = '') -> dict:
		require_text(name=name)
		row = self._store.get(name)
		if row is None:
			return {'status': 'error', 'error': f'unknown entity: {name} (run build_graph first)'}
		return {'status': 'success', 'entity': row}

	def related(self, name: str = '') -> dict:
		require_text(name=name)
		items = self._store.related(name)
		return {'status': 'success', 'entity': name, 'related': items, 'count': len(items)}

	def list_entities(self, type: str = '', limit: str = '100') -> dict:
		lim = int(clamp(limit, 1, 500, default=100))
		items = self._store.list_entities(type_=type, limit=lim)
		return {'status': 'success', 'count': len(items), 'entities': items}

	def duplicate_groups(self) -> dict:
		"""Exact-duplicate chunk texts living under multiple sources."""
		groups: dict[str, list[str]] = defaultdict(list)
		for c in self._get_profile().active_chunks():
			sha = str(c.get('text_sha') or '')
			if sha:
				groups[sha].append(str(c.get('source') or ''))
		dupes = [{'text_sha': sha, 'sources': sorted(set(srcs)), 'copies': len(srcs)}
				 for sha, srcs in sorted(groups.items()) if len(set(srcs)) > 1]
		return {'status': 'success', 'count': len(dupes), 'groups': dupes}

	def stats(self) -> dict:
		out = self._store.stats()
		return {'status': 'success', **out}

	def suggested_merges(self, limit: str = '20') -> dict:
		"""Deterministic merge candidates (shared contact details,
		normalized-name collisions, name similarity), ranked."""
		lim = int(clamp(limit, 1, 100, default=20))
		items = self._store.suggested_merges(limit=lim)
		return {'status': 'success', 'count': len(items), 'suggestions': items}

	def build_events(self, limit: str = '0') -> dict:
		"""(Re)extract events (invoices/payments/deadlines) from active chunks."""
		chunks = self._get_profile().active_chunks()
		lim = int(clamp(limit, 0, 100000, default=0))
		if lim:
			chunks = chunks[:lim]
		out = self._get_events_store().rebuild(chunks)
		return {'status': 'success', 'chunks_scanned': len(chunks), **out}

	def events(self, type: str = '', limit: str = '100') -> dict:
		lim = int(clamp(limit, 1, 1000, default=100))
		items = self._get_events_store().list_events(event_type=type, limit=lim)
		return {'status': 'success', 'count': len(items), 'events': items}

	def invoice_links(self) -> dict:
		"""Match extracted invoice events to finance_ledger transactions
		(amount + date window + counterparty). Builds events if empty."""
		from core.events import link_invoices
		from core.finance_ledger import FinanceLedgerStore

		store = self._get_events_store()
		events = store.list_events(limit=10000)
		if not events:
			self.build_events(limit='0')
			events = store.list_events(limit=10000)
		txs = FinanceLedgerStore().list_transactions(limit=1000)
		out = link_invoices(events, txs)
		return {'status': 'success', **out}

	def merge_entity(self, canonical: str = '', alias: str = '',
					 reason: str = 'manual merge') -> dict:
		"""Merge *alias* entity into *canonical* (alias recorded,
		mentions repointed, counts recomputed)."""
		require_text(canonical=canonical, alias=alias)
		try:
			row = self._store.merge_entity(canonical, alias, reason=reason)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'entity': row}


CAPABILITIES: dict[str, dict] = {
	'knowledge_graph': {
		'description': 'Knowledge graph over the KB: deterministic entity extraction (names, acronyms, contacts, sources), mentions per chunk, co-occurrence relatedness, cross-source duplicate groups, and entity resolution (suggested merges + alias-aware merges).',
		'method': 'stats',
		'params': [],
		'deps': [],
		'module': 'capabilities.knowledge_graph',
		'class': 'KnowledgeGraphCap',
		'category': 'data',
		'builder': True,
		'effects': 'read',
		'method_effects': {'build_graph': 'write', 'merge_entity': 'write',
						   'build_events': 'write'},
	},
}
