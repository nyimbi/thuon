# core/vector_store.py
"""Local vector store over ONNX MiniLM embeddings. Dual-backend:
pgvector on embedded PostgreSQL by default (production), sqlite-vec
vec0 for explicit paths (tests). Both give exact cosine search over
L2-normalized vectors behind this one interface; the PG backend
imports legacy vec0 rows once, reusing stored embeddings.

Why not Chroma: see git history — single-process segment locks,
compaction corruption risk, format churn.

Scale honesty: vec0 KNN is an exact scan implemented in C — faster
constant factor than streaming numpy batches, same asymptotics.
Comfortable to a few hundred thousand chunks; beyond ~1M, an ANN index
(sqlite-vec roadmap / LanceDB / Qdrant) replaces internals behind the
VectorSearchTool interface. Embeddings are L2-normalized, so vec0's
default L2 distance maps to cosine as score = 1 - d^2/2.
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

DEFAULT_DIM = 384  # all-MiniLM-L6-v2 via Chroma's DefaultEmbeddingFunction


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


def _normalize(vec: list[float]) -> list[float]:
	import numpy as np

	arr = np.array(vec, dtype=np.float32)
	norm = float(np.linalg.norm(arr)) or 1.0
	return (arr / norm).tolist()


def min_score() -> float:
    """Cosine relevance floor for vector hits (env THUON_VECTOR_MIN_SCORE,
    default 0.30). Below this, a nearest neighbour is treated as noise —
    grounded consumers must be able to say 'no matching sources'."""
    try:
        return float(os.environ.get('THUON_VECTOR_MIN_SCORE') or 0.30)
    except (TypeError, ValueError):
        return 0.30


def _sha(text: str, metadata: dict) -> str:
	payload = json.dumps({'text': text, 'metadata': metadata}, sort_keys=True, default=str)
	return hashlib.sha1(payload.encode()).hexdigest()


def _vec_literal(vec: list[float]) -> str:
	return '[' + ','.join(repr(float(v)) for v in vec) + ']'


class VectorStore:
	"""Vector store keyed by content sha. Dual-backend: pgvector on
	embedded PostgreSQL when pg_uri/runtime is given (production via
	get_vector_store), sqlite-vec vec0 for explicit paths (tests).
	Exact cosine search on L2-normalized vectors in both backends —
	score = 1 - cosine_distance, identical to the vec0 L2 mapping."""

	def __init__(self, path: Path | None = None, embedder=None, dim: int = DEFAULT_DIM,
				 pg_uri: str | None = None, runtime=None):
		self.path = Path(path) if path else db_path()
		self.path.parent.mkdir(parents=True, exist_ok=True)
		self._embedder = embedder  # callable(texts)->vectors, for tests
		self.dim = int(dim)
		self._pg_uri = pg_uri
		self._runtime = runtime
		self._pg = pg_uri is not None or runtime is not None
		# Legacy import only for the production-default PG store.
		self._is_default_pg = self._pg and pg_uri is None and path is None
		if self._pg:
			self._ensure_pg_schema()
			if self._is_default_pg:
				self._import_legacy_sqlite()
		else:
			self._ensure_schema()

	def _pg_connect(self):
		import psycopg

		if self._pg_uri:
			uri = self._pg_uri
		elif self._runtime is not None:
			uri = self._runtime.uri()
		else:
			raise RuntimeError('VectorStore: PG mode without uri/runtime')
		return psycopg.connect(uri)

	def _ensure_pg_schema(self) -> None:
		from typing import Any, cast

		with self._pg_connect() as conn, conn.cursor() as cur:
			cur.execute('CREATE EXTENSION IF NOT EXISTS vector')
			cur.execute(cast(Any,
				'CREATE TABLE IF NOT EXISTS kb_vectors ('
				'sha TEXT PRIMARY KEY, collection TEXT, source TEXT, chunk_id TEXT, '
				f'text TEXT, embedding vector({self.dim}))'))
			conn.commit()

	def _import_legacy_sqlite(self) -> int:
		"""One-time import of vec0 rows (stored embeddings reused, no
		re-embedding) when the PG table is empty and the legacy
		vectors.sqlite3 exists."""
		if not self.path.exists():
			return 0
		with self._pg_connect() as conn, conn.cursor() as cur:
			cur.execute('SELECT COUNT(*) FROM kb_vectors')
			count_row = cur.fetchone()
			if count_row and int(count_row[0]) > 0:
				return 0
		import numpy as np

		sconn = self._connect()
		try:
			rows = sconn.execute(
				'SELECT sha, collection, source, chunk_id, text, embedding FROM vectors_vec').fetchall()
		except sqlite3.Error:
			return 0
		finally:
			sconn.close()
		migrated = []
		for sha, collection, source, chunk_id, text, blob in rows:
			try:
				vec = np.frombuffer(bytes(blob), dtype=np.float32)[:self.dim].tolist()
			except (TypeError, ValueError):
				continue
			if len(vec) == self.dim:
				migrated.append((sha, collection, source, chunk_id, text, _vec_literal(_normalize(vec))))
		if migrated:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.executemany(
					'INSERT INTO kb_vectors (sha, collection, source, chunk_id, text, embedding) '
					'VALUES (%s, %s, %s, %s, %s, %s::vector) ON CONFLICT (sha) DO NOTHING',
					migrated)
				conn.commit()
		return len(migrated)

	def _connect(self) -> sqlite3.Connection:
		import sqlite_vec

		conn = sqlite3.connect(str(self.path), check_same_thread=False)
		conn.enable_load_extension(True)
		sqlite_vec.load(conn)
		conn.enable_load_extension(False)
		return conn

	def _ensure_schema(self) -> None:
		with self._connect() as conn:
			# Migrate the pre-vec0 blob schema if present: copy rows into
			# the vec0 table reusing stored embeddings (no re-embed).
			legacy = conn.execute(
				"SELECT name FROM sqlite_master WHERE type='table' AND name='vectors'"
			).fetchone()
			if legacy:
				conn.execute('ALTER TABLE vectors RENAME TO vectors_legacy')
				self._create_vec_table(conn)
				rows = conn.execute(
					'SELECT sha, collection, source, text, dim, embedding FROM vectors_legacy'
				).fetchall()
				import numpy as np

				migrated = []
				for sha, collection, source, text, dim, blob in rows:
					vec = np.frombuffer(blob, dtype=np.float32)[:int(dim or self.dim)].tolist()
					if len(vec) == self.dim:
						migrated.append((sha, collection, source, '', text, _vec_literal(_normalize(vec))))
				conn.executemany(
					'INSERT OR IGNORE INTO vectors_vec (sha, collection, source, chunk_id, text, embedding) '
					'VALUES (?, ?, ?, ?, ?, ?)', migrated)
				conn.execute('DROP TABLE vectors_legacy')
			else:
				self._create_vec_table(conn)

	def _create_vec_table(self, conn: sqlite3.Connection) -> None:
		conn.execute(
			f'CREATE VIRTUAL TABLE IF NOT EXISTS vectors_vec USING vec0('
			f'sha TEXT PRIMARY KEY, collection TEXT, source TEXT, chunk_id TEXT, text TEXT, '
			f'embedding FLOAT[{self.dim}])'
		)

	def _embed(self, texts: list[str]) -> list[list[float]]:
		if self._embedder is not None:
			return [[float(v) for v in row] for row in self._embedder(list(texts))]
		return embed(texts)

	def add(self, texts: list[str], metadatas: list[dict] | None = None,
			collection: str = 'default') -> dict:
		"""Insert only rows whose content sha is new (no re-embedding)."""
		metas = metadatas if isinstance(metadatas, list) else []
		items = []
		for i, text in enumerate(texts):
			clean = str(text or '')
			if not clean.strip():
				continue
			meta = metas[i] if i < len(metas) and isinstance(metas[i], dict) else {}
			items.append((_sha(clean, meta), str(meta.get('source') or ''),
						  str(meta.get('chunk_id') or ''), clean))
		if not items:
			return {'added': 0, 'skipped': 0}
		if self._pg:
			with _LOCK, self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute('SELECT sha FROM kb_vectors WHERE collection = %s', (collection,))
				existing = {r[0] for r in cur.fetchall()}
				fresh = [it for it in items if it[0] not in existing]
				skipped = len(items) - len(fresh)
				if fresh:
					vectors = self._embed([it[3] for it in fresh])
					for vec in vectors:
						if len(vec) != self.dim:
							raise ValueError(
								f'embedding dim {len(vec)} does not match store dim {self.dim} '
								f'(table was created for a {self.dim}-dim embedder)')
					cur.executemany(
						'INSERT INTO kb_vectors (sha, collection, source, chunk_id, text, embedding) '
						'VALUES (%s, %s, %s, %s, %s, %s::vector)',
						[(sha, collection, source, chunk_id, text, _vec_literal(_normalize(vec)))
						 for (sha, source, chunk_id, text), vec in zip(fresh, vectors, strict=False)])
					conn.commit()
			return {'added': len(fresh), 'skipped': skipped}
		with _LOCK, self._connect() as conn:
			existing = {r[0] for r in conn.execute(
				'SELECT sha FROM vectors_vec WHERE collection = ?', (collection,))}
			fresh = [it for it in items if it[0] not in existing]
			skipped = len(items) - len(fresh)
			if fresh:
				vectors = self._embed([it[3] for it in fresh])
				for vec in vectors:
					if len(vec) != self.dim:
						raise ValueError(
							f'embedding dim {len(vec)} does not match store dim {self.dim} '
							f'(table was created for a {self.dim}-dim embedder)')
				conn.executemany(
					'INSERT INTO vectors_vec (sha, collection, source, chunk_id, text, embedding) '
					'VALUES (?, ?, ?, ?, ?, ?)',
					[(sha, collection, source, chunk_id, text, _vec_literal(_normalize(vec)))
					 for (sha, source, chunk_id, text), vec in zip(fresh, vectors, strict=False)])
		return {'added': len(fresh), 'skipped': skipped}

	def search(self, query_text: str, top_k: int = 10, collection: str = 'default',
			   source_substring: str = '') -> list[dict]:
		"""Nearest neighbours. With source_substring, the filter is pushed
		into SQL: vec0 rejects LIKE in KNN queries but allows equality/IN
		on auxiliary columns, so resolve matching sources with a plain
		LIKE scan first, then run the KNN with source IN (...) — small
		collections can no longer starve inside a global top-k window."""
		qvec = _normalize(self._embed([str(query_text)])[0])
		k = max(1, int(top_k or 10))
		needle = str(source_substring or '')
		if self._pg:
			q_lit = _vec_literal(qvec)
			with self._pg_connect() as conn, conn.cursor() as cur:
				if needle:
					escaped = needle.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
					cur.execute(
						'SELECT sha, source, chunk_id, text, 1 - (embedding <=> %s::vector) AS score '
						'FROM kb_vectors WHERE collection = %s AND source LIKE %s ESCAPE \'\\\' '
						'ORDER BY embedding <=> %s::vector LIMIT %s',
						(q_lit, collection, f'%{escaped}%', q_lit, k))
				else:
					cur.execute(
						'SELECT sha, source, chunk_id, text, 1 - (embedding <=> %s::vector) AS score '
						'FROM kb_vectors WHERE collection = %s '
						'ORDER BY embedding <=> %s::vector LIMIT %s',
						(q_lit, collection, q_lit, k))
				rows = cur.fetchall()
			return [{'text': text, 'score': max(-1.0, min(1.0, float(score or 0.0))),
					 'metadata': {'source': source, 'chunk_id': chunk_id}, 'id': sha,
					 'chunk_id': chunk_id,
					 'text_sha': hashlib.sha1(str(text or '').encode()).hexdigest()[:16]}
					for sha, source, chunk_id, text, score in rows]
		with self._connect() as conn:
			if needle:
				escaped = needle.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
				sources = [r[0] for r in conn.execute(
					"SELECT DISTINCT source FROM vectors_vec WHERE collection = ? "
					"AND source LIKE ? ESCAPE '\\'",
					(collection, f'%{escaped}%')).fetchall()]
				if not sources:
					return []
				rows = []
				for i in range(0, len(sources), 400):
					chunk = sources[i:i + 400]
					ph = ','.join('?' * len(chunk))
					rows += conn.execute(
						'SELECT sha, source, chunk_id, text, distance FROM vectors_vec '
						f'WHERE collection = ? AND embedding MATCH ? AND k = ? AND source IN ({ph}) '
						'ORDER BY distance',
						(collection, _vec_literal(qvec), k, *chunk)).fetchall()
				rows.sort(key=lambda r: float(r[4] or 0.0))
				rows = rows[:k]
			else:
				rows = conn.execute(
					'SELECT sha, source, chunk_id, text, distance FROM vectors_vec '
					'WHERE collection = ? AND embedding MATCH ? AND k = ? ORDER BY distance',
					(collection, _vec_literal(qvec), k)).fetchall()
		out = []
		for sha, source, chunk_id, text, distance in rows:
			score = max(-1.0, min(1.0, 1.0 - float(distance or 0.0) ** 2 / 2.0))
			out.append({'text': text, 'score': score,
						'metadata': {'source': source, 'chunk_id': chunk_id}, 'id': sha,
						'chunk_id': chunk_id,
						'text_sha': hashlib.sha1(str(text or '').encode()).hexdigest()[:16]})
		return out

	def delete_missing(self, keep_shas: set[str], collection: str = 'default') -> int:
		"""Full-sync reconciliation: drop vectors absent from the source set."""
		if self._pg:
			with _LOCK, self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute('SELECT sha FROM kb_vectors WHERE collection = %s', (collection,))
				existing = {r[0] for r in cur.fetchall()}
				stale = existing - set(keep_shas)
				if stale:
					cur.executemany('DELETE FROM kb_vectors WHERE sha = %s AND collection = %s',
									[(s, collection) for s in stale])
					conn.commit()
			return len(stale)
		with _LOCK, self._connect() as conn:
			existing = {r[0] for r in conn.execute(
				'SELECT sha FROM vectors_vec WHERE collection = ?', (collection,))}
			stale = existing - set(keep_shas)
			if stale:
				conn.executemany('DELETE FROM vectors_vec WHERE sha = ? AND collection = ?',
								 [(s, collection) for s in stale])
			return len(stale)

	def shas(self, collection: str = 'default') -> set[str]:
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute('SELECT sha FROM kb_vectors WHERE collection = %s', (collection,))
				return {r[0] for r in cur.fetchall()}
		with self._connect() as conn:
			return {r[0] for r in conn.execute('SELECT sha FROM vectors_vec WHERE collection = ?', (collection,))}

	def count(self, collection: str = 'default') -> int:
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute('SELECT COUNT(*) FROM kb_vectors WHERE collection = %s', (collection,))
				count_row = cur.fetchone()
				return int(count_row[0]) if count_row else 0
		with self._connect() as conn:
			return int(conn.execute(
				'SELECT COUNT(*) FROM vectors_vec WHERE collection = ?', (collection,)).fetchone()[0])


_store: VectorStore | None = None
_store_lock = threading.Lock()


def get_vector_store() -> VectorStore:
	global _store
	# THUON_VECTOR_DB override (tests/dev) pins the SQLite path; otherwise
	# production runs on pgvector when embedded PG is available. A
	# data-dir env override also pins SQLite: env-isolated runs (tests)
	# must never write into the shared default pgdata.
	if (not os.environ.get('THUON_VECTOR_DB', '')
			and not os.environ.get('THUON_DATA_DIR', '')
			and not os.environ.get('THUON_CHAT_DATA_DIR', '')):
		from core.pg_runtime import get_pg_runtime, pg_enabled

		if pg_enabled():
			if _store is None or not _store._pg:
				with _store_lock:
					if _store is None or not _store._pg:
						_store = VectorStore(runtime=get_pg_runtime())
			return _store
	path = db_path()
	if _store is None or _store._pg or _store.path != path:
		with _store_lock:
			if _store is None or _store._pg or _store.path != path:
				_store = VectorStore(path)
	return _store
