# capabilities/pantry_scan.py
"""Pantry scan: fridge/pantry photo → stock list (fridge_expiry).

Runs vision caption (or OCR) over the photo, extracts lexicon items
with adjacent quantities (core/pantry_scan), and merges them into
fridge stock. The raw caption is always returned/stored in notes
so detections are auditable; zero detections is reported honestly.
Describer/OCR is injectable for tests.
"""

from core.capability_support import clamp
from core.fridge_expiry import FridgeExpiryStore
from core.pantry_scan import PANTRY_VISION_PROMPT, extract_items, parse_vision_json


def _default_caption(photo_path: str) -> str:
	from core.image_index import caption_image

	return caption_image(photo_path)


def _default_vision(photo_path: str) -> str:
	"""Structured item enumeration straight from the vision model."""
	from core.ai_engine import OllamaVisionModel
	from core.image_index import resolve_vision_model

	model = OllamaVisionModel(model_name=resolve_vision_model())
	return str(model.analyze_image(str(photo_path), PANTRY_VISION_PROMPT) or '')


class PantryScanCap:
	def __init__(self, store: FridgeExpiryStore | None = None, describer=None,
				 vision=None):
		self._store = store or FridgeExpiryStore()
		self._describer = describer or _default_caption
		self._vision = vision or _default_vision

	def scan_photo(self, photo_path: str = '', location: str = 'fridge',
				   expiry_days: str = '0') -> dict:
		if not str(photo_path or '').strip():
			return {'status': 'error', 'error': 'photo_path is required'}
		# Primary path: the vision model enumerates items as JSON.
		# Deterministic validation/merge happens in _add_items.
		try:
			raw = str(self._vision(str(photo_path)) or '')
		except Exception:
			raw = ''
		items = parse_vision_json(raw)
		if items:
			out = self._add_items(items, raw, location, expiry_days)
			out['photo_path'] = str(photo_path)
			out['extraction'] = 'vision-json'
			return out
		# Fallback: free caption + lexicon extraction.
		try:
			text = str(self._describer(str(photo_path)) or '')
		except Exception as exc:
			return {'status': 'error', 'error': f'vision failed: {exc}'}
		if not text.strip():
			return {'status': 'error',
					'error': 'vision returned no items and an empty caption'}
		out = self._scan_text(text, location, expiry_days)
		out['photo_path'] = str(photo_path)
		out['extraction'] = 'caption-lexicon'
		if raw.strip():
			out['vision_raw'] = raw[:1000]
		return out

	def scan_text(self, text: str = '', location: str = 'fridge',
				  expiry_days: str = '0') -> dict:
		"""Same extraction over pasted shelf lists / OCR text."""
		if not str(text or '').strip():
			return {'status': 'error', 'error': 'text is required'}
		return self._scan_text(str(text), location, expiry_days)

	def _scan_text(self, text: str, location: str, expiry_days) -> dict:
		return self._add_items(extract_items(text), text, location, expiry_days)

	def _add_items(self, items: list[dict], raw_text: str, location: str,
				   expiry_days) -> dict:
		import datetime as _dt

		days = int(clamp(expiry_days, 0, 36500, default=0))
		expires = ((_dt.date.today() + _dt.timedelta(days=days)).isoformat()
				   if days > 0 else '')
		added = []
		for it in items:
			row = self._store.add_or_merge(
				it['name'], expires_on=expires, location=location,
				qty=it['qty'], unit=it['unit'],
				notes=f'pantry_scan {str(raw_text)[:200]}')
			added.append({'name': it['name'], 'qty': row['qty'],
						'unit': it['unit'], 'merged': row['merged'],
						'id': row['id']})
		return {'status': 'success', 'detected': len(items), 'added': added,
				'raw_caption': str(raw_text)[:2000],
				'note': '' if items else 'no grocery items detected'}


CAPABILITIES: dict[str, dict] = {
	'pantry_scan': {
		'description': 'Pantry scan: fridge/pantry photo (vision caption or OCR text) → detected grocery items merged into fridge_expiry stock, with the raw caption kept for audit.',
		'method': 'scan_text',
		'params': [{'name': 'text', 'type': 'str', 'required': True, 'default': ''},
				   {'name': 'location', 'type': 'str', 'required': False, 'default': 'fridge'},
				   {'name': 'expiry_days', 'type': 'str', 'required': False, 'default': '0'}],
		'deps': [],
		'module': 'capabilities.pantry_scan',
		'class': 'PantryScanCap',
		'category': 'personal',
		'builder': True,
		'effects': 'write',
		'method_effects': {'scan_photo': 'write'},
	},
}
