# core/receipt_vault.py
"""Receipt vault store: purchases with warranty/return windows.

Receipts land from manual entry or photo OCR (cap layer). Warranty
and return deadlines are computed deterministically from the
receipt date + day counts. Spend summaries only sum known totals.
Dual-backend: embedded PG (receipts schema), SQLite explicit.
"""

from __future__ import annotations

import datetime as _dt
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()
_AMOUNT_RE = re.compile(
	r'(?:KES|KSh|USD|EUR|GBP|\$|€|£)\s*([\d]{1,3}(?:,\d{3})+(?:\.\d{2})?|\d+\.\d{2})'
	r'|([\d]{1,3}(?:,\d{3})+(?:\.\d{2})?|\d+\.\d{2})\s*(?:KES|KSh|USD|EUR|GBP)', re.I)
_ISO_DATE_RE = re.compile(r'\b(\d{4}-\d{2}-\d{2})\b')
_DMY_RE = re.compile(r'\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b')


def parse_day(value: str, field: str = 'date') -> _dt.date | None:
	day = str(value or '').strip()[:10]
	if not day:
		return None
	try:
		return _dt.date.fromisoformat(day)
	except ValueError:
		raise ValueError(f'invalid {field} (want YYYY-MM-DD): {value!r}') from None


def extract_total(text: str) -> tuple[float | None, str]:
	"""Largest currency amount in OCR text (receipts: total is the big one)."""
	best: tuple[float, str] | None = None
	for m in _AMOUNT_RE.finditer(str(text or '')):
		raw = m.group(1) or m.group(2) or ''
		cur_m = re.search(r'KES|KSh|USD|EUR|GBP|\$|€|£',
						  str(text)[max(0, m.start() - 12):m.end() + 12], re.I)
		cur = (cur_m.group(0).upper() if cur_m else '')
		if cur == 'KSH':
			cur = 'KES'
		if cur == '$':
			cur = 'USD'
		try:
			val = float(raw.replace(',', ''))
		except ValueError:
			continue
		if best is None or val > best[0]:
			best = (val, cur)
	return (best or (None, ''))


def extract_date(text: str) -> _dt.date | None:
	m = _ISO_DATE_RE.search(str(text or ''))
	if m:
		try:
			return _dt.date.fromisoformat(m.group(1))
		except ValueError:
			pass
	m = _DMY_RE.search(str(text or ''))
	if m:
		d, mo, y = (int(m.group(i)) for i in (1, 2, 3))
		try:
			return _dt.date(y, mo, d)
		except ValueError:
			return None
	return None


def parse_email_receipt(text: str) -> dict:
	"""Parse an email (headers + body) into receipt fields (best-effort).

	Headers are simple ``Key: value`` lines before the first blank
	line. Vendor defaults to the From domain/name; total/date/order
	reference are extracted from subject+body. Anything not found
	stays None/'' — the caller stores the raw email in notes.
	"""
	import email.utils as _eu

	raw = str(text or '')
	head, _, body = raw.partition('\n\n')
	headers: dict[str, str] = {}
	for line in head.splitlines():
		if ':' in line and len(line.split(':', 1)[0]) < 40:
			k, v = line.split(':', 1)
			headers[k.strip().lower()] = v.strip()
	subject = headers.get('subject', '')
	sender = headers.get('from', '')
	vendor = ''
	if sender:
		name, addr = _eu.parseaddr(sender)
		vendor = name or (addr.split('@')[-1].split('.')[0] if '@' in addr else addr)
		vendor = vendor.strip().title()[:120]
	day = None
	if headers.get('date'):
		try:
			day = _eu.parsedate_to_datetime(headers['date']).date()
		except (TypeError, ValueError):
			day = None
	if day is None:
		day = extract_date(f'{subject}\n{body}')
	total, currency = extract_total(f'{subject}\n{body}')
	order_m = re.search(r'\border(?:\s*(?:no|number|#))\s*[:#]?\s*([A-Za-z0-9\-]{3,30})',
						f'{subject}\n{body}', re.I)
	return {'vendor': vendor, 'subject': subject[:300], 'sender': sender[:300],
			'date': day, 'total': total, 'currency': currency,
			'order_ref': order_m.group(1) if order_m else '',
			'body': body[:4000]}


class ReceiptVaultStore(PgDualMixin):
	_pg_schema = 'receipts'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'receipts.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS receipts (id TEXT PRIMARY KEY, '
					"vendor TEXT NOT NULL DEFAULT '', receipt_date TEXT NOT NULL, "
					"total DOUBLE PRECISION, currency TEXT NOT NULL DEFAULT '', "
					"items_text TEXT NOT NULL DEFAULT '', photo_path TEXT NOT NULL DEFAULT '', "
					"source TEXT NOT NULL DEFAULT 'manual', "
					"warranty_until TEXT NOT NULL DEFAULT '', return_until TEXT NOT NULL DEFAULT '', "
					"notes TEXT NOT NULL DEFAULT '', created_at DOUBLE PRECISION NOT NULL)")
				cur.execute("ALTER TABLE receipts ADD COLUMN IF NOT EXISTS email_subject TEXT NOT NULL DEFAULT ''")
				cur.execute("ALTER TABLE receipts ADD COLUMN IF NOT EXISTS email_sender TEXT NOT NULL DEFAULT ''")
				cur.execute('CREATE INDEX IF NOT EXISTS idx_receipts_date '
							'ON receipts(receipt_date)')
				conn.commit()
			self._import_legacy_tables(['receipts'], 'receipts', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS receipts (id TEXT PRIMARY KEY, '
					"vendor TEXT NOT NULL DEFAULT '', receipt_date TEXT NOT NULL, "
					'total REAL, '
					"currency TEXT NOT NULL DEFAULT '', items_text TEXT NOT NULL DEFAULT '', "
					"photo_path TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT 'manual', "
					"warranty_until TEXT NOT NULL DEFAULT '', return_until TEXT NOT NULL DEFAULT '', "
					"notes TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL)")
				cols = {r[1] for r in conn.execute('PRAGMA table_info(receipts)').fetchall()}
				if 'email_subject' not in cols:
					conn.execute("ALTER TABLE receipts ADD COLUMN email_subject TEXT NOT NULL DEFAULT ''")
				if 'email_sender' not in cols:
					conn.execute("ALTER TABLE receipts ADD COLUMN email_sender TEXT NOT NULL DEFAULT ''")
				conn.execute('CREATE INDEX IF NOT EXISTS idx_receipts_date '
							 'ON receipts(receipt_date)')

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def add_receipt(self, vendor: str = '', receipt_date: str = '', total=None,
					currency: str = '', items_text: str = '', photo_path: str = '',
					source: str = 'manual', warranty_days: int = 0,
					return_days: int = 0, notes: str = '', email_subject: str = '',
					email_sender: str = '') -> dict:
		day = parse_day(receipt_date, 'receipt_date') or _dt.date.today()
		tot = None
		if total is not None and str(total).strip() != '':
			try:
				tot = float(total)
			except (ValueError, TypeError):
				raise ValueError('total must be a number') from None
			if tot < 0:
				raise ValueError('total must be >= 0')
		warr = day + _dt.timedelta(days=max(0, int(warranty_days or 0))) \
			if int(warranty_days or 0) > 0 else None
		ret = day + _dt.timedelta(days=max(0, int(return_days or 0))) \
			if int(return_days or 0) > 0 else None
		rid = uuid.uuid4().hex[:12]
		row = {'id': rid, 'vendor': str(vendor or '')[:300],
			   'receipt_date': day.isoformat(), 'total': tot,
			   'currency': str(currency or '').strip().upper()[:10],
			   'items_text': str(items_text or '')[:4000],
			   'photo_path': str(photo_path or '')[:1000],
			   'source': str(source or 'manual')[:60],
			   'warranty_until': warr.isoformat() if warr else '',
			   'return_until': ret.isoformat() if ret else '',
			   'notes': str(notes or '')[:1000],
			   'email_subject': str(email_subject or '')[:500],
			   'email_sender': str(email_sender or '')[:500],
			   'created_at': time.time()}
		sql = ('INSERT INTO receipts (id, vendor, receipt_date, total, currency, items_text, '
			   'photo_path, source, warranty_until, return_until, notes, email_subject, '
			   'email_sender, created_at) '
			   'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO receipts (id, vendor, receipt_date, total, currency, items_text, '
			   'photo_path, source, warranty_until, return_until, notes, email_subject, '
			   'email_sender, created_at) '
			   'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def receipts(self, vendor: str = '', limit: int = 100) -> list[dict]:
		rows = self._query('SELECT * FROM receipts ORDER BY receipt_date DESC, created_at DESC',
						   'SELECT * FROM receipts ORDER BY receipt_date DESC, created_at DESC')
		if vendor:
			rows = [r for r in rows
					if str(vendor).lower() in str(r.get('vendor') or '').lower()]
		return rows[:int(limit)]

	def radar(self, days: int = 30, today: _dt.date | None = None) -> dict:
		today = today or _dt.date.today()
		rows = self.receipts(limit=10000)

		def _within(field: str, lo=None) -> list[dict]:
			out = []
			for r in rows:
				d = parse_day(str(r.get(field) or ''))
				if d is None:
					continue
				delta = (d - today).days
				if lo is None:
					if delta < 0:
						out.append({**r, 'days_until': delta})
				elif 0 <= delta <= int(days):
					out.append({**r, 'days_until': delta})
			return out

		warr_soon = _within('warranty_until', lo=0)
		warr_expired = _within('warranty_until')
		ret_soon = _within('return_until', lo=0)
		ret_closed = _within('return_until')
		return {'today': today.isoformat(), 'soon_days': int(days),
				'warranty_expiring': warr_soon, 'warranty_expired': warr_expired,
				'return_closing_soon': ret_soon, 'return_closed': ret_closed,
				'counts': {'warranty_expiring': len(warr_soon),
						   'return_closing_soon': len(ret_soon)}}

	def spend_summary(self, days: int = 365, today: _dt.date | None = None) -> dict:
		today = today or _dt.date.today()
		cutoff = (today - _dt.timedelta(days=int(days))).isoformat()
		rows = [r for r in self.receipts(limit=10000)
				if str(r.get('receipt_date') or '') >= cutoff]
		known = [r for r in rows if r.get('total') is not None]
		by_currency: dict[str, float] = {}
		for r in known:
			c = str(r.get('currency') or '') or 'unknown'
			by_currency[c] = round(by_currency.get(c, 0.0) + float(r['total']), 2)
		by_vendor: dict[str, float] = {}
		for r in known:
			v = str(r.get('vendor') or 'unknown')
			by_vendor[v] = round(by_vendor.get(v, 0.0) + float(r['total']), 2)
		return {'days': int(days), 'receipt_count': len(rows),
				'known_totals': len(known),
				'by_currency': by_currency,
				'top_vendors': dict(sorted(by_vendor.items(),
										   key=lambda kv: -kv[1])[:5])}
