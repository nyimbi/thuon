# capabilities/radars.py
"""Radar capabilities: news digest ingestion and subscription scanning.

Adopted concepts (native reimplementation, no external service deps):
RSS/Atom radar for briefings, and subscription/renewal detection over
the Gmail connector.
"""

import re
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

from core.capability_support import clamp, require_text

_DEFAULT_FEEDS = [
	'https://news.ycombinator.com/rss',
	'https://feeds.arstechnica.com/arstechnica/index',
	'https://www.theverge.com/rss/index.xml',
]

_AMOUNT_RE = re.compile(r'[$£€]\s?\d[\d,]*(?:\.\d{2})?|\b\d[\d,]*(?:\.\d{2})?\s?(?:USD|EUR|GBP|KES)\b')
_DATE_RE = re.compile(r'\b\d{4}-\d{2}-\d{2}\b|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4}\b')


def _child_text(node, tag: str) -> str:
	el = node.find(tag)
	return (el.text or '').strip() if el is not None and el.text else ''


def _entry_text(node, tag: str) -> str:
	for child in node:
		if str(child.tag).endswith('}' + tag) or child.tag == tag:
			return (child.text or '').strip()
	return ''


def _parse_feed(data: bytes, feed_url: str) -> list[dict]:
	try:
		root = ET.fromstring(data)
	except Exception:
		return []
	items: list[dict] = []
	for node in root.iter('item'):
		items.append({'title': _child_text(node, 'title'), 'link': _child_text(node, 'link'),
			'date': _child_text(node, 'pubDate') or _child_text(node, 'date'),
			'summary': re.sub(r'<[^>]+>', '', _child_text(node, 'description'))[:300], 'feed': feed_url})
	if not items:
		for node in root.iter():
			if not str(node.tag).endswith('}entry') and node.tag != 'entry':
				continue
			link = ''
			for child in node:
				if str(child.tag).endswith('}link'):
					link = child.get('href') or (child.text or '')
					break
			items.append({'title': _entry_text(node, 'title'), 'link': link,
				'date': _entry_text(node, 'published') or _entry_text(node, 'updated'),
				'summary': re.sub(r'<[^>]+>', '', _entry_text(node, 'summary') or _entry_text(node, 'content'))[:300],
				'feed': feed_url})
	return [i for i in items if i['title']]


def _date_key(value: str) -> float:
	text = str(value or '').strip()
	if not text:
		return 0.0
	try:
		return parsedate_to_datetime(text).timestamp()
	except Exception:
		pass
	try:
		from datetime import datetime

		return datetime.fromisoformat(text.replace('Z', '+00:00')).timestamp()
	except Exception:
		return 0.0


class NewsRadarCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def _fetch(self, url: str, timeout_s: float) -> bytes:
		req = urllib.request.Request(str(url), headers={'User-Agent': 'ThuonNewsRadar/1.0'})
		with urllib.request.urlopen(req, timeout=timeout_s) as resp:
			return resp.read(2_000_000)

	def fetch(self, feed_url: str = '', timeout_s: int = 30) -> dict:
		require_text(feed_url=feed_url)
		try:
			items = _parse_feed(self._fetch(str(feed_url), float(clamp(timeout_s, 5, 120, default=30))), str(feed_url))
		except Exception as exc:
			return {'status': 'error', 'error': f'feed fetch failed: {exc}'}
		return {'status': 'success', 'feed': str(feed_url), 'items': items, 'count': len(items)}

	def digest(self, feeds: str = '', max_items: int = 20) -> dict:
		urls = [u.strip() for u in re.split(r'[\n,]+', str(feeds or '')) if u.strip()] or list(_DEFAULT_FEEDS)
		collected: list[dict] = []
		errors: list[dict] = []
		for url in urls[:10]:
			try:
				collected.extend(_parse_feed(self._fetch(url, 30.0), url))
			except Exception as exc:
				errors.append({'feed': url, 'error': str(exc)[:200]})
		seen: set[str] = set()
		unique = []
		for item in collected:
			key = item.get('link') or item.get('title') or ''
			if key and key not in seen:
				seen.add(key)
				unique.append(item)
		unique.sort(key=lambda i: -_date_key(i.get('date') or ''))
		limit = int(clamp(max_items, 1, 100, default=20))
		return {'status': 'success', 'items': unique[:limit], 'count': len(unique[:limit]),
				'feeds': urls, 'errors': errors}


class SubscriptionRadarCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def scan(self, max_messages: int = 10) -> dict:
		from core.connectors import GoogleWorkspace

		client = GoogleWorkspace()
		status = client.status()
		if not status.get('configured'):
			return {'status': 'success', 'configured': False, 'subscriptions': [],
					'note': 'Google not configured — connect it on /connectors'}
		listed = client.gmail_list(query='subscription OR renewal OR "your receipt" OR "price change" OR "payment due"',
									max_results=int(clamp(max_messages, 1, 25, default=10)))
		if listed.get('status') != 'success':
			return {'status': 'error', 'error': str(listed.get('error') or listed)[:300], 'configured': True}
		ids = listed.get('message_ids') or [
			m.get('id') for m in (listed.get('messages') or []) if isinstance(m, dict)]
		subscriptions: list[dict] = []
		seen: set[str] = set()
		for mid in ids[:5]:
			detail = client.gmail_get(mid, fmt='full')
			if detail.get('status') != 'success':
				continue
			message = detail.get('message') or {}
			headers = {}
			for h in (((message.get('payload') or {}).get('headers')) or []):
				if isinstance(h, dict) and h.get('name'):
					headers[str(h['name']).lower()] = str(h.get('value') or '')
			subject = headers.get('subject', '')
			snippet = str(message.get('snippet') or '')
			text = f'{subject} {snippet}'
			if not re.search(r'subscri|renew|receipt|price change|payment due|invoice', text, re.I):
				continue
			amount_m = _AMOUNT_RE.search(text)
			date_m = _DATE_RE.search(text)
			vendor = headers.get('from', '').split('<')[0].strip() or subject
			dedupe_key = f"{vendor.lower()}|{amount_m.group(0) if amount_m else ''}"
			if dedupe_key in seen:
				continue
			seen.add(dedupe_key)
			subscriptions.append({
				'vendor': vendor, 'subject': subject,
				'amount': amount_m.group(0) if amount_m else '',
				'date': date_m.group(0) if date_m else '',
				'message_id': str(mid),
			})
		return {'status': 'success', 'configured': True, 'subscriptions': subscriptions,
				'count': len(subscriptions), 'scanned': len(ids[:5])}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'news_radar': {'description': 'RSS/Atom radar: fetch and digest feeds into deduped, date-sorted headlines for '
	                'briefings.',
	 'method': 'digest',
	 'params': [{'name': 'feeds',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Comma/newline-separated feed URLs (defaults to HN/Ars/Vege)'},
	            {'name': 'max_items',
	             'type': 'int',
	             'required': False,
	             'default': 20,
	             'description': 'Max digest items'}],
	 'deps': [],
	 'module': 'capabilities.radars',
	 'class': 'NewsRadarCap',
	 'category': 'research',
	 'builder': True,
	 'effects': 'read'},
	'subscription_radar': {'description': 'Detect subscriptions/renewals/price changes from Gmail and report vendor, amount '
	                'and date cues.',
	 'method': 'scan',
	 'params': [{'name': 'max_messages',
	             'type': 'int',
	             'required': False,
	             'default': 10,
	             'description': 'Max messages to scan (1-25)'}],
	 'deps': [],
	 'module': 'capabilities.radars',
	 'class': 'SubscriptionRadarCap',
	 'category': 'data',
	 'builder': True,
	 'effects': 'read'},
}
