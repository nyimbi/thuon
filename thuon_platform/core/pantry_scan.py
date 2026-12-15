# core/pantry_scan.py
"""Pantry/fridge photo parsing: detected items from caption/OCR text.

Honesty rule: only lexicon terms actually present in the text are
extracted (with a quantity when one is adjacent); everything else
stays in the raw caption. No items are invented from a photo the
model described vaguely — if the lexicon finds nothing, the scan
reports zero items and keeps the raw text for the user to eyeball.
"""

from __future__ import annotations

import json
import re

PANTRY_VISION_PROMPT = (
	'List every grocery/food item visible in this fridge or pantry photo. '
	'Reply with ONLY a JSON array, no prose: '
	'[{"name": "milk", "qty": 2, "unit": "l"}, {"name": "eggs", "qty": 6, "unit": "pc"}]. '
	'Use qty 1 and unit "" when quantity or unit is not visible. '
	'Include drinks, condiments and frozen items. Do not invent items not visible.')


def parse_vision_json(text: str) -> list[dict]:
	"""Validate a vision model's JSON item list (never trust raw output)."""
	raw = str(text or '').strip()
	start, end = raw.find('['), raw.rfind(']')
	if start < 0 or end <= start:
		return []
	try:
		data = json.loads(raw[start:end + 1])
	except (ValueError, TypeError):
		return []
	if not isinstance(data, list):
		return []
	out: dict[str, dict] = {}
	for entry in data:
		if not isinstance(entry, dict):
			continue
		name = re.sub(r'\s+', ' ', str(entry.get('name') or '')).strip().lower()
		if not name or len(name) > 80:
			continue
		try:
			qty = float(entry.get('qty') or 1)
		except (ValueError, TypeError):
			qty = 1.0
		unit = re.sub(r'[^a-z]', '', str(entry.get('unit') or '').lower())[:10]
		if name in out:
			out[name]['qty'] += qty
		else:
			out[name] = {'name': name, 'qty': qty, 'unit': unit}
	return sorted(out.values(), key=lambda i: i['name'])

# Canonical grocery lexicon: term -> (canonical name, default unit)
LEXICON: dict[str, tuple[str, str]] = {
	'milk': ('milk', 'l'), 'egg': ('eggs', 'pc'), 'eggs': ('eggs', 'pc'),
	'cheese': ('cheese', 'g'), 'yogurt': ('yogurt', 'pc'), 'yoghurt': ('yogurt', 'pc'),
	'butter': ('butter', 'g'), 'bread': ('bread', 'pc'), 'rice': ('rice', 'kg'),
	'pasta': ('pasta', 'g'), 'flour': ('flour', 'kg'), 'sugar': ('sugar', 'kg'),
	'coffee': ('coffee', 'g'), 'tea': ('tea', 'pc'), 'chicken': ('chicken', 'g'),
	'beef': ('beef', 'g'), 'pork': ('pork', 'g'), 'fish': ('fish', 'g'),
	'tomato': ('tomatoes', 'pc'), 'tomatoes': ('tomatoes', 'pc'),
	'potato': ('potatoes', 'kg'), 'potatoes': ('potatoes', 'kg'),
	'onion': ('onions', 'pc'), 'onions': ('onions', 'pc'),
	'garlic': ('garlic', 'pc'), 'carrot': ('carrots', 'g'), 'carrots': ('carrots', 'g'),
	'banana': ('bananas', 'pc'), 'bananas': ('bananas', 'pc'),
	'apple': ('apples', 'pc'), 'apples': ('apples', 'pc'),
	'orange': ('oranges', 'pc'), 'oranges': ('oranges', 'pc'),
	'lemon': ('lemons', 'pc'), 'lemons': ('lemons', 'pc'),
	'avocado': ('avocados', 'pc'), 'avocados': ('avocados', 'pc'),
	'spinach': ('spinach', 'g'), 'lettuce': ('lettuce', 'pc'),
	'cucumber': ('cucumbers', 'pc'), 'pepper': ('peppers', 'pc'),
	'peppers': ('peppers', 'pc'), 'mushroom': ('mushrooms', 'g'),
	'mushrooms': ('mushrooms', 'g'), 'broccoli': ('broccoli', 'pc'),
	'corn': ('corn', 'pc'), 'beans': ('beans', 'g'), 'lentils': ('lentils', 'g'),
	'oats': ('oats', 'g'), 'cereal': ('cereal', 'g'),
	'orange juice': ('orange juice', 'l'), 'juice': ('juice', 'l'),
	'soda': ('soda', 'l'), 'water': ('water', 'l'), 'beer': ('beer', 'pc'),
	'wine': ('wine', 'pc'), 'olive oil': ('olive oil', 'l'), 'oil': ('oil', 'l'),
	'salt': ('salt', 'g'), 'sauce': ('sauce', 'pc'),
	'tomato sauce': ('tomato sauce', 'pc'), 'ketchup': ('ketchup', 'pc'),
	'ham': ('ham', 'g'), 'bacon': ('bacon', 'g'), 'sausage': ('sausages', 'g'),
	'sausages': ('sausages', 'g'), 'tofu': ('tofu', 'g'),
	'ice cream': ('ice cream', 'pc'), 'frozen peas': ('frozen peas', 'g'),
	'peas': ('peas', 'g'),
}
_UNITS = ['kg', 'g', 'mg', 'ml', 'l', 'cl', 'pc', 'pcs', 'pack', 'bunch', 'can', 'bottle', 'box']
_QTY_BEFORE = re.compile(
	r'(\d+(?:\.\d+)?)\s*(' + '|'.join(_UNITS) + r')?\s*(?:x\s*)?', re.I)
_QTY_AFTER = re.compile(
	r'\s*(?:x\s*|[:\-]\s*)(\d+(?:\.\d+)?)\s*(' + '|'.join(_UNITS) + r')?(?=$|[\s,.;])', re.I)


def extract_items(text: str) -> list[dict]:
	"""Find lexicon items in caption/OCR text with adjacent quantities."""
	blob = str(text or '')
	found: dict[str, dict] = {}
	# Longest terms first so 'orange juice' beats 'juice'/'orange'.
	for term in sorted(LEXICON, key=len, reverse=True):
		name, default_unit = LEXICON[term]
		if name in found:
			continue
		m = re.search(r'\b' + re.escape(term) + r'\b', blob, re.I)
		if not m:
			continue
		qty, unit = 1.0, default_unit
		before = blob[max(0, m.start() - 24):m.start()]
		bm = list(_QTY_BEFORE.finditer(before))
		after = blob[m.end():m.end() + 20]
		am = _QTY_AFTER.match(after)
		chosen = None
		if bm:
			last = bm[-1]
			# Accept when only filler words sit between number and term
			# ("2 l of milk", "a carton of eggs" — qty regex needs digits,
			# so bare articles simply yield no match).
			tail = before[last.end():].strip().lower()
			if all(w in ('', 'x', '×', 'of', 'a', 'an', 'the', 'carton', 'bottle', 'pack', 'box')
				   for w in tail.split()):
				chosen = last
		if chosen is not None:
			qty = float(chosen.group(1))
			unit = (chosen.group(2) or default_unit).lower()
		elif am:
			qty = float(am.group(1))
			unit = (am.group(2) or default_unit).lower()
		found[name] = {'name': name, 'qty': qty, 'unit': unit}
	return sorted(found.values(), key=lambda i: i['name'])
