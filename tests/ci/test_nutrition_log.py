# tests/ci/test_nutrition_log.py
"""Nutrition log cap: macro totals, targets, honest photo estimates."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path, describer=None):
	from capabilities.nutrition_log import NutritionLogCap
	from core.nutrition_log import NutritionLogStore

	return NutritionLogCap(
		store=NutritionLogStore(db_path=tmp_path / 'nutrition.db'),
		describer=describer)


class TestNutritionLogCap:
	def test_day_totals_vs_targets(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today().isoformat()
		cap.set_targets(calories='2000', protein='100')
		cap.log_meal(text='Oatmeal and berries', meal_type='breakfast', date=today,
					 calories='350', protein='12', carbs='60', fat='8')
		cap.log_meal(text='Grilled chicken salad', meal_type='lunch', date=today,
					 calories='550', protein='45')
		day = cap.day_summary(date=today)
		assert day['status'] == 'success' and day['entry_count'] == 2
		assert day['calories'] == 900.0 and day['protein'] == 57.0
		assert day['carbs'] == 60.0 and day['fat'] == 8.0
		assert day['vs_targets']['calories']['remaining'] == 1100.0
		assert day['vs_targets']['calories']['pct_of_target'] == 45.0
		assert day['vs_targets']['protein']['pct_of_target'] == 57.0

	def test_unknown_macros_stay_unknown(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today().isoformat()
		cap.log_meal(text='Mystery stew', date=today)  # no numbers supplied
		day = cap.day_summary(date=today)
		assert day['calories'] is None and day['calories_known'] == 0
		week = cap.week_summary(end_date=today, days='7')
		assert week['logged_days'] == 1 and week['avg_calories_logged_days'] is None

	def test_photo_estimate_never_invents_macros(self, tmp_path):
		cap = _cap(tmp_path, describer=lambda p: 'A bowl of soup with bread.')
		out = cap.estimate_from_photo(photo_path='/tmp/soup.jpg',
									  meal_type='lunch')
		assert out['status'] == 'success' and out['macros_known'] is False
		entry = out['entry']
		assert entry['source'] == 'photo-caption'
		assert entry['calories'] is None and entry['description'] == 'A bowl of soup with bread.'

	def test_photo_estimate_with_user_macros(self, tmp_path):
		cap = _cap(tmp_path, describer=lambda p: 'Pasta bowl.')
		out = cap.estimate_from_photo(photo_path='/tmp/pasta.jpg', calories='700')
		assert out['macros_known'] is True and out['entry']['calories'] == 700.0

	def test_week_average(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today()
		for offset, cal in ((2, '600'), (0, '400')):
			day = (today - _dt.timedelta(days=offset)).isoformat()
			cap.log_meal(text='meal', date=day, calories=cal)
		week = cap.week_summary(end_date=today.isoformat(), days='7')
		assert week['logged_days'] == 2
		assert week['avg_calories_logged_days'] == 500.0

	def test_validation(self, tmp_path):
		cap = _cap(tmp_path)
		assert cap.log_meal(text='x', meal_type='brunch')['status'] == 'error'
		assert cap.log_meal(text='x', calories='-5')['status'] == 'error'
		assert cap.log_meal(text='x', calories='lots')['status'] == 'error'
		assert cap.log_meal(text='x', date='yesterday')['status'] == 'error'
		assert cap.set_targets()['status'] == 'error'
		empty = _cap(tmp_path, describer=lambda p: '')
		assert empty.estimate_from_photo(photo_path='/tmp/x.jpg')['status'] == 'error'
		boom = _cap(tmp_path, describer=lambda p: (_ for _ in ()).throw(OSError('no model')))
		assert boom.estimate_from_photo(photo_path='/tmp/x.jpg')['status'] == 'error'
