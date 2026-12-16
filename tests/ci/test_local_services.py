# tests/ci/test_local_services.py
"""Local services cap: directory, jobs, deterministic recommendations."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path):
	from capabilities.local_services import LocalServicesCap
	from core.local_services import LocalServicesStore

	return LocalServicesCap(store=LocalServicesStore(db_path=tmp_path / 'svc.db'))


def _seeded(cap):
	cap.add_provider(name='Good Plumber', trade='plumber', area='Westlands',
					 vetted='true', contact='0700')
	cap.add_provider(name='New Plumber', trade='plumber', area='Westlands')
	cap.add_provider(name='Cheap Plumber', trade='plumber', area='Eastleigh',
					 vetted='true')
	cap.log_job(provider='Good Plumber', description='Fix leak', cost='5000',
				rating='5')
	cap.log_job(provider='Good Plumber', description='Tap', cost='2000',
				rating='4')
	cap.log_job(provider='Cheap Plumber', description='Fix leak', cost='3000',
				rating='2')
	return cap


class TestLocalServicesCap:
	def test_recommend_ordering(self, tmp_path):
		cap = _seeded(_cap(tmp_path))
		recs = cap.recommend(trade='plumber', limit='3')['providers']
		# Vetted first (Good 4.5avg before Cheap 2.0), unvetted last.
		assert [p['name'] for p in recs] == ['Good Plumber', 'Cheap Plumber',
											'New Plumber']
		assert recs[0]['avg_rating'] == 4.5 and recs[0]['jobs'] == 2
		assert recs[0]['total_spent'] == 7000.0
		assert recs[2]['avg_rating'] is None  # no jobs → no invented rating

	def test_area_filter_prefers_local(self, tmp_path):
		cap = _seeded(_cap(tmp_path))
		recs = cap.recommend(trade='plumber', area='Eastleigh')['providers']
		assert recs and recs[0]['name'] == 'Cheap Plumber'

	def test_history(self, tmp_path):
		cap = _seeded(_cap(tmp_path))
		h = cap.provider_history(name='good plumber')
		assert h['status'] == 'success' and h['jobs_count'] == 2
		assert len(h['jobs']) == 2
		assert h['avg_rating'] == 4.5 and h['rated_jobs'] == 2

	def test_validation(self, tmp_path):
		cap = _seeded(_cap(tmp_path))
		assert cap.add_provider(name='Good Plumber')['status'] == 'error'
		assert cap.log_job(provider='Nope')['status'] == 'error'
		assert cap.log_job(provider='Good Plumber', rating='6')['status'] == 'error'
		assert cap.log_job(provider='Good Plumber', rating='0')['status'] == 'error'
		assert cap.log_job(provider='Good Plumber',
						   cost='-1')['status'] == 'error'
		assert cap.provider_history(name='Nope')['status'] == 'error'
