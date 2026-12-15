from collections import deque
from urllib.parse import urljoin, urlparse
from typing import Any

try:
	import requests
except ImportError:
	requests = None

try:
	from bs4 import BeautifulSoup
except ImportError:
	BeautifulSoup = None

from core.capability_support import clamp
from core.settings_manager import get_settings
from tools.web_fetch import _validate_url

_MAX_TEXT = 50000
_MAX_QUEUE = 1000
_MAX_SKIPPED = 20


class WebCrawler:

	def crawl(self, seed_url: str, max_pages: int = 5, same_domain: bool = True) -> dict[str, Any]:
		try:
			if requests is None:
				return {'status': 'error', 'error': 'Package requests not installed. Run: uv add requests'}
			if BeautifulSoup is None:
				return {'status': 'error', 'error': 'Package beautifulsoup4 not installed. Run: uv add beautifulsoup4'}

			settings = get_settings()
			allow_private = bool(settings.get_setting('tools.web_fetch.allow_private_hosts', False))
			timeout = int(clamp(settings.get_setting('tools.web_crawler.timeout', 15), 1, 120, default=15))
			seed_url = _validate_url(str(seed_url or '').strip(), allow_private)
			max_pages = int(clamp(max_pages, 1, 50, default=5))

			seed_domain = urlparse(seed_url).netloc
			queue: deque[str] = deque([seed_url])
			visited: set[str] = set()
			pages: list[dict[str, Any]] = []
			skipped: list[dict[str, str]] = []
			total_links_found = 0

			while queue and len(pages) < max_pages:
				url = queue.popleft()
				if url in visited:
					continue
				visited.add(url)

				try:
					url = _validate_url(url, allow_private)
					resp = requests.get(url, timeout=timeout, headers={'User-Agent': 'ThuonCrawler/1.0'})
					resp.raise_for_status()
				except Exception as exc:
					if len(skipped) < _MAX_SKIPPED:
						skipped.append({'url': url, 'reason': str(exc)})
					continue

				soup = BeautifulSoup(resp.text, 'html.parser')
				title_tag = soup.find('title')
				title = title_tag.get_text(strip=True) if title_tag else ''

				for tag in soup(['script', 'style', 'noscript', 'head']):
					tag.decompose()
				text = soup.get_text(separator=' ', strip=True)[:_MAX_TEXT]

				pages.append({
					'url': url,
					'title': title,
					'text': text,
					'word_count': len(text.split()),
				})

				for a in soup.find_all('a', href=True):
					raw_href = a['href']
					if not isinstance(raw_href, str):
						continue
					href = raw_href.strip()
					if not href or href.startswith('#') or href.startswith('javascript:'):
						continue
					abs_url = urljoin(url, href)
					parsed = urlparse(abs_url)
					if parsed.scheme not in ('http', 'https'):
						continue
					if same_domain and parsed.netloc != seed_domain:
						continue
					total_links_found += 1
					if abs_url not in visited and len(queue) < _MAX_QUEUE:
						queue.append(abs_url)

			return {
				'status': 'success',
				'seed_url': seed_url,
				'pages': pages,
				'total_pages': len(pages),
				'links_found': total_links_found,
				'skipped': skipped,
				'truncated': bool(queue),
			}

		except Exception as e:
			return {'status': 'error', 'error': str(e)}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'web_crawler': {'description': 'BFS web crawler that fetches pages starting from a seed URL, extracts title and '
	                'text content, and follows links up to a configurable page limit.',
	 'method': 'crawl',
	 'params': [{'name': 'seed_url',
	             'type': 'str',
	             'required': True,
	             'description': 'Starting URL for the crawl'},
	            {'name': 'max_pages',
	             'type': 'int',
	             'required': False,
	             'default': 5,
	             'description': 'Maximum number of pages to fetch'},
	            {'name': 'same_domain',
	             'type': 'bool',
	             'required': False,
	             'default': True,
	             'description': 'Restrict crawl to the same domain as seed_url'}],
	 'deps': [],
	 'module': 'tools.web_crawler',
	 'class': 'WebCrawler',
	 'category': 'research',
	 'builder': False,
	 'effects': 'write'},
}
