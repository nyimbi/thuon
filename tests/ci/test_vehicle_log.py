# tests/ci/test_vehicle_log.py
"""Vehicle log cap #212: fuel stats math, due radar, proactive source;
SQLite + PG parity."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _exercise(store):
	from core.vehicle_log import VehicleLogStore

	assert isinstance(store, VehicleLogStore)
	suv = store.add_vehicle('Family SUV', plate='KDJ 123A')
	store.log_entry('Family SUV', kind='fuel', at_date='2026-11-01',
					odometer=10000, litres=40, cost=7200, currency='KES')
	store.log_entry(suv['id'], kind='fuel', at_date='2026-11-15',
					odometer=10400, litres=32, cost=5760, currency='KES')
	stats = store.fuel_stats('Family SUV')
	assert stats['fillups'] == 2
	assert stats['distance'] == 400
	assert stats['litres_between'] == 32
	assert stats['consumption_per_unit'] == 12.5  # 400 km / 32 L
	assert stats['total_cost'] == 12960
	assert stats['avg_cost_per_litre'] == 180.0
	assert stats['cost_per_distance_unit'] == 14.4  # 5760 / 400
	today = _dt.date.today()
	store.log_entry('Family SUV', kind='inspection',
					at_date=(today - _dt.timedelta(days=30)).isoformat(),
					description='annual inspection',
					next_due=(today - _dt.timedelta(days=2)).isoformat())
	store.log_entry('Family SUV', kind='insurance',
					at_date=today.isoformat(), description='comprehensive',
					next_due=(today + _dt.timedelta(days=10)).isoformat())
	r = store.radar(days=30)
	assert r['overdue_count'] == 1 and r['overdue'][0]['kind'] == 'inspection'
	assert r['due_soon_count'] == 1 and r['due_soon'][0]['kind'] == 'insurance'
	assert len(store.history('Family SUV', kind='fuel')) == 2
	return store


class TestVehicleLogStore:
	def test_sqlite(self, tmp_path):
		import pytest

		from core.vehicle_log import VehicleLogStore

		store = _exercise(VehicleLogStore(db_path=tmp_path / 'v.db'))
		with pytest.raises(ValueError):
			store.add_vehicle('Family SUV')  # duplicate
		with pytest.raises(ValueError):
			store.log_entry('Family SUV', kind='wash')
		with pytest.raises(ValueError):
			store.log_entry('Ghost Car', kind='fuel')
		with pytest.raises(ValueError):
			store.log_entry('Family SUV', kind='fuel', litres=-1)
		with pytest.raises(ValueError):
			store.log_entry('Family SUV', kind='fuel', at_date='not-a-date')

	def test_pg_parity(self, pg_uri):
		from core.vehicle_log import VehicleLogStore

		_exercise(VehicleLogStore(pg_uri=pg_uri))


class TestVehicleLogCap:
	def test_cap_flow(self, tmp_path):
		from capabilities.vehicle_log import VehicleLogCap
		from core.vehicle_log import VehicleLogStore

		cap = VehicleLogCap(store=VehicleLogStore(db_path=tmp_path / 'v.db'))
		assert cap.add_vehicle(name='Hatchback')['status'] == 'success'
		assert cap.add_vehicle(name='Hatchback')['status'] == 'error'
		out = cap.log_entry(vehicle='Hatchback', kind='fuel',
							at_date='2026-11-01', odometer='5000',
							litres='35', cost='6300')
		assert out['status'] == 'success'
		bad = cap.log_entry(vehicle='Hatchback', kind='fuel', litres='lots')
		assert bad['status'] == 'error'
		stats = cap.fuel_stats(vehicle='Hatchback')
		assert stats['fillups'] == 1 and stats['total_cost'] == 6300
		assert cap.list_vehicles()['count'] == 1
		assert cap.radar()['status'] == 'success'

	def test_proactive_source(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		from capabilities.proactive_scan import _default_sources
		from core.vehicle_log import VehicleLogStore

		store = VehicleLogStore()
		store.add_vehicle('Pickup')
		today = _dt.date.today()
		store.log_entry('Pickup', kind='service',
						at_date=(today - _dt.timedelta(days=90)).isoformat(),
						description='major service',
						next_due=(today - _dt.timedelta(days=5)).isoformat())
		findings = _default_sources()['vehicle']()
		assert len(findings) == 1
		assert findings[0]['kind'] == 'vehicle_due_overdue'
		assert findings[0]['severity'] == 'high'
		assert 'Pickup' in findings[0]['message']
