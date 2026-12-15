import re
import xml.etree.ElementTree as ET
from typing import Any

try:
	import requests
except ImportError:
	requests = None

from core.capability_support import clamp, string_list
from core.settings_manager import get_settings

_NS = '{http://www.w3.org/2005/Atom}'
_SORT_MAP = {'relevance': 'relevance', 'date': 'submittedDate', 'citations': 'relevance'}
_CATEGORY = re.compile(r'^[A-Za-z]{2,4}(\.[A-Za-z]{2,})?$')
_MAX_ABSTRACT = 5000


def _text(el) -> str:
	"""Element text, stripped, or '' when the element or its text is absent."""
	if el is None or el.text is None:
		return ''
	return el.text.strip()


def _normalise_papers(root) -> tuple[list[dict], list[str]]:
	papers: list[dict] = []
	warnings: list[str] = []
	for entry in root.findall(f'{_NS}entry'):
		title = _text(entry.find(f'{_NS}title'))
		if not title:
			warnings.append('paper dropped: no title')
			continue
		authors = [
			_text(a.find(f'{_NS}name'))
			for a in entry.findall(f'{_NS}author')
			if a.find(f'{_NS}name') is not None
		]
		url = _text(entry.find(f'{_NS}id'))
		cats = [
			t.get('term', '') for t in entry.findall(f'{_NS}category') if t.get('term')
		]
		papers.append({
			'title': title.replace('\n', ' '),
			'authors': [a.replace('\n', ' ') for a in authors if a],
			'abstract': _text(entry.find(f'{_NS}summary')).replace('\n', ' ')[:_MAX_ABSTRACT],
			'url': url,
			'pdf_url': url.replace('/abs/', '/pdf/'),
			'published': _text(entry.find(f'{_NS}published')),
			'categories': cats,
		})
	return papers, warnings


class ArxivSearcher:

	def search(self, query: str, max_results: int = 10, sort_by: str = 'relevance', categories: list = []) -> dict[str, Any]:
		warnings: list[str] = []
		try:
			if requests is None:
				return {'status': 'error', 'error': 'Package requests not installed. Run: uv add requests', 'warnings': warnings}

			query = str(query or '').strip()
			if not query:
				return {'status': 'error', 'error': 'query is required', 'warnings': warnings}
			max_results = int(clamp(max_results, 1, 100, default=10))
			sort_raw = str(sort_by or 'relevance').lower()
			if sort_raw not in _SORT_MAP:
				warnings.append(f'unknown sort_by {sort_raw!r}; using relevance')
			sort_key = _SORT_MAP.get(sort_raw, 'relevance')

			clean_categories: list[str] = []
			for cat in string_list(categories):
				if _CATEGORY.match(cat):
					clean_categories.append(cat)
				else:
					warnings.append(f'invalid arXiv category {cat!r} ignored')

			if clean_categories:
				cat_filter = ' OR '.join(f'cat:{c}' for c in clean_categories)
				search_query = f'({cat_filter}) AND all:{query}'
			else:
				search_query = f'all:{query}'

			settings = get_settings()
			base_url = str(settings.get_setting('tools.arxiv_base_url', 'https://export.arxiv.org/api/query'))
			resp = requests.get(
				base_url, timeout=30,
				params={
					'search_query': search_query,
					'start': 0,
					'max_results': max_results,
					'sortBy': sort_key,
					'sortOrder': 'descending',
				},
			)
			resp.raise_for_status()

			root = ET.fromstring(resp.text)
			papers, paper_warnings = _normalise_papers(root)
			warnings += paper_warnings

			return {
				'status': 'success',
				'query': query,
				'papers': papers,
				'count': len(papers),
				'categories': clean_categories,
				'warnings': warnings,
			}

		except Exception as e:
			return {'status': 'error', 'error': str(e), 'warnings': warnings}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'arxiv_searcher': {'description': 'Search arXiv for academic papers by query string, with optional category '
	                'filtering and sort order.',
	 'method': 'search',
	 'params': [{'name': 'query',
	             'type': 'str',
	             'required': True,
	             'description': 'Search terms to look up on arXiv'},
	            {'name': 'max_results',
	             'type': 'int',
	             'required': False,
	             'default': 10,
	             'description': 'Maximum number of papers to return'},
	            {'name': 'sort_by',
	             'type': 'str',
	             'required': False,
	             'default': 'relevance',
	             'description': "Sort order: 'relevance', 'date', or 'citations'"},
	            {'name': 'categories',
	             'type': 'list',
	             'required': False,
	             'default': [],
	             'description': "arXiv category filters, e.g. ['cs.LG', 'stat.ML']"}],
	 'deps': [],
	 'module': 'tools.arxiv_search',
	 'class': 'ArxivSearcher',
	 'category': 'research',
	 'builder': False,
	 'effects': 'read'},
}
