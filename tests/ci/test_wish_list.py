# tests/ci/test_wish_list.py
"""Wish list cap #211: target prices, priorities, statuses, price_watch
link enrichment; SQLite + PG parity."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _exercise(store):
	from core.wish_list import WishListStore

	assert isinstance(store, WishListStore)
	item = store.add_item('Espresso machine', url='https://example.invalid/x',
						  target_price=45000, currency='kes', priority='high',
						  notes='birthday list')
	assert item['status'] == 'wanted' and item['priority'] == 'high'
	assert item['currency'] == 'KES'
	added = store.add_item('Keyboard', target_price=8000)
	stats = store.stats()
	assert stats['total'] == 2 and stats['by_status']['wanted'] == 2
	assert stats['wanted_target_total'] == 53000
	bought = store.set_status(item['id'], 'bought', bought_price=42999)
	assert bought['status'] == 'bought' and bought['bought_price'] == 42999
	assert bought['bought_at']
	assert [r['name'] for r in store.list_items(status='wanted')] == ['Keyboard']
	assert store.delete_item(added['id']) is True
	assert store.delete_item(added['id']) is False
	return store


class TestWishListStore:
	def test_sqlite(self, tmp_path):
		import pytest

		from core.wish_list import WishListStore

		store = _exercise(WishListStore(db_path=tmp_path / 'wish.db'))
		with pytest.raises(ValueError):
			store.add_item('x', priority='urgent')
		with pytest.raises(ValueError):
			store.add_item('x', target_price=-5)
		with pytest.raises(ValueError):
			store.set_status('nope', 'bought')
		with pytest.raises(ValueError):
			store.set_status(store.list_items()[0]['id'], 'stolen')

	def test_pg_parity(self, pg_uri):
		from core.wish_list import WishListStore

		_exercise(WishListStore(pg_uri=pg_uri))


class _FakeWatches:
	def last_observations(self, wid, limit=1):
		if wid == 'watch-1':
			return [{'price': 43000.0}]
		return []


class TestWishListCap:
	def test_cap_flow_and_enrichment(self, tmp_path):
		from capabilities.wish_list import WishListCap
		from core.wish_list import WishListStore

		cap = WishListCap(store=WishListStore(db_path=tmp_path / 'w.db'),
						  watch_store=_FakeWatches())
		out = cap.add_item(name='Espresso machine', target_price='45000',
						   watch_id='watch-1')
		assert out['status'] == 'success'
		assert out['item']['watch_last_price'] == 43000.0
		assert out['item']['target_hit'] is True
		bad = cap.add_item(name='Bad', target_price='not-a-number')
		assert bad['status'] == 'error'
		listing = cap.list_items()
		assert listing['count'] == 1 and listing['wanted_target_total'] == 45000
		done = cap.set_status(item_id=out['item']['id'], status='dropped')
		assert done['item']['status'] == 'dropped'
		assert cap.list_items(status='wanted')['count'] == 0
		assert cap.delete_item(item_id='missing')['status'] == 'error'
