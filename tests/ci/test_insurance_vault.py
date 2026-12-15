# tests/ci/test_insurance_vault.py
"""Insurance vault cap: policies, claims, radar, premiums, gaps."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path):
	from capabilities.insurance_vault import InsuranceVaultCap
	from core.insurance_vault import InsuranceVaultStore

	return InsuranceVaultCap(
		store=InsuranceVaultStore(db_path=tmp_path / 'insurance.db'))


class TestInsuranceVaultCap:
	def test_policies_radar_and_premiums(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today()

		def iso(offset):
			return (today + _dt.timedelta(days=offset)).isoformat()

		cap.add_policy(name='Health Plus', kind='health', insurer='Acme',
					   premium='100', premium_period='monthly', renewal_date=iso(-5))
		cap.add_policy(name='Car Cover', kind='auto', premium='1200',
					   premium_period='annual', renewal_date=iso(20))
		cap.add_policy(name='Old Life', kind='life', premium='50',
					   premium_period='monthly')  # no renewal date -> unknown

		r = cap.renewal_radar(days='60')
		assert [p['name'] for p in r['lapsed']] == ['Health Plus']
		assert [p['name'] for p in r['renewing_soon']] == ['Car Cover']
		assert [p['name'] for p in r['unknown_renewal']] == ['Old Life']

		summary = cap.premium_summary()
		# Active = not lapsed: Car 1200/yr + Old Life 50*12=600 → 1800 (lapsed excluded).
		assert summary['annual_premium_total'] == 1800.0
		assert summary['by_kind'] == {'auto': 1200.0, 'life': 600.0}
		assert summary['active_policies'] == 2

	def test_claims_flow(self, tmp_path):
		cap = _cap(tmp_path)
		cap.add_policy(name='Car Cover', kind='auto')
		out = cap.log_claim(policy='car cover', amount='2500', status='filed',
							description='Dent repair')
		assert out['status'] == 'success' and out['claim']['policy_name'] == 'Car Cover'
		claims = cap.list_claims(policy='Car Cover')
		assert claims['count'] == 1 and claims['claims'][0]['amount'] == 2500.0
		assert cap.list_claims(policy='Nope')['status'] == 'error'

	def test_coverage_gaps(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today()
		future = (today + _dt.timedelta(days=30)).isoformat()
		cap.add_policy(name='Health', kind='health', renewal_date=future)
		cap.add_policy(name='Old Auto', kind='auto',
					   renewal_date=(today - _dt.timedelta(days=1)).isoformat())
		gaps = cap.coverage_gaps(required='health,auto,home')
		assert gaps['covered'] == ['health']
		# Lapsed auto does not count as covered.
		assert gaps['gaps'] == ['auto', 'home']

	def test_validation(self, tmp_path):
		cap = _cap(tmp_path)
		cap.add_policy(name='Home Cover', kind='home')
		assert cap.add_policy(name='Home Cover', kind='home')['status'] == 'error'
		assert cap.add_policy(name='X', kind='spaceship')['status'] == 'error'
		assert cap.add_policy(name='Y', premium='-1')['status'] == 'error'
		assert cap.add_policy(name='Z', premium_period='weekly')['status'] == 'error'
		assert cap.add_policy(name='W', renewal_date='next year')['status'] == 'error'
		assert cap.log_claim(policy='Nope')['status'] == 'error'
		assert cap.log_claim(policy='Home Cover', status='pending')[
			'status'] == 'error'
		assert cap.log_claim(policy='Home Cover', amount='-3')['status'] == 'error'
