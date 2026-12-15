# tests/ci/test_receipt_vault.py
"""Receipt vault cap: manual entry, OCR scan extraction, radar, spend."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))

_OCR_TEXT = """NAIROBI MART
2026-12-01
Rice 2kg          KES 450.00
Cooking oil       KES 380.00
TOTAL             KES 830.00
"""


def _cap(tmp_path, ocr=None):
	from capabilities.receipt_vault import ReceiptVaultCap
	from core.receipt_vault import ReceiptVaultStore

	return ReceiptVaultCap(
		store=ReceiptVaultStore(db_path=tmp_path / 'receipts.db'), ocr=ocr)


class TestReceiptVaultCap:
	def test_add_receipt_windows(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today()
		out = cap.add_receipt(vendor='Shop', date=today.isoformat(), total='100',
							  currency='KES', warranty_days='365', return_days='30')
		assert out['status'] == 'success'
		r = out['receipt']
		assert r['return_until'] == (today + _dt.timedelta(days=30)).isoformat()
		assert r['warranty_until'] == (today + _dt.timedelta(days=365)).isoformat()

	def test_scan_photo_extracts_total_and_date(self, tmp_path):
		cap = _cap(tmp_path, ocr=lambda p: _OCR_TEXT)
		out = cap.scan_photo(photo_path='/tmp/receipt.jpg', vendor='Nairobi Mart',
							 return_days='14')
		assert out['status'] == 'success'
		assert out['extracted_total'] is True and out['extracted_date'] == '2026-12-01'
		r = out['receipt']
		assert r['total'] == 830.0 and r['currency'] == 'KES'
		assert r['source'] == 'photo-ocr' and 'Rice' in r['items_text']

	def test_scan_photo_unreadable(self, tmp_path):
		cap = _cap(tmp_path, ocr=lambda p: '')
		assert cap.scan_photo(photo_path='/tmp/x.jpg')['status'] == 'error'
		boom = _cap(tmp_path, ocr=lambda p: (_ for _ in ()).throw(OSError('no tesseract')))
		assert boom.scan_photo(photo_path='/tmp/x.jpg')['status'] == 'error'

	def test_radar_and_spend(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today()
		past = (today - _dt.timedelta(days=350)).isoformat()
		cap.add_receipt(vendor='TechShop', date=past, total='1000', currency='KES',
						warranty_days='365')  # warranty expires in 15d
		cap.add_receipt(vendor='TechShop', date=today.isoformat(), total='500',
						currency='KES', return_days='7')
		cap.add_receipt(vendor='Cafe', date=today.isoformat())  # unknown total
		r = cap.radar(days='30')
		assert r['counts']['warranty_expiring'] == 1
		assert r['counts']['return_closing_soon'] == 1
		spend = cap.spend_summary(days='365')
		assert spend['by_currency']['KES'] == 1500.0
		assert spend['known_totals'] == 2 and spend['receipt_count'] == 3

	def test_ingest_email_parses_headers_and_total(self, tmp_path):
		cap = _cap(tmp_path)
		email = (
			'From: TechShop Orders <orders@techshop.example>\n'
			'Subject: Your order confirmation #ORD-99120\n'
			'Date: Mon, 01 Dec 2026 10:15:00 +0300\n\n'
			'Thanks for your order. Order number: ORD-99120\n'
			'Wireless keyboard  KES 2,500.00\n'
			'USB hub            KES 1,200.00\n'
			'Total paid: KES 3,700.00\n')
		out = cap.ingest_email(email_text=email, return_days='30')
		assert out['status'] == 'success'
		assert out['extracted_total'] is True
		assert out['extracted_date'] == '2026-12-01'
		assert out['order_ref'] == 'ORD-99120'
		r = out['receipt']
		assert r['vendor'] == 'Techshop Orders' and r['total'] == 3700.0
		assert r['source'] == 'email' and 'ORD-99120' in r['notes']
		assert 'order confirmation' in r['email_subject']
		assert 'techshop.example' in r['email_sender']
		assert r['return_until'] == '2026-12-31'

	def test_ingest_email_unknowns_stay_unknown(self, tmp_path):
		cap = _cap(tmp_path)
		out = cap.ingest_email(email_text='Subject: Hello\n\nNo prices here.')
		assert out['status'] == 'success'
		assert out['extracted_total'] is False and out['receipt']['total'] is None

	def test_validation(self, tmp_path):
		cap = _cap(tmp_path)
		assert cap.add_receipt(date='yesterday-ish')['status'] == 'error'
		assert cap.add_receipt(total='-5')['status'] == 'error'
		assert cap.add_receipt(total='lots')['status'] == 'error'
		assert cap.scan_photo(photo_path='')['status'] == 'error'
