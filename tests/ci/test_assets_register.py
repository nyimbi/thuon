# tests/ci/test_assets_register.py
"""Assets register cap: purchases, warranty radar, service log."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path):
	from capabilities.assets_register import AssetsRegisterCap
	from core.assets_register import AssetsRegisterStore

	return AssetsRegisterCap(
		store=AssetsRegisterStore(db_path=tmp_path / 'assets.db'))


class TestAssetsRegisterCap:
	def test_warranty_from_months_and_radar(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today()
		bought = (today - _dt.timedelta(days=340)).isoformat()
		row = cap.add_asset(name='Laptop', category='electronics', serial='X1',
							purchase_date=bought, purchase_price='120000',
							currency='KES', warranty_months='12',
							receipt_id='r-1')['asset']
		# 340d ago + 12 months → ~25 days of warranty left.
		assert row['warranty_until']
		r = cap.radar(days='90')
		assert 20 <= r['warranty_expiring'][0]['warranty_days_left'] <= 30
		assert [a['name'] for a in r['warranty_expiring']] == ['Laptop']
		assert r['purchase_value_by_currency'] == {'KES': 120000.0}

	def test_explicit_warranty_and_unknown(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today()
		past = (today - _dt.timedelta(days=5)).isoformat()
		cap.add_asset(name='Expired TV', warranty_until=past)
		cap.add_asset(name='Mystery box')
		r = cap.radar(days='90')
		assert [a['name'] for a in r['warranty_expired']] == ['Expired TV']
		assert [a['name'] for a in r['unknown_warranty']] == ['Mystery box']

	def test_service_history_and_status(self, tmp_path):
		cap = _cap(tmp_path)
		a = cap.add_asset(name='Washer', purchase_price='45000',
						  currency='KES')['asset']
		cap.log_service(asset_id=a['id'], description='Drum replaced',
						cost='8000')
		cap.log_service(asset_id=a['id'], description='Inspection')
		hist = cap.service_history(asset_id=a['id'])
		assert len(hist['services']) == 2 and hist['service_spend'] == 8000.0
		assert hist['asset']['name'] == 'Washer'
		sold = cap.set_status(asset_id=a['id'], status='sold')
		assert sold['asset']['status'] == 'sold'
		assert cap.list_assets(status='owned')['count'] == 0

	def test_validation(self, tmp_path):
		cap = _cap(tmp_path)
		assert cap.add_asset(name='X', purchase_date='last year')[
			'status'] == 'error'
		assert cap.add_asset(name='X', purchase_price='-1')['status'] == 'error'
		assert cap.add_asset(name='X', warranty_months='many')[
			'status'] == 'error'
		assert cap.log_service(asset_id='nope')['status'] == 'error'
		assert cap.set_status(asset_id='nope', status='sold')['status'] == 'error'
