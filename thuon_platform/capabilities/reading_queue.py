# capabilities/reading_queue.py
"""Reading queue: read-later triage over saved links/bookmarks."""

import json
from pathlib import Path

from core.capability_support import clamp, require_text
from core.reading_queue import ReadingQueueStore


class ReadingQueueCap:
	def __init__(self, store: ReadingQueueStore | None = None):
		self._store = store or ReadingQueueStore()

	def add_item(self, url: str = '', title: str = '', tags: str = '',
				 priority: str = '3', est_minutes: str = '') -> dict:
		require_text(url=url)
		try:
			row = self._store.add_item(
				url, title=title, tags=tags,
				priority=int(clamp(priority, 1, 5, default=3)),
				est_minutes=est_minutes or None)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'item': row,
				'duplicate': bool(row.get('duplicate'))}

	def import_bookmarks(self, file_path: str = '', limit: str = '0') -> dict:
		require_text(file_path=file_path)
		path = Path(str(file_path)).expanduser()
		if not path.is_file():
			return {'status': 'error', 'error': f'bookmarks file not found: {file_path}'}
		try:
			data = json.loads(path.read_text(encoding='utf-8'))
		except (ValueError, OSError) as exc:
			return {'status': 'error', 'error': f'cannot read bookmarks JSON: {exc}'}
		from capabilities.bookmark_import import parse_bookmarks

		entries = parse_bookmarks(data)
		lim = int(clamp(limit, 0, 100000, default=0))
		if lim:
			entries = entries[:lim]
		out = self._store.bulk_add(entries, source='bookmarks')
		return {'status': 'success', 'parsed': len(entries), **out}

	def next_up(self, limit: str = '5') -> dict:
		items = self._store.next_up(limit=int(clamp(limit, 1, 500, default=5)))
		return {'status': 'success', 'count': len(items), 'items': items}

	def list_items(self, status: str = '', limit: str = '100') -> dict:
		items = self._store.list_items(
			status=status, limit=int(clamp(limit, 1, 10000, default=100)))
		return {'status': 'success', 'count': len(items), 'items': items}

	def set_status(self, item_id: str = '', status: str = '') -> dict:
		require_text(item_id=item_id, status=status)
		try:
			row = self._store.set_status(item_id, status)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'item': row}

	def stats(self) -> dict:
		return {'status': 'success', **self._store.stats()}


CAPABILITIES: dict[str, dict] = {
	'reading_queue': {
		'description': 'Reading queue: read-later triage with priority ordering, bulk Chrome-bookmark import (URL-deduped), queue→reading→done lifecycle and aging stats.',
		'method': 'next_up',
		'params': [{'name': 'limit', 'type': 'str', 'required': False, 'default': '5'}],
		'deps': [],
		'module': 'capabilities.reading_queue',
		'class': 'ReadingQueueCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_item': 'write', 'import_bookmarks': 'write',
						   'set_status': 'write'},
	},
}
