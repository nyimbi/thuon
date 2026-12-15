# core/meal_planner.py
"""Meal planner store: recipes, week plan entries, pantry stock.

The punter chain (docs/plans/everyday-life-capabilities.md §Food):
recipes → week plan → grocery list. Grocery generation is
deterministic aggregation: ingredients scaled by planned servings /
recipe servings, merged on (name, unit), then pantry stock (same
name+unit only — no fuzzy unit conversion) subtracted. A planned
meal with no recipe contributes nothing (reported, never invented).

Dual-backend: embedded PG (meals schema) by default in production,
SQLite for explicit paths (tests).
"""

from __future__ import annotations

import datetime as _dt
import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()
MEALS = ('breakfast', 'lunch', 'dinner', 'snack')


def parse_ingredients(text: str) -> list[dict]:
	"""Parse 'eggs:6:pc; milk:500:ml; flour:1:kg' (name[:qty[:unit]])."""
	out: list[dict] = []
	for part in str(text or '').split(';'):
		part = part.strip()
		if not part:
			continue
		bits = [b.strip() for b in part.split(':')]
		name = bits[0]
		if not name:
			continue
		try:
			qty = float(bits[1]) if len(bits) > 1 and bits[1] else 1.0
		except ValueError:
			qty = 1.0
		unit = bits[2].lower() if len(bits) > 2 and bits[2] else ''
		out.append({'name': name, 'qty': qty, 'unit': unit})
	return out


def _valid_date(value: str) -> str:
	day = str(value or '').strip()[:10]
	try:
		_dt.date.fromisoformat(day)
	except ValueError:
		raise ValueError(f'invalid date (want YYYY-MM-DD): {value!r}') from None
	return day


def aggregate_groceries(entries: list[dict], recipes_by_id: dict,
						pantry: list[dict]) -> dict:
	"""Merge scaled ingredients for plan entries; subtract pantry."""
	needed: dict[tuple[str, str], dict] = {}
	unresolved: list[dict] = []
	for e in entries:
		rid = str(e.get('recipe_id') or '')
		recipe = recipes_by_id.get(rid)
		if recipe is None:
			if e.get('free_text'):
				unresolved.append({'date': e.get('entry_date'),
								   'meal': e.get('meal'),
								   'free_text': e.get('free_text')})
			continue
		base = float(recipe.get('servings') or 4) or 4.0
		want = float(e.get('servings') or base) or base
		factor = want / base
		raw_ings = recipe.get('ingredients')
		ing_list = raw_ings if isinstance(raw_ings, list) else json.loads(str(raw_ings or '[]'))
		for ing in ing_list:
			key = (str(ing['name']).strip().lower(), str(ing.get('unit') or ''))
			row = needed.setdefault(key, {
				'name': str(ing['name']).strip(), 'unit': key[1],
				'qty': 0.0, 'used_in': []})
			row['qty'] += float(ing.get('qty') or 0) * factor
			if recipe.get('name') not in row['used_in']:
				row['used_in'].append(recipe.get('name'))
	pantry_map = {(str(p['name']).strip().lower(), str(p.get('unit') or '')): float(p.get('qty') or 0)
				  for p in pantry}
	items: list[dict] = []
	for key in sorted(needed):
		row = needed[key]
		have = pantry_map.get(key, 0.0)
		row['qty'] = round(row['qty'], 3)
		row['pantry_qty'] = have
		row['to_buy'] = round(max(0.0, row['qty'] - have), 3)
		items.append(row)
	return {'items': items, 'unresolved_meals': unresolved,
			'fully_stocked': [r['name'] for r in items if r['to_buy'] == 0]}


class MealPlannerStore(PgDualMixin):
	_pg_schema = 'meals'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'meals.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		types = 'DOUBLE PRECISION' if self._pg else 'REAL'
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS recipes (id TEXT PRIMARY KEY, '
					'name TEXT NOT NULL, servings INTEGER NOT NULL DEFAULT 4, '
					"tags TEXT NOT NULL DEFAULT '', meals TEXT NOT NULL DEFAULT '', "
					"ingredients TEXT NOT NULL DEFAULT '[]', "
					"instructions TEXT NOT NULL DEFAULT '', created_at DOUBLE PRECISION NOT NULL)")
				cur.execute(
					'CREATE TABLE IF NOT EXISTS plan_entries (id TEXT PRIMARY KEY, '
					'entry_date TEXT NOT NULL, meal TEXT NOT NULL, '
					"recipe_id TEXT NOT NULL DEFAULT '', recipe_name TEXT NOT NULL DEFAULT '', "
					"free_text TEXT NOT NULL DEFAULT '', servings INTEGER NOT NULL DEFAULT 0, "
					'created_at DOUBLE PRECISION NOT NULL)')
				cur.execute(
					'CREATE TABLE IF NOT EXISTS pantry (name_key TEXT PRIMARY KEY, '
					'name TEXT NOT NULL, qty DOUBLE PRECISION NOT NULL DEFAULT 0, '
					"unit TEXT NOT NULL DEFAULT '', updated_at DOUBLE PRECISION NOT NULL)")
				cur.execute('CREATE INDEX IF NOT EXISTS idx_plan_date ON plan_entries(entry_date, meal)')
				conn.commit()
			self._import_legacy_tables(['recipes', 'plan_entries', 'pantry'],
									   'recipes', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					f"""
					CREATE TABLE IF NOT EXISTS recipes (
						id TEXT PRIMARY KEY, name TEXT NOT NULL,
						servings INTEGER NOT NULL DEFAULT 4,
						tags TEXT NOT NULL DEFAULT '', meals TEXT NOT NULL DEFAULT '',
						ingredients TEXT NOT NULL DEFAULT '[]',
						instructions TEXT NOT NULL DEFAULT '', created_at {types} NOT NULL);
					CREATE TABLE IF NOT EXISTS plan_entries (
						id TEXT PRIMARY KEY, entry_date TEXT NOT NULL, meal TEXT NOT NULL,
						recipe_id TEXT NOT NULL DEFAULT '', recipe_name TEXT NOT NULL DEFAULT '',
						free_text TEXT NOT NULL DEFAULT '', servings INTEGER NOT NULL DEFAULT 0,
						created_at {types} NOT NULL);
					CREATE TABLE IF NOT EXISTS pantry (
						name_key TEXT PRIMARY KEY, name TEXT NOT NULL,
						qty {types} NOT NULL DEFAULT 0,
						unit TEXT NOT NULL DEFAULT '', updated_at {types} NOT NULL);
					CREATE INDEX IF NOT EXISTS idx_plan_date ON plan_entries(entry_date, meal);
					""")

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	# -- recipes --------------------------------------------------------
	def add_recipe(self, name: str, ingredients: list[dict], servings: int = 4,
				   tags: str = '', meals: str = '', instructions: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('recipe name must be non-empty')
		rid = uuid.uuid4().hex[:12]
		row = {'id': rid, 'name': name, 'servings': max(1, int(servings or 4)),
			   'tags': str(tags or '')[:200].lower(),
			   'meals': ','.join(m for m in (s.strip().lower() for s in str(meals or '').split(','))
								 if m in MEALS),
			   'ingredients': json.dumps(ingredients),
			   'instructions': str(instructions or '')[:4000],
			   'created_at': time.time()}
		sql = ('INSERT INTO recipes (id, name, servings, tags, meals, ingredients, '
			   'instructions, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)' if self._pg
			   else 'INSERT INTO recipes (id, name, servings, tags, meals, ingredients, '
					'instructions, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return {**row, 'ingredients': ingredients}

	def recipes(self, tag: str = '') -> list[dict]:
		ph = self._ph()
		sql = 'SELECT * FROM recipes'
		params: list = []
		if tag:
			sql += f' WHERE tags LIKE {ph}'
			params.append(f'%{str(tag).lower()}%')
		sql += ' ORDER BY name'
		out = self._query(sql, sql, params)
		for r in out:
			try:
				r['ingredients'] = json.loads(str(r.get('ingredients') or '[]'))
			except (TypeError, ValueError):
				r['ingredients'] = []
		return out

	# -- plan -----------------------------------------------------------
	def plan_meal(self, entry_date: str, meal: str, recipe_id: str = '',
				  free_text: str = '', servings: int = 0) -> dict:
		day = _valid_date(entry_date)
		meal = str(meal or '').strip().lower()
		if meal not in MEALS:
			raise ValueError(f'meal must be one of {MEALS}')
		recipe_name = ''
		if recipe_id:
			ph = self._ph()
			rows = self._query(f'SELECT * FROM recipes WHERE id = {ph}',
							   f'SELECT * FROM recipes WHERE id = {ph}', (recipe_id,))
			if not rows:
				raise ValueError(f'unknown recipe_id: {recipe_id}')
			recipe_name = str(rows[0]['name'])
		elif not str(free_text or '').strip():
			raise ValueError('plan_meal needs recipe_id or free_text')
		# Replace any existing entry for the same date+meal slot.
		with _LOCK:
			self._modify('DELETE FROM plan_entries WHERE entry_date = ? AND meal = ?',
						 'DELETE FROM plan_entries WHERE entry_date = %s AND meal = %s',
						 (day, meal))
			eid = uuid.uuid4().hex[:12]
			sql = ('INSERT INTO plan_entries (id, entry_date, meal, recipe_id, recipe_name, '
				   'free_text, servings, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)'
				   if self._pg else
				   'INSERT INTO plan_entries (id, entry_date, meal, recipe_id, recipe_name, '
				   'free_text, servings, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)')
			self._modify(sql, sql, (eid, day, meal, str(recipe_id or ''), recipe_name,
									str(free_text or '')[:300], max(0, int(servings or 0)),
									time.time()))
		return {'id': eid, 'entry_date': day, 'meal': meal,
				'recipe_id': str(recipe_id or ''), 'recipe_name': recipe_name,
				'free_text': str(free_text or ''), 'servings': max(0, int(servings or 0))}

	def entries_between(self, start: str, days: int) -> list[dict]:
		start_day = _valid_date(start)
		end = (_dt.date.fromisoformat(start_day)
			   + _dt.timedelta(days=max(1, int(days))))
		ph = self._ph()
		return self._query(
			f'SELECT * FROM plan_entries WHERE entry_date >= {ph} AND entry_date < {ph} '
			'ORDER BY entry_date, meal',
			f'SELECT * FROM plan_entries WHERE entry_date >= {ph} AND entry_date < {ph} '
			'ORDER BY entry_date, meal',
			(start_day, end.isoformat()))

	def suggest_week(self, start: str, tags: str = '', servings: int = 0,
					 slots: tuple[str, ...] = ('lunch', 'dinner')) -> list[dict]:
		"""Deterministically fill `days*slots` from recipes matching tags.

		Rotation walks the name-sorted pool cyclically, preferring a
		recipe whose `meals` include the slot and avoiding repeats
		within the week while alternatives remain."""
		start_day = _dt.date.fromisoformat(_valid_date(start))
		pool = self.recipes(tag=tags)
		if not pool:
			return []
		created: list[dict] = []
		used: set[str] = set()
		cursor = 0
		for offset in range(7):
			day = (start_day + _dt.timedelta(days=offset)).isoformat()
			for slot in slots:
				pick = None
				for attempt in range(len(pool)):
					cand = pool[(cursor + attempt) % len(pool)]
					if cand['id'] in used:
						continue
					cand_meals = [m.strip() for m in str(cand.get('meals') or '').split(',')]
					if cand_meals and slot not in cand_meals:
						continue
					pick = cand
					break
				if pick is None:  # all used/filtered: allow reuse, still slot-aware
					for attempt in range(len(pool)):
						cand = pool[(cursor + attempt) % len(pool)]
						cand_meals = [m.strip() for m in str(cand.get('meals') or '').split(',')]
						if not cand_meals or slot in cand_meals:
							pick = cand
							break
				if pick is None:
					pick = pool[cursor % len(pool)]
				cursor = pool.index(pick) + 1
				used.add(pick['id'])
				created.append(self.plan_meal(day, slot, recipe_id=pick['id'],
											  servings=servings))
		return created

	def grocery_list(self, start: str, days: int = 7) -> dict:
		entries = self.entries_between(start, days)
		recipes = {r['id']: r for r in self.recipes()}
		pantry = self._query('SELECT * FROM pantry ORDER BY name',
							 'SELECT * FROM pantry ORDER BY name')
		out = aggregate_groceries(entries, recipes, pantry)
		return {'start': _valid_date(start), 'days': int(days),
				'entries': len(entries), **out}

	# -- pantry ---------------------------------------------------------
	def set_pantry(self, name: str, qty: float, unit: str = '') -> dict:
		name = str(name or '').strip()
		if not name:
			raise ValueError('pantry item name must be non-empty')
		key = f"{name.lower()}|{str(unit or '').strip().lower()}"
		row = {'name_key': key, 'name': name, 'qty': float(qty),
			   'unit': str(unit or '').strip().lower(), 'updated_at': time.time()}
		if self._pg:
			sql = ('INSERT INTO pantry (name_key, name, qty, unit, updated_at) '
				   'VALUES (%s, %s, %s, %s, %s) ON CONFLICT (name_key) DO UPDATE SET '
				   'name = EXCLUDED.name, qty = EXCLUDED.qty, unit = EXCLUDED.unit, '
				   'updated_at = EXCLUDED.updated_at')
		else:
			sql = ('INSERT INTO pantry (name_key, name, qty, unit, updated_at) '
				   'VALUES (?, ?, ?, ?, ?) ON CONFLICT(name_key) DO UPDATE SET '
				   'name = excluded.name, qty = excluded.qty, unit = excluded.unit, '
				   'updated_at = excluded.updated_at')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def pantry(self) -> list[dict]:
		return self._query('SELECT * FROM pantry ORDER BY name',
						   'SELECT * FROM pantry ORDER BY name')
