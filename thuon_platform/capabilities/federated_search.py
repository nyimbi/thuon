# capabilities/federated_search.py
"""Federated search: one query across KB (hybrid) and the web,
merged by reciprocal rank with per-source provenance tags.
Design adapted from PersonalOS federated_search_service —
clean-room over Thuon's KB + DuckDuckGo substrate.
"""

from core.capability_support import clamp, require_text


class FederatedSearchCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def _web_hits(self, query: str, limit: int) -> list[dict]:
		engine = self.search_engine
		if engine is None:
			from core.search_engine import DuckDuckGoSearch

			engine = DuckDuckGoSearch()
		raw = engine.search(query, num_results=max(1, int(limit)))
		out: list[dict] = []
		for hit in (raw or []):
			if not isinstance(hit, dict):
				continue
			out.append({'source': 'web',
						'title': str(hit.get('title') or ''),
						'url': str(hit.get('href') or hit.get('url') or ''),
						'snippet': str(hit.get('body') or hit.get('snippet') or '')[:400]})
		return out

	def search(self, query: str = '', limit: str = '10', include_web: str = 'true') -> dict:
		"""Federated query: KB hybrid hits + web hits, RRF-merged with
		source tags (kb sources carry path + lines when available)."""
		require_text(query=query)
		lim = int(clamp(limit, 1, 50, default=10))
		merged: dict[str, dict] = {}
		errors: list[dict] = []

		def _add(rank: int, item: dict) -> None:
			key = item.get('url') or f"kb:{item.get('title')}|{item.get('snippet', '')[:80]}"
			entry = merged.setdefault(key, {**item, 'score': 0.0, 'sources': []})
			entry['score'] = round(float(entry.get('score') or 0) + 1.0 / (60 + rank + 1), 6)
			if item['source'] not in entry['sources']:
				entry['sources'].append(item['source'])

		try:
			from capabilities.kb_query import KbQueryCap

			hits = KbQueryCap().search(query=str(query), limit=lim, mode='hybrid')
			kb_error = hits.get('bm25_error') or hits.get('vector_error') or ''
			if kb_error:
				errors.append({'source': 'kb', 'error': str(kb_error)[:200]})
			for rank, r in enumerate(hits.get('results') or []):
				_add(rank, {'source': 'kb', 'title': str(r.get('source') or ''),
							'url': '', 'snippet': str(r.get('text') or '')[:400],
							'chunk_id': r.get('chunk_id')})
		except Exception as exc:
			errors.append({'source': 'kb', 'error': f'{type(exc).__name__}: {str(exc)[:200]}'})

		if str(include_web or 'true').strip().lower() in ('true', '1', 'yes'):
			try:
				for rank, hit in enumerate(self._web_hits(str(query), lim)):
					_add(rank, hit)
			except Exception as exc:
				errors.append({'source': 'web', 'error': f'{type(exc).__name__}: {str(exc)[:200]}'})

		results = sorted(merged.values(), key=lambda x: -float(x.get('score') or 0))[:lim]
		return {'status': 'success', 'query': str(query), 'count': len(results),
				'results': results, 'errors': errors}


CAPABILITIES: dict[str, dict] = {
	'federated_search': {
		'description': 'Federated search: one query across the KB (hybrid BM25+vector) and the web, RRF-merged with kb/web provenance tags.',
		'method': 'search',
		'params': [
			{'name': 'query', 'type': 'str', 'required': False, 'default': ''},
			{'name': 'limit', 'type': 'str', 'required': False, 'default': '10'},
			{'name': 'include_web', 'type': 'str', 'required': False, 'default': 'true'},
		],
		'deps': ['search_engine'],
		'module': 'capabilities.federated_search',
		'class': 'FederatedSearchCap',
		'category': 'data',
		'builder': True,
		'effects': 'read',
	},
}
