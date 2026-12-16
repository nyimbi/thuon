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
		# Embedded-PG cutover: only the real default profile (no explicit
		# dir, no data-dir env override) runs on PG. Tmp/env-isolated
		# test profiles stay on fast local SQLite -- note the resolved
		# dir alone is NOT a safe check: under THUON_DATA_DIR=<tmp> the
		# "default" dir moves with the override and would falsely match.
		runtime = None
		try:
			env_override = (os.environ.get('THUON_DATA_DIR')
							or os.environ.get('THUON_CHAT_DATA_DIR'))
			if profile_dir is None and not env_override and self._dir == _default_company_dir():
				from core.pg_runtime import get_pg_runtime, pg_enabled

				if pg_enabled():
					runtime = get_pg_runtime()
		except Exception:
			runtime = None
		# Only pass runtime when cutting over: keeps the historical
		# single-kwarg construction for test doubles/fakes.
		if runtime is not None:
			self._kb = KnowledgeIngestionPipeline(store_path=store_path, runtime=runtime)
		else:
			self._kb = KnowledgeIngestionPipeline(store_path=store_path)
		# Notebook memberships: PG-backed in cutover mode (legacy JSON
		# imported once, still mirrored to notebooks.json on save).
		self._notebook_store = None
		if runtime is not None:
			try:
				from core.notebooks import NotebookStore

				self._notebook_store = NotebookStore(runtime=runtime)
				self._notebook_store.import_legacy_json(
					self._dir / 'notebooks.json')
			except Exception:
				self._notebook_store = None
		self._lock = threading.Lock()
		self._batch_depth = 0
		self._pending_vector_chunks: list[dict] = []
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
		if self._batch_depth:
			# Defer embedding until the batch flushes (one sha-incremental
			# pass over everything the batch added, not one per file).
			self._pending_vector_chunks.extend(chunks)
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

	def ingest_clip(self, title: str, url: str, text: str, valid_from: str = '') -> dict:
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
			result = self._kb.ingest_text(content, source=filename, valid_from=valid_from)
		self._index_vectors(result.get('added_chunks') or [])
		return {'status': 'success', 'clip_file': filename,
				'chunks_added': result.get('chunks_added', 0),
				'ingested': result.get('status')}

	@property
	def chunk_count(self) -> int:
		return self._kb.chunk_count

	@property
	def profile_dir(self) -> Path:
		"""Public profile directory (capabilities must not reach for
		the private _dir — see tests/ci/test_architecture_fitness.py)."""
		return self._dir

	@property
	def kb_store_path(self) -> str:
		return str(self._kb.db_path or self._kb.store_path or '')

	def all_chunks(self) -> list[dict]:
		"""Public KB chunk access (copies; safe to filter/sort)."""
		with self._lock:
			return self._kb.all_chunks()

	def active_chunks(self, as_of: str = '') -> list[dict]:
		"""Current chunks; as_of=YYYY-MM-DD gives valid-time versions."""
		with self._lock:
			return self._kb.active_chunks(as_of=as_of)

	def chunks_by_source(self, needle: str) -> list[dict]:
		"""Chunks whose source path contains needle (case-insensitive)."""
		n = str(needle or '').lower()
		if not n:
			return self.all_chunks()
		return [c for c in self.all_chunks() if n in str(c.get('source') or '').lower()]

	def batch(self):
		"""Bulk-ingest context: one store save + one vector-index pass
		for everything ingested inside (directory imports, reloads)."""
		import contextlib

		@contextlib.contextmanager
		def _ctx():
			with self._lock:
				self._batch_depth += 1
			kb_cm = self._kb.batch()
			kb_cm.__enter__()
			try:
				yield self
			finally:
				kb_cm.__exit__(None, None, None)
				with self._lock:
					self._batch_depth -= 1
					pending = self._pending_vector_chunks
					self._pending_vector_chunks = []
				if pending:
					self._index_vectors(pending)

		return _ctx()

	# -- First-class notebooks -------------------------------------------
	# A notebook is a named, persisted membership list of source-path
	# substrings (name != path): the same source can belong to several
	# notebooks, and renaming/moving files does not silently change
	# membership. PG-backed (core/notebooks.py) in cutover mode with
	# notebooks.json kept as a mirror beside the KB files.

	def _notebooks_path(self) -> Path:
		return self._dir / 'notebooks.json'

	def _load_notebooks(self) -> dict:
		import json as _json

		store = getattr(self, '_notebook_store', None)
		if store is not None:
			try:
				return store.load_all()
			except Exception:
				pass  # fall through to the JSON mirror
		try:
			data = _json.loads(self._notebooks_path().read_text(encoding='utf-8'))
			return data if isinstance(data, dict) else {}
		except Exception:
			return {}

	def _save_notebooks(self, notebooks: dict) -> None:
		import json as _json

		store = getattr(self, '_notebook_store', None)
		if store is not None:
			store.save_all(notebooks)
		self._dir.mkdir(parents=True, exist_ok=True)
		tmp = self._notebooks_path().with_suffix('.json.tmp')
		tmp.write_text(_json.dumps(notebooks, indent=1, sort_keys=True), encoding='utf-8')
		tmp.replace(self._notebooks_path())

	@staticmethod
	def _notebook_key(notebooks: dict, name: str) -> str | None:
		want = str(name or '').strip().lower()
		for key in notebooks:
			if key.lower() == want:
				return key
		return None

	def list_notebooks(self) -> list[dict]:
		with self._lock:
			notebooks = self._load_notebooks()
		return [{'name': name, 'description': str((nb or {}).get('description') or ''),
				 'sources': list((nb or {}).get('sources') or [])}
				for name, nb in sorted(notebooks.items())]

	def notebook_sources(self, name: str) -> list[str] | None:
		"""Member source substrings for a notebook name, or None when no
		such notebook exists (callers then treat the name as a raw
		source-path substring — the legacy behaviour)."""
		with self._lock:
			notebooks = self._load_notebooks()
		key = self._notebook_key(notebooks, name)
		if key is None:
			return None
		return [str(s) for s in (notebooks[key].get('sources') or [])]

	def create_notebook(self, name: str, sources: str = '', description: str = '') -> dict:
		import time as _time

		name = str(name or '').strip()
		if not name:
			raise ValueError('notebook name must be non-empty')
		members = [s.strip() for s in str(sources or '').split(',') if s.strip()]
		with self._lock:
			notebooks = self._load_notebooks()
			key = self._notebook_key(notebooks, name)
			if not key:
				key = name
				notebooks[key] = {'sources': members, 'description': str(description or ''),
								  'created': _time.strftime('%Y-%m-%dT%H:%M:%S')}
			else:
				entry = notebooks[key]
				existing = [str(s) for s in (entry.get('sources') or [])]
				entry['sources'] = existing + [m for m in members if m not in existing]
			entry = notebooks[key]
			self._save_notebooks(notebooks)
			return {'name': key, 'sources': list(entry.get('sources') or [])}

	def _notebook_entry(self, notebooks: dict, name: str) -> tuple[str, dict]:
		key = self._notebook_key(notebooks, name)
		if key is None:
			raise ValueError(f'no such notebook: {name!r}')
		return key, notebooks[key]

	def add_notebook_source(self, name: str, source: str) -> dict:
		source = str(source or '').strip()
		if not source:
			raise ValueError('source must be non-empty')
		with self._lock:
			notebooks = self._load_notebooks()
			key, entry = self._notebook_entry(notebooks, name)
			sources = [str(s) for s in (entry.get('sources') or [])]
			if source not in sources:
				sources.append(source)
			entry['sources'] = sources
			self._save_notebooks(notebooks)
			return {'name': key, 'sources': sources}

	def remove_notebook_source(self, name: str, source: str) -> dict:
		with self._lock:
			notebooks = self._load_notebooks()
			key, entry = self._notebook_entry(notebooks, name)
			entry['sources'] = [str(s) for s in (entry.get('sources') or []) if str(s) != str(source).strip()]
			self._save_notebooks(notebooks)
			return {'name': key, 'sources': list(entry['sources'])}

	def delete_notebook(self, name: str) -> dict:
		with self._lock:
			notebooks = self._load_notebooks()
			key, _entry = self._notebook_entry(notebooks, name)
			del notebooks[key]
			self._save_notebooks(notebooks)
			return {'name': key, 'deleted': True}

	# ── Internal ─────────────────────────────────────────────────────────────

	def ingest_page(self, filename: str, content: str) -> dict:
		"""Ingest a fetched page (bookmark import): persist under
		bookmarks/ so hourly reloads re-ingest it, index new chunks."""
		with self._lock:
			sub = self._dir / 'bookmarks'
			sub.mkdir(parents=True, exist_ok=True)
			target = (sub / filename).resolve()
			if not str(target).startswith(str(sub.resolve()) + '/'):
				raise ValueError(f'unsafe ingest filename: {filename!r}')
			target.write_text(content, encoding='utf-8')
			result = self._kb.ingest_text(content, source=f'bookmarks/{filename}')
		self._index_vectors(result.get('added_chunks') or [])
		return {'status': 'success', 'clip_file': f'bookmarks/{filename}',
				'chunks_added': result.get('chunks_added', 0), 'ingested': result.get('status')}

	def ingest_document(self, rel_path: str, content: str, valid_from: str = '') -> dict:
		"""Ingest a normalized markdown document under imports/<rel_path>
		(directory imports: vaults, Notes exports, document folders)."""
		with self._lock:
			base = (self._dir / 'imports').resolve()
			target = (base / rel_path).resolve()
			if not str(target).startswith(str(base) + '/'):
				raise ValueError(f'unsafe ingest path: {rel_path!r}')
			target.parent.mkdir(parents=True, exist_ok=True)
			target.write_text(content, encoding='utf-8')
			result = self._kb.ingest_text(content, source=f'imports/{rel_path}',
										  valid_from=valid_from)
		self._index_vectors(result.get('added_chunks') or [])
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
		with self._kb.batch():
			for md_file in sorted(self._dir.rglob('*.md')):
				try:
					# Relative source paths keep chunk sources clean/filterable
					# (bookmarks/..., imports/..., plain company files) instead of
					# absolute filesystem paths.
					text = md_file.read_text(encoding='utf-8', errors='replace')
					import datetime as _dt

					mtime_date = _dt.date.fromtimestamp(md_file.stat().st_mtime).isoformat()
					self._kb.ingest_text(text, source=md_file.relative_to(self._dir).as_posix(),
										 valid_from=mtime_date)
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
				# Pass no explicit dir when the resolved dir is the true
				# default with no env override: CompanyProfile's PG
				# cutover only fires when profile_dir is None, and
				# passing `desired` here previously defeated it on the
				# normal server path (KB + notebooks silently file-mode).
				env_override = (os.environ.get('THUON_DATA_DIR')
								or os.environ.get('THUON_CHAT_DATA_DIR'))
				if desired == _default_company_dir() and not env_override:
					_instance = CompanyProfile()
				else:
					_instance = CompanyProfile(desired)
	return _instance


def reset_company_profile() -> None:
	"""Drop the cached singleton (tests re-point THUON_DATA_DIR per case)."""
	global _instance
	with _instance_lock:
		_instance = None
