# capabilities/grocery_list.py
"""Grocery list: persistent shopping lists with pantry transfer.

`add_from_mealplan` pulls the pantry-aware computed list from
meal_planner (to_buy > 0 only); checking an item bought can
transfer it straight into fridge_expiry stock.
"""

import datetime as _dt

from core.capability_support import clamp, require_text
from core.grocery_list import GroceryListStore


class GroceryListCap:
	def __init__(self, store: GroceryListStore | None = None,
				 meal_store=None, fridge_store=None):
		self._store = store or GroceryListStore()
		self._meal_store = meal_store
		self._fridge_store = fridge_store

	def _meals(self):
		if self._meal_store is not None:
			return self._meal_store
		from core.meal_planner import MealPlannerStore

		return MealPlannerStore()

	def _fridge(self):
		if self._fridge_store is not None:
			return self._fridge_store
		from core.fridge_expiry import FridgeExpiryStore

		return FridgeExpiryStore()

	def add_item(self, name: str = '', qty: str = '1', unit: str = '',
				 list_name: str = 'Groceries') -> dict:
		require_text(name=name)
		try:
			if float(qty or 1) < 0:
				return {'status': 'error', 'error': 'qty must be >= 0'}
		except (TypeError, ValueError):
			return {'status': 'error', 'error': 'qty must be a number'}
		try:
			row = self._store.add_item(name, list_name=list_name,
									   qty=float(clamp(qty, 0, 1e9, default=1)),
									   unit=unit)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'item': row}

	def add_from_mealplan(self, start_date: str = '', days: str = '7',
						  list_name: str = 'Groceries') -> dict:
		require_text(start_date=start_date)
		try:
			out = self._meals().grocery_list(
				start_date, days=int(clamp(days, 1, 31, default=7)))
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		added = merged = 0
		stored = []
		for it in out.get('items') or []:
			if float(it.get('to_buy') or 0) <= 0:
				continue
			row = self._store.add_item(it['name'], list_name=list_name,
									   qty=float(it['to_buy']),
									   unit=str(it.get('unit') or ''),
									   source='mealplan')
			merged += 1 if row.get('merged') else 0
			added += 0 if row.get('merged') else 1
			stored.append(row)
		return {'status': 'success', 'added': added, 'merged': merged,
				'items': stored, 'unresolved_meals': out.get('unresolved_meals') or []}

	def list_items(self, list_name: str = 'Groceries', status: str = '') -> dict:
		items = self._store.list_items(list_name, status=status)
		return {'status': 'success', 'count': len(items), 'items': items}

	def check_off(self, item_id: str = '', transfer_to_pantry: str = 'true',
				  location: str = 'fridge', expiry_days: str = '0') -> dict:
		require_text(item_id=item_id)
		try:
			row = self._store.set_status(item_id, 'bought')
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		transferred = None
		if str(transfer_to_pantry or '').strip().lower() in ('true', '1', 'yes'):
			days = int(clamp(expiry_days, 0, 36500, default=0))
			expires = ((_dt.date.today() + _dt.timedelta(days=days)).isoformat()
					   if days > 0 else '')
			transferred = self._fridge().add_or_merge(
				row['display_name'], expires_on=expires, location=location,
				qty=float(row.get('qty') or 1), unit=str(row.get('unit') or ''),
				notes='grocery_list check-off')
		return {'status': 'success', 'item': row, 'transferred': transferred}

	def skip_item(self, item_id: str = '') -> dict:
		require_text(item_id=item_id)
		try:
			row = self._store.set_status(item_id, 'skipped')
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'item': row}

	def remove_item(self, item_id: str = '') -> dict:
		require_text(item_id=item_id)
		if not self._store.delete_item(item_id):
			return {'status': 'error', 'error': f'unknown item_id: {item_id}'}
		return {'status': 'success', 'deleted': item_id}

	def clear_bought(self, list_name: str = 'Groceries') -> dict:
		n = self._store.clear_finished(list_name)
		return {'status': 'success', 'cleared': n}

	def stats(self, list_name: str = 'Groceries') -> dict:
		return {'status': 'success', **self._store.stats(list_name)}


CAPABILITIES: dict[str, dict] = {
	'grocery_list': {
		'description': 'Grocery list: persistent shopping lists you check off while shopping (deduped by name+unit), importable from meal_planner computed lists, with bought items transferable into fridge_expiry stock.',
		'method': 'list_items',
		'params': [{'name': 'list_name', 'type': 'str', 'required': False, 'default': 'Groceries'},
				   {'name': 'status', 'type': 'str', 'required': False, 'default': ''}],
		'deps': [],
		'module': 'capabilities.grocery_list',
		'class': 'GroceryListCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_item': 'write', 'add_from_mealplan': 'write',
						   'check_off': 'write', 'skip_item': 'write',
						   'remove_item': 'write', 'clear_bought': 'write'},
	},
}
