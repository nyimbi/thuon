# tests/ci/test_book_log.py
"""Book log cap #220: reading lifecycle + ratings; SQLite + PG parity."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _exercise(store):
	from core.book_log import BookLogStore

	assert isinstance(store, BookLogStore)
	book = store.add_book('The Creative Act', author='Rick Rubin')
	assert book['status'] == 'want_to_read'
	started = store.set_status(book['id'], 'reading',
							   started_date='2026-11-01')
	assert started['started_date'] == '2026-11-01'
	done = store.set_status(book['id'], 'finished', rating=5,
							finished_date='2026-11-20')
	assert done['rating'] == 5 and done['finished_date'] == '2026-11-20'
	store.add_book('Deep Work', author='Cal Newport', status='reading',
				   started_date='2026-12-10')
	stats = store.stats()
	assert stats['total'] == 2 and stats['currently_reading'] == 1
	assert stats['avg_rating'] == 5.0 and stats['finished_this_year'] == 1
	assert [b['title'] for b in store.list_books(search='newport')] == ['Deep Work']
	assert store.delete_book(store.list_books(status='reading')[0]['id']) is True
	return store


class TestBookLogStore:
	def test_sqlite(self, tmp_path):
		import pytest

		from core.book_log import BookLogStore

		store = _exercise(BookLogStore(db_path=tmp_path / 'b.db'))
		with pytest.raises(ValueError):
			store.add_book('The Creative Act', author='Rick Rubin')  # duplicate
		with pytest.raises(ValueError):
			store.add_book('x', status='skimmed')
		with pytest.raises(ValueError):
			store.add_book('x', rating=0)
		with pytest.raises(ValueError):
			store.add_book('x', started_date='2026-12-10',
						   finished_date='2026-12-01')
		with pytest.raises(ValueError):
			store.set_status('nope', 'finished')

	def test_pg_parity(self, pg_uri):
		from core.book_log import BookLogStore

		_exercise(BookLogStore(pg_uri=pg_uri))


class TestBookLogCap:
	def test_cap_flow(self, tmp_path):
		from capabilities.book_log import BookLogCap
		from core.book_log import BookLogStore

		cap = BookLogCap(store=BookLogStore(db_path=tmp_path / 'b.db'))
		out = cap.add_book(title='Project Hail Mary', author='Andy Weir')
		assert out['status'] == 'success'
		assert cap.add_book(title='Project Hail Mary',
							author='Andy Weir')['status'] == 'error'
		assert cap.set_status(book_id=out['book']['id'],
							  rating='lots')['status'] == 'error'
		done = cap.set_status(book_id=out['book']['id'], status='finished',
							  rating='5',
							  finished_date=_dt.date.today().isoformat())
		assert done['book']['finished_date'] == _dt.date.today().isoformat()
		lst = cap.list_books(status='want_to_read')
		assert lst['count'] == 0 and lst['finished_this_year'] == 1
		assert cap.delete_book(book_id='missing')['status'] == 'error'
