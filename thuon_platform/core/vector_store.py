# core/vector_store.py
"""Local vector store: SQLite + numpy brute-force cosine search.

Why not Chroma PersistentClient: single-process segment locks,
compaction corruption risk, storage-format churn across versions, and
stop-the-world backups — poor fits for a personal local-first app whose
other stores (approvals, wearables, chat) are single SQLite files.
Here durability = one transactions-safe file you can copy; indexing is
sha-addressed and incremental (re-indexing never re-embeds unchanged
chunks); deletion syncs against the source set on full passes.

Scale honesty: search streams embeddings in batches (bounded RAM) and
scores with a matvec — fine to a few hundred thousand chunks (~0.2s at
200k on SSD). Beyond ~1M vectors, swap this module's internals for
sqlite-vec/LanceDB behind the same VectorSearchTool interface.

Embeddings: Chroma's bundled ONNX MiniLM (384-dim, cached under
~/.cache/chroma after first download) — reused as an embedder only,
not as a store. Injectable for tests.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
from pathlib import Path

_LOCK = threading.Lock()
_embedder = None
_embedder_lock = threading.Lock()


def db_path() -> Path:
	override = os.environ.get('THUON_VECTOR_DB', '')
	if override:
		return Path(override)
	from core.bundle import writable_data_dir

	return writable_data_dir() / 'vectors.sqlite3'


def _get_embedder():
	global _embedder
	if _embedder is None:
		with _embedder_lock:
			if _embedder is None:
				from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

				_embedder = DefaultEmbeddingFunction()
	return _embedder


def embed(texts: list[str]) -> list[list[float]]:
	fn = _get_embedder()
	out = fn(list(texts))
	return [[float(v) for v in row] for row in out]


def _sha(text: str, metadata: dict) -> str:
	payload = json.dumps({'text': text, 'metadata': metadata}, sort_keys=True, default=str)
	return hashlib.sha1(payload.encode()).hexdigest()


class VectorStore:
	"""One SQLite file; tables keyed by content sha."""

	def __init__(self, path: Path | None = None, embedder=None):
		self.path = Path(path) if path else db_path()
		self.path.parent.mkdir(parents=True, exist_ok=True)
		self._embedder = embedder  # callable(texts)->vectors, for tests
		self._connect().executescript(
			"""
			CREATE TABLE IF NOT EXISTS vectors (
				sha TEXT PRIMARY KEY, collection TEXT NOT NULL DEFAULT 'default',
				source TEXT NOT NULL DEFAULT '', text TEXT NOT NULL,
				dim INTEGER NOT NULL, embedding BLOB NOT NULL,
				created_at REAL NOT NULL DEFAULT 0
			);
			CREATE INDEX IF NOT EXISTS idx_vectors_collection ON vectors(collection);
			"""
		)

	def _connect(self) -> sqlite3.Connection:
		return sqlite3.connect(str(self.path), check_same_thread=False)

	def _embed(self, texts: list[str]) -> list[list[float]]:
		if self._embedder is not None:
			return [[float(v) for v in row] for row in self._embedder(list(texts))]
		return embed(texts)

	def add(self, texts: list[str], metadatas: list[dict] | None = None,
			collection: str = 'default') -> dict:
		"""Insert only rows whose content sha is new (no re-embedding)."""
		import time as _time

		metas = metadatas if isinstance(metadatas, list) else []
		items = []
		for i, text in enumerate(texts):
			clean = str(text or '')
			if not clean.strip():
				continue
			meta = metas[i] if i < len(metas) and isinstance(metas[i], dict) else {}
			items.append((_sha(clean, meta), str(meta.get('source') or ''), clean, meta))
		if not items:
			return {'added': 0, 'skipped': 0}
		with _LOCK, self._connect() as conn:
			existing = {r[0] for r in conn.execute('SELECT sha FROM vectors WHERE collection = ?', (collection,))}
			fresh = [it for it in items if it[0] not in existing]
			skipped = len(items) - len(fresh)
			if fresh:
				vectors = self._embed([it[2] for it in fresh])
				now = _time.time()
				conn.executemany(
					'INSERT OR REPLACE INTO vectors (sha, collection, source, text, dim, embedding, created_at) '
					'VALUES (?, ?, ?, ?, ?, ?, ?)',
					[(sha, collection, source, text, len(vec),
					  _pack(vec), now) for (sha, source, text, _meta), vec in zip(fresh, vectors, strict=False)])
		return {'added': len(fresh), 'skipped': skipped}

	def search(self, query_text: str, top_k: int = 10, collection: str = 'default') -> list[dict]:
		import heapq

		import numpy as np

		q = np.array(self._embed([str(query_text)])[0], dtype=np.float32)
		q_norm = float(np.linalg.norm(q)) or 1.0
		top: list[tuple[float, str, str, str]] = []  # (score, sha, source, text)
		with self._connect() as conn:
			cursor = conn.execute(
				'SELECT sha, source, text, dim, embedding FROM vectors WHERE collection = ?', (collection,))
			batch: list[tuple] = []

			def _score_batch(rows: list[tuple]) -> None:
				if not rows:
					return
				mat = np.vstack([_unpack(r[4], r[3]) for r in rows]).astype(np.float32)
				norms = np.linalg.norm(mat, axis=1)
				norms[norms == 0] = 1.0
				scores = (mat @ q) / (norms * q_norm)
				for row, score in zip(rows, scores, strict=False):
					entry = (float(score), row[0], row[1], row[2])
					if len(top) < top_k:
						heapq.heappush(top, entry)
					elif entry > top[0]:
						heapq.heapreplace(top, entry)

			for row in cursor:
				batch.append(row)
				if len(batch) >= 4096:
					_score_batch(batch)
					batch = []
			_score_batch(batch)
		top.sort(key=lambda e: -e[0])
		return [{'text': text, 'score': score, 'metadata': {'source': source}, 'id': sha}
				for score, sha, source, text in top]

	def delete_missing(self, keep_shas: set[str], collection: str = 'default') -> int:
		"""Full-sync reconciliation: drop vectors absent from the source set."""
		with _LOCK, self._connect() as conn:
			existing = {r[0] for r in conn.execute(
				'SELECT sha FROM vectors WHERE collection = ?', (collection,))}
			stale = existing - set(keep_shas)
			if stale:
				conn.executemany('DELETE FROM vectors WHERE sha = ? AND collection = ?',
								 [(s, collection) for s in stale])
			return len(stale)

	def shas(self, collection: str = 'default') -> set[str]:
		with self._connect() as conn:
			return {r[0] for r in conn.execute('SELECT sha FROM vectors WHERE collection = ?', (collection,))}

	def count(self, collection: str = 'default') -> int:
		with self._connect() as conn:
			return int(conn.execute('SELECT COUNT(*) FROM vectors WHERE collection = ?', (collection,)).fetchone()[0])


def _pack(vec: list[float]) -> bytes:
	import numpy as np

	return np.array(vec, dtype=np.float32).tobytes()


def _unpack(blob: bytes, dim: int):
	import numpy as np

	return np.frombuffer(blob, dtype=np.float32)[:dim]


_store: VectorStore | None = None
_store_lock = threading.Lock()


def get_vector_store() -> VectorStore:
	global _store
	path = db_path()
	if _store is None or _store.path != path:
		with _store_lock:
			if _store is None or _store.path != path:
				_store = VectorStore(path)
	return _store
