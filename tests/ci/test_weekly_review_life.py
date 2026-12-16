# tests/ci/test_weekly_review_life.py
"""Weekly review life context: habits, follow-ups, bills, proactive scan."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _generator(tmp_path, monkeypatch):
	import core.bill_calendar as bc_mod
	import core.habit_tracker as ht_mod
	import core.meeting_followthrough as ft_mod
	import core.proactive_scan as ps_mod
	from capabilities.weekly_review_generator import WeeklyReviewGenerator
	from core.bill_calendar import BillCalendarStore
	from core.habit_tracker import HabitTrackerStore
	from core.meeting_followthrough import MeetingFollowthroughStore
	from core.proactive_scan import ProactiveScanStore

	today = _dt.date.today()
	habits = HabitTrackerStore(db_path=tmp_path / 'habits.db')
	habits.create_habit('Meditate')
	monkeypatch.setattr(ht_mod, 'HabitTrackerStore', lambda: habits)

	ft = MeetingFollowthroughStore(db_path=tmp_path / 'ft.db')
	ft.add_action('Send Q3 numbers', meeting_title='Sync', owner='Ama',
				  due_date=(today - _dt.timedelta(days=2)).isoformat())
	monkeypatch.setattr(ft_mod, 'MeetingFollowthroughStore', lambda: ft)

	bills = BillCalendarStore(db_path=tmp_path / 'bills.db')
	bills.add_bill('Rent', amount=1500, currency='KES',
				   next_due=(today - _dt.timedelta(days=1)).isoformat())
	monkeypatch.setattr(bc_mod, 'BillCalendarStore', lambda: bills)

	scan = ProactiveScanStore(db_path=tmp_path / 'scan.db')
	scan.record_run([{'kind': 'bill_overdue', 'severity': 'high',
					  'message': 'Rent overdue', 'source': 'bills'}])
	monkeypatch.setattr(ps_mod, 'ProactiveScanStore', lambda: scan)

	gen = WeeklyReviewGenerator(ai_engine=lambda prompt: '{}')
	gen._unavailable = []  # normally set by generate()
	return gen


class TestWeeklyReviewLifeContext:
	def test_life_context_aggregates_all_sources(self, tmp_path, monkeypatch):
		gen = _generator(tmp_path, monkeypatch)
		text = gen._gather_life_context()
		assert 'Meditate' in text
		assert 'habits due today' in text
		assert 'follow-ups: 1 overdue' in text
		assert 'Send Q3 numbers' in text
		assert 'bills: 1 overdue' in text
		assert 'proactive scan: 1 finding(s)' in text
		assert 'Rent overdue' in text
		assert gen._unavailable == []

	def test_life_context_failure_isolated(self, tmp_path, monkeypatch):
		import core.habit_tracker as ht_mod

		gen = _generator(tmp_path, monkeypatch)

		def boom():
			raise RuntimeError('habits down')

		monkeypatch.setattr(ht_mod, 'HabitTrackerStore', boom)
		text = gen._gather_life_context()
		# Other sources still render; failure recorded, not raised.
		assert 'bills: 1 overdue' in text
		assert any('habits_context' in u for u in gen._unavailable)
