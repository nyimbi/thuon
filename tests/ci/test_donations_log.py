# tests/ci/test_donations_log.py
"""Donations log cap #216: yearly summaries by currency; SQLite + PG parity."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _exercise(store):
	from core.donations_log import DonationsLogStore

	assert isinstance(store, DonationsLogStore)
	store.log_donation("St. Mary's School", 50000, currency='KES',
					   at_date='2026-03-01', method='bank',
					   category='education', tax_deductible=True,
					   receipt_ref='RCPT-1')
	store.log_donation("St. Mary's School", 20000, currency='KES',
					   at_date='2026-09-01', category='education',
					   tax_deductible=True)
	store.log_donation('Food Bank', 150, currency='USD',
					   at_date='2026-05-01', method='card')
	store.log_donation('Old Gift', 999, currency='KES',
					   at_date='2025-12-01', tax_deductible=True)
	s = store.yearly_summary(year='2026')
	assert s['count'] == 3
	assert s['by_currency']['KES'] == {'total': 70000.0,
									   'deductible_total': 70000.0, 'count': 2}
	assert s['by_currency']['USD']['total'] == 150
	assert s['by_category'] == {'education': 2, 'charity': 1}
	assert s['top_recipients'][0]['recipient'] == "St. Mary's School"
	assert s['top_recipients'][0]['total'] == 70000
	assert len(store.list_donations(year='2025')) == 1
	assert store.delete_donation(store.list_donations(year='2025')[0]['id'])
	return store


class TestDonationsStore:
	def test_sqlite(self, tmp_path):
		import pytest

		from core.donations_log import DonationsLogStore

		store = _exercise(DonationsLogStore(db_path=tmp_path / 'd.db'))
		with pytest.raises(ValueError):
			store.log_donation('x', 0)
		with pytest.raises(ValueError):
			store.log_donation('x', -5)
		with pytest.raises(ValueError):
			store.log_donation('x', 10, category='lottery')
		with pytest.raises(ValueError):
			store.log_donation('x', 10, at_date='someday')

	def test_pg_parity(self, pg_uri):
		from core.donations_log import DonationsLogStore

		_exercise(DonationsLogStore(pg_uri=pg_uri))


class TestDonationsCap:
	def test_cap_flow(self, tmp_path):
		from capabilities.donations_log import DonationsLogCap
		from core.donations_log import DonationsLogStore

		cap = DonationsLogCap(store=DonationsLogStore(db_path=tmp_path / 'd.db'))
		out = cap.log_donation(recipient='Library Fund', amount='25000',
							   currency='kes', at_date='2026-01-15',
							   tax_deductible='true')
		assert out['status'] == 'success'
		assert out['donation']['tax_deductible'] == 1
		assert cap.log_donation(recipient='Bad', amount='lots')['status'] == 'error'
		s = cap.yearly_summary(year='2026')
		assert s['by_currency']['KES']['deductible_total'] == 25000
		assert cap.list_donations(year='2026')['count'] == 1
		assert cap.delete_donation(donation_id='missing')['status'] == 'error'
