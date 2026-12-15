# core/recipe_vault.py
"""Recipe vault: save recipes from web pages or pasted text, normalized
into the meal planner (docs/plans/everyday-life-capabilities.md §Food).

Web save prefers schema.org JSON-LD (`@type: Recipe` — name,
recipeIngredient, recipeInstructions, recipeYield); without JSON-LD
the page title + extracted text are vaulted raw and no recipe is
invented. Text save parses an Ingredients/Instructions-shaped blob.
Normalized recipes land in MealPlannerStore (single recipe substrate);
the vault table keeps provenance (source URL/type, raw text, link).

Dual-backend: embedded PG (vault schema) by default, SQLite explicit.
"""

from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()
_UNITS = {'g', 'kg', 'mg', 'ml', 'l', 'cl', 'tbsp', 'tsp', 'cup', 'cups',
		  'oz', 'lb', 'pc', 'pcs', 'pinch', 'can', 'pack', 'slice', 'slices',
		  'clove', 'cloves', 'bunch', 'head'}


def parse_free_ingredient(text: str) -> dict:
	"""Parse '200 g flour' / '1/2 cup sugar' / '2 eggs' / 'salt to taste'."""
	raw = re.sub(r'\s+', ' ', str(text or '').strip().lstrip('-*•· '))
	if not raw:
		return {'name': '', 'qty': 1.0, 'unit': ''}
	m = re.match(r'^(\d+(?:\.\d+)?(?:/\d+)?)\s*(.*)$', raw)
	if not m:
		return {'name': raw, 'qty': 1.0, 'unit': ''}
	num = m.group(1)
	if '/' in num:
		a, b = num.split('/', 1)
		qty = float(a) / float(b) if float(b) else 1.0
	else:
		qty = float(num)
	rest = m.group(2).strip()
	words = rest.split()
	unit = ''
	if words and words[0].lower().rstrip('.') in _UNITS:
		unit = words[0].lower().rstrip('.')
		words = words[1:]
	name = ' '.join(words) or raw
	return {'name': name, 'qty': qty, 'unit': unit}


def extract_jsonld_recipe(html: str) -> dict | None:
	"""First schema.org Recipe from JSON-LD script blocks, normalized."""
	for block in re.findall(
			r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
			str(html or ''), re.I | re.S):
		try:
			data = json.loads(block.strip())
		except (ValueError, TypeError):
			continue
		candidates = data if isinstance(data, list) else [data]
		for cand in candidates:
			for node in _recipe_nodes(cand):
				return _normalize_recipe_node(node)
	return None


def _recipe_nodes(data) -> list[dict]:
	if not isinstance(data, dict):
		return []
	out = []
	graph = data.get('@graph')
	if isinstance(graph, list):
		out.extend(n for n in graph if isinstance(n, dict))
	out.append(data)
	return [n for n in out
			if 'Recipe' in str(n.get('@type') or '').split() or
			str(n.get('@type') or '') == 'Recipe']


def _normalize_recipe_node(node: dict) -> dict:
	ingredients = [parse_free_ingredient(x) for x in
				   (node.get('recipeIngredient') or [])
				   if str(x).strip()]
	for ing in ingredients:
		ing['name'] = ing['name'].strip()
	ingredients = [i for i in ingredients if i['name']]
	raw_steps = node.get('recipeInstructions')
	if isinstance(raw_steps, str):
		steps = raw_steps
	elif isinstance(raw_steps, list):
		parts = []
		for step in raw_steps:
			if isinstance(step, str):
				parts.append(step)
			elif isinstance(step, dict):
				text = step.get('text') or step.get('name') or ''
				if step.get('itemListElement'):
					text = ' '.join(
						s.get('text', '') for s in step['itemListElement']
						if isinstance(s, dict))
				if text:
					parts.append(text)
		steps = '\n'.join(parts)
	else:
		steps = str(raw_steps or '')
	yield_raw = node.get('recipeYield')
	servings = 4
	if isinstance(yield_raw, list) and yield_raw:
		yield_raw = yield_raw[0]
	m = re.search(r'\d+', str(yield_raw or ''))
	if m:
		servings = max(1, min(100, int(m.group())))
	return {'name': str(node.get('name') or '').strip(),
			'ingredients': ingredients, 'servings': servings,
			'instructions': steps[:4000],
			'tags': str(node.get('keywords') or '').lower()[:200]}


def parse_text_recipe(text: str, title: str = '') -> dict:
	"""Parse 'Ingredients:'/'Instructions:' shaped pasted text."""
	blob = str(text or '')
	ing_block = ''
	m = re.search(r'ingredients?\s*:\s*\n?(.*?)(?:\n\s*(?:instructions?|method|directions?)\s*:|\Z)',
				  blob, re.I | re.S)
	if m:
		ing_block = m.group(1)
	else:
		ing_block = '\n'.join(
			line for line in blob.splitlines()
			if line.strip().startswith(('-', '*', '•', '·')))
	ingredients = [parse_free_ingredient(x) for x in
				   re.split(r'[\n;►]', ing_block) if str(x).strip()]
	m2 = re.search(r'(?:instructions?|method|directions?)\s*:\s*\n?(.*)', blob, re.I | re.S)
	instructions = m2.group(1).strip() if m2 else ''
	name = str(title or '').strip()
	if not name:
		first = blob.strip().splitlines()[0] if blob.strip() else ''
		name = first.lstrip('#').strip()[:120]
	return {'name': name, 'ingredients': [i for i in ingredients if i['name']],
			'servings': 4, 'instructions': instructions[:4000], 'tags': ''}


class RecipeVaultStore(PgDualMixin):
	_pg_schema = 'vault'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'recipe_vault.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS saved_recipes (id TEXT PRIMARY KEY, '
					"title TEXT NOT NULL, source_url TEXT NOT NULL DEFAULT '', "
					"source_type TEXT NOT NULL DEFAULT '', recipe_id TEXT NOT NULL DEFAULT '', "
					"raw_text TEXT NOT NULL DEFAULT '', created_at DOUBLE PRECISION NOT NULL)")
				cur.execute('CREATE INDEX IF NOT EXISTS idx_vault_created '
							'ON saved_recipes(created_at DESC)')
				conn.commit()
			self._import_legacy_tables(['saved_recipes'], 'saved_recipes', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS saved_recipes (id TEXT PRIMARY KEY, '
					"title TEXT NOT NULL, source_url TEXT NOT NULL DEFAULT '', "
					"source_type TEXT NOT NULL DEFAULT '', recipe_id TEXT NOT NULL DEFAULT '', "
					"raw_text TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL)")
				conn.execute('CREATE INDEX IF NOT EXISTS idx_vault_created '
							 'ON saved_recipes(created_at DESC)')

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def record(self, title: str, source_url: str, source_type: str,
			   recipe_id: str, raw_text: str) -> dict:
		sid = uuid.uuid4().hex[:12]
		row = {'id': sid, 'title': str(title or '')[:300],
			   'source_url': str(source_url or '')[:1000],
			   'source_type': str(source_type or '')[:60],
			   'recipe_id': str(recipe_id or ''),
			   'raw_text': str(raw_text or '')[:20000],
			   'created_at': time.time()}
		sql = ('INSERT INTO saved_recipes (id, title, source_url, source_type, recipe_id, '
			   'raw_text, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO saved_recipes (id, title, source_url, source_type, recipe_id, '
			   'raw_text, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def list_saved(self, limit: int = 50) -> list[dict]:
		sql = ('SELECT id, title, source_url, source_type, recipe_id, created_at '
			   'FROM saved_recipes ORDER BY created_at DESC LIMIT %s' if self._pg else
			   'SELECT id, title, source_url, source_type, recipe_id, created_at '
			   'FROM saved_recipes ORDER BY created_at DESC LIMIT ?')
		return self._query(sql, sql, (int(limit),))

	def get_saved(self, saved_id: str) -> dict | None:
		ph = '%s' if self._pg else '?'
		rows = self._query(f'SELECT * FROM saved_recipes WHERE id = {ph}',
						   f'SELECT * FROM saved_recipes WHERE id = {ph}',
						   (str(saved_id or ''),))
		return rows[0] if rows else None
