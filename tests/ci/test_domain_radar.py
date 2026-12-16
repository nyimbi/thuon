# tests/ci/test_domain_radar.py
"""Domain radar cap #217: expiry radar + proactive source; SQLite + PG parity."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _d(offset):
	return (_dt.date.today() + _dt.timedelta(days=offset)).isoformat()


def _exercise(store):
	from core.domain_radar import DomainRadarStore

	assert isinstance(store, DomainRadarStore)
	d = store.add_domain('https://Example.COM/path', registrar='RegCo',
						 registered_date=_d(-300), expiry_date=_d(-2))
	assert d['domain'] == 'example.com'  # normalized
	store.add_domain('soon.example', expiry_date=_d(10))
	store.add_domain('safe.example', expiry_date=_d(400), auto_renew=True)
	store.add_domain('nodate.example', notes='no expiry recorded')
	r = store.radar(days=60)
	assert r['expired_count'] == 1 and r['expired'][0]['domain'] == 'example.com'
	assert r['expiring_count'] == 1 and r['expiring'][0]['domain'] == 'soon.example'
	assert r['no_expiry_count'] == 1
	retired = store.set_status(d['id'], 'retired')
	assert retired['status'] == 'retired'
	assert store.radar(days=60)['expired_count'] == 0
	assert store.get_by_domain('EXAMPLE.com')['id'] == d['id']
	return store


class TestDomainStore:
	def test_sqlite(self, tmp_path):
		import pytest

		from core.domain_radar import DomainRadarStore

		store = _exercise(DomainRadarStore(db_path=tmp_path / 'dom.db'))
		with pytest.raises(ValueError):
			store.add_domain('not a domain')
		with pytest.raises(ValueError):
			store.add_domain('example.com')  # duplicate (retired still exists)
		with pytest.raises(ValueError):
			store.add_domain('x.example', registered_date=_d(5),
							 expiry_date=_d(-5))
		with pytest.raises(ValueError):
			store.set_status('nope', 'retired')

	def test_pg_parity(self, pg_uri):
		from core.domain_radar import DomainRadarStore

		_exercise(DomainRadarStore(pg_uri=pg_uri))


class TestDomainCap:
	def test_cap_flow(self, tmp_path):
		from capabilities.domain_radar import DomainRadarCap
		from core.domain_radar import DomainRadarStore

		cap = DomainRadarCap(store=DomainRadarStore(db_path=tmp_path / 'dom.db'))
		out = cap.add_domain(domain='ClientSite.org', registrar='RegCo',
							 expiry_date=_d(15), auto_renew='false')
		assert out['status'] == 'success'
		assert out['domain']['domain'] == 'clientsite.org'
		assert out['domain']['auto_renew'] == 0
		assert cap.add_domain(domain='bad domain')['status'] == 'error'
		r = cap.radar(days='60')
		assert r['expiring_count'] == 1
		done = cap.retire_domain(domain_id=out['domain']['id'])
		assert done['domain']['status'] == 'retired'
		assert cap.delete_domain(domain_id='missing')['status'] == 'error'
		assert cap.list_domains(status='retired')['count'] == 1

	def test_proactive_source(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		from capabilities.proactive_scan import _default_sources
		from core.domain_radar import DomainRadarStore

		store = DomainRadarStore()
		store.add_domain('gone.example', expiry_date=_d(-3))
		store.add_domain('manual.example', expiry_date=_d(9))
		findings = _default_sources()['domains']()
		kinds = {f['kind'] for f in findings}
		assert kinds == {'domain_expired', 'domain_expiring'}
		assert any('auto-renew OFF' in f['message'] for f in findings
					if f['kind'] == 'domain_expiring')
