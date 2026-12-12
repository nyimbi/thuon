import hashlib
import json
from typing import Any

from core.capability_support import clamp, require_list, require_text
from core.settings_manager import get_settings


def _stable_ids(texts: list[str], metadata: list) -> list[str]:
	"""Content-addressed ids keep re-indexing idempotent."""
	ids = []
	for i, text in enumerate(texts):
		meta = metadata[i] if i < len(metadata) else {}
		payload = json.dumps({'text': text, 'metadata': meta}, sort_keys=True, default=str)
		ids.append(hashlib.sha1(payload.encode()).hexdigest())
	return ids


def _score(value) -> float:
	try:
		return float(value)
	except (TypeError, ValueError):
		return 0.0


class VectorSearchTool:

	def __init__(self, rag_engine=None):
		self.rag_engine = rag_engine

	def search(self, query: str, collection: str = 'default', max_results: int = 10) -> dict[str, Any]:
		try:
			require_text(query=query)
			collection = str(collection or 'default').strip() or 'default'
			max_results = int(clamp(max_results, 1, 100, default=10))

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

			try:
				import chromadb  # type: ignore[import]
			except ImportError:
				return {'status': 'error', 'error': 'Package chromadb not installed. Run: uv add chromadb'}

			settings = get_settings()
			persist_dir = settings.get_setting('tools.vector_search.persist_dir', '/tmp/thuon_vectors')
			client = chromadb.PersistentClient(path=persist_dir)
			col = client.get_or_create_collection(collection)

			raw = col.query(query_texts=[query], n_results=max_results)
			docs = raw.get('documents', [[]])[0]
			distances = raw.get('distances', [[]])[0]
			metadatas = raw.get('metadatas', [[]])[0]
			ids = raw.get('ids', [[]])[0]

			results = []
			for i, text in enumerate(docs):
				results.append({
					'text': text,
					# chroma returns L2 distance; invert so lower distance = higher score
					'score': 1.0 / (1.0 + _score(distances[i])) if i < len(distances) else 0.0,
					'metadata': metadatas[i] if i < len(metadatas) else {},
					'id': ids[i] if i < len(ids) else '',
				})
			return {'status': 'success', 'query': query, 'collection': collection, 'results': results, 'count': len(results)}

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
				docs = [{'text': t, **m} for t, m in zip(clean_texts, metas)]
				if not self.rag_engine.index_documents(collection, docs, text_key='text'):
					return {'status': 'error', 'error': 'Indexing failed - check the vector store connection'}
				return {'status': 'success', 'collection': collection, 'added': len(clean_texts), 'ids': ids, 'warnings': warnings}

			try:
				import chromadb  # type: ignore[import]
			except ImportError:
				return {'status': 'error', 'error': 'Package chromadb not installed. Run: uv add chromadb'}

			settings = get_settings()
			persist_dir = settings.get_setting('tools.vector_search.persist_dir', '/tmp/thuon_vectors')
			client = chromadb.PersistentClient(path=persist_dir)
			col = client.get_or_create_collection(collection)
			col.add(documents=clean_texts, ids=ids, metadatas=metas)

			return {'status': 'success', 'collection': collection, 'added': len(clean_texts), 'ids': ids, 'warnings': warnings}

		except Exception as e:
			return {'status': 'error', 'error': str(e)}
