# tests/ci/test_grocery_list.py
"""Grocery list cap: add/dedupe, mealplan import, check-off transfer."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path):
	from capabilities.grocery_list import GroceryListCap
	from core.fridge_expiry import FridgeExpiryStore
	from core.grocery_list import GroceryListStore
	from core.meal_planner import MealPlannerStore

	meals = MealPlannerStore(db_path=tmp_path / 'meals.db')
	r = meals.add_recipe('Pancakes', [
		{'name': 'flour', 'qty': 200.0, 'unit': 'g'},
		{'name': 'eggs', 'qty': 3.0, 'unit': 'pc'}], servings=4)
	meals.plan_meal('2026-12-21', 'breakfast', recipe_id=r['id'], servings=2)
	meals.set_pantry('eggs', 3, 'pc')  # eggs fully stocked → excluded
	return GroceryListCap(store=GroceryListStore(db_path=tmp_path / 'grocery.db'),
						  meal_store=meals,
						  fridge_store=FridgeExpiryStore(
							  db_path=tmp_path / 'fridge.db'))


class TestGroceryListCap:
	def test_add_dedupes_pending_by_name_unit(self, tmp_path):
		cap = _cap(tmp_path)
		a = cap.add_item(name='Milk', qty='2', unit='l')['item']
		b = cap.add_item(name='milk', qty='1', unit='l')['item']
		assert b['merged'] is True and b['qty'] == 3.0 and b['id'] == a['id']
		c = cap.add_item(name='Milk', qty='1', unit='pc')['item']
		assert c['merged'] is False
		assert cap.stats()['pending'] == 2

	def test_add_from_mealplan_skips_stocked(self, tmp_path):
		cap = _cap(tmp_path)
		out = cap.add_from_mealplan(start_date='2026-12-21', days='7')
		assert out['status'] == 'success'
		names = {i['name'] for i in out['items']}
		assert names == {'flour'}  # eggs covered by pantry

	def test_check_off_transfers_to_pantry(self, tmp_path):
		cap = _cap(tmp_path)
		item = cap.add_item(name='Milk', qty='2', unit='l')['item']
		out = cap.check_off(item_id=item['id'], expiry_days='7')
		assert out['status'] == 'success'
		assert out['transferred'] is not None
		stock = cap._fridge_store.list_items()
		assert stock and stock[0]['name'] == 'Milk'
		assert stock[0]['qty'] == 2.0 and stock[0]['expires_on']
		assert cap.stats()['by_status']['bought'] == 1
		assert cap.clear_bought()['cleared'] == 1

	def test_skip_remove_and_validation(self, tmp_path):
		cap = _cap(tmp_path)
		item = cap.add_item(name='Eggs', qty='12', unit='pc')['item']
		assert cap.skip_item(item_id=item['id'])['item']['status'] == 'skipped'
		assert cap.remove_item(item_id=item['id'])['status'] == 'success'
		assert cap.remove_item(item_id=item['id'])['status'] == 'error'
		assert cap.add_item(name='X', qty='-1')['status'] == 'error'
		assert cap.check_off(item_id='nope')['status'] == 'error'
