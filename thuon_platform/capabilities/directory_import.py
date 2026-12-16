# capabilities/directory_import.py
"""General directory import into the KB: walk a tree (Obsidian vault,
iCloud Notes export, document folders), extract text per file type, and
ingest normalized markdown copies under company/imports/<label>/ —
so the hourly reload re-ingests them (BM25) and vectors sync along.

Resumable: existing target files are skipped. Excluded dir names prune
build/cache trees (.git, .lake, .obsidian, node_modules...). Extractors:
md/txt direct, docx/pdf via knowledge_ingestion, xlsx via openpyxl,
pptx via slide-XML text nodes, epub via OPF spine XHTML text.
"""

import re
import time
import zipfile
from html import unescape as _unescape
from pathlib import Path

from core.capability_support import require_text

_EXCLUDE_DIRS = {'.git', '.obsidian', '.lake', 'node_modules', '__pycache__', '.venv', '.trash'}
from core.image_index import RASTER_SUFFIXES

_DEFAULT_INCLUDE = 'md,txt,docx,pdf,xlsx,pptx,epub,png,jpg,jpeg,gif,webp,bmp,tif,tiff,svg,mp3,wav,flac,ogg,m4a'
_AUDIO_SUFFIXES = {'.mp3', '.wav', '.flac', '.ogg', '.m4a'}


def _extract_xlsx(path: Path) -> str:
	from openpyxl import load_workbook

	wb = load_workbook(str(path), read_only=True, data_only=True)
	parts: list[str] = []
	for ws in wb.worksheets:
		parts.append(f'## Sheet: {ws.title}')
		for row in ws.iter_rows(values_only=True):
			cells = [str(c) for c in row if c is not None]
			if cells:
				parts.append(' | '.join(cells))
	wb.close()
	return '\n'.join(parts)


def _extract_pptx(path: Path) -> str:
	parts: list[str] = []
	with zipfile.ZipFile(str(path)) as zf:
		for name in sorted(n for n in zf.namelist() if n.startswith('ppt/slides/slide')):
			xml = zf.read(name).decode('utf-8', errors='replace')
			texts = [_unescape(t) for t in re.findall(r'<a:t>([^<]+)</a:t>', xml)]
			if texts:
				parts.append(' '.join(texts))
	return '\n'.join(parts)


def _strip_xhtml(xml: str) -> str:
	text = re.sub(r'<(script|style)\b[^>]*>.*?</\1>', ' ', xml, flags=re.I | re.S)
	text = re.sub(r'<br\s*/?>', '\n', text, flags=re.I)
	text = re.sub(r'</(p|div|h[1-6]|li|tr|section|article)>', '\n', text, flags=re.I)
	text = re.sub(r'<[^>]+>', '', text)
	text = _unescape(text)
	lines = [' '.join(ln.split()) for ln in text.splitlines()]
	return '\n'.join(ln for ln in lines if ln.strip()).strip()


def _extract_epub(path: Path) -> str:
	"""EPUB -> text in OPF spine order (fallback: sorted XHTML entries)."""
	with zipfile.ZipFile(str(path)) as zf:
		names = zf.namelist()
		opf_name = None
		try:
			container = zf.read('META-INF/container.xml').decode('utf-8', errors='replace')
			m = re.search(r'full-path="([^"]+\.opf)"', container)
			if m:
				opf_name = m.group(1)
		except KeyError:
			pass
		if opf_name is None:
			opf_name = next((n for n in names if n.lower().endswith('.opf')), None)
		ordered: list[str] = []
		title = ''
		if opf_name and opf_name in names:
			opf = zf.read(opf_name).decode('utf-8', errors='replace')
			tm = re.search(r'<dc:title[^>]*>([^<]+)</dc:title>', opf)
			title = tm.group(1).strip() if tm else ''
			manifest = {
				m.group(1): m.group(2)
				for m in re.finditer(r'<item\b[^>]*\bid="([^"]+)"[^>]*\bhref="([^"]+)"', opf)
			}
			base = opf_name.rsplit('/', 1)[0] + '/' if '/' in opf_name else ''
			for ref in re.findall(r'<itemref\b[^>]*\bidref="([^"]+)"', opf):
				href = manifest.get(ref)
				if href:
					ordered.append(base + href.split('#')[0])
		if not ordered:
			ordered = sorted(n for n in names
							 if n.lower().endswith(('.xhtml', '.html', '.htm')))
		parts = [f'# {title}'] if title else []
		for name in ordered:
			if name not in names:
				continue
			text = _strip_xhtml(zf.read(name).decode('utf-8', errors='replace'))
			if text:
				parts.append(text)
	return '\n\n'.join(parts).strip()


def extract_file_text(path: Path) -> str:
	suffix = path.suffix.lower().lstrip('.')
	if suffix == 'pdf':
		from core.knowledge_ingestion import _extract_pdf

		return _extract_pdf(str(path))
	if suffix in ('docx', 'doc'):
		from core.knowledge_ingestion import _extract_docx

		return _extract_docx(str(path))
	if suffix == 'xlsx':
		return _extract_xlsx(path)
	if suffix == 'pptx':
		return _extract_pptx(path)
	if suffix == 'epub':
		return _extract_epub(path)
	if f'.{suffix}' in _AUDIO_SUFFIXES:
		# Audio recordings become transcript sources (local Cohere STT).
		from core.transcribe import transcribe_file

		return str(transcribe_file(path).get('text') or '')
	return path.read_text(encoding='utf-8', errors='replace')


def _iter_files(root: Path, include: set[str]):
	for dirpath, dirnames, filenames in os_walk(root):
		dirnames[:] = [d for d in dirnames if d not in _EXCLUDE_DIRS and not d.startswith('.icloud')]
		for name in sorted(filenames):
			suffix = Path(name).suffix.lower().lstrip('.')
			if suffix in include:
				yield Path(dirpath) / name


def os_walk(root: Path):
	import os

	yield from os.walk(root)


class DirectoryImportCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def import_directory(self, path: str = '', include: str = '', label: str = 'import',
						 limit: int = 0, dry_run: str = 'false') -> dict:
		"""Import a directory tree into the company KB under imports/<label>/.

		include: comma-separated suffixes (default md,txt,docx,pdf,xlsx,pptx,epub,...).
		limit: max files to process (0 = all matched). dry_run=true counts only.
		"""
		require_text(path=path)
		root = Path(str(path)).expanduser()
		if not root.is_dir():
			return {'status': 'error', 'error': f'directory not found: {root}'}
		include_set = {s.strip().lower().lstrip('.') for s in str(include or _DEFAULT_INCLUDE).split(',') if s.strip()}
		label_slug = re.sub(r'[^A-Za-z0-9_-]+', '-', str(label or 'import').lower()).strip('-') or 'import'
		dry = str(dry_run or 'false').strip().lower() in ('true', '1', 'yes')

		files = list(_iter_files(root, include_set))
		matched = len(files)
		cap_n = int(limit or 0)
		if cap_n > 0:
			files = files[:cap_n]
		if dry:
			words = 0
			for f in files:
				try:
					words += len(extract_file_text(f).split())
				except Exception:
					pass
			return {'status': 'success', 'dry_run': True, 'source': str(root), 'matched': matched,
					'selected': len(files), 'estimated_words': words,
					'estimated_chunks': int(words / 850)} if words else {
						'status': 'success', 'dry_run': True, 'source': str(root), 'matched': matched,
						'selected': len(files), 'estimated_words': 0, 'estimated_chunks': 0}

		from core.company_profile import get_company_profile

		profile = get_company_profile()
		started = time.time()
		imported = 0
		skipped_existing = 0
		chunks_added = 0
		failures: list[dict] = []
		with profile.batch():
			for f in files:
				rel = f.relative_to(root)
				target_rel = f'{label_slug}/{rel.with_suffix(".md")}'
				target = profile.profile_dir / 'imports' / target_rel
				if target.exists():
					skipped_existing += 1
					continue
				if f.suffix.lower() in RASTER_SUFFIXES or f.suffix.lower() == '.svg':
					# Images/drawings: OCR + metadata sidecar into the KB and a
					# CLIP vector (visual search), instead of text extraction.
					try:
						from core.image_index import process_image, slug_for

						res = process_image(f, profile, f'{label_slug}/images/{slug_for(f)}.md')
						chunks_added += int(res.get('chunks_added') or 0)
						imported += 1
					except Exception as exc:
						failures.append({'file': str(rel), 'error': f'image ingest failed: {str(exc)[:150]}'})
					continue
				try:
					text = extract_file_text(f)
				except Exception as exc:
					failures.append({'file': str(rel), 'error': f'{type(exc).__name__}: {str(exc)[:150]}'})
					continue
				if not str(text or '').strip():
					failures.append({'file': str(rel), 'error': 'no text extracted'})
					continue
				content = f'# {rel.as_posix()}\n\nSource: {f}\n\n{text}\n'
				try:
					res = profile.ingest_document(target_rel, content)
					chunks_added += int(res.get('chunks_added') or 0)
					imported += 1
				except Exception as exc:
					failures.append({'file': str(rel), 'error': f'ingest failed: {str(exc)[:150]}'})
		return {'status': 'success', 'source': str(root), 'label': label_slug,
				'matched': matched, 'selected': len(files), 'imported': imported,
				'skipped_existing': skipped_existing, 'chunks_added': chunks_added,
				'failed': len(failures), 'failures_sample': failures[:10],
				'elapsed_s': round(time.time() - started, 1)}

	def import_joplin(self, db_path: str = '', label: str = 'joplin') -> dict:
		"""Import a Joplin notes database (joplin.db sqlite export):
		each non-trashed note becomes imports/<label>/joplin-<slug>.md
		via the profile (BM25 + vectors, re-import deduped)."""
		require_text(db_path=db_path)
		import sqlite3 as _sq

		p = Path(str(db_path)).expanduser()
		if not p.is_file():
			return {'status': 'error', 'error': f'joplin db not found: {db_path}'}
		try:
			conn = _sq.connect(str(p))
			conn.row_factory = _sq.Row
			tables = {r[0] for r in conn.execute(
				"SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
			if 'notes' not in tables:
				conn.close()
				return {'status': 'error', 'error': 'not a Joplin database (no notes table)'}
			cols = {r[1] for r in conn.execute('PRAGMA table_info(notes)').fetchall()}
			folder_names: dict[str, str] = {}
			if 'folders' in tables:
				try:
					for r in conn.execute('SELECT id, title FROM folders').fetchall():
						folder_names[str(r['id'])] = str(r['title'] or '')
				except Exception:
					folder_names = {}
			where = 'WHERE (deleted_time IS NULL OR deleted_time = 0)' if 'deleted_time' in cols else ''
			order = 'user_updated_time' if 'user_updated_time' in cols else 'id'
			notes = conn.execute(f'SELECT * FROM notes {where} ORDER BY {order}').fetchall()
			rows = [dict(r) for r in notes]
			conn.close()
		except Exception as exc:
			return {'status': 'error', 'error': f'{type(exc).__name__}: {str(exc)[:200]}'}

		from core.company_profile import get_company_profile

		profile = get_company_profile()
		label_slug = re.sub(r'[^A-Za-z0-9_-]+', '-', str(label or 'joplin').lower()).strip('-') or 'joplin'
		imported = 0
		chunks_added = 0
		failures: list[dict] = []
		with profile.batch():
			for row in rows:
				title = str(row.get('title') or 'Untitled').strip() or 'Untitled'
				body = str(row.get('body') or '')
				if not body.strip():
					continue
				slug = re.sub(r'[^A-Za-z0-9_-]+', '-', title.lower()).strip('-')[:48] or 'note'
				folder = folder_names.get(str(row.get('parent_id') or ''), '')
				rel = f'{label_slug}/joplin-{slug}.md'
				content = f'# {title}\n'
				if folder:
					content += f'\nFolder: {folder}\n'
				content += f'\n{body}\n'
				try:
					res = profile.ingest_document(rel, content)
					chunks_added += int(res.get('chunks_added') or 0)
					imported += 1
				except Exception as exc:
					failures.append({'title': title[:80], 'error': str(exc)[:150]})
		return {'status': 'success', 'imported': imported, 'chunks_added': chunks_added,
				'failed': len(failures), 'failures_sample': failures[:5]}

	def status(self) -> dict:
		return {'status': 'success', 'configured': True}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'directory_import': {'description': 'Import a whole directory tree (Obsidian vault, iCloud Notes export, document '
	                'folders) into the KB: extracts md/txt/docx/pdf/xlsx/pptx text, stores normalized '
	                'markdown under company/imports/<label>/, BM25 + vector indexed. Resumable, '
	                'dry-run countable.',
	 'method': 'import_directory',
	 'params': [{'name': 'path',
	             'type': 'str',
	             'required': True,
	             'default': '',
	             'description': 'Directory to import'},
	            {'name': 'include',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Comma-separated suffixes (default md,txt,docx,pdf,xlsx,pptx,epub,...)'},
	            {'name': 'label',
	             'type': 'str',
	             'required': False,
	             'default': 'import',
	             'description': 'Subdirectory label under company/imports/'},
	            {'name': 'limit',
	             'type': 'int',
	             'required': False,
	             'default': 0,
	             'description': 'Max files to process (0 = all matched)'},
	            {'name': 'dry_run',
	             'type': 'str',
	             'required': False,
	             'default': 'false',
	             'description': 'true = count files/words/chunks without writing'}],
	 'deps': [],
	 'module': 'capabilities.directory_import',
	 'class': 'DirectoryImportCap',
	 'category': 'research',
	 'builder': True,
	 'effects': 'write',
	 'method_effects': {'import_joplin': 'write'}},
}
