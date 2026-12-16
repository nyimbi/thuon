# tests/ci/test_screening_radar.py
"""Screening radar cap: intervals, completions, radar buckets."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path):
	from capabilities.screening_radar import ScreeningRadarCap
	from core.screening_radar import ScreeningRadarStore

	return ScreeningRadarCap(store=ScreeningRadarStore(db_path=tmp_path / 'scr.db'))


class TestScreeningRadarCap:
	def test_interval_advances_on_completion(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today()
		last = (today - _dt.timedelta(days=350)).isoformat()
		row = cap.add_screening(person='Ama', name='Flu vaccine',
								interval_days='365', last_done=last)['screening']
		# 350d ago + 365d interval → due in 15 days.
		out = cap.log_done(screening_id=row['id'], date=today.isoformat(),
						   provider='Clinic')
		assert out['completion']['next_due'] == (
			today + _dt.timedelta(days=365)).isoformat()
		hist = cap.history(screening_id=row['id'])
		assert len(hist['completions']) == 1
		assert hist['screening']['days_until'] == 365

	def test_radar_buckets(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today()

		def iso(o):
			return (today + _dt.timedelta(days=o)).isoformat()

		cap.add_screening(person='Ama', name='Overdue dental', next_due=iso(-3))
		cap.add_screening(person='Ama', name='Soon check', next_due=iso(10))
		cap.add_screening(person='Kofi', name='Unscheduled')
		r = cap.radar(days='60')
		assert [s['name'] for s in r['overdue']] == ['Overdue dental']
		assert [s['name'] for s in r['due_soon']] == ['Soon check']
		assert [s['name'] for s in r['unknown']] == ['Unscheduled']
		assert r['counts'] == {'overdue': 1, 'due_soon': 1, 'unknown': 1}

	def test_one_off_completion_clears_due(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today()
		row = cap.add_screening(
			person='Kofi', name='Travel clinic',
			next_due=(today + _dt.timedelta(days=5)).isoformat())['screening']
		out = cap.log_done(screening_id=row['id'], date=today.isoformat())
		assert out['completion']['next_due'] == ''  # no interval → unknown again

	def test_validation(self, tmp_path):
		cap = _cap(tmp_path)
		assert cap.add_screening(person='A', name='X',
								 interval_days='0')['status'] == 'error'
		assert cap.add_screening(person='A', name='X',
								 last_done='a while ago')['status'] == 'error'
		assert cap.log_done(screening_id='nope')['status'] == 'error'
		assert cap.history(screening_id='nope')['status'] == 'error'
