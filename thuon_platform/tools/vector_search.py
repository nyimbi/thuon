import hashlib
import json
from typing import Any

from core.capability_support import clamp, require_list, require_text


def _stable_ids(texts: list[str], metadata: list) -> list[str]:
	"""Content-addressed ids keep re-indexing idempotent."""
	ids = []
	for i, text in enumerate(texts):
		meta = metadata[i] if i < len(metadata) else {}
		payload = json.dumps({'text': text, 'metadata': meta}, sort_keys=True, default=str)
		ids.append(hashlib.sha1(payload.encode()).hexdigest())
	return ids


def _persist_dir() -> str:
	"""Directory holding the local vector store (kept for compatibility;
	the store itself is core.vector_store's single SQLite file)."""
	from core.vector_store import db_path

	return str(db_path().parent)


def _score(value) -> float:
	try:
		return float(value)
	except (TypeError, ValueError):
		return 0.0


class VectorSearchTool:

	def __init__(self, rag_engine=None):
		self.rag_engine = rag_engine

	def search(self, query: str, collection: str = 'default', max_results: int = 10,
			   source_substring: str = '') -> dict[str, Any]:
		try:
			require_text(query=query)
			collection = str(collection or 'default').strip() or 'default'
			max_results = int(clamp(max_results, 1, 500, default=10))

			if self.rag_engine is not None:
				raw = self.rag_engine.query_vector_database(collection, query, top_k=max_results)
				results = []
				for item in (raw if isinstance(raw, list) else []):
					if not isinstance(item, dict):
						continue
					results.append({
						'text': item.get('text', item.get('content', '')),
						'score': _score(item.get('score', item.get('distance', 0.0))),
						'metadata': item.get('metadata', {}),
						'id': item.get('id', ''),
					})
				return {'status': 'success', 'query': query, 'collection': collection, 'results': results, 'count': len(results)}

			# Local store: SQLite+numpy (core.vector_store). Chroma's
			# PersistentClient was replaced (see vector_store docstring:
			# single-process segments, compaction risk, format churn);
			# Chroma now supplies only the ONNX embedding function.
			from core.vector_store import get_vector_store

			results = get_vector_store().search(str(query), top_k=max_results, collection=collection,
												source_substring=str(source_substring or ''))
			return {'status': 'success', 'query': query, 'collection': collection,
					'results': results, 'count': len(results)}

		except Exception as e:
			return {'status': 'error', 'error': str(e)}

	def add_documents(self, texts: list, metadata: list = [], collection: str = 'default') -> dict[str, Any]:
		try:
			require_list('texts', texts)
			clean_texts = [str(t).strip() for t in texts if str(t).strip()]
			if not clean_texts:
				return {'status': 'error', 'error': 'texts contains no non-empty strings'}
			collection = str(collection or 'default').strip() or 'default'
			metadata = metadata if isinstance(metadata, list) else []
			warnings: list[str] = []
			if metadata and len(metadata) != len(clean_texts):
				warnings.append(
					f'metadata has {len(metadata)} entries for {len(clean_texts)} texts; '
					f'missing entries default to {{}}'
				)
			metas = [
				(metadata[i] if i < len(metadata) and isinstance(metadata[i], dict) else {})
				for i in range(len(clean_texts))
			]
			ids = _stable_ids(clean_texts, metas)

			if self.rag_engine is not None:
				docs = [{'text': t, **m} for t, m in zip(clean_texts, metas, strict=True)]
				if not self.rag_engine.index_documents(collection, docs, text_key='text'):
					return {'status': 'error', 'error': 'Indexing failed - check the vector store connection'}
				return {'status': 'success', 'collection': collection, 'added': len(clean_texts), 'ids': ids, 'warnings': warnings}

			from core.vector_store import get_vector_store

			added = get_vector_store().add(clean_texts, metas, collection=collection)
			return {'status': 'success', 'collection': collection,
					'added': added.get('added', 0), 'skipped': added.get('skipped', 0),
					'ids': ids, 'warnings': warnings}

		except Exception as e:
			return {'status': 'error', 'error': str(e)}
