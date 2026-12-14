# core/knowledge_ingestion.py
"""
Knowledge ingestion pipeline: PDF/DOCX/plain text/URL → text chunks → BM25 index.
Deduplicates by SHA-256 content hash. Optionally persists chunk store to JSON.
"""

from __future__ import annotations
import hashlib
import json
import logging
import os
import re
import threading
from pathlib import Path

_log_ = logging.getLogger('thuon.knowledge_ingestion')


def _chunk_text(text: str, size: int = 1000, overlap: int = 150) -> list[str]:
	# Heading-aware: markdown sections never share a chunk (a chunk that
	# straddles a heading mixes two topics and blurs citations), then
	# word-window within each section as before.
	sections: list[str] = []
	current: list[str] = []
	for line in str(text or '').splitlines():
		if re.match(r'#{1,6}\s', line) and current:
			sections.append('\n'.join(current))
			current = [line]
		else:
			current.append(line)
	if current:
		sections.append('\n'.join(current))
	chunks: list[str] = []
	for section in sections:
		words = section.split()
		i = 0
		while i < len(words):
			chunks.append(' '.join(words[i:i + size]))
			i += size - overlap
	return [c for c in chunks if len(c.strip()) > 50]


def _extract_pdf(path: str) -> str:
	from pypdf import PdfReader
	reader = PdfReader(path)
	return '\n\n'.join(p.extract_text() or '' for p in reader.pages)


def _extract_docx(path: str) -> str:
	from docx import Document
	doc = Document(path)
	return '\n'.join(p.text for p in doc.paragraphs)


def _extract_url(url: str) -> str:
	try:
		import trafilatura
		downloaded = trafilatura.fetch_url(url)
		if downloaded:
			text = trafilatura.extract(downloaded)
			if text:
				return text
	except ImportError:
		pass
	import requests
	from bs4 import BeautifulSoup
	r = requests.get(url, timeout=15, headers={'User-Agent': 'Thuon/1.0'})
	r.raise_for_status()
	soup = BeautifulSoup(r.text, 'html.parser')
	for tag in soup(['script', 'style', 'nav', 'footer', 'header']):
		tag.decompose()
	return soup.get_text('\n', strip=True)[:20000]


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

	def __init__(self, store_path: str | None = None):
		self.store_path = store_path
		self._chunks: list[dict] = []
		self._index = None
		self._lock = threading.RLock()
		if store_path and os.path.exists(store_path):
			self._load()

	# ── Ingest ───────────────────────────────────────────────────────────────

	def ingest_text(self, text: str, source: str = 'text') -> dict:
		# Locked load-modify-save: concurrent ingests on one pipeline
		# instance cannot lose each other's chunks.
		with self._lock:
			sha = hashlib.sha256(text.encode()).hexdigest()
			if any(c['sha256'] == sha for c in self._chunks):
				return {'status': 'duplicate', 'source': source, 'sha256': sha}
			chunks = _chunk_text(text)
			added = 0
			for i, chunk in enumerate(chunks):
				self._chunks.append({
					'id':     f'{sha[:8]}-{i}',
					'source': source,
					'text':   chunk,
					'sha256': sha,
				})
				added += 1
			if added > 0:
				self._index = None
			if self.store_path:
				self._save()
			return {'status': 'ok', 'source': source, 'chunks_added': added, 'sha256': sha}

	def ingest_file(self, path: str) -> dict:
		ext = Path(path).suffix.lower()
		if ext == '.pdf':
			text = _extract_pdf(path)
		elif ext in ('.docx', '.doc'):
			text = _extract_docx(path)
		else:
			with open(path, encoding='utf-8', errors='replace') as f:
				text = f.read()
		return self.ingest_text(text, source=path)

	def ingest_url(self, url: str) -> dict:
		text = _extract_url(url)
		return self.ingest_text(text, source=url)

	# ── Search ───────────────────────────────────────────────────────────────

	def search(self, query: str, top_k: int = 5) -> list[dict]:
		if not self._chunks:
			return []
		self._ensure_index()
		if self._index is None:
			return []
		tokenized_query = query.lower().split()
		scores = self._index.get_scores(tokenized_query)
		ranked = sorted(zip(scores, self._chunks, strict=False), key=lambda x: -x[0])
		return [
			{'score': float(score), 'source': c['source'], 'text': c['text']}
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
			if changed and self.store_path:
				self._save()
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
			self._index = None
			if self.store_path and os.path.exists(self.store_path):
				os.remove(self.store_path)

	# ── Internal ─────────────────────────────────────────────────────────────

	def _ensure_index(self) -> None:
		if self._index is None:
			from rank_bm25 import BM25Okapi
			tokenized = [c['text'].lower().split() for c in self._chunks]
			self._index = BM25Okapi(tokenized)

	def _save(self) -> None:
		if not self.store_path:
			return
		# Atomic replace: a crash mid-write can never leave a truncated
		# store that the next load would silently discard as empty.
		tmp = f'{self.store_path}.tmp{os.getpid()}-{threading.get_ident()}'
		with open(tmp, 'w') as f:
			json.dump(self._chunks, f)
		os.replace(tmp, self.store_path)

	def _load(self) -> None:
		if not self.store_path:
			return
		with open(self.store_path) as f:
			content = f.read().strip()
		if content:
			# A truncated or half-written store used to raise here and make every
			# later ingestion call fail, with the parse error as the only clue.
			# Start empty and say which file to look at.
			try:
				self._chunks = json.loads(content)
			except json.JSONDecodeError as exc:
				self._chunks = []
				_log_.warning('Unreadable chunk store %s, starting empty: %s', self.store_path, exc)
