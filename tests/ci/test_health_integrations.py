# tests/ci/test_health_integrations.py
"""Health integrations: labs + screenings in coach and appointment prep."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path):
	from capabilities.health import HealthCap
	from core.health import HealthStore
	from core.lab_trends import LabTrendsStore
	from core.screening_radar import ScreeningRadarStore

	labs = LabTrendsStore(db_path=tmp_path / 'labs.db')
	screening = ScreeningRadarStore(db_path=tmp_path / 'scr.db')
	cap = HealthCap(store=HealthStore(db_path=tmp_path / 'health.db'),
					labs_store=labs, screening_store=screening)
	return cap, labs, screening


class TestHealthIntegrations:
	def test_coach_surfaces_labs_and_screenings(self, tmp_path):
		cap, labs, screening = _cap(tmp_path)
		today = _dt.date.today()
		labs.add_result('Ama', 'HbA1c', 6.4, today.isoformat(), unit='%',
						ref_low=4.0, ref_high=5.6)
		screening.add_screening(
			'Ama', 'Dental check',
			next_due=(today - _dt.timedelta(days=5)).isoformat())
		coach = cap.weekly_coach(days='7')
		assert coach['lab_flags'] and coach['lab_flags'][0]['latest_flag'] == 'high'
		assert coach['due_screenings']
		joined = ' '.join(coach['suggestions'])
		assert 'HbA1c out of range' in joined
		assert 'screening(s) overdue' in joined

	def test_appointment_prep_includes_sections(self, tmp_path):
		cap, labs, screening = _cap(tmp_path)
		today = _dt.date.today()
		appts = cap.add_appointment(
			title='GP review',
			when=(today + _dt.timedelta(days=7)).isoformat() + 'T09:00',
			provider='Clinic')
		assert appts['status'] == 'success', appts
		labs.add_result('Ama', 'HbA1c', 6.4, today.isoformat(), unit='%',
						ref_low=4.0, ref_high=5.6)
		screening.add_screening('Ama', 'Dental check',
								next_due=today.isoformat())
		prep = cap.appointment_prep()
		assert prep['status'] == 'success'
		assert '## Lab flags' in prep['markdown']
		assert 'HbA1c' in prep['markdown']
		assert '## Due screenings' in prep['markdown']
		assert prep['lab_flags'] and prep['due_screenings']

	def test_empty_stores_stay_quiet(self, tmp_path):
		cap, _labs, _scr = _cap(tmp_path)
		coach = cap.weekly_coach(days='7')
		assert coach['lab_flags'] == [] and coach['due_screenings'] == []
		assert 'HbA1c' not in ' '.join(coach['suggestions'])
