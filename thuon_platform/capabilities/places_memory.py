# capabilities/places_memory.py
"""Places memory: visited places with ratings and would-return."""

from core.capability_support import clamp, require_text
from core.places_memory import PlacesMemoryStore


def _int_or_none(raw, label):
	if not str(raw or '').strip():
		return None, ''
	try:
		return int(float(raw)), ''
	except (TypeError, ValueError):
		return None, f'{label} must be a number'


class PlacesMemoryCap:
	def __init__(self, store: PlacesMemoryStore | None = None):
		self._store = store or PlacesMemoryStore()

	def recommend(self, city: str = '', kind: str = '',
				  min_rating: str = '0') -> dict:
		rows = self._store.recommend(
			city=str(city or ''), kind=str(kind or ''),
			min_rating=int(clamp(min_rating, 0, 5, default=0)))
		return {'status': 'success', 'count': len(rows), 'places': rows}

	def add_place(self, name: str = '', kind: str = 'other', city: str = '',
				  visited_date: str = '', rating: str = '',
				  would_return: str = '', price_level: str = '',
				  notes: str = '', tags: str = '') -> dict:
		require_text(name=name)
		rating_val, err = _int_or_none(rating, 'rating')
		if err:
			return {'status': 'error', 'error': err}
		price_val, err = _int_or_none(price_level, 'price_level')
		if err:
			return {'status': 'error', 'error': err}
		try:
			row = self._store.add_place(
				name, kind=kind, city=city, visited_date=visited_date,
				rating=rating_val, would_return=would_return,
				price_level=price_val, notes=notes, tags=tags)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'place': row}

	def list_places(self, search: str = '', kind: str = '') -> dict:
		rows = self._store.list_places(search=str(search or ''),
									   kind=str(kind or ''))
		return {'status': 'success', 'count': len(rows), 'places': rows,
				**self._store.stats()}


CAPABILITIES: dict[str, dict] = {
	'places_memory': {
		'description': 'Memory of visited places: kind, city, visit date, rating, would-return verdict, price level, notes and tags — with recommendations ranked by would-return and rating for trip planning.',
		'method': 'recommend',
		'params': [
			{'name': 'city', 'type': 'str', 'required': False, 'default': '',
			 'description': 'Only places in this city'},
			{'name': 'kind', 'type': 'str', 'required': False, 'default': '',
			 'description': 'Only places of this kind'},
			{'name': 'min_rating', 'type': 'str', 'required': False, 'default': '0',
			 'description': 'Minimum rating (1-5); unrated places always pass'},
		],
		'deps': [],
		'module': 'capabilities.places_memory',
		'class': 'PlacesMemoryCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_place': 'write'},
	},
}
