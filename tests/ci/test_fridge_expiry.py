# tests/ci/test_fridge_expiry.py
"""Fridge expiry cap: radar buckets, use/dispose accounting."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path):
	from capabilities.fridge_expiry import FridgeExpiryCap
	from core.fridge_expiry import FridgeExpiryStore

	return FridgeExpiryCap(store=FridgeExpiryStore(db_path=tmp_path / 'fridge.db'))


class TestFridgeExpiryCap:
	def test_radar_buckets_and_ordering(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today()
		def iso(offset):
			return (today + _dt.timedelta(days=offset)).isoformat()

		cap.add_item(name='Old milk', expires_on=iso(-1), location='fridge', qty='1', unit='l')
		cap.add_item(name='Yogurt', expires_on=iso(2), location='fridge')
		cap.add_item(name='Eggs', expires_on=iso(20), location='fridge', qty='12', unit='pc')
		cap.add_item(name='Mystery jar', location='pantry')  # no expiry -> unknown

		r = cap.radar(days='7')
		assert r['status'] == 'success'
		assert r['expired_count'] == 1 and r['expired'][0]['name'] == 'Old milk'
		assert r['expired'][0]['days_until'] == -1
		assert [i['name'] for i in r['expiring_soon']] == ['Yogurt']
		assert r['unknown_count'] == 1 and r['unknown'][0]['name'] == 'Mystery jar'
		# use-first: expired before expiring
		assert [i['name'] for i in r['use_first']] == ['Old milk', 'Yogurt']

	def test_wider_window_includes_more(self, tmp_path):
		cap = _cap(tmp_path)
		soon = (_dt.date.today() + _dt.timedelta(days=20)).isoformat()
		cap.add_item(name='Eggs', expires_on=soon)
		assert cap.radar(days='7')['expiring_count'] == 0
		assert cap.radar(days='30')['expiring_count'] == 1

	def test_use_and_dispose(self, tmp_path):
		cap = _cap(tmp_path)
		item = cap.add_item(name='Milk', qty='2', unit='l')['item']
		assert cap.use_item(item_id=item['id'], qty='0.5')['item']['qty'] == 1.5
		# Over-use refused, stock unchanged.
		assert cap.use_item(item_id=item['id'], qty='99')['status'] == 'error'
		assert cap.list_items()['items'][0]['qty'] == 1.5
		assert cap.dispose_item(item_id=item['id'])['status'] == 'success'
		assert cap.list_items()['count'] == 0
		assert cap.dispose_item(item_id=item['id'])['status'] == 'error'
		assert cap.use_item(item_id=item['id'])['status'] == 'error'

	def test_validation(self, tmp_path):
		cap = _cap(tmp_path)
		assert cap.add_item(name='X', expires_on='next week')['status'] == 'error'
		assert cap.add_item(name='X', location='garage')['status'] == 'error'
		assert cap.add_item(name='X', opened_on='2026-13-01')['status'] == 'error'
		assert cap.dispose_item(item_id='nope')['status'] == 'error'
