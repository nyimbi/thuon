# tests/ci/test_places_memory.py
"""Places memory cap #215: ratings, would-return ranking; SQLite + PG parity."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _exercise(store):
	from core.places_memory import PlacesMemoryStore

	assert isinstance(store, PlacesMemoryStore)
	store.add_place('Trattoria Roma', kind='restaurant', city='Nairobi',
					visited_date='2026-11-02', rating=5, would_return='yes',
					price_level=2, notes='best pasta', tags='date-night')
	store.add_place('Rooftop Bar', kind='venue', city='Nairobi',
					rating=4, would_return='yes')
	store.add_place('Noisy Diner', kind='restaurant', city='Nairobi',
					rating=5, would_return='no')
	store.add_place('Mombasa Beach Cafe', kind='cafe', city='Mombasa',
					rating=3, would_return='unsure')
	recs = store.recommend(city='Nairobi')
	# would-return yes first (rating desc), then the no.
	assert [r['name'] for r in recs] == ['Trattoria Roma', 'Rooftop Bar',
										 'Noisy Diner']
	top = store.recommend(min_rating=5)
	assert {r['name'] for r in top} == {'Trattoria Roma', 'Noisy Diner'}
	found = store.list_places(search='pasta')
	assert len(found) == 1 and found[0]['name'] == 'Trattoria Roma'
	stats = store.stats()
	assert stats['total'] == 4 and stats['would_return_yes'] == 2
	assert stats['avg_rating'] == 4.25
	return store


class TestPlacesStore:
	def test_sqlite(self, tmp_path):
		import pytest

		from core.places_memory import PlacesMemoryStore

		store = _exercise(PlacesMemoryStore(db_path=tmp_path / 'p.db'))
		with pytest.raises(ValueError):
			store.add_place('Trattoria Roma', city='Nairobi')  # duplicate
		with pytest.raises(ValueError):
			store.add_place('x', kind='spaceship')
		with pytest.raises(ValueError):
			store.add_place('x', rating=7)
		with pytest.raises(ValueError):
			store.add_place('x', would_return='maybe')
		with pytest.raises(ValueError):
			store.add_place('x', price_level=9)

	def test_pg_parity(self, pg_uri):
		from core.places_memory import PlacesMemoryStore

		_exercise(PlacesMemoryStore(pg_uri=pg_uri))


class TestPlacesCap:
	def test_cap_flow(self, tmp_path):
		from capabilities.places_memory import PlacesMemoryCap
		from core.places_memory import PlacesMemoryStore

		cap = PlacesMemoryCap(store=PlacesMemoryStore(db_path=tmp_path / 'p.db'))
		out = cap.add_place(name='Old Town', kind='attraction', city='Lamu',
							rating='5', would_return='yes')
		assert out['status'] == 'success'
		assert cap.add_place(name='Bad', rating='lots')['status'] == 'error'
		assert cap.add_place(name='Old Town', city='Lamu')['status'] == 'error'
		recs = cap.recommend(city='Lamu')
		assert recs['count'] == 1
		lst = cap.list_places(search='lamu')
		assert lst['count'] == 1 and lst['total'] == 1
