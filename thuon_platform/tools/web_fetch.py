import ipaddress
import re
import socket
from typing import Any
from urllib.parse import urljoin, urlparse

import trafilatura
import requests
from bs4 import BeautifulSoup

from core.settings_manager import get_settings

_MAX_BYTES = 2_000_000
_MAX_TEXT = 200_000
_MAX_LINKS = 500


def _validate_url(url: str, allow_private: bool) -> str:
	parsed = urlparse(url)
	if parsed.scheme not in ('http', 'https'):
		raise ValueError('url must be an absolute http(s) URL')
	if not parsed.hostname:
		raise ValueError('url must include a host')
	if allow_private:
		return url
	try:
		infos = socket.getaddrinfo(parsed.hostname, None)
	except socket.gaierror as exc:
		raise ValueError(f'cannot resolve host {parsed.hostname!r}: {exc}') from exc
	for info in infos:
		ip = ipaddress.ip_address(info[4][0])
		if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
			raise ValueError(
				f'refusing to fetch private address {ip} '
				f'(set tools.web_fetch.allow_private_hosts to override)'
			)
	return url


def _links(soup: BeautifulSoup, base_url: str) -> list[str]:
	out: list[str] = []
	seen: set[str] = set()
	for a in soup.find_all('a', href=True):
		href = a['href']
		if not isinstance(href, str):
			continue
		absolute = urljoin(base_url, href)
		if not absolute.startswith(('http://', 'https://')):
			continue
		if absolute not in seen:
			seen.add(absolute)
			out.append(absolute)
		if len(out) >= _MAX_LINKS:
			break
	return out


class WebFetcher:

	def fetch(self, url: str, extract_text: bool = True, selector: str = '') -> dict[str, Any]:
		try:
			settings = get_settings()
			allow_private = bool(settings.get_setting('tools.web_fetch.allow_private_hosts', False))
			url = _validate_url(str(url or '').strip(), allow_private)

			resp = requests.get(
				url, timeout=15, stream=True,
				headers={
					'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
					'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
					'Accept-Language': 'en-US,en;q=0.9',
				},
			)
			resp.raise_for_status()
			raw = resp.raw.read(_MAX_BYTES + 1, decode_content=True)
			truncated = len(raw) > _MAX_BYTES
			html = raw[:_MAX_BYTES].decode(resp.encoding or 'utf-8', errors='replace')

			if not html:
				return {'status': 'error', 'error': f'could not fetch content from {url}'}

			soup = BeautifulSoup(html, 'html.parser')
			title_tag = soup.find('title')
			title = title_tag.get_text(strip=True) if title_tag else ''
			warnings: list[str] = []

			if selector:
				nodes = soup.select(selector)
				if not nodes:
					warnings.append(f'selector {selector!r} matched no elements')
				text = '\n'.join(n.get_text(separator=' ', strip=True) for n in nodes)
			elif extract_text:
				extracted = trafilatura.extract(html, include_links=True)
				text = extracted or soup.get_text(separator=' ', strip=True)
			else:
				text = html

			text = text[:_MAX_TEXT]
			word_count = len(re.findall(r'\S+', text)) if text else 0

			return {
				'status': 'success',
				'url': url,
				'title': title,
				'text': text,
				'word_count': word_count,
				'links': _links(soup, url),
				'content_type': resp.headers.get('content-type', ''),
				'truncated': truncated or len(text) >= _MAX_TEXT,
				'warnings': warnings,
			}

		except Exception as e:
			return {'status': 'error', 'error': str(e)}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'web_fetcher': {'description': 'Fetch a URL and return clean extracted text, page title, word count, and outbound '
	                'links. Supports CSS selector targeting for focused extraction.',
	 'method': 'fetch',
	 'params': [{'name': 'url', 'type': 'str', 'required': True, 'description': 'URL to fetch'},
	            {'name': 'extract_text',
	             'type': 'bool',
	             'required': False,
	             'default': True,
	             'description': 'Use trafilatura to extract clean article text (ignored when selector '
	                            'is set)'},
	            {'name': 'selector',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'CSS selector; if provided, extract only matching elements instead of '
	                            'full-page text'}],
	 'deps': [],
	 'module': 'tools.web_fetch',
	 'class': 'WebFetcher',
	 'category': 'research',
	 'builder': False,
	 'effects': 'read'},
}
