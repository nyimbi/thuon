# core/knowledge_ingestion.py
"""
Knowledge ingestion pipeline: PDF/DOCX/plain text/URL → text chunks → BM25 index.
Deduplicates by SHA-256 content hash. Optionally persists chunk store to JSON.
"""

from __future__ import annotations
import datetime as _dt
import hashlib
import json
import logging
import os
import re
import threading
import time
from pathlib import Path

_log_ = logging.getLogger('thuon.knowledge_ingestion')


def _chunk_spans(text: str, size: int = 1000, overlap: int = 150) -> list[dict]:
	"""Heading-aware chunks with line spans and original formatting kept.

	Markdown sections never share a chunk; windows are taken over word
	offsets inside a section and the chunk text is the ORIGINAL slice
	(preserving newlines/tables/code), with 1-based start/end lines for
	line-addressed citations. Tiny sections/chunks (<=50 chars) merge
	into the following chunk instead of being dropped.
	"""
	import bisect as _bisect

	lines = str(text or '').splitlines()
	# section boundaries at heading lines
	bounds: list[tuple[int, int]] = []
	sec_start = 0
	for idx, line in enumerate(lines):
		if idx > sec_start and re.match(r'#{1,6}\s', line):
			bounds.append((sec_start, idx))
			sec_start = idx
	bounds.append((sec_start, len(lines)))
	spans: list[dict] = []
	for lo, hi in bounds:
		section = '\n'.join(lines[lo:hi])
		if not section.strip():
			continue
		line_starts = []
		pos = 0
		for ln in lines[lo:hi]:
			line_starts.append(pos)
			pos += len(ln) + 1
		words = list(re.finditer(r'\S+', section))
		if not words:
			continue
		i = 0
		while i < len(words):
			window = words[i:i + size]
			first, last = window[0], window[-1]
			end_pos = last.end()
			# Sentence-boundary extension: a window ending mid-sentence
			# extends to the next terminator (bounded lookahead) so
			# relation extraction and citation lines stay coherent.
			if end_pos < len(section) and section[end_pos - 1] not in '.!?':
				m = re.search(r'[.!?](?=\s|$)', section[end_pos:end_pos + 240])
				if m:
					end_pos = end_pos + m.start() + 1
			spans.append({
				'text': section[first.start():end_pos],
				'start_line': lo + _bisect.bisect_right(line_starts, first.start()),
				'end_line': lo + _bisect.bisect_right(line_starts, last.start()),
			})
			consumed = 0
			for w in words[i:]:
				if w.start() < end_pos:
					consumed += 1
				else:
					break
			# Step by the nominal window (not the possibly-shorter actual
			# window) so sections shorter than `size` yield one span;
			# sentence extension can only grow the step via `consumed`.
			i += max(1, max(size, consumed) - overlap)
	# merge tiny spans forward so short-but-real content stays indexable
	merged: list[dict] = []
	buffer: list[dict] = []
	for span in spans:
		if len(span['text'].strip()) <= 50:
			buffer.append(span)
			continue
		if buffer:
			joined = '\n'.join(s['text'] for s in buffer)
			span = {'text': joined + '\n' + span['text'], 'start_line': buffer[0]['start_line'],
					'end_line': span['end_line']}
			buffer = []
		merged.append(span)
	if buffer:
		joined = '\n'.join(s['text'] for s in buffer)
		if merged:
			merged[-1] = {'text': merged[-1]['text'] + '\n' + joined,
						   'start_line': merged[-1]['start_line'], 'end_line': buffer[-1]['end_line']}
		elif len(joined.strip()) > 50:
			merged.append({'text': joined, 'start_line': buffer[0]['start_line'],
							 'end_line': buffer[-1]['end_line']})
	return merged


def _chunk_text(text: str, size: int = 1000, overlap: int = 150) -> list[str]:
	return [s['text'] for s in _chunk_spans(text, size=size, overlap=overlap)]


def _extract_pdf(path: str) -> str:
	from pypdf import PdfReader
	reader = PdfReader(path)
	return '\n\n'.join(p.extract_text() or '' for p in reader.pages)


def _extract_docx(path: str) -> str:
	from docx import Document
	doc = Document(path)
	return '\n'.join(p.text for p in doc.paragraphs)


def _extract_url(url: str) -> str:
	# Fetch through the SSRF-checked requester (per-hop host checks incl.
	# redirects and DNS resolution) with a size cap — never follow a
	# redirect to a private/metadata target.
	from capabilities.core_nodes import _checked_request

	resp, final_url = _checked_request('GET', str(url), {'User-Agent': 'Thuon/1.0'}, None, 20.0)
	resp.raise_for_status()
	content = resp.content[:5_000_000]
	if 'pdf' in str(resp.headers.get('Content-Type', '')).lower() or final_url.lower().endswith('.pdf'):
		import tempfile

		with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as tmp:
			tmp.write(content)
			tmp_path = tmp.name
		try:
			return _extract_pdf(tmp_path)
		finally:
			os.unlink(tmp_path)
	try:
		import trafilatura

		text = trafilatura.extract(content)
		if text:
			return text
	except Exception:
		pass
	from bs4 import BeautifulSoup

	soup = BeautifulSoup(content, 'html.parser')
	for tag in soup(['script', 'style', 'nav', 'footer', 'header']):
		tag.decompose()
	return soup.get_text('\n', strip=True)[:20000]


def _chunk_sha(text: str) -> str:
	return hashlib.sha1(str(text or '').encode()).hexdigest()[:16]


class KnowledgeIngestionPipeline:
	"""
	Ingests documents and URLs into a BM25-indexed chunk store.

	Usage:
		pipe = KnowledgeIngestionPipeline(store_path='/tmp/kb.json')
		pipe.ingest_file('report.pdf')
		pipe.ingest_url('https://example.com/article')
		results = pipe.search('AI regulation', top_k=5)
		context = pipe.get_context('AI regulation')
	"""

	def __init__(self, store_path: str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self.store_path = store_path
		self._pg_uri = pg_uri
		self._runtime = runtime
		# PG mode: explicit pg_uri/runtime (production profile / PG tests).
		# Plain store_path stays SQLite — the fast, isolated test path.
		self._pg = pg_uri is not None or runtime is not None
		self._chunks: list[dict] = []
		self._index = None
		self._lock = threading.RLock()
		self._chunk_keys: set[tuple[str, str]] = set()
		self._batch_depth = 0
		if self._pg:
			self._ensure_pg_table()
			self._load()
			self._rebuild_chunk_keys()
		elif store_path and (os.path.exists(store_path) or os.path.exists(self._db_path())):
			self._load()
			self._rebuild_chunk_keys()

	def _persists(self) -> bool:
		return bool(self.store_path) or self._pg

	def _pg_connect(self):
		import psycopg

		if self._pg_uri:
			uri = self._pg_uri
		elif self._runtime is not None:
			uri = self._runtime.uri()
		else:
			raise RuntimeError('KB pipeline: PG mode without uri/runtime')
		return psycopg.connect(uri)

	def _ensure_pg_table(self) -> None:
		with self._pg_connect() as conn, conn.cursor() as cur:
			cur.execute(
				'CREATE TABLE IF NOT EXISTS kb_chunks ('
				'seq BIGINT PRIMARY KEY, id TEXT, source TEXT, text TEXT, '
				'sha256 TEXT, text_sha TEXT, start_line INTEGER, end_line INTEGER, extra TEXT)')
			conn.commit()

	def _db_path(self) -> str:
		"""SQLite sibling of the legacy JSON store path (.json -> .db,
		anything else gets .db appended). The caller-visible
		store_path stays the historical path; persistence is SQLite
		(architecture principle 4: one store pattern)."""
		sp = str(self.store_path or '')
		return sp[:-5] + '.db' if sp.endswith('.json') else sp + '.db'

	@property
	def db_path(self) -> str:
		return self._db_path() if self.store_path else ''

	# ── Ingest ───────────────────────────────────────────────────────────────

	def batch(self):
		"""Context manager for bulk ingest: suppress the per-call
		full-store save (and index invalidation churn) until the
		outermost batch exits, then save exactly once. Without this,
		_load_all / directory imports rewrite the entire JSON store
		per file — O(files × store)."""
		import contextlib

		@contextlib.contextmanager
		def _ctx():
			with self._lock:
				self._batch_depth += 1
			try:
				yield self
			finally:
				with self._lock:
					self._batch_depth -= 1
					if self._batch_depth == 0 and self._persists():
						self._save()

		return _ctx()

	def _rebuild_chunk_keys(self) -> None:
		self._chunk_keys = {(str(c.get('source') or ''), str(c.get('text_sha') or _chunk_sha(c.get('text') or '')))
							for c in self._chunks}
		# Persistent key->chunk index for O(1) dedupe/backfill lookups
		# (rebuilding it per ingest made profile reload quadratic).
		self._chunk_map = {(str(c.get('source') or ''),
							str(c.get('text_sha') or _chunk_sha(c.get('text') or ''))): c
						   for c in self._chunks}

	def ingest_text(self, text: str, source: str = 'text', origin: str = 'text',
					valid_from: str = '') -> dict:
		# Locked load-modify-save: concurrent ingests on one pipeline
		# instance cannot lose each other's chunks. Dedupe is per
		# (source, chunk-text) so the same content may legitimately live
		# under two collections, while re-ingesting one source is a no-op.
		# Re-ingesting a changed version of a source supersedes its
		# vanished chunks (kept for lineage, excluded from search).
		with self._lock:
			sha = hashlib.sha256(str(text).encode()).hexdigest()
			spans = _chunk_spans(str(text))
			now = time.time()
			# Bi-temporal valid time: the document's own date (email Date,
			# invoice date, file mtime...) when the caller knows it;
			# otherwise the ingest date. Stored per chunk (extra column).
			vf = str(valid_from or '')[:10]
			try:
				_dt.date.fromisoformat(vf)
			except ValueError:
				vf = _dt.date.fromtimestamp(now).isoformat()
			new_shas = {_chunk_sha(span['text']) for span in spans}
			superseded = 0
			for existing in self._chunks:
				if (str(existing.get('source') or '') == str(source)
						and not existing.get('superseded_at')
						and str(existing.get('text_sha') or _chunk_sha(existing.get('text') or '')) not in new_shas):
					existing['superseded_at'] = now
					superseded += 1
			added_chunks: list[dict] = []
			backfilled = 0
			if not hasattr(self, '_chunk_map'):
				self._rebuild_chunk_keys()
			for span in spans:
				chunk_text = span['text']
				text_sha = _chunk_sha(chunk_text)
				key = (str(source), text_sha)
				if key in self._chunk_keys:
					# Backfill valid_from on deduped chunks that predate
					# bi-temporal threading (e.g. file reloads passing mtime).
					existing = self._chunk_map.get(key)
					if existing is not None and not existing.get('valid_from'):
						existing['valid_from'] = vf
						backfilled += 1
					continue
				cid = hashlib.sha1(f"{source}\n{chunk_text}".encode()).hexdigest()[:12]
				chunk = {
					'id': cid,
					'source': source,
					'text': chunk_text,
					'sha256': sha,
					'text_sha': text_sha,
					'start_line': span['start_line'],
					'end_line': span['end_line'],
					'ingested_at': now,
					'origin': str(origin or 'text')[:60],
					'valid_from': vf,
				}
				self._chunks.append(chunk)
				self._chunk_keys.add(key)
				self._chunk_map[key] = chunk
				added_chunks.append(dict(chunk))
			if added_chunks or superseded:
				self._index = None
			if self._persists() and not self._batch_depth and (added_chunks or superseded or backfilled):
				self._save()
			status = 'ok' if added_chunks else 'duplicate'
			return {'status': status, 'source': source, 'chunks_added': len(added_chunks),
					'superseded': superseded, 'valid_from_backfilled': backfilled,
					'sha256': sha, 'added_chunks': added_chunks}

	def ingest_file(self, path: str) -> dict:
		ext = Path(path).suffix.lower()
		if ext == '.pdf':
			text = _extract_pdf(path)
		elif ext in ('.docx', '.doc'):
			text = _extract_docx(path)
		else:
			with open(path, encoding='utf-8', errors='replace') as f:
				text = f.read()
		return self.ingest_text(text, source=path, origin='file')

	def ingest_url(self, url: str) -> dict:
		text = _extract_url(url)
		return self.ingest_text(text, source=url, origin='url')

	# ── Search ───────────────────────────────────────────────────────────────

	@staticmethod
	def _chunk_valid_from(c: dict) -> str:
		"""Valid-time start for a chunk: explicit valid_from, else ingest date."""
		vf = str(c.get('valid_from') or '')[:10]
		if vf:
			try:
				_dt.date.fromisoformat(vf)
				return vf
			except ValueError:
				pass
		try:
			return _dt.date.fromtimestamp(float(c.get('ingested_at') or 0)).isoformat()
		except (TypeError, ValueError, OSError):
			return ''

	def active_chunks(self, as_of: str = '') -> list[dict]:
		"""Current chunks. Default: transaction-time current (not superseded).
		With *as_of* (YYYY-MM-DD): valid-time current — per source, the
		chunk versions whose valid_from is the latest one on/before the
		date (validity intervals derived from each source's version dates)."""
		if not as_of:
			return [dict(c) for c in self._chunks if not c.get('superseded_at')]
		day = str(as_of)[:10]
		try:
			_dt.date.fromisoformat(day)
		except ValueError:
			return [dict(c) for c in self._chunks if not c.get('superseded_at')]
		by_source: dict[str, list[str]] = {}
		for c in self._chunks:
			vf = self._chunk_valid_from(c)
			if vf:
				by_source.setdefault(str(c.get('source') or ''), []).append(vf)
		out: list[dict] = []
		for c in self._chunks:
			vf = self._chunk_valid_from(c)
			if not vf or vf > day:
				continue
			versions = sorted(set(by_source.get(str(c.get('source') or ''), [])))
			idx = versions.index(vf) if vf in versions else -1
			next_vf = versions[idx + 1] if 0 <= idx < len(versions) - 1 else ''
			if not next_vf or day < next_vf:
				out.append(dict(c))
		return out

	def search(self, query: str, top_k: int = 5) -> list[dict]:
		active = self.active_chunks()
		if not active:
			return []
		self._ensure_index()
		if self._index is None:
			return []
		tokenized_query = query.lower().split()
		scores = self._index.get_scores(tokenized_query)
		ranked = sorted(zip(scores, active, strict=False), key=lambda x: -x[0])
		return [
			{'score': float(score), 'source': c['source'], 'text': c['text'],
			 'id': c.get('id'), 'chunk_id': c.get('id'),
			 'text_sha': c.get('text_sha') or _chunk_sha(c.get('text') or ''),
			 'start_line': c.get('start_line'), 'end_line': c.get('end_line')}
			for score, c in ranked[:top_k]
			if score > 0
		]

	def get_context(self, query: str, top_k: int = 3) -> str:
		results = self.search(query, top_k=top_k)
		if not results:
			return ''
		parts = [f"[Source: {r['source']}]\n{r['text']}" for r in results]
		return '\n\n---\n\n'.join(parts)

	def all_chunks(self) -> list[dict]:
		"""Snapshot copies of every stored chunk (for vector indexing)."""
		with self._lock:
			return [dict(c) for c in self._chunks]

	def retag_sources(self, transform) -> int:
		"""Rewrite chunk sources via transform(source)->new_source.
		Returns how many changed; persists when anything changed."""
		with self._lock:
			changed = 0
			for c in self._chunks:
				new = transform(str(c.get('source') or ''))
				if new and new != c.get('source'):
					c['source'] = new
					changed += 1
			if changed and self._persists():
				self._save(merge=False)
			return changed

	@property
	def chunk_count(self) -> int:
		return len(self._chunks)

	@property
	def source_count(self) -> int:
		return len({c['source'] for c in self._chunks})

	def clear(self) -> None:
		with self._lock:
			self._chunks = []
			self._chunk_keys = set()
			self._chunk_map = {}
			self._index = None
			if self._pg:
				with self._pg_connect() as conn, conn.cursor() as cur:
					cur.execute('DELETE FROM kb_chunks')
					conn.commit()
			if self.store_path:
				if os.path.exists(self._db_path()):
					with self._connect_db() as conn:
						conn.execute('DELETE FROM chunks')
				if os.path.exists(self.store_path):
					os.remove(self.store_path)

	# ── Internal ─────────────────────────────────────────────────────────────

	def _ensure_index(self) -> None:
		if self._index is None:
			from rank_bm25 import BM25Okapi
			tokenized = [c['text'].lower().split() for c in self.active_chunks()]
			self._index = BM25Okapi(tokenized) if tokenized else None

	def _connect_db(self):
		import sqlite3

		def _open():
			conn = sqlite3.connect(self._db_path(), timeout=30)
			conn.row_factory = sqlite3.Row
			conn.execute('PRAGMA journal_mode=WAL')
			conn.execute('PRAGMA busy_timeout=5000')
			conn.execute(
				'CREATE TABLE IF NOT EXISTS chunks ('
				'seq INTEGER PRIMARY KEY, id TEXT, source TEXT, text TEXT, '
				'sha256 TEXT, text_sha TEXT, start_line INTEGER, end_line INTEGER, extra TEXT)')
			cols = {r[1] for r in conn.execute('PRAGMA table_info(chunks)').fetchall()}
			if 'extra' not in cols:
				conn.execute('ALTER TABLE chunks ADD COLUMN extra TEXT')
			return conn

		try:
			return _open()
		except sqlite3.DatabaseError:
			# Corrupt/garbage db file: quarantine it (and WAL sidecars)
			# and start fresh — callers with a legacy JSON store fall
			# back to it in _load, so data survives either way.
			import time as _time

			q = f'{self._db_path()}.corrupt-{int(_time.time())}'
			_log_.warning('Quarantining corrupt KB sqlite store: %s -> %s', self._db_path(), q)
			for suffix in ('', '-wal', '-shm'):
				src = self._db_path() + suffix
				if os.path.exists(src):
					os.replace(src, q + suffix)
			return _open()

	_KNOWN_COLS = ('id', 'source', 'text', 'sha256', 'text_sha', 'start_line', 'end_line')

	def _chunk_key(self, c: dict) -> tuple[str, str]:
		return (str(c.get('source') or ''),
				str(c.get('text_sha') or _chunk_sha(c.get('text') or '')))

	def _merge_with(self, existing: list[dict]) -> list[dict]:
		"""Union stored chunks with this instance's snapshot by
		(source, text_sha), preserving stored order then new appends."""
		merged: dict[tuple[str, str], dict] = {}
		order: list[tuple[str, str]] = []
		for d in existing:
			k = self._chunk_key(d)
			merged[k] = d
			order.append(k)
		for c in self._chunks:
			k = self._chunk_key(c)
			if k not in merged:
				order.append(k)
			merged[k] = c
		return [merged[k] for k in order]

	@staticmethod
	def _row_to_chunk(d: dict) -> dict:
		d = dict(d)
		extra = json.loads(d.pop('extra') or '{}') if d.get('extra') else {}
		if isinstance(extra, dict):
			d.update(extra)
		return d

	def _save(self, merge: bool = True) -> None:
		if not self._persists():
			return
		# Transactional rewrite (same all-or-nothing guarantee the old
		# atomic JSON replace provided; batch() suppresses per-file
		# saves so this runs once per bulk ingest, not per document).
		# merge=True (ingest path): another instance/process may have
		# written since our snapshot — union by (source, text_sha)
		# under BEGIN IMMEDIATE so concurrent writers cannot silently
		# erase each other. merge=False (retag/clear paths) rewrites
		# authoritatively from memory.
		import sqlite3 as _sq

		def _row_of(c: dict) -> tuple:
			extra = {k: v for k, v in c.items() if k not in self._KNOWN_COLS}
			return (str(c.get('id') or ''), str(c.get('source') or ''), str(c.get('text') or ''),
					str(c.get('sha256') or ''), str(c.get('text_sha') or _chunk_sha(c.get('text') or '')),
					c.get('start_line'), c.get('end_line'),
					json.dumps(extra, default=str) if extra else '')

		if self._pg:
			from psycopg.rows import dict_row

			with self._lock, self._pg_connect() as conn:
				try:
					existing: list[dict] = []
					if merge:
						with conn.cursor(row_factory=dict_row) as cur:
							cur.execute(
								'SELECT id, source, text, sha256, text_sha, start_line, end_line, extra '
								'FROM kb_chunks ORDER BY seq')
							existing = [self._row_to_chunk(r) for r in cur.fetchall()]
					merged_list = self._merge_with(existing)
					with conn.cursor() as cur:
						cur.execute('DELETE FROM kb_chunks')
						cur.executemany(
							'INSERT INTO kb_chunks (seq, id, source, text, sha256, text_sha, '
							'start_line, end_line, extra) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)',
							[(i, *_row_of(c)) for i, c in enumerate(merged_list)])
					conn.commit()
				except Exception:
					conn.rollback()
					raise
			return

		with self._lock:
			conn = self._connect_db()
			try:
				conn.execute('BEGIN IMMEDIATE')
				existing = []
				if merge:
					try:
						existing = [self._row_to_chunk(dict(r)) for r in conn.execute(
							'SELECT id, source, text, sha256, text_sha, start_line, end_line, extra '
							'FROM chunks ORDER BY seq')]
					except _sq.Error:
						existing = []
				merged_list = self._merge_with(existing)
				conn.execute('DELETE FROM chunks')
				conn.executemany(
					'INSERT INTO chunks (seq, id, source, text, sha256, text_sha, start_line, end_line, extra) '
					'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
					[(i, *_row_of(c)) for i, c in enumerate(merged_list)])
				conn.commit()
			except Exception:
				conn.rollback()
				raise
			finally:
				conn.close()

	def _load(self) -> None:
		if self._pg:
			from psycopg.rows import dict_row

			with self._pg_connect() as conn, conn.cursor(row_factory=dict_row) as cur:
				cur.execute(
					'SELECT id, source, text, sha256, text_sha, start_line, end_line, extra '
					'FROM kb_chunks ORDER BY seq')
				rows = cur.fetchall()
			if rows:
				self._chunks = [self._row_to_chunk(r) for r in rows]
				return
			# Empty PG table: one-time legacy import (SQLite sibling or
			# JSON), persisted straight into PG.
			self._load_legacy()
			if self._chunks:
				self._save(merge=False)
			return
		self._load_legacy()

	def _load_legacy(self) -> None:
		if not self.store_path:
			return
		import sqlite3 as _sq

		db_path = self._db_path()
		if os.path.exists(db_path):
			try:
				with self._connect_db() as conn:
					rows = conn.execute(
						'SELECT id, source, text, sha256, text_sha, start_line, end_line, extra '
						'FROM chunks ORDER BY seq').fetchall()
				if rows:
					self._chunks = []
					for r in rows:
						d = dict(r)
						extra = json.loads(d.pop('extra') or '{}') if d.get('extra') else {}
						if isinstance(extra, dict):
							d.update(extra)
						self._chunks.append(d)
					return
				# Empty table may mean a crashed first write before the
				# legacy JSON was migrated — fall through to JSON below
				# rather than cementing an empty store over real data.
				_log_.warning('KB sqlite store %s exists but is empty; checking legacy JSON', db_path)
			except _sq.Error as exc:
				_log_.warning('Unreadable KB sqlite store %s (%s); falling back to legacy JSON',
							  db_path, exc)
		if not os.path.exists(self.store_path):
			return
		# Legacy JSON store: migrate in place on first SQLite-era load.
		with open(self.store_path) as f:
			content = f.read().strip()
		if content:
			# A truncated or half-written store used to raise here and make every
			# later ingestion call fail, with the parse error as the only clue.
			# Start empty and say which file to look at.
			try:
				data = json.loads(content)
				if not isinstance(data, list) or not all(isinstance(c, dict) for c in data):
					raise ValueError('chunk store JSON must be a list of chunk objects')
				self._chunks = data
			except (json.JSONDecodeError, ValueError) as exc:
				self._chunks = []
				_log_.warning('Unreadable chunk store %s, starting empty: %s', self.store_path, exc)
				return
			self._save(merge=False)
