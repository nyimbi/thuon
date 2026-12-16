# core/donations_log.py
"""Donations log store: giving record with tax-ready yearly summaries.

Amounts stay grouped by currency (no silent FX mixing); the
tax-deductible flag per entry drives the deductible totals a
year-end summary needs.
Dual-backend: embedded PG (donations schema), SQLite explicit.
"""

from __future__ import annotations

import datetime as _dt
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from core.pg_runtime import PgDualMixin

_LOCK = threading.RLock()
CATEGORIES = ('charity', 'religious', 'community', 'education',
			  'health', 'other')


class DonationsLogStore(PgDualMixin):
	_pg_schema = 'donations'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'donations.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		ddl = (
			'CREATE TABLE IF NOT EXISTS donations (id TEXT PRIMARY KEY, '
			'recipient TEXT NOT NULL, amount %s NOT NULL, '
			'currency TEXT NOT NULL DEFAULT \'\', at_date TEXT NOT NULL, '
			"method TEXT NOT NULL DEFAULT '', category TEXT NOT NULL DEFAULT 'charity', "
			'tax_deductible INTEGER NOT NULL DEFAULT 0, '
			"receipt_ref TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '', "
			'created_at %s NOT NULL)')
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(ddl % ('DOUBLE PRECISION', 'DOUBLE PRECISION'))
				conn.commit()
			self._import_legacy_tables(['donations'], 'donations', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(ddl % ('REAL', 'REAL'))

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def _ph(self) -> str:
		return '%s' if self._pg else '?'

	def log_donation(self, recipient: str, amount: float, currency: str = '',
					 at_date: str = '', method: str = '',
					 category: str = 'charity', tax_deductible: bool = False,
					 receipt_ref: str = '', notes: str = '') -> dict:
		recipient = str(recipient or '').strip()
		if not recipient:
			raise ValueError('recipient must be non-empty')
		if float(amount) <= 0:
			raise ValueError('amount must be > 0')
		category = str(category or 'charity').strip().lower()
		if category not in CATEGORIES:
			raise ValueError(f'category must be one of {CATEGORIES}')
		when = str(at_date or '')[:10]
		if when:
			try:
				_dt.date.fromisoformat(when)
			except ValueError as exc:
				raise ValueError(
					f'at_date must be YYYY-MM-DD, got {at_date!r}') from exc
		else:
			when = _dt.date.today().isoformat()
		did = uuid.uuid4().hex[:12]
		with _LOCK:
			self._modify(
				'INSERT INTO donations (id, recipient, amount, currency, at_date, '
				'method, category, tax_deductible, receipt_ref, notes, created_at) '
				'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
				'INSERT INTO donations (id, recipient, amount, currency, at_date, '
				'method, category, tax_deductible, receipt_ref, notes, created_at) '
				'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)',
				(did, recipient[:200], float(amount),
				 str(currency or '')[:10].upper(), when,
				 str(method or '')[:60], category,
				 1 if tax_deductible else 0, str(receipt_ref or '')[:200],
				 str(notes or '')[:1000], time.time()))
		return self._require(did)

	def _require(self, donation_id: str) -> dict:
		rows = self._query(f'SELECT * FROM donations WHERE id = {self._ph()}',
						   f'SELECT * FROM donations WHERE id = {self._ph()}',
						   (str(donation_id or ''),))
		if not rows:
			raise ValueError(f'unknown donation_id: {donation_id}')
		return rows[0]

	def list_donations(self, year: str = '', category: str = '') -> list[dict]:
		rows = self._query('SELECT * FROM donations ORDER BY at_date DESC, created_at DESC',
						   'SELECT * FROM donations ORDER BY at_date DESC, created_at DESC',
						   ())
		if year:
			rows = [r for r in rows if str(r.get('at_date') or '')[:4] == str(year)]
		if category:
			rows = [r for r in rows
					if str(r.get('category') or '') == str(category).lower()]
		return rows

	def delete_donation(self, donation_id: str) -> bool:
		with _LOCK:
			n = self._modify('DELETE FROM donations WHERE id = ?',
							 'DELETE FROM donations WHERE id = %s',
							 (str(donation_id),))
		return n > 0

	def yearly_summary(self, year: str = '') -> dict:
		year = str(year or _dt.date.today().year)
		rows = self.list_donations(year=year)
		by_currency: dict[str, dict] = {}
		by_category: dict[str, int] = {}
		by_recipient: dict[str, float] = {}
		for r in rows:
			cur = str(r.get('currency') or '') or '(unspecified)'
			bucket = by_currency.setdefault(
				cur, {'total': 0.0, 'deductible_total': 0.0, 'count': 0})
			amt = float(r.get('amount') or 0)
			bucket['total'] += amt
			bucket['count'] += 1
			if int(r.get('tax_deductible') or 0):
				bucket['deductible_total'] += amt
			cat = str(r.get('category') or 'other')
			by_category[cat] = by_category.get(cat, 0) + 1
			by_recipient[str(r.get('recipient'))] = \
				by_recipient.get(str(r.get('recipient')), 0.0) + amt
		for bucket in by_currency.values():
			bucket['total'] = round(bucket['total'], 2)
			bucket['deductible_total'] = round(bucket['deductible_total'], 2)
		top = sorted(by_recipient.items(), key=lambda kv: -kv[1])[:5]
		return {'year': year, 'count': len(rows), 'by_currency': by_currency,
				'by_category': by_category,
				'top_recipients': [{'recipient': name, 'total': round(total, 2)}
								   for name, total in top]}
