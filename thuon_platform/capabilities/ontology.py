# capabilities/ontology.py
"""Ontology services over the KB: typed relations, conflict
detection, and knowledge packs (named entity sets).

The KB is the system of record; notebooks are analysis views over
selected sources. The ontology sits under the KB: build_ontology
extracts relations from all active chunks, entity_relations queries
them, conflicts surfaces same-subject contradictions for human
resolution (never auto-resolved), packs curate entity sets whose
mentions can be pulled as chunk bundles.
"""

import json

from core.capability_support import clamp, require_text
from core.ontology import OntologyStore


class OntologyCap:
	def __init__(self, store: OntologyStore | None = None, profile=None, entity_store=None):
		self._store = store or OntologyStore()
		self._profile = profile
		self._entity_store = entity_store

	def _get_profile(self):
		if self._profile is not None:
			return self._profile
		from core.company_profile import get_company_profile

		return get_company_profile()

	def _get_entity_store(self):
		if self._entity_store is not None:
			return self._entity_store
		from core.entities import EntityStore

		return EntityStore()

	def build_ontology(self, limit: str = '0') -> dict:
		"""Rebuild relations from active KB chunks."""
		chunks = self._get_profile().active_chunks()
		lim = int(clamp(limit, 0, 100000, default=0))
		if lim:
			chunks = chunks[:lim]
		out = self._store.rebuild(chunks)
		return {'status': 'success', 'chunks_scanned': len(chunks), **out}

	def entity_relations(self, name: str = '') -> dict:
		require_text(name=name)
		relations = self._store.relations_for(name)
		return {'status': 'success', 'entity': name, 'count': len(relations),
				'relations': relations}

	def conflicts(self) -> dict:
		items = self._store.conflicts()
		return {'status': 'success', 'count': len(items), 'conflicts': items}

	def certify_relation(self, subject: str = '', predicate: str = '', object: str = '',
						 certified: str = 'true') -> dict:
		"""Mark an extracted relation user-certified (trusted for
		context assembly) or clear the flag with certified=false."""
		require_text(subject=subject, predicate=predicate, object=object)
		updated = self._store.certify_relation(
			subject, predicate, object,
			certified=str(certified or '').strip().lower() in ('true', '1', 'yes'))
		return {'status': 'success', 'updated': updated}

	def define_term(self, term: str = '', definition: str = '', source: str = '') -> dict:
		"""Set the canonical definition for a term (upsert)."""
		require_text(term=term, definition=definition)
		from core.glossary import GlossaryStore

		row = GlossaryStore().define(term, definition, source)
		return {'status': 'success', 'term': row}

	def lookup_term(self, term: str = '') -> dict:
		require_text(term=term)
		from core.glossary import GlossaryStore

		row = GlossaryStore().lookup(term)
		return {'status': 'success', 'found': row is not None, 'term': row}

	def list_terms(self, limit: str = '100') -> dict:
		from core.glossary import GlossaryStore

		items = GlossaryStore().list_terms(limit=int(clamp(limit, 1, 1000, default=100)))
		return {'status': 'success', 'count': len(items), 'terms': items}

	def certified_relations(self, name: str = '') -> dict:
		require_text(name=name)
		items = self._store.certified_relations_for(name)
		return {'status': 'success', 'entity': name, 'count': len(items),
				'relations': items}

	def types(self) -> dict:
		"""Entity-type taxonomy counts + relation predicates in use."""
		entity_stats = self._get_entity_store().stats()
		return {'status': 'success', 'entity_types': entity_stats.get('by_type') or {},
				'predicates': self._store.predicates(),
				'relations': entity_stats.get('mentions')}

	def create_pack(self, name: str = '', entities: str = '', types: str = '') -> dict:
		require_text(name=name)
		names = [x.strip() for x in json.loads(entities) if x.strip()] \
			if str(entities or '').strip().startswith('[') else \
			[x.strip() for x in str(entities or '').split(',') if x.strip()]
		type_list = [x.strip() for x in str(types or '').split(',') if x.strip()]
		try:
			row = self._store.create_pack(name, entity_names=names, types=type_list)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'pack': row}

	def list_packs(self) -> dict:
		packs = self._store.list_packs()
		return {'status': 'success', 'count': len(packs), 'packs': packs}

	def pack_chunks(self, name: str = '') -> dict:
		"""Chunks mentioning any pack entity (by name or entity type)."""
		require_text(name=name)
		pack = self._store.get_pack(name)
		if not pack:
			return {'status': 'error', 'error': f'no such pack: {name}'}
		entity_store = self._get_entity_store()
		chunk_ids: dict[str, dict] = {}
		wanted_names = [str(x).lower() for x in (pack.get('entity_names') or [])]
		wanted_types = [str(x).lower() for x in (pack.get('types') or [])]
		for ent in entity_store.list_entities(limit=5000):
			if wanted_names and str(ent['name']).lower() not in wanted_names:
				continue
			if wanted_types and str(ent.get('type') or '').lower() not in wanted_types:
				continue
			detail = entity_store.get(str(ent['name']))
			for mention in (detail or {}).get('mentions') or []:
				chunk_ids[str(mention.get('chunk_id') or '')] = mention
		return {'status': 'success', 'pack': pack['name'],
				'chunk_ids': sorted(k for k in chunk_ids if k), 'count': len(chunk_ids)}

	def stats(self) -> dict:
		out = self._store.stats()
		return {'status': 'success', **out}


CAPABILITIES: dict[str, dict] = {
	'ontology': {
		'description': 'Ontology services over the KB: typed relation extraction (is-a, works-at, located-in, acquired, founded-by, ceo-of), conflict detection, and knowledge packs (named entity sets).',
		'method': 'types',
		'params': [],
		'deps': [],
		'module': 'capabilities.ontology',
		'class': 'OntologyCap',
		'category': 'data',
		'builder': True,
		'effects': 'read',
		'method_effects': {'build_ontology': 'write', 'create_pack': 'write',
						   'certify_relation': 'write', 'define_term': 'write'},
	},
}
