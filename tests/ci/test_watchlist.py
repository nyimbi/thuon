# tests/ci/test_watchlist.py
"""Watchlist cap #219: lifecycle + ratings; SQLite + PG parity."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _exercise(store):
	from core.watchlist import WatchlistStore

	assert isinstance(store, WatchlistStore)
	film = store.add_item('The Last Reel', kind='film', tags='classic')
	assert film['status'] == 'wanted' and film['rating'] is None
	show = store.add_item('Harbour Lights', kind='show')
	done = store.set_status(film['id'], 'finished', rating=5,
							watched_date='2026-11-20')
	assert done['status'] == 'finished' and done['rating'] == 5
	assert done['watched_date'] == '2026-11-20'
	# Finishing without a date stamps today.
	auto = store.set_status(show['id'], 'finished',
							watched_date=_dt.date.today().isoformat())
	assert auto['watched_date'] == _dt.date.today().isoformat()
	assert [i['title'] for i in store.list_items(status='wanted')] == []
	assert [i['title'] for i in store.list_items(search='reel')] == ['The Last Reel']
	stats = store.stats()
	assert stats['total'] == 2 and stats['by_status']['finished'] == 2
	assert stats['avg_rating'] == 5.0
	assert stats['finished_this_year'] == 2
	assert store.delete_item(show['id']) is True
	assert store.stats()['total'] == 1
	return store


class TestWatchlistStore:
	def test_sqlite(self, tmp_path):
		import pytest

		from core.watchlist import WatchlistStore

		store = _exercise(WatchlistStore(db_path=tmp_path / 'w.db'))
		with pytest.raises(ValueError):
			store.add_item('The Last Reel', kind='film')  # duplicate
		with pytest.raises(ValueError):
			store.add_item('x', kind='book')
		with pytest.raises(ValueError):
			store.set_status(store.list_items()[0]['id'], 'watched')
		with pytest.raises(ValueError):
			store.set_status(store.list_items()[0]['id'], 'finished', rating=9)
		with pytest.raises(ValueError):
			store.set_status('nope', 'finished')

	def test_pg_parity(self, pg_uri):
		from core.watchlist import WatchlistStore

		_exercise(WatchlistStore(pg_uri=pg_uri))


class TestWatchlistCap:
	def test_cap_flow(self, tmp_path):
		from capabilities.watchlist import WatchlistCap
		from core.watchlist import WatchlistStore

		cap = WatchlistCap(store=WatchlistStore(db_path=tmp_path / 'w.db'))
		out = cap.add_item(title='Deep Camps', kind='documentary')
		assert out['status'] == 'success'
		assert cap.add_item(title='Deep Camps', kind='documentary')['status'] == 'error'
		assert cap.set_status(item_id=out['item']['id'],
							  rating='lots')['status'] == 'error'
		done = cap.set_status(item_id=out['item']['id'], status='finished',
							  rating='4')
		assert done['item']['rating'] == 4
		lst = cap.list_items(status='wanted')
		assert lst['count'] == 0 and lst['finished_this_year'] == 1
		assert cap.delete_item(item_id='missing')['status'] == 'error'
