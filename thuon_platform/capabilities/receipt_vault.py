# capabilities/receipt_vault.py
"""Receipt vault: purchases with warranty/return-window tracking.

Photo scans run OCR (injectable for tests) and extract total/date
heuristically; anything not found stays unknown — an OCR receipt
with no readable total is stored with total=None, never guessed.
"""

from core.capability_support import clamp, require_text
from core.receipt_vault import (ReceiptVaultStore, extract_date, extract_total,
								parse_email_receipt)


def _default_ocr(photo_path: str) -> str:
	from core.image_index import ocr_image

	return ocr_image(str(photo_path)) or ''


class ReceiptVaultCap:
	def __init__(self, store: ReceiptVaultStore | None = None, ocr=None):
		self._store = store or ReceiptVaultStore()
		self._ocr = ocr or _default_ocr

	def add_receipt(self, vendor: str = '', date: str = '', total: str = '',
					currency: str = '', items_text: str = '', photo_path: str = '',
					warranty_days: str = '0', return_days: str = '0',
					notes: str = '') -> dict:
		try:
			row = self._store.add_receipt(
				vendor=vendor, receipt_date=date, total=total or None,
				currency=currency, items_text=items_text, photo_path=photo_path,
				warranty_days=int(clamp(warranty_days, 0, 36500, default=0)),
				return_days=int(clamp(return_days, 0, 36500, default=0)),
				notes=notes)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'receipt': row}

	def scan_photo(self, photo_path: str = '', vendor: str = '',
				   warranty_days: str = '0', return_days: str = '0') -> dict:
		if not str(photo_path or '').strip():
			return {'status': 'error', 'error': 'photo_path is required'}
		try:
			text = str(self._ocr(str(photo_path)) or '')
		except Exception as exc:
			return {'status': 'error', 'error': f'OCR failed: {exc}'}
		if not text.strip():
			return {'status': 'error',
					'error': 'no text could be read from the photo (tesseract installed?)'}
		total, currency = extract_total(text)
		day = extract_date(text)
		row = self._store.add_receipt(
			vendor=vendor, receipt_date=day.isoformat() if day else '',
			total=total, currency=currency, items_text=text[:4000],
			photo_path=str(photo_path), source='photo-ocr',
			warranty_days=int(clamp(warranty_days, 0, 36500, default=0)),
			return_days=int(clamp(return_days, 0, 36500, default=0)))
		return {'status': 'success', 'receipt': row,
				'extracted_total': total is not None,
				'extracted_date': day.isoformat() if day else None}

	def ingest_email(self, email_text: str = '', vendor: str = '',
					 warranty_days: str = '0', return_days: str = '0') -> dict:
		"""Ingest a receipt email (.eml text or pasted message).

		Parses From/Subject/Date headers + body amounts; the raw
		body is kept in items_text and the order reference (when
		found) in notes. Unknown total/date stay unknown.
		"""
		require_text(email_text=email_text)
		parsed = parse_email_receipt(str(email_text))
		notes = f"order ref: {parsed['order_ref']}" if parsed['order_ref'] else ''
		try:
			row = self._store.add_receipt(
				vendor=str(vendor or parsed['vendor']), 
				receipt_date=parsed['date'].isoformat() if parsed['date'] else '',
				total=parsed['total'], currency=parsed['currency'],
				items_text=parsed['body'], source='email',
				warranty_days=int(clamp(warranty_days, 0, 36500, default=0)),
				return_days=int(clamp(return_days, 0, 36500, default=0)),
				notes=notes, email_subject=parsed['subject'],
				email_sender=parsed['sender'])
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'receipt': row,
				'extracted_total': parsed['total'] is not None,
				'extracted_date': parsed['date'].isoformat() if parsed['date'] else None,
				'order_ref': parsed['order_ref']}

	def list_receipts(self, vendor: str = '', limit: str = '100') -> dict:
		items = self._store.receipts(
			vendor=vendor, limit=int(clamp(limit, 1, 10000, default=100)))
		return {'status': 'success', 'count': len(items), 'receipts': items}

	def radar(self, days: str = '30') -> dict:
		out = self._store.radar(days=int(clamp(days, 0, 3650, default=30)))
		return {'status': 'success', **out}

	def spend_summary(self, days: str = '365') -> dict:
		out = self._store.spend_summary(days=int(clamp(days, 1, 36500, default=365)))
		return {'status': 'success', **out}


CAPABILITIES: dict[str, dict] = {
	'receipt_vault': {
		'description': 'Receipt vault: purchase receipts (manual or photo-OCR) with computed warranty and return-window deadlines, expiring/closing radar, and spend summaries (unknown totals never guessed).',
		'method': 'radar',
		'params': [{'name': 'days', 'type': 'str', 'required': False, 'default': '30'}],
		'deps': [],
		'module': 'capabilities.receipt_vault',
		'class': 'ReceiptVaultCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_receipt': 'write', 'scan_photo': 'write',
						   'ingest_email': 'write'},
	},
}
