# capabilities/meal_planner.py
"""Meal planner: recipes → week plan → grocery list (pantry-aware).

Ingredients are given as a semicolon string: ``eggs:6:pc; milk:500:ml``
(name[:qty[:unit]]). suggest_week fills lunch+dinner deterministically
from tagged recipes; grocery_list scales by planned servings, merges
duplicate ingredients and subtracts pantry stock (same name+unit).
"""

from core.capability_support import clamp, require_text
from core.meal_planner import MealPlannerStore, parse_ingredients


class MealPlannerCap:
	def __init__(self, store: MealPlannerStore | None = None):
		self._store = store or MealPlannerStore()

	def add_recipe(self, name: str = '', ingredients: str = '', servings: str = '4',
				   tags: str = '', meals: str = '', instructions: str = '') -> dict:
		require_text(name=name)
		parsed = parse_ingredients(ingredients)
		if not parsed:
			return {'status': 'error',
					'error': 'ingredients required, e.g. "eggs:6:pc; milk:500:ml"'}
		try:
			row = self._store.add_recipe(
				name, parsed, servings=int(clamp(servings, 1, 100, default=4)),
				tags=tags, meals=meals, instructions=instructions)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'recipe': row}

	def list_recipes(self, tag: str = '') -> dict:
		items = self._store.recipes(tag=tag)
		return {'status': 'success', 'count': len(items), 'recipes': items}

	def plan_meal(self, date: str = '', meal: str = '', recipe_id: str = '',
				  free_text: str = '', servings: str = '0') -> dict:
		require_text(date=date, meal=meal)
		try:
			row = self._store.plan_meal(
				date, meal, recipe_id=recipe_id, free_text=free_text,
				servings=int(clamp(servings, 0, 100, default=0)))
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'entry': row}

	def suggest_week(self, start_date: str = '', tags: str = '', servings: str = '0') -> dict:
		require_text(start_date=start_date)
		try:
			created = self._store.suggest_week(
				start_date, tags=tags,
				servings=int(clamp(servings, 0, 100, default=0)))
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		if not created:
			return {'status': 'error',
					'error': 'no recipes match (add recipes or loosen tags)'}
		return {'status': 'success', 'count': len(created), 'entries': created}

	def week_plan(self, start_date: str = '', days: str = '7') -> dict:
		require_text(start_date=start_date)
		try:
			items = self._store.entries_between(
				start_date, int(clamp(days, 1, 31, default=7)))
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'count': len(items), 'entries': items}

	def grocery_list(self, start_date: str = '', days: str = '7') -> dict:
		require_text(start_date=start_date)
		try:
			out = self._store.grocery_list(
				start_date, days=int(clamp(days, 1, 31, default=7)))
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', **out}

	def set_pantry(self, name: str = '', qty: str = '0', unit: str = '') -> dict:
		require_text(name=name)
		try:
			row = self._store.set_pantry(name, float(clamp(qty, 0, 1e9, default=0)), unit)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'pantry_item': row}

	def list_pantry(self) -> dict:
		items = self._store.pantry()
		return {'status': 'success', 'count': len(items), 'pantry': items}


CAPABILITIES: dict[str, dict] = {
	'meal_planner': {
		'description': 'Meal planner: recipe vault, deterministic week-plan suggestions, and a pantry-aware grocery list (serving-scaled ingredient aggregation).',
		'method': 'list_recipes',
		'params': [{'name': 'tag', 'type': 'str', 'required': False, 'default': ''}],
		'deps': [],
		'module': 'capabilities.meal_planner',
		'class': 'MealPlannerCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_recipe': 'write', 'plan_meal': 'write',
						   'suggest_week': 'write', 'set_pantry': 'write'},
	},
}
