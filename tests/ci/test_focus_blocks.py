# tests/ci/test_focus_blocks.py
"""Focus blocks cap: timeboxing into calendar gaps, deadlines, summary."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


class _FakeCalendar:
	def __init__(self, events):
		self._events = events

	def all(self, include_past=False):
		return list(self._events)


def _cap(tmp_path, calendar_events=()):
	from capabilities.focus_blocks import FocusBlocksCap
	from core.focus_blocks import FocusBlocksStore

	return FocusBlocksCap(
		store=FocusBlocksStore(db_path=tmp_path / 'focus.db'),
		calendar_store=_FakeCalendar(list(calendar_events)))


class TestFocusBlocksCap:
	def test_plan_respects_calendar_and_deadline(self, tmp_path):
		cap = _cap(tmp_path, calendar_events=[
			{'date': '2026-12-21', 'time': '09:00', 'title': 'Standup'}])
		out = cap.plan_day(
			tasks='Write report|90|2026-12-22|1; Review PRs|30|2026-12-21|2',
			date='2026-12-21', block_minutes='30')
		assert out['status'] == 'success' and out['planned'] >= 4
		blocks = cap.list_blocks(date='2026-12-21')['blocks']
		# 09:00 standup blocks the first hour → first block starts 10:00.
		assert blocks[0]['start_at'] >= '2026-12-21T10:00'
		# All 30 minutes of the due-today task placed on the 21st.
		review = [b for b in blocks if b['task_title'] == 'Review PRs']
		assert sum(b['minutes'] for b in review) == 30
		assert all(b['entry_date'] <= '2026-12-22' for b in blocks)

	def test_unscheduled_remainder_reported(self, tmp_path):
		cap = _cap(tmp_path)
		out = cap.plan_day(tasks='Huge task|5000|2026-12-21|1',
						   date='2026-12-21', block_minutes='60',
						   work_start='9', work_end='10', horizon_days='1')
		assert out['unscheduled']
		assert out['unscheduled'][0]['unplaced_minutes'] > 0

	def test_plan_from_task_store(self, tmp_path):
		from capabilities.focus_blocks import FocusBlocksCap
		from core.focus_blocks import FocusBlocksStore

		class FakeTasks:
			def all(self):
				return [{'id': 't1', 'title': 'Write docs', 'priority': 2,
						 'due_date': '2026-12-23'},
						{'id': 't2', 'title': 'Reply emails', 'priority': 1,
						 'due_date': None}]

		cap = FocusBlocksCap(
			store=FocusBlocksStore(db_path=tmp_path / 'focus.db'),
			calendar_store=_FakeCalendar([]), task_store=FakeTasks())
		out = cap.plan_from_tasks(date='2026-12-21', estimate_minutes='50')
		assert out['status'] == 'success' and out['planned'] >= 2
		titles = {b['task_title'] for b in out['blocks']}
		assert titles == {'Write docs', 'Reply emails'}

	def test_mark_done_and_summary(self, tmp_path):
		cap = _cap(tmp_path)
		out = cap.plan_day(tasks='Deep work|50|2026-12-21|1', date='2026-12-21',
						   block_minutes='25')
		first = out['blocks'][0]
		assert cap.mark_block(block_id=first['id'], status='done')['status'] == 'success'
		summary = cap.day_summary(date='2026-12-21')
		assert summary['done_minutes'] == 25 and summary['planned_minutes'] == 25
		assert cap.mark_block(block_id='nope')['status'] == 'error'
		assert cap.mark_block(block_id=first['id'],
							  status='lost')['status'] == 'error'

	def test_validation(self, tmp_path):
		import pytest
		from core.capability_support import CapabilityInputError

		cap = _cap(tmp_path)
		assert cap.plan_day(tasks='X|30', date='tomorrow')['status'] == 'error'
		with pytest.raises(CapabilityInputError):
			cap.plan_day(tasks='   ', date='2026-12-21')
		assert cap.plan_day(tasks='|30', date='2026-12-21')['status'] == 'error'
