# core/rag_index.py
"""
Retrieval over the Thuon system itself: capability registry entries,
capability/core source code, docs, and the SKILL.md corpus.

Used by the chat surfaces (capability-page bottom chat, home chat) so the
model can answer "how does X work / where is Y / which capability…"
grounded in the actual codebase and docs, with citations.

Index is built lazily and rebuilt when any source file's mtime changes.
Search is BM25 over word tokens — no embeddings, no external service.
"""

import ast
import math
import re
from collections import Counter
from pathlib import Path

_THUON = Path(__file__).resolve().parent.parent
_ROOT = _THUON.parent
_TOKEN_RE = re.compile(r'[a-z0-9]+')
_STOPWORDS = {
	'a', 'an', 'the', 'is', 'are', 'was', 'were', 'be', 'been', 'of', 'to', 'in',
	'on', 'for', 'and', 'or', 'with', 'by', 'at', 'from', 'as', 'it', 'this',
	'that', 'these', 'those', 'i', 'you', 'me', 'my', 'your', 'we', 'our',
	'how', 'what', 'which', 'where', 'when', 'why', 'who', 'does', 'do', 'can',
	'could', 'should', 'would', 'tell', 'about', 'explain', 'show', 'give',
}


def _tokens(text: str) -> list[str]:
	return [t for t in _TOKEN_RE.findall(str(text or '').lower()) if t not in _STOPWORDS and len(t) > 1]


class _Chunk:
	__slots__ = ('source', 'title', 'path', 'text', 'freq', 'length')

	def __init__(self, source: str, title: str, path: str, text: str):
		self.source = source
		self.title = title
		self.path = path
		self.text = text
		self.freq = Counter(_tokens(text))
		self.length = max(1, sum(self.freq.values()))


class RAGIndex:
	def __init__(self):
		self.chunks: list[_Chunk] = []
		self._df: Counter = Counter()
		self._avgdl = 1.0
		self._signature: tuple | None = None
		self._files: list[Path] = []

	def _source_files(self) -> list[Path]:
		files: list[Path] = []
		for base, pattern in ((_THUON / 'capabilities', '*.py'), (_THUON / 'core', '*.py')):
			if base.exists():
				files.extend(sorted(base.glob(pattern)))
		docs = sorted((_ROOT / 'docs').glob('*.md')) if (_ROOT / 'docs').exists() else []
		synth = sorted((_ROOT / 'docs' / 'research').glob('*/SYNTHESIS.md')) if (_ROOT / 'docs' / 'research').exists() else []
		files.extend(docs)
		files.extend(synth)
		if (_ROOT / 'README.md').exists():
			files.append(_ROOT / 'README.md')
		for root in (_THUON / 'skills',):
			if root.exists():
				files.extend(sorted(root.rglob('SKILL.md')))
		return files

	def _file_signature(self, files: list[Path]) -> tuple:
		sig = []
		for f in files:
			try:
				st = f.stat()
				sig.append((str(f), st.st_mtime_ns, st.st_size))
			except OSError:
				continue
		return tuple(sig)

	def ensure_built(self) -> None:
		files = self._source_files()
		sig = self._file_signature(files)
		registry_sig = self._registry_signature()
		if self._signature == (sig, registry_sig) and self.chunks:
			return
		self.chunks = []
		for f in files:
			try:
				self.chunks.extend(self._chunk_file(f))
			except Exception:
				continue
		self.chunks.extend(self._registry_chunks())
		self._df = Counter()
		for chunk in self.chunks:
			for token in chunk.freq:
				self._df[token] += 1
		self._avgdl = (sum(c.length for c in self.chunks) / len(self.chunks)) if self.chunks else 1.0
		self._signature = (sig, registry_sig)

	def _registry_signature(self) -> str:
		# Hash the serialized registry contents: editing an existing
		# capability's description/params must invalidate cached chunks,
		# not just adding/removing one.
		try:
			import hashlib
			import json as _json

			from interfaces.web_app import CAPABILITY_REGISTRY
			blob = _json.dumps(CAPABILITY_REGISTRY, sort_keys=True, default=str)
			return hashlib.sha256(blob.encode('utf-8', errors='replace')).hexdigest()[:16]
		except Exception:
			return 'none'

	# ── Chunk builders ────────────────────────────────────────────────────

	def _chunk_file(self, path: Path) -> list[_Chunk]:
		rel = str(path.relative_to(_ROOT)) if path.is_relative_to(_ROOT) else str(path)
		text = path.read_text(encoding='utf-8', errors='replace')
		if path.suffix == '.py':
			return self._chunk_python(rel, text)
		if path.name == 'SKILL.md':
			return self._chunk_markdown(rel, text, source='skill', split_chars=3500)
		return self._chunk_markdown(rel, text, source='docs', split_chars=3000)

	def _chunk_python(self, rel: str, text: str) -> list[_Chunk]:
		chunks: list[_Chunk] = []
		try:
			tree = ast.parse(text)
		except SyntaxError:
			return [_Chunk('code', rel, rel, text[:3500])]
		module_doc = ast.get_docstring(tree) or ''
		if module_doc:
			chunks.append(_Chunk('code', f'{rel} (module)', rel, module_doc))
		for node in tree.body:
			if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
				segment = ast.get_source_segment(text, node) or ''
				if segment:
					chunks.append(_Chunk('code', f'{rel}::{node.name}', rel, segment[:4500]))
		if not chunks:
			chunks.append(_Chunk('code', rel, rel, text[:3500]))
		return chunks

	def _chunk_markdown(self, rel: str, text: str, source: str, split_chars: int) -> list[_Chunk]:
		chunks: list[_Chunk] = []
		title = rel
		buf: list[str] = []

		def flush():
			joined = '\n'.join(buf).strip()
			if len(joined) > 40:
				chunks.append(_Chunk(source, title, rel, joined[:split_chars]))
			buf.clear()

		for line in text.splitlines():
			m = re.match(r'#{1,4}\s+(.+)', line)
			if m and buf:
				flush()
				title = f'{rel} — {m.group(1).strip()}'
			buf.append(line)
			if sum(len(x) for x in buf) > split_chars:
				flush()
		flush()
		return chunks or [_Chunk(source, rel, rel, text[:split_chars])]

	def _registry_chunks(self) -> list[_Chunk]:
		chunks: list[_Chunk] = []
		try:
			from interfaces.web_app import CAPABILITY_REGISTRY, _CATEGORY_MAP
		except Exception:
			return chunks
		try:
			from thuon import _REGISTRY as _facade
		except Exception:
			_facade = {}
		for name, cfg in CAPABILITY_REGISTRY.items():
			params = cfg.get('params') or []
			param_lines = '\n'.join(
				f"- {p['name']} ({p.get('type', 'str')}{', required' if p.get('required') else ''}"
				f"{', default=' + str(p['default']) if 'default' in p else ''}): {p.get('description') or ''}"
				for p in params
			)
			keywords = ', '.join((_facade.get(name) or {}).get('keywords') or [])
			text = (
				f'Capability: {name}\n'
				f"Description: {cfg.get('description') or ''}\n"
				f"Category: {_CATEGORY_MAP.get(name, 'other')}\n"
				f"Entry point: {cfg.get('module')}.{cfg.get('class')}.{cfg.get('method')}\n"
				f"Dependencies: {', '.join(cfg.get('deps') or [])}\n"
				f'Keywords: {keywords}\n'
				f'Parameters:\n{param_lines or "(none)"}'
			)
			chunks.append(_Chunk('capability', f'Capability: {name}', f'capability:{name}', text))
		return chunks

	# ── Search ────────────────────────────────────────────────────────────

	def search(self, query: str, top_k: int = 8) -> list[dict]:
		self.ensure_built()
		tokens = _tokens(query)
		if not tokens or not self.chunks:
			return []
		k1, b = 1.5, 0.75
		n_docs = len(self.chunks)
		scored: list[tuple[float, _Chunk]] = []
		for chunk in self.chunks:
			score = 0.0
			for token in tokens:
				tf = chunk.freq.get(token, 0)
				if not tf:
					continue
				df = self._df.get(token, 0)
				idf = math.log(1 + (n_docs - df + 0.5) / (df + 0.5))
				score += idf * (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * chunk.length / self._avgdl))
			# Path/title affinity: a doc *named* for the query topic should not
			# lose to incidental term density elsewhere (e.g. a guide called
			# creating-capabilities.md vs code full of the word "register").
			# Light prefix stemming (creating ~ created) via 5-char prefixes.
			path_tokens = _tokens(chunk.path) + _tokens(chunk.title)
			for token in tokens:
				df = self._df.get(token, 0)
				if not df:
					continue
				idf = math.log(1 + (n_docs - df + 0.5) / (df + 0.5))
				for pt in path_tokens:
					if pt == token or (len(pt) >= 5 and len(token) >= 5 and pt[:5] == token[:5]):
						score += idf * 1.5
						break
			# Exact name/title matches get a strong boost.
			q = query.lower()
			if chunk.title.lower() == q or q in chunk.title.lower():
				score += 5.0
			if score > 0:
				scored.append((score, chunk))
		scored.sort(key=lambda p: -p[0])
		return [
			{'score': round(score, 3), 'source': c.source, 'title': c.title, 'path': c.path, 'text': c.text}
			for score, c in scored[:top_k]
		]

	def stats(self) -> dict:
		self.ensure_built()
		by_source: Counter = Counter(c.source for c in self.chunks)
		return {'chunks': len(self.chunks), 'by_source': dict(by_source)}


_index = RAGIndex()


def search_system(query: str, top_k: int = 8) -> list[dict]:
	return _index.search(query, top_k=top_k)


def format_context(results: list[dict], per_chunk_chars: int = 1200, total_chars: int = 9000) -> str:
	parts: list[str] = []
	used = 0
	for r in results:
		text = (r.get('text') or '')[:per_chunk_chars]
		if used + len(text) > total_chars:
			text = text[:max(0, total_chars - used)]
		if not text:
			break
		parts.append(f"[{r.get('title')}] ({r.get('path')})\n{text}")
		used += len(text)
	return '\n\n---\n\n'.join(parts)
