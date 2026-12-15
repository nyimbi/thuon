# tests/ci/test_flight_price_watch.py
"""Flight price watch cap: watches, records, alerts, honest no-fetcher."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path, fetcher=None):
	from capabilities.flight_price_watch import FlightPriceWatchCap
	from core.flight_price_watch import FlightPriceWatchStore

	return FlightPriceWatchCap(
		store=FlightPriceWatchStore(db_path=tmp_path / 'flights.db'),
		fetcher=fetcher)


class TestFlightPriceWatchCap:
	def test_watch_and_record_and_alert(self, tmp_path):
		cap = _cap(tmp_path, fetcher=lambda w: (420.0, 'TestAir'))
		w = cap.add_watch(origin='nbo', destination='LHR',
						  depart_date='2027-02-01', return_date='2027-02-08',
						  target_price='500')['watch']
		assert w['origin'] == 'NBO'
		out = cap.check_watches()
		assert out['alerts'] and out['alerts'][0]['price'] == 420.0
		listed = cap.list_watches()['watches'][0]
		assert listed['last_price'] == 420.0 and listed['best_price'] == 420.0
		assert listed['below_target'] is True

	def test_no_fetcher_records_error_not_price(self, tmp_path):
		cap = _cap(tmp_path)
		cap.add_watch(origin='NBO', destination='DXB',
					  depart_date='2027-03-01')
		out = cap.check_watches()
		assert out['alerts'] == []
		assert 'no fare fetcher' in out['results'][0]['error']
		listed = cap.list_watches()['watches'][0]
		assert listed['last_price'] is None and listed['observations'] == 1

	def test_manual_record_and_best_price(self, tmp_path):
		cap = _cap(tmp_path)
		w = cap.add_watch(origin='NBO', destination='JNB',
						  depart_date='2027-04-01', target_price='300')['watch']
		cap.record_price(watch_id=w['id'], price='450', airline='ManualAir')
		cap.record_price(watch_id=w['id'], price='280', airline='ManualAir')
		listed = cap.list_watches()['watches'][0]
		assert listed['best_price'] == 280.0 and listed['last_price'] == 280.0
		assert listed['below_target'] is True
		hist = cap.price_history(watch_id=w['id'])
		assert hist['count'] == 2

	def test_fetcher_failure_recorded(self, tmp_path):
		def boom(w):
			raise RuntimeError('upstream down')

		cap = _cap(tmp_path, fetcher=boom)
		cap.add_watch(origin='NBO', destination='CDG', depart_date='2027-05-01')
		out = cap.check_watches()
		assert 'upstream down' in out['results'][0]['error']
		assert cap.list_watches()['watches'][0]['last_price'] is None

	def test_validation_and_delete(self, tmp_path):
		cap = _cap(tmp_path)
		assert cap.add_watch(origin='Nairobi', destination='LHR',
							 depart_date='2027-02-01')['status'] == 'error'
		assert cap.add_watch(origin='NBO', destination='LHR',
							 depart_date='2027-02-08',
							 return_date='2027-02-01')['status'] == 'error'
		assert cap.add_watch(origin='NBO', destination='LHR',
							 depart_date='soon')['status'] == 'error'
		w = cap.add_watch(origin='NBO', destination='LHR',
						  depart_date='2027-02-01')['watch']
		assert cap.record_price(watch_id='nope', price='10')['status'] == 'error'
		assert cap.record_price(watch_id=w['id'], price='-1')['status'] == 'error'
		assert cap.delete_watch(watch_id=w['id'])['status'] == 'success'
		assert cap.list_watches()['count'] == 0
		assert cap.delete_watch(watch_id=w['id'])['status'] == 'error'
