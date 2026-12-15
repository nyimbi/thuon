# tests/ci/test_meal_planner.py
"""Meal planner cap: recipes, week suggestion, pantry-aware groceries."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path):
	from capabilities.meal_planner import MealPlannerCap
	from core.meal_planner import MealPlannerStore

	return MealPlannerCap(store=MealPlannerStore(db_path=tmp_path / 'meals.db'))


class TestMealPlannerCap:
	def test_grocery_aggregation_scales_and_subtracts_pantry(self, tmp_path):
		cap = _cap(tmp_path)
		r1 = cap.add_recipe(name='Pancakes', ingredients='flour:200:g; eggs:3:pc; milk:300:ml',
							servings='4')
		assert r1['status'] == 'success'
		r2 = cap.add_recipe(name='Omelette', ingredients='eggs:2:pc; cheese:50:g',
							servings='2')
		assert cap.plan_meal(date='2026-12-21', meal='breakfast',
							 recipe_id=r1['recipe']['id'], servings='2')['status'] == 'success'
		assert cap.plan_meal(date='2026-12-21', meal='dinner',
							 recipe_id=r2['recipe']['id'])['status'] == 'success'
		assert cap.plan_meal(date='2026-12-22', meal='lunch',
							 free_text='leftovers')['status'] == 'success'
		cap.set_pantry(name='eggs', qty='2', unit='pc')

		g = cap.grocery_list(start_date='2026-12-21', days='7')
		assert g['status'] == 'success'
		by_name = {i['name']: i for i in g['items']}
		# Pancakes at half servings: flour 100; eggs 1.5 + omelette 2 = 3.5, pantry 2 → buy 1.5
		assert by_name['flour']['qty'] == 100.0 and by_name['flour']['to_buy'] == 100.0
		assert by_name['eggs']['qty'] == 3.5 and by_name['eggs']['to_buy'] == 1.5
		assert by_name['milk']['qty'] == 150.0
		assert by_name['cheese']['used_in'] == ['Omelette']
		# Free-text meal is unresolved, never invented into ingredients.
		assert g['unresolved_meals'][0]['free_text'] == 'leftovers'
		assert 'milk' not in g['unresolved_meals'][0]['free_text']

	def test_suggest_week_fills_slots_without_repeats(self, tmp_path):
		cap = _cap(tmp_path)
		for name in ('Soup', 'Pasta', 'Salad', 'Curry'):
			cap.add_recipe(name=name, ingredients='rice:100:g', servings='2',
						   tags='vegan', meals='lunch,dinner')
		cap.add_recipe(name='Steak', ingredients='beef:200:g', servings='1',
					   tags='meat', meals='dinner')
		out = cap.suggest_week(start_date='2026-12-21', tags='vegan')
		assert out['status'] == 'success' and out['count'] == 14
		names = [e['recipe_name'] for e in out['entries']]
		assert 'Steak' not in names
		assert len(set(names)) == 4  # pool exhausted before any repeat within week fill order

	def test_validation_errors(self, tmp_path):
		cap = _cap(tmp_path)
		assert cap.add_recipe(name='Empty', ingredients='')['status'] == 'error'
		assert cap.plan_meal(date='21/12/2026', meal='lunch',
							 free_text='x')['status'] == 'error'
		assert cap.plan_meal(date='2026-12-21', meal='brunch',
							 free_text='x')['status'] == 'error'
		assert cap.plan_meal(date='2026-12-21', meal='lunch',
							 recipe_id='nope')['status'] == 'error'
		assert cap.suggest_week(start_date='2026-12-21')['status'] == 'error'

	def test_plan_meal_replaces_slot(self, tmp_path):
		cap = _cap(tmp_path)
		r = cap.add_recipe(name='Soup', ingredients='water:1:l', servings='2')
		cap.plan_meal(date='2026-12-21', meal='lunch', free_text='old')
		cap.plan_meal(date='2026-12-21', meal='lunch', recipe_id=r['recipe']['id'])
		week = cap.week_plan(start_date='2026-12-21')
		assert week['count'] == 1 and week['entries'][0]['recipe_name'] == 'Soup'
