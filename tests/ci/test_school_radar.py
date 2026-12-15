# tests/ci/test_school_radar.py
"""School radar cap: terms, events, radar buckets."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path):
	from capabilities.school_radar import SchoolRadarCap
	from core.school_radar import SchoolRadarStore

	return SchoolRadarCap(store=SchoolRadarStore(db_path=tmp_path / 'school.db'))


class TestSchoolRadarCap:
	def test_terms_and_status(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today()

		def iso(offset):
			return (today + _dt.timedelta(days=offset)).isoformat()

		cap.add_term(name='Summer', start_date=iso(-10), end_date=iso(20))
		cap.add_term(name='Autumn', start_date=iso(40), end_date=iso(100))
		st = cap.term_status()
		assert st['in_term'] is True and st['term'] == 'Summer'
		assert st['days_left_in_term'] == 20
		# Overlap refused, inverted range refused.
		assert cap.add_term(name='Clash', start_date=iso(0),
							end_date=iso(5))['status'] == 'error'
		assert cap.add_term(name='Backwards', start_date=iso(200),
							end_date=iso(150))['status'] == 'error'

	def test_holiday_gap_status(self, tmp_path):
		store = _cap(tmp_path)._store
		today = _dt.date.today()
		store.add_term('Past', (today - _dt.timedelta(days=50)).isoformat(),
					   (today - _dt.timedelta(days=10)).isoformat())
		store.add_term('Future', (today + _dt.timedelta(days=15)).isoformat(),
					   (today + _dt.timedelta(days=60)).isoformat())
		st = store.term_status(today)
		assert st['in_term'] is False
		assert st['next_term']['name'] == 'Future'
		assert st['days_until_next_term'] == 15

	def test_events_radar_and_completion(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today()

		def iso(offset):
			return (today + _dt.timedelta(days=offset)).isoformat()

		cap.add_event(title='Maths exam', date=iso(5), child_name='Ama',
					  category='exam')
		cap.add_event(title='Consent form due', date=iso(-1), child_name='Ama',
					  category='form')
		cap.add_event(title='Zoo trip', date=iso(90), child_name='Kofi',
					  category='trip')
		r = cap.radar(days='30')
		assert [e['title'] for e in r['upcoming']] == ['Maths exam']
		assert [e['title'] for e in r['overdue']] == ['Consent form due']
		assert cap.list_events(child_name='kofi')['count'] == 1
		ev = cap.list_events(child_name='Ama', category='exam')['events'][0]
		assert cap.complete_event(event_id=ev['id'])['status'] == 'success'
		assert cap.radar(days='30')['upcoming_count'] == 0

	def test_validation(self, tmp_path):
		cap = _cap(tmp_path)
		assert cap.add_event(title='X', date='next Friday')['status'] == 'error'
		assert cap.add_event(title='X', date='2026-12-25',
							 category='party')['status'] == 'error'
		assert cap.complete_event(event_id='nope')['status'] == 'error'
