# tests/ci/test_scheduler_assistant.py
"""Scheduler assistant cap: fairness ranking, busy avoidance, filters."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


class _FakeCalendar:
	def __init__(self, events):
		self._events = events

	def all(self, include_past=False):
		return list(self._events)


def _cap(tmp_path, calendar_events=()):
	from capabilities.scheduler_assistant import SchedulerAssistantCap
	from core.scheduler_assistant import SchedulerAssistantStore

	return SchedulerAssistantCap(
		store=SchedulerAssistantStore(db_path=tmp_path / 'sched.db'),
		calendar_store=_FakeCalendar(list(calendar_events)))


class TestSchedulerAssistantCap:
	def test_fairness_prefers_overlap_hours(self, tmp_path):
		cap = _cap(tmp_path)
		# 2026-12-21 is a Monday. Nairobi +03 vs New York -05: best overlap
		# is 16:00 UTC (19:00 Nairobi / 11:00 New York) — penalty 0 slots
		# exist and must rank first.
		out = cap.find_slots(start_date='2026-12-21', days='1',
							 duration_minutes='60',
							 participants='Ama:+03:00,Kofi:-05:00', limit='5')
		assert out['status'] == 'success' and out['count'] == 5
		top = out['slots'][0]
		assert top['fairness_penalty'] == 0.0
		assert top['start_utc'] >= '2026-12-21T13:00'  # NY >=08:00
		assert top['start_utc'] <= '2026-12-21T17:00'  # Nairobi <=20:00 end
		penalties = [s['fairness_penalty'] for s in out['slots']]
		assert penalties == sorted(penalties)

	def test_busy_blocks_excluded(self, tmp_path):
		cap = _cap(tmp_path, calendar_events=[
			{'date': '2026-12-21', 'time': '08:00', 'title': 'Standup'}])
		cap.add_busy(start_at='2026-12-21T09:00:00Z',
					 end_at='2026-12-21T12:00:00Z', label='External hold')
		out = cap.find_slots(start_date='2026-12-21', days='1',
							 duration_minutes='60', participants='Me:+00:00')
		starts = {s['start_utc'] for s in out['slots']}
		assert '2026-12-21T08:00:00+00:00' not in starts
		assert '2026-12-21T10:00:00+00:00' not in starts
		assert '2026-12-21T12:00:00+00:00' in starts or out['slots']

	def test_weekends_skipped_by_default(self, tmp_path):
		cap = _cap(tmp_path)
		# 2026-12-19 is a Saturday, 21st Monday.
		out = cap.find_slots(start_date='2026-12-19', days='3',
							 duration_minutes='30', participants='Me:+00:00',
							 limit='3')
		assert all(not s['start_utc'].startswith(('2026-12-19', '2026-12-20'))
					for s in out['slots'])
		with_we = cap.find_slots(start_date='2026-12-19', days='1',
								 duration_minutes='30', include_weekends='true')
		assert with_we['count'] > 0

	def test_all_day_event_blocks_day(self, tmp_path):
		cap = _cap(tmp_path, calendar_events=[
			{'date': '2026-12-21', 'time': '', 'title': 'Holiday'}])
		out = cap.find_slots(start_date='2026-12-21', days='2',
							 duration_minutes='30', participants='Me:+00:00')
		assert out['slots'] and all(
			not s['start_utc'].startswith('2026-12-21') for s in out['slots'])

	def test_validation(self, tmp_path):
		cap = _cap(tmp_path)
		assert cap.find_slots(start_date='next week')['status'] == 'error'
		assert cap.find_slots(start_date='2026-12-21',
							  participants='Ama')['status'] == 'error'
		assert cap.add_busy(start_at='2026-12-21T10:00:00Z',
							end_at='2026-12-21T09:00:00Z')['status'] == 'error'
		assert cap.add_busy(start_at='nope',
							end_at='2026-12-21T09:00:00Z')['status'] == 'error'
