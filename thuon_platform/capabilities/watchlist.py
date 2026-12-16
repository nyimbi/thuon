# capabilities/watchlist.py
"""Watchlist: films/shows queue with watched lifecycle + ratings."""

from core.capability_support import require_text
from core.watchlist import WatchlistStore


class WatchlistCap:
	def __init__(self, store: WatchlistStore | None = None):
		self._store = store or WatchlistStore()

	def list_items(self, status: str = 'wanted', kind: str = '',
				   search: str = '') -> dict:
		rows = self._store.list_items(status=str(status or ''),
									  kind=str(kind or ''),
									  search=str(search or ''))
		return {'status': 'success', 'count': len(rows), 'items': rows,
				**self._store.stats()}

	def add_item(self, title: str = '', kind: str = 'film', notes: str = '',
				 tags: str = '') -> dict:
		require_text(title=title)
		try:
			row = self._store.add_item(title, kind=kind, notes=notes, tags=tags)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'item': row}

	def set_status(self, item_id: str = '', status: str = 'finished',
				   rating: str = '', watched_date: str = '') -> dict:
		require_text(item_id=item_id)
		rating_val = None
		if str(rating or '').strip():
			try:
				rating_val = int(float(rating))
			except (TypeError, ValueError):
				return {'status': 'error', 'error': 'rating must be a number'}
		try:
			row = self._store.set_status(item_id, status, rating=rating_val,
										 watched_date=watched_date)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'item': row}

	def delete_item(self, item_id: str = '') -> dict:
		require_text(item_id=item_id)
		if not self._store.delete_item(item_id):
			return {'status': 'error', 'error': f'unknown item_id: {item_id}'}
		return {'status': 'success', 'deleted': item_id}


CAPABILITIES: dict[str, dict] = {
	'watchlist': {
		'description': 'Media watchlist: films/shows/documentaries/courses with wanted/watching/finished lifecycle, ratings and watched dates.',
		'method': 'list_items',
		'params': [
			{'name': 'status', 'type': 'str', 'required': False, 'default': 'wanted',
			 'description': 'Filter by status: wanted, watching, finished or dropped'},
			{'name': 'kind', 'type': 'str', 'required': False, 'default': '',
			 'description': 'Filter by kind: film, show, documentary, course'},
			{'name': 'search', 'type': 'str', 'required': False, 'default': '',
			 'description': 'Text search over title, notes and tags'},
		],
		'deps': [],
		'module': 'capabilities.watchlist',
		'class': 'WatchlistCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_item': 'write', 'set_status': 'write',
						   'delete_item': 'irreversible'},
	},
}
