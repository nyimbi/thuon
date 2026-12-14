# core/company_profile.py
"""
Company knowledge base — loads all data/company/*.md files into a BM25 store.
Used by all RFP/content capabilities as company context.
"""

from __future__ import annotations
import os
import threading
from pathlib import Path
from core.knowledge_ingestion import KnowledgeIngestionPipeline
from core.settings_manager import get_settings
from core.bundle import writable_data_dir, app_root


def _default_company_dir() -> Path:
	return writable_data_dir() / 'company'



def _resolve_company_dir(profile_dir: Path | str | None = None) -> Path:
	"""Resolve the company dir: explicit arg > data-dir env override >
	settings company.profile_dir > writable_data_dir()/company.

	An explicit THUON_DATA_DIR / THUON_CHAT_DATA_DIR override relocates
	ALL writable data (tests, alternate deployments) — it beats the
	config file's profile_dir, which otherwise pins the KB to the real
	tree and makes env-isolated tests write into production data.
	"""
	settings = get_settings()
	default = str(_default_company_dir())
	env_override = os.environ.get('THUON_DATA_DIR') or os.environ.get('THUON_CHAT_DATA_DIR')
	configured = None if (profile_dir or env_override) else settings.get_setting('company.profile_dir', default)
	if not isinstance(configured, (str, Path)):
		configured = None  # misconfigured value (e.g. bool) falls back to the default dir
	raw = Path(profile_dir or configured or default)
	return raw if raw.is_absolute() else (app_root().parent / raw)

class CompanyProfile:
	def __init__(self, profile_dir: Path | str | None = None):
		self._dir = _resolve_company_dir(profile_dir)
		store_path = str(self._dir.parent / '_company_kb.json')
		self._kb = KnowledgeIngestionPipeline(store_path=store_path)
		self._lock = threading.Lock()
		self._load_all()

	# ── Public API ────────────────────────────────────────────────────────────

	def get_context(self, topic: str = '', top_k: int = 5) -> str:
		"""BM25 search over company docs; returns formatted context block."""
		with self._lock:
			if not topic:
				# Return all chunks up to top_k when no query
				results = self._kb.search('company capabilities services', top_k=top_k)
			else:
				results = self._kb.search(topic, top_k=top_k)
		if not results:
			return '[Company KB: no documents loaded. Fill in data/company/*.md files.]'
		for _src in {str(r.get('source') or '') for r in results}:
			if _src:
				self._log_read(Path(_src).name)
		parts = [f"[{r['source']}]\n{r['text']}" for r in results]
		return '\n\n---\n\n'.join(parts)

	def _log_read(self, name: str) -> None:
		try:
			import json as _json
			import time as _time

			log_path = self._dir / '.kb_usage.jsonl'
			with log_path.open('a', encoding='utf-8') as fh:
				fh.write(_json.dumps({'ts': _time.time(), 'file': name}) + '\n')
			# Bound growth: trim to the last 1000 lines past ~1MB.
			try:
				if log_path.stat().st_size > 1_000_000:
					lines = log_path.read_text(encoding='utf-8', errors='replace').splitlines()[-1000:]
					log_path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
			except Exception:
				pass
		except Exception:
			pass

	def kb_usage_counts(self, days: int = 7) -> dict[str, int]:
		"""Read counts per KB file over the last `days` days (from .kb_usage.jsonl)."""
		import json as _json
		import time as _time

		counts: dict[str, int] = {}
		log_path = self._dir / '.kb_usage.jsonl'
		if not log_path.is_file():
			return counts
		cutoff = _time.time() - days * 86400
		try:
			lines = log_path.read_text(encoding='utf-8', errors='replace').splitlines()[-5000:]
		except Exception:
			return counts
		for line in lines:
			try:
				rec = _json.loads(line)
				if float(rec.get('ts') or 0) >= cutoff and rec.get('file'):
					counts[rec['file']] = counts.get(rec['file'], 0) + 1
			except Exception:
				continue
		return counts

	def get_file(self, name: str, log: bool = True) -> str:
		"""Return raw markdown of a specific company file (e.g. 'win_themes.md')."""
		if not name.endswith('.md'):
			name = name + '.md'
		path = (self._dir / name).resolve()
		try:
			path.relative_to(self._dir.resolve())
		except ValueError:
			# Reject ../ traversal out of the company profile directory.
			return f'[{name} not found in {self._dir}]'
		if path.is_file():
			if log:
				self._log_read(name)
			return path.read_text(encoding='utf-8')
		return f'[{name} not found in {self._dir}]'

	def list_files(self) -> list[str]:
		if not self._dir.exists():
			return []
		return sorted(p.name for p in self._dir.glob('*.md'))

	def reload(self) -> None:
		"""Re-ingest all company markdown files (called by scheduler hourly)."""
		with self._lock:
			self._kb.clear()
			self._load_all()

	def search(self, query: str, top_k: int = 5) -> list[dict]:
		"""BM25 search over the KB (raw hits for hybrid_search fusion)."""
		with self._lock:
			return self._kb.search(query, top_k=top_k)

	def _index_vectors(self, chunks: list[dict], full_sync: bool = False) -> None:
		"""Best-effort semantic indexing of KB chunks into the vector store
		(SQLite-backed VectorSearchTool). Failures are logged, never fatal
		to ingestion: BM25 remains authoritative, vectors are the second
		leg. Indexing is sha-incremental (unchanged chunks are not
		re-embedded); full_sync (post-reload) also deletes vectors whose
		source chunk no longer exists, so edits/deletes do not linger."""
		if not chunks:
			return
		try:
			from tools.vector_search import VectorSearchTool, _stable_ids

			texts = [str(c.get('text') or '') for c in chunks if str(c.get('text') or '').strip()]
			metas = [{'source': str(c.get('source') or ''), 'chunk_id': str(c.get('id') or '')}
					 for c in chunks if str(c.get('text') or '').strip()]
			if texts:
				VectorSearchTool().add_documents(texts, metas)
				if full_sync:
					from core.vector_store import get_vector_store

					get_vector_store().delete_missing(set(_stable_ids(texts, metas)))
		except Exception as exc:
			import logging

			logging.getLogger('thuon.company_profile').warning('Vector indexing failed (BM25 unaffected): %s', exc)

	def ingest_clip(self, title: str, url: str, text: str) -> dict:
		"""Clip-to-KB single owner: persist the clip as a company markdown
		file (so the hourly reload re-ingests it instead of dropping it)
		and ingest the identical text into the live KB under the profile
		lock (so the singleton sees it immediately, no stale divergence).
		"""
		import re as _re
		import time as _time

		content = f'# {title}\n\nSource: {url}\n\n{text}\n'
		slug = _re.sub(r'[^A-Za-z0-9_-]+', '-', str(title or 'clip').lower()).strip('-')[:48] or 'clip'
		filename = f"clip-{_time.strftime('%Y%m%d-%H%M%S')}-{int(_time.time() * 1000) % 100000:05d}-{slug}.md"
		with self._lock:
			self._dir.mkdir(parents=True, exist_ok=True)
			(self._dir / filename).write_text(content, encoding='utf-8')
			before = {c.get('sha256') for c in self._kb.all_chunks()}
			result = self._kb.ingest_text(content, source=filename)
			new_chunks = [c for c in self._kb.all_chunks() if c.get('sha256') not in before]
		self._index_vectors(new_chunks)
		return {'status': 'success', 'clip_file': filename,
				'chunks_added': result.get('chunks_added', 0),
				'ingested': result.get('status')}

	@property
	def chunk_count(self) -> int:
		return self._kb.chunk_count

	# ── Internal ─────────────────────────────────────────────────────────────

	def ingest_page(self, filename: str, content: str) -> dict:
		"""Ingest a fetched page (bookmark import): persist under
		bookmarks/ so hourly reloads re-ingest it, index new chunks."""
		with self._lock:
			sub = self._dir / 'bookmarks'
			sub.mkdir(parents=True, exist_ok=True)
			(sub / filename).write_text(content, encoding='utf-8')
			before = {c.get('sha256') for c in self._kb.all_chunks()}
			result = self._kb.ingest_text(content, source=f'bookmarks/{filename}')
			new_chunks = [c for c in self._kb.all_chunks() if c.get('sha256') not in before]
		self._index_vectors(new_chunks)
		return {'status': 'success', 'clip_file': f'bookmarks/{filename}',
				'chunks_added': result.get('chunks_added', 0), 'ingested': result.get('status')}

	def ingest_document(self, rel_path: str, content: str) -> dict:
		"""Ingest a normalized markdown document under imports/<rel_path>
		(directory imports: vaults, Notes exports, document folders)."""
		with self._lock:
			target = self._dir / 'imports' / rel_path
			target.parent.mkdir(parents=True, exist_ok=True)
			target.write_text(content, encoding='utf-8')
			before = {c.get('sha256') for c in self._kb.all_chunks()}
			result = self._kb.ingest_text(content, source=f'imports/{rel_path}')
			new_chunks = [c for c in self._kb.all_chunks() if c.get('sha256') not in before]
		self._index_vectors(new_chunks)
		return {'status': 'success', 'clip_file': f'imports/{rel_path}',
				'chunks_added': result.get('chunks_added', 0), 'ingested': result.get('status')}

	def _load_all(self) -> None:
		if not self._dir.exists():
			return
		# Heal legacy absolute-path chunk sources to company-relative ones
		# (dedupe would otherwise keep the absolute variants forever).
		self._kb.retag_sources(
			lambda s: Path(s).relative_to(self._dir).as_posix()
			if Path(s).is_absolute() and Path(s).is_relative_to(self._dir) else s)
		for md_file in sorted(self._dir.rglob('*.md')):
			try:
				# Relative source paths keep chunk sources clean/filterable
				# (bookmarks/..., imports/..., plain company files) instead of
				# absolute filesystem paths.
				text = md_file.read_text(encoding='utf-8', errors='replace')
				self._kb.ingest_text(text, source=md_file.relative_to(self._dir).as_posix())
			except Exception as exc:
				import logging
				logging.getLogger('thuon.company_profile').warning('Failed to ingest %s: %s', md_file.name, exc)
		self._index_vectors(self._kb.all_chunks(), full_sync=True)


# Module-level singleton (created lazily)
_instance: CompanyProfile | None = None
_instance_lock = threading.Lock()


def get_company_profile() -> CompanyProfile:
	# Env-aware singleton: if the resolved company dir changed (tests
	# re-pointing THUON_DATA_DIR, deployment relocation), rebuild rather
	# than serving a stale profile bound to a deleted tmp dir.
	global _instance
	desired = _resolve_company_dir()
	if _instance is None or _instance._dir != desired:
		with _instance_lock:
			if _instance is None or _instance._dir != desired:
				_instance = CompanyProfile(desired)
	return _instance


def reset_company_profile() -> None:
	"""Drop the cached singleton (tests re-point THUON_DATA_DIR per case)."""
	global _instance
	with _instance_lock:
		_instance = None
