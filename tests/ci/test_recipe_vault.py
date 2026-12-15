# tests/ci/test_recipe_vault.py
"""Recipe vault cap: JSON-LD web save, text save, raw fallback."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))

_HTML = """<html><head><title>Best Pancakes Ever</title>
<script type="application/ld+json">
{"@context":"https://schema.org","@type":"Recipe","name":"Best Pancakes",
 "recipeIngredient":["200 g flour","3 eggs","300 ml milk","1/2 cup sugar"],
 "recipeInstructions":[{"@type":"HowToStep","text":"Mix dry ingredients."},
                       {"@type":"HowToStep","text":"Fry 2 minutes per side."}],
 "recipeYield":"4 servings","keywords":"breakfast,vegetarian"}
</script></head><body>hi</body></html>"""


def _cap(tmp_path, fetcher=None):
	from capabilities.recipe_vault import RecipeVaultCap
	from core.meal_planner import MealPlannerStore
	from core.recipe_vault import RecipeVaultStore

	return RecipeVaultCap(
		store=RecipeVaultStore(db_path=tmp_path / 'vault.db'),
		meal_store=MealPlannerStore(db_path=tmp_path / 'meals.db'),
		fetcher=fetcher)


class TestRecipeVaultCap:
	def test_save_url_jsonld_normalizes_into_meal_planner(self, tmp_path):
		cap = _cap(tmp_path, fetcher=lambda url: _HTML)
		out = cap.save_url(url='https://example.com/pancakes')
		assert out['status'] == 'success' and out['normalized'] is True
		assert out['recipe_id']
		recipes = cap._meal_store.recipes()
		assert len(recipes) == 1 and recipes[0]['name'] == 'Best Pancakes'
		ings = {i['name']: i for i in recipes[0]['ingredients']}
		assert ings['flour']['qty'] == 200.0 and ings['flour']['unit'] == 'g'
		assert ings['sugar']['qty'] == 0.5 and ings['sugar']['unit'] == 'cup'
		assert recipes[0]['servings'] == 4
		assert 'vegetarian' in recipes[0]['tags']
		saved = cap.list_saved()
		assert saved['count'] == 1 and saved['saved'][0]['source_type'] == 'web-jsonld'

	def test_save_url_without_jsonld_vaults_raw(self, tmp_path):
		cap = _cap(tmp_path, fetcher=lambda url: '<title>Plain Page</title><p>x</p>')
		out = cap.save_url(url='https://example.com/plain')
		assert out['status'] == 'success' and out['normalized'] is False
		assert out['recipe_id'] == '' and cap._meal_store.recipes() == []

	def test_save_text_parses_ingredients(self, tmp_path):
		cap = _cap(tmp_path)
		text = ('Tomato Soup\nIngredients:\n- 500 g tomatoes\n- 2 cloves garlic\n'
				'Instructions:\nSimmer 20 minutes.')
		out = cap.save_text(title='Tomato Soup', text=text)
		assert out['status'] == 'success' and out['normalized'] is True
		recipe = cap._meal_store.recipes()[0]
		names = [i['name'] for i in recipe['ingredients']]
		assert 'tomatoes' in names and 'garlic' in names
		assert 'Simmer 20 minutes.' in recipe['instructions']

	def test_errors(self, tmp_path):
		cap = _cap(tmp_path, fetcher=lambda url: (_ for _ in ()).throw(OSError('down')))
		assert cap.save_url(url='ftp://x')['status'] == 'error'
		assert cap.save_url(url='https://example.com/x')['status'] == 'error'
		assert cap.save_text(text='just prose with no ingredients')['status'] == 'error'
		assert cap.get_saved(saved_id='nope')['status'] == 'error'

	def test_parse_free_ingredient(self, tmp_path):
		from core.recipe_vault import parse_free_ingredient

		assert parse_free_ingredient('200 g flour') == {'name': 'flour', 'qty': 200.0, 'unit': 'g'}
		assert parse_free_ingredient('2 eggs') == {'name': 'eggs', 'qty': 2.0, 'unit': ''}
		assert parse_free_ingredient('salt to taste')['name'] == 'salt to taste'
		assert parse_free_ingredient('- 1/2 tsp cumin') == {'name': 'cumin', 'qty': 0.5, 'unit': 'tsp'}
