# tests/ci/test_workout_planner.py
"""Workout planner cap: library, deterministic generation, done-tracking."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _seeded_cap(tmp_path):
	from capabilities.workout_planner import WorkoutPlannerCap
	from core.workout_planner import WorkoutPlannerStore

	cap = WorkoutPlannerCap(store=WorkoutPlannerStore(db_path=tmp_path / 'workouts.db'))
	for name, muscle, eq in [
			('Push-up', 'chest', ''), ('Bench Press', 'chest', 'barbell'),
			('Row', 'back', 'dumbbell'), ('Pull-up', 'back', ''),
			('Squat', 'legs', ''), ('Deadlift', 'legs', 'barbell'),
			('Plank', 'core', ''), ('Curl', 'arms', 'dumbbell')]:
		assert cap.add_exercise(name=name, muscle=muscle, equipment=eq)['status'] == 'success'
	return cap


class TestWorkoutPlannerCap:
	def test_generate_respects_equipment_and_time(self, tmp_path):
		cap = _seeded_cap(tmp_path)
		out = cap.generate_week(start_date='2026-12-21', goal='strength',
								days_per_week='3', minutes='40', equipment='')
		assert out['status'] == 'success' and out['count'] > 0
		names = {e['exercise_name'] for e in out['entries']}
		# Bodyweight only: no barbell/dumbbell exercises.
		assert names <= {'Push-up', 'Pull-up', 'Squat', 'Plank'}
		# 40 min budget → ≤10 sets per session day.
		from collections import defaultdict
		sets_by_day = defaultdict(int)
		for e in out['entries']:
			sets_by_day[e['entry_date']] += e['sets']
			assert e['reps'] == '5'  # strength scheme
		assert all(v <= 10 for v in sets_by_day.values())
		assert len(sets_by_day) == 3

	def test_generate_is_deterministic_and_replaces(self, tmp_path):
		cap = _seeded_cap(tmp_path)
		a = cap.generate_week(start_date='2026-12-21', goal='general',
							  days_per_week='2', minutes='45', equipment='dumbbell')
		sig_a = [(e['entry_date'], e['exercise_name'], e['sets']) for e in a['entries']]
		b = cap.generate_week(start_date='2026-12-21', goal='general',
							  days_per_week='2', minutes='45', equipment='dumbbell')
		sig_b = [(e['entry_date'], e['exercise_name'], e['sets']) for e in b['entries']]
		assert sig_a == sig_b
		plan = cap.week_plan(start_date='2026-12-21')
		assert plan['count'] == len(sig_a)  # replaced, not duplicated

	def test_mark_done_and_summary(self, tmp_path):
		cap = _seeded_cap(tmp_path)
		out = cap.generate_week(start_date='2026-12-21', goal='general',
								days_per_week='1', minutes='30')
		first = out['entries'][0]
		assert cap.mark_done(entry_id=first['id'])['status'] == 'success'
		assert cap.mark_done(entry_id='nope')['status'] == 'error'
		s = cap.week_summary(start_date='2026-12-21')
		assert s['done_entries'] == 1 and s['entries'] >= 1
		assert s['estimated_minutes'] == s['total_sets'] * 4

	def test_focus_filter_and_errors(self, tmp_path):
		cap = _seeded_cap(tmp_path)
		out = cap.generate_week(start_date='2026-12-21', focus='core',
								days_per_week='1', minutes='20')
		assert out['status'] == 'success'
		assert {e['muscle'] for e in out['entries']} == {'core'}
		assert cap.generate_week(start_date='2026-12-21', goal='shred')[
			'status'] == 'error'
		# Unknown equipment still allows bodyweight exercises.
		bw = cap.generate_week(start_date='2026-12-21', equipment='kettlebell',
							   days_per_week='1', minutes='20')
		assert bw['status'] == 'success'
		assert {e['muscle'] for e in bw['entries']} <= {'chest', 'back', 'legs', 'core'}
		import pytest
		from core.capability_support import CapabilityInputError

		with pytest.raises(CapabilityInputError):
			cap.add_exercise(name='')

		# Empty eligible pool (only weighted exercises, none allowed) errors.
		from capabilities.workout_planner import WorkoutPlannerCap
		from core.workout_planner import WorkoutPlannerStore

		only = WorkoutPlannerCap(store=WorkoutPlannerStore(
			db_path=tmp_path / 'only.db'))
		only.add_exercise(name='Curl', muscle='arms', equipment='dumbbell')
		assert only.generate_week(start_date='2026-12-21',
								  equipment='')['status'] == 'error'
