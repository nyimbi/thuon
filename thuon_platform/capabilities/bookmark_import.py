# capabilities/bookmark_import.py
"""Chrome bookmark import: fetch the actual pages bookmarks point to and
ingest their text into the company KB (BM25 + vectors).

Resumable by design: each page lands as company/bookmarks/<slug>-<urlhash>.md;
re-runs skip URLs whose file already exists. Dead pages and fetch errors are
recorded in the result, never fatal. Folder-substring and since-year filters
keep big imports sliceable. Fetching is plain HTTP extraction (trafilatura
via knowledge_ingestion) — JS-rendered pages may yield little text; that is
recorded honestly via the extracted char count.
"""

import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core.capability_support import clamp

_CHROME_EPOCH = datetime(1601, 1, 1, tzinfo=timezone.utc)


def default_bookmarks_path(profile: str = 'Default') -> Path:
	name = str(profile or 'Default')
	return Path.home() / 'Library' / 'Application Support' / 'Google' / 'Chrome' / name / 'Bookmarks'


def _chrome_date(value) -> str:
	try:
		us = int(value)
	except (TypeError, ValueError):
		return ''
	if us <= 0:
		return ''
	try:
		return (_CHROME_EPOCH + timedelta(microseconds=us)).date().isoformat()
	except (OverflowError, OSError, ValueError):
		return ''


def parse_bookmarks(data: dict) -> list[dict]:
	"""Flatten Chrome roots into [{title, url, folder, date_added}]."""
	out: list[dict] = []

	def walk(node, folder_path: str) -> None:
		if not isinstance(node, dict):
			return
		if node.get('type') == 'url':
			url = str(node.get('url') or '')
			if url.startswith(('http://', 'https://')):
				out.append({'title': str(node.get('name') or url)[:300], 'url': url,
							'folder': folder_path, 'date_added': _chrome_date(node.get('date_added'))})
		elif node.get('type') == 'folder':
			here = f"{folder_path}/{node.get('name') or ''}".strip('/')
			for child in node.get('children') or []:
				walk(child, here)

	roots = data.get('roots') if isinstance(data, dict) else None
	for root_name, root in (roots or {}).items():
		walk(root, root_name)
	return out


def bookmark_filename(title: str, url: str) -> str:
	slug = re.sub(r'[^A-Za-z0-9_-]+', '-', str(title or 'bookmark').lower()).strip('-')[:48] or 'bookmark'
	return f"{slug}-{hashlib.sha1(str(url).encode()).hexdigest()[:8]}.md"


def _extract_page(url: str) -> str:
	from core.knowledge_ingestion import _extract_url

	return _extract_url(url)


class BookmarkImportCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def import_bookmarks(self, file_path: str = '', limit: int = 0, folder: str = '',
						 fetch_content: str = 'true', concurrency: int = 4,
						 dry_run: str = 'false') -> dict:
		"""Import Chrome bookmarks (optionally fetching page content) into the KB.

		file_path: Chrome Bookmarks JSON (default: Default profile).
		limit: max bookmarks to process (0 = all matched).
		folder: only bookmarks whose folder path contains this substring.
		fetch_content: 'false' imports title/url/folder metadata only (no HTTP).
		dry_run: 'true' lists matches without fetching or writing.
		"""
		path = Path(str(file_path)).expanduser() if str(file_path or '').strip() else default_bookmarks_path()
		if not path.is_file():
			return {'status': 'error', 'error': f'Chrome Bookmarks file not found: {path}'}
		try:
			data = json.loads(path.read_text(encoding='utf-8', errors='replace'))
		except Exception as exc:
			return {'status': 'error', 'error': f'could not parse Bookmarks JSON: {str(exc)[:200]}'}

		bookmarks = parse_bookmarks(data)
		if folder:
			needle = str(folder).lower()
			bookmarks = [b for b in bookmarks if needle in b['folder'].lower()]
		seen: set[str] = set()
		unique: list[dict] = []
		for b in bookmarks:
			if b['url'] not in seen:
				seen.add(b['url'])
				unique.append(b)
		matched = len(unique)
		cap_n = int(limit or 0)
		if cap_n > 0:
			unique = unique[:cap_n]

		fetch = str(fetch_content or 'true').strip().lower() not in ('false', '0', 'no')
		dry = str(dry_run or 'false').strip().lower() in ('true', '1', 'yes')
		result: dict = {'status': 'success', 'source_file': str(path), 'matched': matched,
						'selected': len(unique), 'dry_run': dry, 'fetch_content': fetch}
		if dry:
			result['bookmarks'] = unique[:50]
			return result

		from core.company_profile import get_company_profile

		profile = get_company_profile()
		bookmarks_dir = profile.profile_dir / 'bookmarks'
		bookmarks_dir.mkdir(parents=True, exist_ok=True)

		started = time.time()
		fetched_ok = 0
		skipped_existing = 0
		chunks_added = 0
		failures: list[dict] = []

		def _target(bm: dict) -> Path:
			return bookmarks_dir / bookmark_filename(bm['title'], bm['url'])

		todo = []
		for bm in unique:
			if _target(bm).exists():
				skipped_existing += 1
			else:
				todo.append(bm)

		def _ingest(bm: dict, text: str) -> int:
			body = (f"# {bm['title']}\n\nSource: {bm['url']}\nFolder: {bm['folder']}\n"
					f"Added: {bm['date_added']}\n\n{text}\n")
			res = profile.ingest_page(_target(bm).name, body)
			return int(res.get('chunks_added') or 0)

		if fetch and todo:
			workers = int(clamp(concurrency, 1, 8, default=4))
			with ThreadPoolExecutor(max_workers=workers) as pool:
				futures = {pool.submit(_extract_page, bm['url']): bm for bm in todo}
				for fut in as_completed(futures):
					bm = futures[fut]
					try:
						text = fut.result(timeout=60)
					except Exception as exc:
						failures.append({'url': bm['url'], 'error': f'{type(exc).__name__}: {str(exc)[:150]}'})
						continue
					if not str(text or '').strip():
						failures.append({'url': bm['url'], 'error': 'no text extracted (empty/JS-only page)'})
						continue
					try:
						chunks_added += _ingest(bm, str(text))
						fetched_ok += 1
					except Exception as exc:
						failures.append({'url': bm['url'], 'error': f'ingest failed: {str(exc)[:150]}'})
		elif todo:
			for bm in todo:
				meta_text = f"Bookmark: {bm['title']}\nURL: {bm['url']}\nFolder: {bm['folder']}"
				try:
					chunks_added += _ingest(bm, meta_text)
					fetched_ok += 1
				except Exception as exc:
					failures.append({'url': bm['url'], 'error': str(exc)[:150]})

		result.update({'fetched_ok': fetched_ok, 'skipped_existing': skipped_existing,
					   'chunks_added': chunks_added, 'failed': len(failures),
					   'failures_sample': failures[:10], 'elapsed_s': round(time.time() - started, 1)})
		return result

	def status(self) -> dict:
		path = default_bookmarks_path()
		return {'status': 'success', 'configured': path.is_file(), 'bookmarks_file': str(path)}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'bookmark_import': {'description': 'Import Chrome bookmarks and fetch the pages they point to into the KB (BM25 + '
	                'vectors): resumable bulk import with folder filters, dead-link failures recorded, '
	                'dry-run available.',
	 'method': 'import_bookmarks',
	 'params': [{'name': 'file_path',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Chrome Bookmarks JSON path (defaults to the Default profile)'},
	            {'name': 'limit',
	             'type': 'int',
	             'required': False,
	             'default': 0,
	             'description': 'Max bookmarks to process (0 = all matched)'},
	            {'name': 'folder',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Only bookmarks whose folder path contains this substring'},
	            {'name': 'fetch_content',
	             'type': 'str',
	             'required': False,
	             'default': 'true',
	             'description': 'true = fetch page text; false = metadata only'},
	            {'name': 'concurrency',
	             'type': 'int',
	             'required': False,
	             'default': 4,
	             'description': 'Parallel fetches (1-8)'},
	            {'name': 'dry_run',
	             'type': 'str',
	             'required': False,
	             'default': 'false',
	             'description': 'true = list matches without fetching or writing'}],
	 'deps': [],
	 'module': 'capabilities.bookmark_import',
	 'class': 'BookmarkImportCap',
	 'category': 'research',
	 'builder': True,
	 'effects': 'write'},
}
