# tests/ci/test_garden_log.py
"""Garden log cap #218: plants, care events, thirst radar; SQLite + PG parity."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _d(offset):
	return (_dt.date.today() + _dt.timedelta(days=offset)).isoformat()


def _exercise(store):
	from core.garden_log import GardenLogStore

	assert isinstance(store, GardenLogStore)
	tom = store.add_plant('Tomatoes', kind='vegetable', location='Bed 2',
						  planted_date=_d(-40))
	store.add_plant('Basil', kind='herb', location='Bed 2')
	store.log_care('Tomatoes', kind='watering', at_date=_d(-10))
	store.log_care('Tomatoes', kind='feeding', at_date=_d(-3),
				   details='half-strength feed')
	store.log_care('Basil', kind='watering', at_date=_d(-1))
	r = store.radar(thirsty_days=7)
	# Tomatoes thirsty (10d), Basil fine (1d).
	assert r['thirsty_count'] == 1 and r['thirsty'][0]['name'] == 'Tomatoes'
	assert r['thirsty'][0]['days_since_water'] == 10
	assert len(store.history('Tomatoes')) == 2
	assert store.history(tom['id'], limit=1)[0]['kind'] == 'feeding'
	done = store.set_status(tom['id'], 'harvested')
	assert done['status'] == 'harvested'
	assert store.radar(thirsty_days=7)['thirsty_count'] == 0
	assert [p['name'] for p in store.list_plants(status='growing')] == ['Basil']
	return store


class TestGardenStore:
	def test_sqlite(self, tmp_path):
		import pytest

		from core.garden_log import GardenLogStore

		store = _exercise(GardenLogStore(db_path=tmp_path / 'g.db'))
		with pytest.raises(ValueError):
			store.add_plant('Basil')  # duplicate
		with pytest.raises(ValueError):
			store.add_plant('x', kind='cactus')
		with pytest.raises(ValueError):
			store.log_care('Basil', kind='singing')
		with pytest.raises(ValueError):
			store.log_care('Ghost Plant', kind='watering')
		with pytest.raises(ValueError):
			store.set_status('nope', 'dead')

	def test_pg_parity(self, pg_uri):
		from core.garden_log import GardenLogStore

		_exercise(GardenLogStore(pg_uri=pg_uri))


class TestGardenCap:
	def test_cap_flow(self, tmp_path):
		from capabilities.garden_log import GardenLogCap
		from core.garden_log import GardenLogStore

		cap = GardenLogCap(store=GardenLogStore(db_path=tmp_path / 'g.db'))
		assert cap.add_plant(name='Kale', kind='vegetable',
							 location='Bed 1')['status'] == 'success'
		out = cap.log_care(plant='Kale', kind='harvest', yield_amount='2 bunches')
		assert out['status'] == 'success'
		assert cap.log_care(plant='Kale', kind='dancing')['status'] == 'error'
		assert cap.history(plant='Kale')['count'] == 1
		# Never watered -> thirsty.
		assert cap.radar()['thirsty_count'] == 1
		assert cap.list_plants()['count'] == 1

	def test_proactive_source(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		from capabilities.proactive_scan import _default_sources
		from core.garden_log import GardenLogStore

		store = GardenLogStore()
		store.add_plant('Peppers', location='Bed 3')
		store.log_care('Peppers', kind='watering', at_date=_d(-12))
		findings = _default_sources()['garden']()
		assert len(findings) == 1
		assert findings[0]['kind'] == 'plant_thirsty'
		assert findings[0]['severity'] == 'warning'
		assert 'Peppers' in findings[0]['message']
