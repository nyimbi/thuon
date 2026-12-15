# capabilities/nutrition_log.py
"""Nutrition log: macro diary + targets, photo estimates via vision caption.

Photo estimates store the caption verbatim with unknown macros —
calories/macros are only recorded when the user supplies them,
never inferred from a caption.
"""

from core.capability_support import clamp, require_text
from core.nutrition_log import NutritionLogStore


def _default_describer(photo_path: str) -> str:
	from core.image_index import caption_image

	return caption_image(photo_path)


class NutritionLogCap:
	def __init__(self, store: NutritionLogStore | None = None, describer=None):
		self._store = store or NutritionLogStore()
		self._describer = describer or _default_describer

	def log_meal(self, text: str = '', meal_type: str = 'other', date: str = '',
				 calories: str = '', protein: str = '', carbs: str = '',
				 fat: str = '', photo_path: str = '') -> dict:
		require_text(text=text)
		try:
			row = self._store.log_entry(
				text, meal_type=meal_type, date=date, calories=calories or None,
				protein=protein or None, carbs=carbs or None, fat=fat or None,
				photo_path=photo_path, source='manual')
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'entry': row}

	def estimate_from_photo(self, photo_path: str = '', meal_type: str = 'other',
							date: str = '', calories: str = '', protein: str = '',
							carbs: str = '', fat: str = '') -> dict:
		require_text(photo_path=photo_path)
		try:
			caption = str(self._describer(str(photo_path)) or '').strip()
		except Exception as exc:
			return {'status': 'error', 'error': f'vision caption failed: {exc}'}
		if not caption:
			return {'status': 'error', 'error': 'vision returned an empty caption'}
		try:
			row = self._store.log_entry(
				caption, meal_type=meal_type, date=date, calories=calories or None,
				protein=protein or None, carbs=carbs or None, fat=fat or None,
				photo_path=str(photo_path), source='photo-caption')
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'entry': row,
				'macros_known': row['calories'] is not None}

	def day_summary(self, date: str = '') -> dict:
		try:
			out = self._store.day_summary(date)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', **out}

	def week_summary(self, end_date: str = '', days: str = '7') -> dict:
		try:
			out = self._store.range_summary(
				end_date, days=int(clamp(days, 1, 90, default=7)))
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', **out}

	def set_targets(self, calories: str = '', protein: str = '') -> dict:
		if not str(calories or '').strip() and not str(protein or '').strip():
			return {'status': 'error', 'error': 'set calories and/or protein'}
		try:
			row = self._store.set_targets(calories=calories or None,
										  protein=protein or None)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'targets': row}

	def list_entries(self, date: str = '') -> dict:
		try:
			items = self._store.entries_on(date)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'count': len(items), 'entries': items}


CAPABILITIES: dict[str, dict] = {
	'nutrition_log': {
		'description': 'Nutrition log: macro-structured meal diary (calories/protein/carbs/fat) with daily targets, day/week summaries, and vision-caption photo entries (macros never inferred from captions).',
		'method': 'day_summary',
		'params': [{'name': 'date', 'type': 'str', 'required': False, 'default': ''}],
		'deps': [],
		'module': 'capabilities.nutrition_log',
		'class': 'NutritionLogCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'log_meal': 'write', 'estimate_from_photo': 'write',
						   'set_targets': 'write'},
	},
}
