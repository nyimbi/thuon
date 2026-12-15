import os
import re
import tempfile
from typing import Any

from core.capability_support import clamp
from core.settings_manager import get_settings

_DEFAULT_MAX_BYTES = 50 * 1024 * 1024
_RANGE = re.compile(r'^(\d+)(?:\s*-\s*(\d+))?$')


def _max_bytes() -> int:
	"""
	Size cap, configurable via tools.pdf_extractor.max_bytes.

	The 50 MB default bounds memory and parse time for an unauthenticated
	local API; raise it for a deployment that handles larger documents.
	Clamped to [1 MB, 1 GB] so a typo cannot disable the guard.
	"""
	try:
		configured = int(get_settings().get_setting('tools.pdf_extractor.max_bytes', _DEFAULT_MAX_BYTES))
	except (TypeError, ValueError):
		configured = _DEFAULT_MAX_BYTES
	return int(clamp(configured, 1_048_576, 1_073_741_824, default=_DEFAULT_MAX_BYTES))


def _page_indices(page_range: str, max_pages: int, total: int) -> list[int]:
	"""Resolve 1-based page selection into 0-based indices, or raise."""
	if page_range:
		match = _RANGE.match(str(page_range).strip())
		if not match:
			raise ValueError(f'invalid page_range {page_range!r}; use N or N-M')
		start = int(match.group(1))
		end = int(match.group(2) or start)
		if start < 1 or end < start:
			raise ValueError(f'invalid page_range {page_range!r}; pages are 1-based and end >= start')
		if start > total:
			raise ValueError(f'page_range starts at {start} but the PDF has {total} pages')
		return list(range(start - 1, min(end, total)))
	max_pages = int(clamp(max_pages, 0, 1000, default=0))
	if max_pages > 0:
		return list(range(min(max_pages, total)))
	return list(range(total))


class PDFExtractor:

	def extract(self, source: str, max_pages: int = 0, page_range: str = '') -> dict[str, Any]:
		tmp_path = None
		max_bytes = _max_bytes()
		try:
			source = str(source or '').strip()
			if not source:
				return {'status': 'error', 'error': 'source is required'}
			try:
				from pypdf import PdfReader
			except ImportError:
				return {'status': 'error', 'error': 'Package pypdf not installed. Run: uv add pypdf'}

			pdf_path = source
			if source.startswith(('http://', 'https://')):
				try:
					import requests
				except ImportError:
					return {'status': 'error', 'error': 'Package requests not installed. Run: uv add requests'}
				from tools.web_fetch import _validate_url
				settings = get_settings()
				allow_private = bool(settings.get_setting('tools.web_fetch.allow_private_hosts', False))
				source = _validate_url(source, allow_private)

				resp = requests.get(source, timeout=60, stream=True)
				resp.raise_for_status()
				# A private temp file, not a predictable /tmp name.
				fd, tmp_path = tempfile.mkstemp(suffix='.pdf', prefix='thuon_pdf_')
				with os.fdopen(fd, 'wb') as fh:
					written = 0
					for chunk in resp.iter_content(65536):
						written += len(chunk)
						if written > max_bytes:
							raise ValueError(f'PDF exceeds the {max_bytes // (1024 * 1024)} MB limit')
						fh.write(chunk)
				pdf_path = tmp_path
			else:
				if not os.path.isfile(pdf_path):
					return {'status': 'error', 'error': f'File not found: {pdf_path}'}
				if os.path.getsize(pdf_path) > max_bytes:
					return {'status': 'error', 'error': f'PDF exceeds the {max_bytes // (1024 * 1024)} MB limit'}

			reader = PdfReader(pdf_path)
			total_pages = len(reader.pages)
			indices = _page_indices(page_range, max_pages, total_pages)

			pages_out: list[dict[str, Any]] = []
			combined: list[str] = []
			for i in indices:
				text = reader.pages[i].extract_text() or ''
				pages_out.append({
					'page_num': i + 1,
					'text': text,
					'word_count': len(text.split()) if text.strip() else 0,
				})
				combined.append(text)

			raw_meta = reader.metadata or {}
			metadata = {
				'title': str(raw_meta.get('/Title') or raw_meta.get('title') or ''),
				'author': str(raw_meta.get('/Author') or raw_meta.get('author') or ''),
				'subject': str(raw_meta.get('/Subject') or raw_meta.get('subject') or ''),
				'creator': str(raw_meta.get('/Creator') or raw_meta.get('creator') or ''),
				'num_pages': total_pages,
			}

			return {
				'status': 'success',
				'source': source,
				'text': '\n'.join(combined),
				'pages': pages_out,
				'metadata': metadata,
				'page_count': len(indices),
				'word_count': sum(p['word_count'] for p in pages_out),
				'truncated': len(indices) < total_pages,
			}

		except Exception as e:
			return {'status': 'error', 'error': str(e)}
		finally:
			if tmp_path and os.path.exists(tmp_path):
				os.unlink(tmp_path)


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'pdf_extractor': {'description': 'Extract text and metadata from a PDF given a local file path or URL. Supports '
	                'page range and max_pages limits.',
	 'method': 'extract',
	 'params': [{'name': 'source',
	             'type': 'str',
	             'required': True,
	             'description': 'Local file path or HTTP/HTTPS URL to a PDF file'},
	            {'name': 'max_pages',
	             'type': 'int',
	             'required': False,
	             'default': 0,
	             'description': 'Maximum pages to extract; 0 means all pages'},
	            {'name': 'page_range',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Page range to extract, e.g. "1-5" or "3" (1-indexed); overrides '
	                            'max_pages'}],
	 'deps': [],
	 'module': 'tools.pdf_extractor',
	 'class': 'PDFExtractor',
	 'category': 'data',
	 'builder': False,
	 'effects': 'write'},
}
