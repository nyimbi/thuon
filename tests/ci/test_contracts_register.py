# tests/ci/test_contracts_register.py
"""Contracts register cap #214: term/notice radar; SQLite + PG parity."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _d(offset):
	return (_dt.date.today() + _dt.timedelta(days=offset)).isoformat()


def _exercise(store):
	from core.contracts_register import ContractsRegisterStore

	assert isinstance(store, ContractsRegisterStore)
	lease = store.add_contract('Office lease', counterparty='Landlord Ltd',
							   kind='lease', value_amount=2400000,
							   currency='kes', start_date=_d(-300),
							   end_date=_d(20), notice_days=30)
	assert lease['status'] == 'active' and lease['currency'] == 'KES'
	store.add_contract('Old MSA', kind='service', end_date=_d(-3))
	store.add_contract('Long supply', kind='supply', end_date=_d(200),
					   notice_days=30)
	r = store.radar(days=90)
	assert r['expired_count'] == 1 and r['expired'][0]['name'] == 'Old MSA'
	# Lease ends in 20d with 30d notice: notice deadline already passed.
	assert any(c['name'] == 'Office lease' for c in r['notice_due'])
	assert any(c['name'] == 'Office lease' for c in r['expiring'])
	assert not any(c['name'] == 'Long supply' for c in r['expiring'])
	ended = store.set_status(lease['id'], 'ended')
	assert ended['status'] == 'ended'
	assert store.list_contracts(status='active') and \
		all(c['name'] != 'Office lease' for c in store.list_contracts(status='active'))
	return store


class TestContractsStore:
	def test_sqlite(self, tmp_path):
		import pytest

		from core.contracts_register import ContractsRegisterStore

		store = _exercise(ContractsRegisterStore(db_path=tmp_path / 'c.db'))
		with pytest.raises(ValueError):
			store.add_contract('x', kind='marriage')
		with pytest.raises(ValueError):
			store.add_contract('x', end_date=_d(5), start_date=_d(10))
		with pytest.raises(ValueError):
			store.add_contract('x', value_amount=-1)
		with pytest.raises(ValueError):
			store.set_status('nope', 'ended')
		with pytest.raises(ValueError):
			store.set_status(store.list_contracts()[0]['id'], 'paused')

	def test_pg_parity(self, pg_uri):
		from core.contracts_register import ContractsRegisterStore

		_exercise(ContractsRegisterStore(pg_uri=pg_uri))


class TestContractsCap:
	def test_cap_flow(self, tmp_path):
		from capabilities.contracts_register import ContractsRegisterCap
		from core.contracts_register import ContractsRegisterStore

		cap = ContractsRegisterCap(
			store=ContractsRegisterStore(db_path=tmp_path / 'c.db'))
		out = cap.add_contract(name='Retainer', counterparty='Client Co',
							   kind='service', value_amount='150000',
							   end_date=_d(45), notice_days='30')
		assert out['status'] == 'success'
		assert out['contract']['value_amount'] == 150000
		assert cap.add_contract(name='Bad', value_amount='lots')['status'] == 'error'
		r = cap.radar(days='90')
		assert r['expiring_count'] == 1 and r['notice_due_count'] == 1
		lst = cap.list_contracts(status='active')
		assert lst['count'] == 1
		done = cap.end_contract(contract_id=out['contract']['id'])
		assert done['contract']['status'] == 'ended'
		assert cap.radar(days='90')['expiring_count'] == 0

	def test_proactive_source(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		from capabilities.proactive_scan import _default_sources
		from core.contracts_register import ContractsRegisterStore

		store = ContractsRegisterStore()
		store.add_contract('Expired NDA', kind='nda', end_date=_d(-1))
		store.add_contract('Renewing lease', kind='lease', end_date=_d(60),
						   notice_days=45)
		findings = _default_sources()['contracts']()
		kinds = {f['kind'] for f in findings}
		assert 'contract_expired' in kinds
		assert 'contract_notice' in kinds
