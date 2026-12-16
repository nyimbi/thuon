# tests/ci/test_okr_forecast.py
"""OKR/milestone forecast: pure pace logic + both cap methods."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


class TestOkrForecastCore:
	def test_on_track_ahead_behind_completed_missed(self):
		from core.okr_forecast import forecast_items, parse_milestones

		today = _dt.date(2026, 12, 21)  # halfway through a 20-day window
		items = parse_milestones(
			'On track|2026-12-11|2026-12-31|50;'
			'Ahead|2026-12-11|2026-12-31|80;'
			'Behind|2026-12-11|2026-12-31|10;'
			'Done|2026-12-11|2026-12-31|100')
		out = forecast_items(items, today=today)
		by_name = {r['name']: r for r in out['items']}
		assert by_name['On track']['status'] == 'on_track'
		assert by_name['On track']['probability'] == 0.9
		assert by_name['Ahead']['status'] == 'ahead'
		assert by_name['Ahead']['projected_date'] < '2026-12-31'
		assert by_name['Behind']['status'] == 'behind'
		assert by_name['Behind']['probability'] == 0.15
		assert by_name['Done']['status'] == 'completed'
		assert by_name['Done']['probability'] == 1.0
		assert out['by_status']['behind'] == 1

	def test_decreasing_target_and_missed(self):
		from core.okr_forecast import forecast_item

		row = forecast_item('Churn', 10.0, 7.0, 4.0,
							_dt.date(2026, 12, 1), _dt.date(2026, 12, 31),
							_dt.date(2026, 12, 16))
		assert row['progress_pct'] == 50.0
		missed = forecast_item('Late', 0.0, 40.0, 100.0,
							   _dt.date(2026, 11, 1), _dt.date(2026, 12, 1),
							   _dt.date(2026, 12, 16))
		assert missed['status'] == 'missed' and missed['probability'] == 0.0

	def test_not_started_and_zero_span(self):
		from core.okr_forecast import forecast_item

		row = forecast_item('Future', 0.0, 0.0, 100.0,
							_dt.date(2027, 1, 1), _dt.date(2027, 2, 1),
							_dt.date(2026, 12, 21))
		assert row['status'] == 'not_started' and row['probability'] is None
		flat = forecast_item('Flat', 5.0, 5.0, 5.0,
							 _dt.date(2026, 12, 1), _dt.date(2026, 12, 31),
							 _dt.date(2026, 12, 21))
		assert flat['status'] == 'unknown'


class TestOkrForecastCapMethods:
	def test_project_task_manager_method(self):
		from capabilities.ProjectTaskManager import ProjectTaskManager

		cap = ProjectTaskManager(ai_engine=lambda prompt: '{}')
		out = cap.forecast_milestones(
			milestones='Beta|2026-12-11|2026-12-31|50', today='2026-12-21')
		assert out['status'] == 'success'
		assert out['items'][0]['status'] == 'on_track'
		assert cap.forecast_milestones(milestones='Bad spec')['status'] == 'error'

	def test_strategic_planning_method_decreasing(self):
		from capabilities.strategic_planning import StrategicPlanner

		cap = StrategicPlanner(ai_engine=lambda prompt: '{}')
		out = cap.forecast_objectives(
			objectives_spec='Cut churn|10|7|4|2026-12-01|2026-12-31',
			today='2026-12-16')
		assert out['status'] == 'success'
		assert out['items'][0]['progress_pct'] == 50.0
		assert cap.forecast_objectives(objectives_spec='X|1|2')['status'] == 'error'
