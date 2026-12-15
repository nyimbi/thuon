# capabilities/recipe_vault.py
"""Recipe vault: save recipes from the web or pasted text.

Web saves prefer schema.org JSON-LD and normalize into meal_planner
recipes; pages without JSON-LD are vaulted raw (title + text) with
`recipe_id` empty — never a fabricated recipe. Text saves parse an
Ingredients/Instructions blob.
"""

import re
import urllib.request

from core.capability_support import clamp, require_text
from core.recipe_vault import (RecipeVaultStore, extract_jsonld_recipe,
							   parse_text_recipe)


def _default_fetch(url: str) -> str:
	req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Thuon recipe_vault)'})
	with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310
		return resp.read().decode('utf-8', errors='replace')


def _page_title(html: str) -> str:
	m = re.search(r'<title[^>]*>(.*?)</title>', str(html or ''), re.I | re.S)
	return re.sub(r'\s+', ' ', m.group(1)).strip()[:200] if m else ''


class RecipeVaultCap:
	def __init__(self, store: RecipeVaultStore | None = None, meal_store=None,
				 fetcher=None):
		self._store = store or RecipeVaultStore()
		self._meal_store = meal_store
		self._fetcher = fetcher or _default_fetch

	def _meals(self):
		if self._meal_store is not None:
			return self._meal_store
		from core.meal_planner import MealPlannerStore

		return MealPlannerStore()

	def _vault_normalized(self, parsed: dict, source_url: str,
						  source_type: str, raw_text: str) -> dict:
		recipe_id = ''
		if parsed.get('name') and parsed.get('ingredients'):
			row = self._meals().add_recipe(
				parsed['name'], parsed['ingredients'],
				servings=int(parsed.get('servings') or 4),
				tags=parsed.get('tags') or '',
				instructions=parsed.get('instructions') or '')
			recipe_id = row['id']
		saved = self._store.record(parsed.get('name') or 'Untitled recipe',
								   source_url, source_type, recipe_id, raw_text)
		return {'status': 'success', 'saved_id': saved['id'],
				'title': saved['title'], 'recipe_id': recipe_id,
				'normalized': bool(recipe_id)}

	def save_url(self, url: str = '') -> dict:
		require_text(url=url)
		url = str(url).strip()
		if not re.match(r'^https?://', url):
			return {'status': 'error', 'error': 'url must start with http:// or https://'}
		try:
			html = self._fetcher(url)
		except Exception as exc:
			return {'status': 'error', 'error': f'fetch failed: {exc}'}
		parsed = extract_jsonld_recipe(html)
		if parsed and parsed.get('ingredients'):
			out = self._vault_normalized(parsed, url, 'web-jsonld', html[:20000])
			out['ingredients'] = parsed['ingredients']
			return out
		title = _page_title(html) or url
		saved = self._store.record(title, url, 'web-raw', '', html[:20000])
		return {'status': 'success', 'saved_id': saved['id'], 'title': title,
				'recipe_id': '', 'normalized': False,
				'note': 'no JSON-LD recipe found; page vaulted raw'}

	def save_text(self, title: str = '', text: str = '') -> dict:
		require_text(text=text)
		parsed = parse_text_recipe(text, title=title)
		if not parsed['ingredients']:
			return {'status': 'error',
					'error': 'no ingredients found (use "Ingredients:" list or bullet lines)'}
		return self._vault_normalized(parsed, '', 'text', text)

	def list_saved(self, limit: str = '50') -> dict:
		items = self._store.list_saved(
			limit=int(clamp(limit, 1, 500, default=50)))
		return {'status': 'success', 'count': len(items), 'saved': items}

	def get_saved(self, saved_id: str = '') -> dict:
		require_text(saved_id=saved_id)
		row = self._store.get_saved(saved_id)
		if row is None:
			return {'status': 'error', 'error': f'unknown saved_id: {saved_id}'}
		return {'status': 'success', 'saved': row}


CAPABILITIES: dict[str, dict] = {
	'recipe_vault': {
		'description': 'Recipe vault: save recipes from URLs (schema.org JSON-LD preferred, raw page otherwise) or pasted text; normalized recipes land in meal_planner with provenance.',
		'method': 'list_saved',
		'params': [{'name': 'limit', 'type': 'str', 'required': False, 'default': '50'}],
		'deps': [],
		'module': 'capabilities.recipe_vault',
		'class': 'RecipeVaultCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'save_url': 'write', 'save_text': 'write'},
	},
}
