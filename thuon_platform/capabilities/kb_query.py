# capabilities/kb_query.py
"""Knowledge-base query: BM25 + vector fusion with source filters,
explicit ordering (relevance/source/newest/oldest), pagination, and
document-level listing/stats over the company KB chunk store.
"""

import re

from core.capability_support import clamp, require_text

_ORDERS = ('relevance', 'source', 'newest', 'oldest')


def _source_mtime(profile, source: str) -> float:
	"""Best-effort mtime for a chunk source (filename or imports/... path)."""
	candidates = [profile.profile_dir / str(source), profile.profile_dir / 'imports' / str(source)]
	for cand in candidates:
		try:
			return cand.stat().st_mtime
		except OSError:
			continue
	return 0.0


def _fuse(bm25_hits: list[dict], vector_hits: list[dict]) -> list[dict]:
	import hashlib as _hl

	fused: dict[str, dict] = {}

	def identity(hit: dict, text: str, source: str) -> str:
		# Chunk identity first (stable across legs); fall back to a
		# full-text hash — never a prefix key, which collides distinct
		# chunks that share a 120-char opening.
		cid = str(hit.get('chunk_id') or '')
		if cid:
			return f'chunk:{cid}'
		meta = hit.get('metadata') if isinstance(hit.get('metadata'), dict) else {}
		cid = str(meta.get('chunk_id') or '')
		if cid:
			return f'chunk:{cid}'
		normalized = ' '.join(str(text or '').lower().split())
		return 'text:' + _hl.sha1(f'{source}|{normalized}'.encode()).hexdigest()

	for rank, hit in enumerate(bm25_hits):
		text = str(hit.get('text') or '')
		k = identity(hit, text, str(hit.get('source') or ''))
		entry = fused.setdefault(k, {'text': text, 'source': str(hit.get('source') or ''), 'score': 0.0, 'sources': [],
									 'chunk_id': hit.get('chunk_id') or hit.get('id'),
									 'text_sha': hit.get('text_sha'),
									 'start_line': hit.get('start_line'), 'end_line': hit.get('end_line')})
		entry['score'] += 1.0 / (60 + rank + 1)
		if 'bm25' not in entry['sources']:
			entry['sources'].append('bm25')
	for rank, hit in enumerate(vector_hits):
		if not isinstance(hit, dict):
			continue
		text = str(hit.get('text') or hit.get('content') or '')
		meta = hit.get('metadata') if isinstance(hit.get('metadata'), dict) else {}
		source = str(meta.get('source') or hit.get('id') or 'vector')
		k = identity(hit, text, source)
		prev = fused.get(k)
		prev_score = float(prev.get('score') or 0.0) if prev else 0.0
		prev_sources = [str(s) for s in (prev.get('sources') or [])] if prev else []
		if 'vector' not in prev_sources:
			prev_sources.append('vector')
		entry = dict(prev) if prev else {'text': text, 'source': source,
											   'chunk_id': hit.get('chunk_id') or meta.get('chunk_id'),
											   'text_sha': hit.get('text_sha')}
		entry['score'] = prev_score + 1.0 / (60 + rank + 1)
		entry['sources'] = prev_sources
		fused[k] = entry
	return list(fused.values())


class KbQueryCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def _profile(self):
		from core.company_profile import get_company_profile

		return get_company_profile()

	def search(self, query: str = '', source: str = '', order: str = 'relevance',
			   mode: str = 'hybrid', limit: int = 20, offset: int = 0) -> dict:
		"""Search KB chunks. mode: hybrid|bm25|vector. source: substring
		filter on chunk source path. order: relevance|source|newest|oldest."""
		require_text(query=query)
		lim = int(clamp(limit, 1, 200, default=20))
		off = max(0, int(offset or 0))
		order_key = str(order or 'relevance').strip().lower()
		if order_key not in _ORDERS:
			order_key = 'relevance'
		mode_key = str(mode or 'hybrid').strip().lower()
		if mode_key not in ('hybrid', 'bm25', 'vector'):
			mode_key = 'hybrid'
		needle = str(source or '').strip().lower()

		profile = self._profile()
		bm25_hits: list[dict] = []
		bm25_error = ''
		if mode_key in ('hybrid', 'bm25'):
			try:
				# With a source filter, request the full ranked pool:
				# BM25 already sorts every positive score, so a capped
				# pre-filter window is exactly how small collections
				# starved. The needle filter below then slices fairly.
				pool = 100_000 if needle else min(500, lim * 5 + 50)
				bm25_hits = profile.search(str(query), top_k=pool)
			except Exception as exc:
				bm25_error = str(exc)
			# Content-term floor: stopword-only BM25 matches are noise, not
			# relevance (keeps off-topic queries honestly empty downstream).
			_stop = {'how', 'do', 'does', 'the', 'and', 'what', 'why', 'when', 'where', 'with', 'from', 'that', 'this',
					 'time', 'times', 'way', 'ways', 'about', 'into', 'your', 'you', 'are', 'can', 'all', 'any'}
			_terms = {t for t in re.findall(r'[a-z0-9]+', str(query).lower()) if len(t) > 2 and t not in _stop}
			if not _terms:
				# Stopword-only query: BM25 hits carry no content signal;
				# returning them would ground answers on noise.
				bm25_hits = []
			elif bm25_hits:
				need = min(2, len(_terms))
				kept = []
				for h in bm25_hits:
					text_low = str(h.get('text') or '').lower()
					if sum(1 for t in _terms if t in text_low) >= need:
						kept.append(h)
				bm25_hits = kept
		vector_hits: list[dict] = []
		vector_error = ''
		if mode_key in ('hybrid', 'vector'):
			try:
				from tools.vector_search import VectorSearchTool

				# Filtered searches push the source predicate into SQL
				# (vec0 source IN (...)); unfiltered keeps the cap.
				_tool = VectorSearchTool()
				try:
					raw = _tool.search(str(query), collection='default',
									   max_results=min(500, lim * 5 + 50),
									   source_substring=needle)
				except TypeError:
					raw = _tool.search(str(query), collection='default',
									   max_results=min(500, lim * 5 + 50))
				if isinstance(raw, dict) and raw.get('status') == 'success':
					vector_hits = raw.get('results') or []
				elif isinstance(raw, dict):
					vector_error = str(raw.get('error') or 'vector search failed')
			except Exception as exc:
				vector_error = str(exc)
		# Relevance gate: vec0 always returns nearest neighbours, even for
		# off-topic queries. Drop sub-threshold cosine hits so grounded
		# consumers (notebook.chat) can honestly report "no sources".
		if vector_hits:
			from core.vector_store import min_score as _min_score

			threshold = _min_score()
			vector_hits = [h for h in vector_hits if float(h.get('score') or 0.0) >= threshold]

		def _source_of(hit: dict) -> str:
			meta = hit.get('metadata') if isinstance(hit.get('metadata'), dict) else {}
			return str(hit.get('source') or meta.get('source') or '')

		if needle:
			bm25_hits = [h for h in bm25_hits if needle in _source_of(h).lower()]
			vector_hits = [h for h in vector_hits if needle in _source_of(h).lower()]

		if mode_key == 'hybrid':
			results = _fuse(bm25_hits, vector_hits)
		elif mode_key == 'bm25':
			results = [{'text': str(h.get('text') or ''), 'source': _source_of(h),
						'score': 1.0 / (60 + rank + 1), 'sources': ['bm25'],
						'chunk_id': h.get('chunk_id') or h.get('id'), 'text_sha': h.get('text_sha'),
						'start_line': h.get('start_line'), 'end_line': h.get('end_line')}
					   for rank, h in enumerate(bm25_hits)]
		else:
			results = [{'text': str(h.get('text') or h.get('content') or ''), 'source': _source_of(h),
						'score': float(h.get('score') or 0.0), 'sources': ['vector'],
						'chunk_id': h.get('chunk_id') or (h.get('metadata') or {}).get('chunk_id'),
						'text_sha': h.get('text_sha')}
					   for h in vector_hits]

		rerank_applied = False
		rerank_error = ''
		rerank_ms = 0.0
		rerank_candidates = 0
		if order_key == 'relevance' and len(results) > 1:
			from core.rerank import enabled as _rerank_enabled

			if _rerank_enabled():
				# Cap cross-encoder work to the top-50 fused candidates
				# (the rest keep fusion order after them); time it so the
				# latency trigger is measurable from the response itself.
				import time as _time

				from core.rerank import rerank_results

				by_score = sorted(results, key=lambda r: -float(r.get('score') or 0.0))
				head, tail = by_score[:50], by_score[50:]
				rerank_candidates = len(head)
				_t0 = _time.time()
				ranked_head, rerank_error = rerank_results(str(query), head)
				rerank_ms = round((_time.time() - _t0) * 1000, 1)
				if not rerank_error:
					results = ranked_head + tail
					rerank_applied = True
		if rerank_applied:
			pass  # cross-encoder order is the relevance order
		elif order_key == 'source':
			results.sort(key=lambda r: (str(r.get('source') or '').lower(), -float(r.get('score') or 0)))
		elif order_key in ('newest', 'oldest'):
			results.sort(key=lambda r: _source_mtime(profile, str(r.get('source') or '')),
						 reverse=(order_key == 'newest'))
		else:
			results.sort(key=lambda r: -float(r.get('score') or 0.0))

		total = len(results)
		page = results[off:off + lim]
		for r in page:
			_raw_score = r.get('score')
			r['score'] = round(float(_raw_score), 4) if isinstance(_raw_score, (int, float)) else 0.0
		return {'status': 'success', 'query': str(query), 'mode': mode_key, 'order': order_key,
				'source_filter': needle or None, 'results': page, 'count': len(page),
				'total': total, 'limit': lim, 'offset': off, 'reranked': rerank_applied,
				'rerank_ms': rerank_ms, 'rerank_candidates': rerank_candidates,
				'bm25_error': bm25_error, 'vector_error': vector_error, 'rerank_error': rerank_error}

	def documents(self, order: str = 'newest', limit: int = 50, offset: int = 0) -> dict:
		"""List KB documents (chunk sources) with counts/sizes/mtimes."""
		lim = int(clamp(limit, 1, 500, default=50))
		off = max(0, int(offset or 0))
		profile = self._profile()
		by_source: dict[str, dict] = {}
		for chunk in profile.all_chunks():
			src = str(chunk.get('source') or 'unknown')
			entry = by_source.setdefault(src, {'source': src, 'chunks': 0, 'chars': 0})
			entry['chunks'] += 1
			entry['chars'] += len(str(chunk.get('text') or ''))
		docs = []
		for entry in by_source.values():
			mtime = _source_mtime(profile, entry['source'])
			entry = {**entry, 'updated': _iso(mtime), 'mtime': mtime}
			docs.append(entry)
		key = str(order or 'newest').strip().lower()
		if key == 'name':
			docs.sort(key=lambda d: d['source'].lower())
		elif key == 'chunks_desc':
			docs.sort(key=lambda d: -d['chunks'])
		elif key == 'oldest':
			docs.sort(key=lambda d: d['mtime'])
		else:
			docs.sort(key=lambda d: -d['mtime'])
		total = len(docs)
		return {'status': 'success', 'documents': docs[off:off + lim], 'count': min(lim, max(0, total - off)),
				'total': total, 'limit': lim, 'offset': off}

	def stats(self) -> dict:
		profile = self._profile()
		chunks = profile.all_chunks()
		by_area: dict[str, int] = {}
		for c in chunks:
			src = str(c.get('source') or '')
			area = ('bookmarks' if '/bookmarks/' in src or src.startswith('bookmarks/') else
					'imports' if '/imports/' in src or src.startswith('imports/') else 'company')
			by_area[area] = by_area.get(area, 0) + 1
		from core.vector_store import get_vector_store

		try:
			vectors = get_vector_store().count()
		except Exception:
			vectors = None
		return {'status': 'success', 'chunks': len(chunks), 'documents': len({str(c.get('source')) for c in chunks}),
				'by_area': by_area, 'vectors_indexed': vectors,
				'kb_dir': str(profile.profile_dir), 'store_path': profile.kb_store_path}

	def status(self) -> dict:
		try:
			return {'status': 'success', 'configured': True, **{k: v for k, v in self.stats().items() if k != 'status'}}
		except Exception as exc:
			return {'status': 'success', 'configured': False, 'error': str(exc)[:200]}


def _iso(mtime: float) -> str:
	if not mtime:
		return ''
	from datetime import datetime, timezone

	return datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat()


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'kb_query': {'description': 'Query the knowledge base properly: BM25+vector hybrid (or single-leg) search with '
	                'source-substring filters, relevance/source/newest/oldest ordering, pagination; '
	                'document listing and KB stats.',
	 'method': 'search',
	 'params': [{'name': 'query',
	             'type': 'str',
	             'required': True,
	             'default': '',
	             'description': 'Search query'},
	            {'name': 'source',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Only chunks whose source path contains this substring (e.g. '
	                            'bookmarks/, imports/icloud-notes)'},
	            {'name': 'order',
	             'type': 'str',
	             'required': False,
	             'default': 'relevance',
	             'description': 'relevance | source | newest | oldest'},
	            {'name': 'mode',
	             'type': 'str',
	             'required': False,
	             'default': 'hybrid',
	             'description': 'hybrid | bm25 | vector'},
	            {'name': 'limit',
	             'type': 'int',
	             'required': False,
	             'default': 20,
	             'description': 'Results per page (1-200)'},
	            {'name': 'offset',
	             'type': 'int',
	             'required': False,
	             'default': 0,
	             'description': 'Pagination offset'}],
	 'deps': [],
	 'module': 'capabilities.kb_query',
	 'class': 'KbQueryCap',
	 'category': 'research',
	 'builder': True,
	 'effects': 'read'},
}
