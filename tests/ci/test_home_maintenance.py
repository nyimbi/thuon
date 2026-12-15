# tests/ci/test_home_maintenance.py
"""Home maintenance cap: schedules, completions advancing due dates, radar."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path):
	from capabilities.home_maintenance import HomeMaintenanceCap
	from core.home_maintenance import HomeMaintenanceStore

	return HomeMaintenanceCap(
		store=HomeMaintenanceStore(db_path=tmp_path / 'home.db'))


class TestHomeMaintenanceCap:
	def test_next_due_from_last_done_and_completion_advances(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today()
		last = (today - _dt.timedelta(days=360)).isoformat()
		row = cap.add_schedule(name='Boiler service', interval_days='365',
							   category='heating', last_done=last)
		assert row['status'] == 'success'
		# 360 days ago + 365 interval = due in 5 days.
		assert row['schedule']['next_due'] == (
			today + _dt.timedelta(days=5)).isoformat()
		out = cap.log_completion(name='boiler service', date=today.isoformat(),
								 cost='180')
		assert out['status'] == 'success'
		assert out['completion']['next_due'] == (
			today + _dt.timedelta(days=365)).isoformat()
		r = cap.radar(days='30')
		assert r['overdue_count'] == 0 and r['due_soon_count'] == 0
		assert cap.spend(days='365')['total_cost'] == 180.0

	def test_radar_buckets(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today()

		def iso(offset):
			return (today + _dt.timedelta(days=offset)).isoformat()

		cap.add_schedule(name='Overdue job', interval_days='30', next_due=iso(-3))
		cap.add_schedule(name='Today job', interval_days='30', next_due=iso(0))
		cap.add_schedule(name='Soon job', interval_days='30', next_due=iso(10))
		cap.add_schedule(name='Later job', interval_days='30', next_due=iso(90))
		r = cap.radar(days='30')
		assert [i['name'] for i in r['overdue']] == ['Overdue job']
		assert r['overdue'][0]['days_until'] == -3
		assert [i['name'] for i in r['due_today']] == ['Today job']
		assert [i['name'] for i in r['due_soon']] == ['Soon job']

	def test_default_next_due_is_today_plus_interval(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today()
		row = cap.add_schedule(name='HVAC filter', interval_days='90')
		assert row['schedule']['next_due'] == (
			today + _dt.timedelta(days=90)).isoformat()

	def test_validation_and_history(self, tmp_path):
		cap = _cap(tmp_path)
		cap.add_schedule(name='Gutter clean', interval_days='180')
		assert cap.add_schedule(name='Gutter clean', interval_days='30')[
			'status'] == 'error'  # duplicate
		assert cap.add_schedule(name='Bad interval', interval_days='0')[
			'status'] == 'error'
		assert cap.add_schedule(name='Bad date', interval_days='30',
								last_done='sometime')['status'] == 'error'
		assert cap.log_completion(name='Nope')['status'] == 'error'
		assert cap.log_completion(name='Gutter clean', cost='-5')['status'] == 'error'
		cap.log_completion(name='Gutter clean', cost='90')
		hist = cap.history(name='gutter clean')
		assert hist['count'] == 1 and hist['completions'][0]['cost'] == 90.0
		assert cap.history(name='Nope')['status'] == 'error'
