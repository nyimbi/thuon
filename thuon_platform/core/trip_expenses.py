# core/trip_expenses.py
"""Trip expenses store: shared trip costs split by traveller.

Receipt capture design adapted: expenses can reference a
receipt_vault receipt_id. Settlement is deterministic greedy
matching per currency: each traveller's net = paid - share
(share = amount / split_among, defaulting to just the payer),
then debtors pay creditors largest-first. Currencies never mix.
Dual-backend: embedded PG (tripexpenses schema), SQLite explicit.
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


def _day(value: str) -> _dt.date | None:
	text = str(value or '').strip()[:10]
	if not text:
		return None
	try:
		return _dt.date.fromisoformat(text)
	except ValueError:
		raise ValueError(f'invalid date (want YYYY-MM-DD): {value!r}') from None


def compute_settlements(expenses: list[dict]) -> dict:
	"""Per-currency net balances + greedy transfer suggestions."""
	# currency -> person -> net (paid - share); positive = is owed.
	nets: dict[str, dict[str, float]] = {}
	for e in expenses:
		cur = str(e.get('currency') or 'KES').upper()
		amount = float(e.get('amount') or 0)
		payer = str(e.get('paid_by') or '').strip()
		if not payer or amount <= 0:
			continue
		split = [s.strip() for s in str(e.get('split_among') or '').split(',') if s.strip()]
		if not split:
			split = [payer]
		book = nets.setdefault(cur, {})
		book[payer] = book.get(payer, 0.0) + amount
		share = amount / len(split)
		for person in split:
			book[person] = book.get(person, 0.0) - share
	out: dict[str, dict] = {}
	for cur, book in nets.items():
		rounded = {p: round(v, 2) for p, v in book.items() if abs(round(v, 2)) >= 0.01}
		debtors = sorted((p for p, v in rounded.items() if v < 0),
						 key=lambda p: rounded[p])
		creditors = sorted((p for p, v in rounded.items() if v > 0),
						 key=lambda p: -rounded[p])
		bal = {p: -v for p, v in rounded.items() if v < 0}   # owed by debtor
		owed = {p: v for p, v in rounded.items() if v > 0}   # owed to creditor
		transfers = []
		for d in debtors:
			for c in creditors:
				if bal.get(d, 0) <= 0.009 or owed.get(c, 0) <= 0.009:
					continue
				pay = round(min(bal[d], owed[c]), 2)
				transfers.append({'from': d, 'to': c, 'amount': pay,
								  'currency': cur})
				bal[d] = round(bal[d] - pay, 2)
				owed[c] = round(owed[c] - pay, 2)
		out[cur] = {'balances': rounded, 'transfers': transfers}
	return out


class TripExpensesStore(PgDualMixin):
	_pg_schema = 'tripexpenses'

	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'trip_expenses.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					'CREATE TABLE IF NOT EXISTS expenses (id TEXT PRIMARY KEY, '
					"trip TEXT NOT NULL, title TEXT NOT NULL DEFAULT '', "
					'amount DOUBLE PRECISION NOT NULL, '
					"currency TEXT NOT NULL DEFAULT 'KES', paid_by TEXT NOT NULL, "
					"split_among TEXT NOT NULL DEFAULT '', expense_date TEXT NOT NULL DEFAULT '', "
					"category TEXT NOT NULL DEFAULT '', receipt_id TEXT NOT NULL DEFAULT '', "
					'created_at DOUBLE PRECISION NOT NULL)')
				cur.execute('CREATE INDEX IF NOT EXISTS idx_tripexp_trip '
							'ON expenses(trip, expense_date)')
				conn.commit()
			self._import_legacy_tables(['expenses'], 'expenses', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.execute(
					'CREATE TABLE IF NOT EXISTS expenses (id TEXT PRIMARY KEY, '
					"trip TEXT NOT NULL, title TEXT NOT NULL DEFAULT '', "
					'amount REAL NOT NULL, '
					"currency TEXT NOT NULL DEFAULT 'KES', paid_by TEXT NOT NULL, "
					"split_among TEXT NOT NULL DEFAULT '', expense_date TEXT NOT NULL DEFAULT '', "
					"category TEXT NOT NULL DEFAULT '', receipt_id TEXT NOT NULL DEFAULT '', "
					'created_at REAL NOT NULL)')
				conn.execute('CREATE INDEX IF NOT EXISTS idx_tripexp_trip '
							 'ON expenses(trip, expense_date)')

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	def add_expense(self, trip: str, amount, paid_by: str, title: str = '',
					currency: str = 'KES', split_among: str = '',
					expense_date: str = '', category: str = '',
					receipt_id: str = '') -> dict:
		trip = str(trip or '').strip()
		paid_by = str(paid_by or '').strip()
		if not trip:
			raise ValueError('trip name must be non-empty')
		if not paid_by:
			raise ValueError('paid_by must be non-empty')
		try:
			amt = float(amount)
		except (TypeError, ValueError):
			raise ValueError('amount must be a number') from None
		if amt <= 0:
			raise ValueError('amount must be > 0')
		day = _day(expense_date)
		eid = uuid.uuid4().hex[:12]
		row = {'id': eid, 'trip': trip[:200], 'title': str(title or '')[:300],
			   'amount': amt, 'currency': str(currency or 'KES').strip().upper()[:10],
			   'paid_by': paid_by[:120],
			   'split_among': str(split_among or '')[:500],
			   'expense_date': day.isoformat() if day else '',
			   'category': str(category or '').strip().lower()[:60],
			   'receipt_id': str(receipt_id or '')[:60],
			   'created_at': time.time()}
		sql = ('INSERT INTO expenses (id, trip, title, amount, currency, paid_by, '
			   'split_among, expense_date, category, receipt_id, created_at) '
			   'VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)' if self._pg else
			   'INSERT INTO expenses (id, trip, title, amount, currency, paid_by, '
			   'split_among, expense_date, category, receipt_id, created_at) '
			   'VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)')
		with _LOCK:
			self._modify(sql, sql, tuple(row.values()))
		return row

	def expenses(self, trip: str = '', limit: int = 1000) -> list[dict]:
		rows = self._query(
			'SELECT * FROM expenses ORDER BY expense_date, created_at',
			'SELECT * FROM expenses ORDER BY expense_date, created_at')
		if trip:
			rows = [r for r in rows
					if str(r.get('trip') or '').lower() == str(trip).lower()]
		return rows[:int(limit)]

	def trips(self) -> list[str]:
		rows = self.expenses()
		seen: list[str] = []
		for r in rows:
			t = str(r.get('trip') or '')
			if t and t not in seen:
				seen.append(t)
		return seen

	def summary(self, trip: str) -> dict:
		rows = self.expenses(trip)
		by_currency: dict[str, float] = {}
		by_category: dict[str, float] = {}
		by_payer: dict[str, float] = {}
		for r in rows:
			amt = float(r.get('amount') or 0)
			cur = str(r.get('currency') or 'KES')
			by_currency[cur] = round(by_currency.get(cur, 0.0) + amt, 2)
			cat = str(r.get('category') or 'other')
			by_category[cat] = round(by_category.get(cat, 0.0) + amt, 2)
			payer = str(r.get('paid_by') or '')
			by_payer[payer] = round(by_payer.get(payer, 0.0) + amt, 2)
		return {'trip': trip, 'expense_count': len(rows),
				'by_currency': by_currency, 'by_category': by_category,
				'by_payer': by_payer,
				'settlements': compute_settlements(rows)}
