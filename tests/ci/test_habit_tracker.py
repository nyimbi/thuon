# tests/ci/test_habit_tracker.py
"""Habit tracker cap: check-ins, streaks, adherence, due-today."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path):
	from capabilities.habit_tracker import HabitTrackerCap
	from core.habit_tracker import HabitTrackerStore

	return HabitTrackerCap(store=HabitTrackerStore(db_path=tmp_path / 'habits.db'))


class TestHabitTrackerCap:
	def test_streak_and_adherence(self, tmp_path):
		cap = _cap(tmp_path)
		assert cap.create_habit(name='Meditate', target_per_week='7')['status'] == 'success'
		assert cap.create_habit(name='Meditate')['status'] == 'error'  # duplicate
		today = _dt.date.today()
		for offset in (4, 3, 2, 1):  # gap yesterday->today handled below
			day = (today - _dt.timedelta(days=offset)).isoformat()
			assert cap.check_in(habit='Meditate', date=day)['status'] == 'success'
		# Break: no check-in 1 day ago already covered; today missing → streak counts to yesterday.
		stats = cap.habit_stats(habit='Meditate')
		assert stats['status'] == 'success'
		assert stats['current_streak'] == 4
		assert stats['checked_today'] is False
		assert cap.due_today()['due_today'] == ['Meditate']
		assert cap.check_in(habit='meditate', date=today.isoformat())['status'] == 'success'
		stats = cap.habit_stats(habit='meditate')
		assert stats['current_streak'] == 5 and stats['checked_today'] is True
		assert stats['adherence_7d']['checkin_days'] == 5
		assert cap.due_today()['count'] == 0

	def test_streak_breaks_on_gap(self, tmp_path):
		cap = _cap(tmp_path)
		cap.create_habit(name='Run', target_per_week='3')
		today = _dt.date.today()
		for offset in (10, 9, 8, 2, 1, 0):
			cap.check_in(habit='Run', date=(today - _dt.timedelta(days=offset)).isoformat())
		stats = cap.habit_stats(habit='Run')
		assert stats['current_streak'] == 3
		assert stats['best_streak'] == 3
		# 3x/week target: 3 check-in days in last 7 → adherence 1.0
		assert stats['adherence_7d']['adherence'] == 1.0

	def test_validation(self, tmp_path):
		import pytest
		from core.capability_support import CapabilityInputError

		cap = _cap(tmp_path)
		with pytest.raises(CapabilityInputError):
			cap.create_habit(name='')
		assert cap.check_in(habit='Nope')['status'] == 'error'
		cap.create_habit(name='Read')
		future = (_dt.date.today() + _dt.timedelta(days=1)).isoformat()
		assert cap.check_in(habit='Read', date=future)['status'] == 'error'
		assert cap.check_in(habit='Read', date='not-a-date')['status'] == 'error'
		assert cap.habit_stats(habit='Nope')['status'] == 'error'

	def test_daily_brief_habits_section(self, tmp_path, monkeypatch):
		import core.habit_tracker as ht
		from capabilities.daily_brief import DailyBrief
		from core.habit_tracker import HabitTrackerStore

		store = HabitTrackerStore(db_path=tmp_path / 'habits.db')
		store.create_habit('Meditate')
		monkeypatch.setattr(ht, 'HabitTrackerStore', lambda: store)

		sec = DailyBrief(ai_engine=lambda *a, **k: '')._habits_section(
			_dt.date.today().isoformat())
		assert sec['status'] == 'ok'
		assert sec['due_today'] == ['Meditate']
		assert sec['habits'][0]['name'] == 'Meditate'
