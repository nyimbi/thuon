# capabilities/book_log.py
"""Book log: finished-books register with reading lifecycle + ratings."""

from core.capability_support import require_text
from core.book_log import BookLogStore


class BookLogCap:
	def __init__(self, store: BookLogStore | None = None):
		self._store = store or BookLogStore()

	def list_books(self, status: str = 'want_to_read', search: str = '') -> dict:
		rows = self._store.list_books(status=str(status or ''),
									  search=str(search or ''))
		return {'status': 'success', 'count': len(rows), 'books': rows,
				**self._store.stats()}

	def add_book(self, title: str = '', author: str = '',
				 status: str = 'want_to_read', started_date: str = '',
				 finished_date: str = '', rating: str = '', notes: str = '',
				 tags: str = '') -> dict:
		require_text(title=title)
		rating_val = None
		if str(rating or '').strip():
			try:
				rating_val = int(float(rating))
			except (TypeError, ValueError):
				return {'status': 'error', 'error': 'rating must be a number'}
		try:
			row = self._store.add_book(
				title, author=author, status=status,
				started_date=started_date, finished_date=finished_date,
				rating=rating_val, notes=notes, tags=tags)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'book': row}

	def set_status(self, book_id: str = '', status: str = 'finished',
				   rating: str = '', finished_date: str = '',
				   started_date: str = '') -> dict:
		require_text(book_id=book_id)
		rating_val = None
		if str(rating or '').strip():
			try:
				rating_val = int(float(rating))
			except (TypeError, ValueError):
				return {'status': 'error', 'error': 'rating must be a number'}
		try:
			row = self._store.set_status(
				book_id, status, rating=rating_val,
				finished_date=finished_date, started_date=started_date)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'book': row}

	def delete_book(self, book_id: str = '') -> dict:
		require_text(book_id=book_id)
		if not self._store.delete_book(book_id):
			return {'status': 'error', 'error': f'unknown book_id: {book_id}'}
		return {'status': 'success', 'deleted': book_id}


CAPABILITIES: dict[str, dict] = {
	'book_log': {
		'description': 'Book log: books with author, want_to_read/reading/finished/abandoned lifecycle, started/finished dates, ratings and notes. Distinct from reading_queue (URL read-later triage).',
		'method': 'list_books',
		'params': [
			{'name': 'status', 'type': 'str', 'required': False,
			 'default': 'want_to_read',
			 'description': 'Filter by status: want_to_read, reading, finished or abandoned'},
			{'name': 'search', 'type': 'str', 'required': False, 'default': '',
			 'description': 'Text search over title, author, notes and tags'},
		],
		'deps': [],
		'module': 'capabilities.book_log',
		'class': 'BookLogCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_book': 'write', 'set_status': 'write',
						   'delete_book': 'irreversible'},
	},
}
