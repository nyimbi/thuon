# core/accounting.py
"""Comprehensive double-entry accounting: chart of accounts, balanced
journal entries, trial balance, income statement, balance sheet and
cashflow statement — plus an idempotent bridge from FinanceLedgerStore.

This is the books layer underneath finance_ledger: the ledger records
cash movements; accounting double-books them so the user can see a
real financial position — assets, liabilities, equity, profit — with
the balance sheet balancing by construction (every entry must balance
at post time, or it is refused).

Conventions: normal balance is debit for asset/expense, credit for
liability/equity/income. Amounts are major units, 2dp. Single-currency
per entry (multi-currency revaluation is out of scope). SQLite via
writable_data_dir()/accounting.db, lock-guarded, busy_timeout — the
house store pattern. Informational bookkeeping, not statutory advice.
"""

from __future__ import annotations

import sqlite3
import threading
import time
import uuid
from datetime import date
from pathlib import Path

_LOCK = threading.RLock()
_TOL = 0.005

_ACCOUNT_TYPES = ('asset', 'liability', 'equity', 'income', 'expense')
_DEBIT_NORMAL = ('asset', 'expense')

# (code, name, type) — seeded chart, safe to re-run.
SEED_CHART: list[tuple[str, str, str]] = [
	('1000', 'Cash', 'asset'),
	('1010', 'Bank / Mobile Money', 'asset'),
	('1100', 'Accounts Receivable', 'asset'),
	('1500', 'Fixed Assets', 'asset'),
	('1900', 'Other Assets', 'asset'),
	('2000', 'Accounts Payable', 'liability'),
	('2100', 'Loans & Debt', 'liability'),
	('2900', 'Other Liabilities', 'liability'),
	('3000', 'Opening Balance Equity', 'equity'),
	('3100', 'Capital / Owner Equity', 'equity'),
	('3200', 'Retained Earnings', 'equity'),
	('4000', 'Revenue', 'income'),
	('4100', 'Salary Income', 'income'),
	('4110', 'Other Income', 'income'),
	('5000', 'Operating Expenses', 'expense'),
	('5010', 'Groceries', 'expense'),
	('5020', 'Transport', 'expense'),
	('5030', 'Rent', 'expense'),
	('5040', 'Dining', 'expense'),
	('5050', 'Utilities', 'expense'),
	('5060', 'Health', 'expense'),
	('5070', 'Shopping', 'expense'),
	('5090', 'Uncategorized Expenses', 'expense'),
]

_EXPENSE_BY_CATEGORY = {
	'groceries': '5010', 'transport': '5020', 'rent': '5030', 'dining': '5040',
	'utilities': '5050', 'health': '5060', 'shopping': '5070',
}
_INCOME_BY_CATEGORY = {'salary': '4100'}
CASH_ACCOUNTS = ('1000', '1010')
BANK_ACCOUNT = '1010'


def _today() -> str:
	return date.today().isoformat()


def _check_date(value: str) -> str:
	dt = str(value or _today())[:10]
	try:
		date.fromisoformat(dt)
	except ValueError as exc:
		raise ValueError(f'date must be YYYY-MM-DD, got {value!r}') from exc
	return dt


def _amt(value: object) -> float:
	if value is None or value == '':
		return 0.0
	return round(float(str(value)), 2)


from core.pg_runtime import PgDualMixin


class AccountingStore(PgDualMixin):
	_pg_schema = 'accounting'  # vs journal.journal_entries -- same table name
	def __init__(self, db_path: Path | str | None = None, pg_uri: str | None = None,
				 runtime=None):
		self._pg_setup(db_path_given=db_path is not None, pg_uri=pg_uri, runtime=runtime)
		if db_path is None:
			from core.bundle import writable_data_dir

			db_path = writable_data_dir() / 'accounting.db'
		self.db_path = Path(db_path)
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		if self._pg:
			with self._pg_connect() as conn, conn.cursor() as cur:
				cur.execute(
					"CREATE TABLE IF NOT EXISTS accounts (code TEXT PRIMARY KEY, "
					"name TEXT NOT NULL, type TEXT NOT NULL, "
					"currency TEXT NOT NULL DEFAULT '', created_at DOUBLE PRECISION NOT NULL)")
				cur.execute(
					"CREATE TABLE IF NOT EXISTS journal_entries (id TEXT PRIMARY KEY, "
					"entry_date TEXT NOT NULL, memo TEXT NOT NULL DEFAULT '', "
					"currency TEXT NOT NULL DEFAULT '', "
					"source TEXT NOT NULL DEFAULT 'manual', source_ref TEXT NOT NULL DEFAULT '', "
					'created_at DOUBLE PRECISION NOT NULL)')
				cur.execute(
					"CREATE UNIQUE INDEX IF NOT EXISTS ux_journal_source_ref "
					"ON journal_entries(source, source_ref) WHERE source_ref != ''")
				cur.execute(
					'CREATE TABLE IF NOT EXISTS journal_lines ('
					'id TEXT PRIMARY KEY, entry_id TEXT NOT NULL, account_code TEXT NOT NULL, '
					'debit DOUBLE PRECISION NOT NULL DEFAULT 0, credit DOUBLE PRECISION NOT NULL DEFAULT 0, '
					"memo TEXT NOT NULL DEFAULT '', seq BIGINT GENERATED ALWAYS AS IDENTITY)")
				cur.execute('CREATE INDEX IF NOT EXISTS idx_lines_entry ON journal_lines(entry_id)')
				cur.execute('CREATE INDEX IF NOT EXISTS idx_lines_account ON journal_lines(account_code)')
				cur.execute('CREATE INDEX IF NOT EXISTS idx_entries_date ON journal_entries(entry_date)')
				conn.commit()
			self._import_legacy_tables(['accounts'], 'accounts', self.db_path)
			self._import_legacy_tables(['journal_entries'], 'journal_entries', self.db_path)
			self._import_legacy_tables(['journal_lines'], 'journal_lines', self.db_path)
		else:
			with _LOCK, self._connect() as conn:
				conn.executescript(
					"""
					CREATE TABLE IF NOT EXISTS accounts (
						code TEXT PRIMARY KEY, name TEXT NOT NULL, type TEXT NOT NULL,
						currency TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL
					);
					CREATE TABLE IF NOT EXISTS journal_entries (
						id TEXT PRIMARY KEY, entry_date TEXT NOT NULL, memo TEXT NOT NULL DEFAULT '',
						currency TEXT NOT NULL DEFAULT '',
						source TEXT NOT NULL DEFAULT 'manual', source_ref TEXT NOT NULL DEFAULT '',
						created_at REAL NOT NULL
					);
					CREATE UNIQUE INDEX IF NOT EXISTS ux_journal_source_ref
						ON journal_entries(source, source_ref) WHERE source_ref != '';
					CREATE TABLE IF NOT EXISTS journal_lines (
						id TEXT PRIMARY KEY, entry_id TEXT NOT NULL,
						account_code TEXT NOT NULL,
						debit REAL NOT NULL DEFAULT 0, credit REAL NOT NULL DEFAULT 0,
						memo TEXT NOT NULL DEFAULT ''
					);
					CREATE INDEX IF NOT EXISTS idx_lines_entry ON journal_lines(entry_id);
					CREATE INDEX IF NOT EXISTS idx_lines_account ON journal_lines(account_code);
					CREATE INDEX IF NOT EXISTS idx_entries_date ON journal_entries(entry_date);
					"""
				)
		self.seed_chart()

	def _connect(self) -> sqlite3.Connection:
		conn = sqlite3.connect(str(self.db_path), timeout=30)
		conn.row_factory = sqlite3.Row
		conn.execute('PRAGMA busy_timeout=5000')
		conn.execute('PRAGMA journal_mode=WAL')
		return conn

	# -- chart of accounts --------------------------------------------------

	def seed_chart(self) -> dict:
		now = time.time()
		if self._pg:
			with _LOCK, self._pg_connect() as conn, conn.cursor() as cur:
				cur.executemany(
					'INSERT INTO accounts (code, name, type, created_at) VALUES (%s, %s, %s, %s) '
					'ON CONFLICT (code) DO NOTHING',
					[(c, n, t, now) for c, n, t in SEED_CHART])
				conn.commit()
		else:
			with _LOCK, self._connect() as conn:
				conn.executemany(
					'INSERT OR IGNORE INTO accounts (code, name, type, created_at) VALUES (?, ?, ?, ?)',
					[(c, n, t, now) for c, n, t in SEED_CHART])
		return {'accounts': len(self.list_accounts())}

	def add_account(self, code: str, name: str, account_type: str, currency: str = '') -> dict:
		code = str(code or '').strip()
		name = str(name or '').strip()
		account_type = str(account_type or '').strip().lower()
		if not code or not name:
			raise ValueError('code and name must be non-empty')
		if account_type not in _ACCOUNT_TYPES:
			raise ValueError(f'account type must be one of {_ACCOUNT_TYPES}')
		if self.get_account(code) is not None:
			raise ValueError(f'account already exists: {code}')
		with _LOCK:
			self._modify(
				'INSERT INTO accounts (code, name, type, currency, created_at) VALUES (?, ?, ?, ?, ?)',
				'INSERT INTO accounts (code, name, type, currency, created_at) VALUES (%s, %s, %s, %s, %s)',
				(code[:40], name[:200], account_type, str(currency or '')[:20], time.time()))
		row = self.get_account(code)
		return row or {}

	def get_account(self, code: str) -> dict | None:
		return self._query_one(
			'SELECT * FROM accounts WHERE code = ?', 'SELECT * FROM accounts WHERE code = %s',
			(str(code),))

	def list_accounts(self) -> list[dict]:
		sql = 'SELECT * FROM accounts ORDER BY code'
		return self._query(sql, sql)

	# -- journal ------------------------------------------------------------

	def post_entry(self, entry_date: str, memo: str, lines: list[dict],
				   currency: str = '', source: str = 'manual',
				   source_ref: str = '') -> dict:
		"""Post a balanced journal entry. Raises ValueError if unbalanced,
		a line has both/neither debit+credit, an account is unknown, or
		(source, source_ref) was already posted (idempotent bridge)."""
		dt = _check_date(entry_date)
		clean: list[tuple[str, float, float, str]] = []
		total_debit = total_credit = 0.0
		for ln in lines or []:
			code = str(ln.get('account') or ln.get('account_code') or '').strip()
			if not code:
				raise ValueError('every journal line needs an account')
			debit, credit = _amt(ln.get('debit')), _amt(ln.get('credit'))
			if debit < 0 or credit < 0:
				raise ValueError('debit/credit must be >= 0')
			if (debit > 0) == (credit > 0):
				raise ValueError(f'line for {code} must have exactly one of debit/credit > 0')
			if self.get_account(code) is None:
				raise ValueError(f'unknown account: {code}')
			total_debit, total_credit = total_debit + debit, total_credit + credit
			clean.append((code, debit, credit, str(ln.get('memo') or '')[:200]))
		if len(clean) < 2:
			raise ValueError('a journal entry needs at least two lines')
		if abs(total_debit - total_credit) > _TOL:
			raise ValueError(f'unbalanced entry: debits {total_debit:.2f} != credits {total_credit:.2f}')
		eid = uuid.uuid4().hex[:12]
		if self._pg:
			import psycopg

			with _LOCK, self._pg_connect() as conn, conn.cursor() as cur:
				if source_ref:
					cur.execute(
						'SELECT id FROM journal_entries WHERE source = %s AND source_ref = %s',
						(str(source), str(source_ref)))
					if cur.fetchone():
						raise ValueError(f'already posted: {source}:{source_ref}')
				try:
					cur.execute(
						'INSERT INTO journal_entries (id, entry_date, memo, currency, source, source_ref, created_at) '
						'VALUES (%s, %s, %s, %s, %s, %s, %s)',
						(eid, dt, str(memo or '')[:500], str(currency or '')[:20],
						 str(source or 'manual')[:80], str(source_ref or '')[:200], time.time()))
				except psycopg.errors.UniqueViolation as exc:
					raise ValueError(f'already posted: {source}:{source_ref}') from exc
				cur.executemany(
					'INSERT INTO journal_lines (id, entry_id, account_code, debit, credit, memo) '
					'VALUES (%s, %s, %s, %s, %s, %s)',
					[(uuid.uuid4().hex[:12], eid, c, d, cr, m) for c, d, cr, m in clean])
				conn.commit()
			row = self.get_entry(eid)
			assert row is not None
			return row
		with _LOCK, self._connect() as conn:
			if source_ref:
				dup = conn.execute(
					'SELECT id FROM journal_entries WHERE source = ? AND source_ref = ?',
					(str(source), str(source_ref))).fetchone()
				if dup:
					raise ValueError(f'already posted: {source}:{source_ref}')
			try:
				conn.execute(
					'INSERT INTO journal_entries (id, entry_date, memo, currency, source, source_ref, created_at) '
					'VALUES (?, ?, ?, ?, ?, ?, ?)',
					(eid, dt, str(memo or '')[:500], str(currency or '')[:20],
					 str(source or 'manual')[:80], str(source_ref or '')[:200], time.time()))
			except sqlite3.IntegrityError as exc:
				raise ValueError(f'already posted: {source}:{source_ref}') from exc
			conn.executemany(
				'INSERT INTO journal_lines (id, entry_id, account_code, debit, credit, memo) '
				'VALUES (?, ?, ?, ?, ?, ?)',
				[(uuid.uuid4().hex[:12], eid, c, d, cr, m) for c, d, cr, m in clean])
		row = self.get_entry(eid)
		assert row is not None
		return row

	def get_entry(self, entry_id: str) -> dict | None:
		out = self._query_one(
			'SELECT * FROM journal_entries WHERE id = ?', 'SELECT * FROM journal_entries WHERE id = %s',
			(str(entry_id),))
		if out is None:
			return None
		lines = self._query(
			'SELECT * FROM journal_lines WHERE entry_id = ? ORDER BY rowid',
			'SELECT * FROM journal_lines WHERE entry_id = %s ORDER BY seq',
			(str(entry_id),))
		for ln in lines:
			ln.pop('seq', None)
		out['lines'] = lines
		return out

	def list_entries(self, limit: int = 100, month: str = '') -> list[dict]:
		ph = '%s' if self._pg else '?'
		sql = 'SELECT * FROM journal_entries WHERE 1=1'
		params: list = []
		if month:
			sql += f' AND substr(entry_date, 1, 7) = {ph}'
			params.append(str(month)[:7])
		sql += f' ORDER BY entry_date DESC, created_at DESC LIMIT {ph}'
		params.append(int(limit))
		rows = self._query(sql, sql, params)
		for r in rows:
			lines = self._query(
				'SELECT * FROM journal_lines WHERE entry_id = ? ORDER BY rowid',
				'SELECT * FROM journal_lines WHERE entry_id = %s ORDER BY seq',
				(r['id'],))
			for ln in lines:
				ln.pop('seq', None)
			r['lines'] = lines
		return rows

	def entry_exists(self, source: str, source_ref: str) -> bool:
		return self._query_one(
			'SELECT 1 AS one FROM journal_entries WHERE source = ? AND source_ref = ?',
			'SELECT 1 AS one FROM journal_entries WHERE source = %s AND source_ref = %s',
			(str(source), str(source_ref))) is not None

	# -- balances & statements ---------------------------------------------

	def _raw_balances(self, start: str = '', end: str = '') -> dict[str, tuple[float, float]]:
		"""account_code -> (total_debit, total_credit) within [start, end]."""
		ph = '%s' if self._pg else '?'
		sql = ('SELECT l.account_code AS code, COALESCE(SUM(l.debit), 0) AS d, '
			   'COALESCE(SUM(l.credit), 0) AS c FROM journal_lines l '
			   'JOIN journal_entries e ON e.id = l.entry_id WHERE 1=1')
		params: list = []
		if start:
			sql += f' AND e.entry_date >= {ph}'
			params.append(str(start)[:10])
		if end:
			sql += f' AND e.entry_date <= {ph}'
			params.append(str(end)[:10])
		sql += ' GROUP BY l.account_code'
		return {str(r['code']): (float(r['d']), float(r['c']))
				for r in self._query(sql, sql, params)}

	@staticmethod
	def _normal_balance(account_type: str, debit: float, credit: float) -> float:
		return round(debit - credit, 2) if account_type in _DEBIT_NORMAL else round(credit - debit, 2)

	def account_balances(self, as_of: str = '') -> list[dict]:
		end = str(as_of)[:10] if as_of else ''
		raw = self._raw_balances(end=end)
		out: list[dict] = []
		for acc in self.list_accounts():
			debit, credit = raw.get(acc['code'], (0.0, 0.0))
			out.append({**acc, 'total_debit': round(debit, 2), 'total_credit': round(credit, 2),
						'balance': self._normal_balance(acc['type'], debit, credit)})
		return out

	def trial_balance(self, as_of: str = '') -> dict:
		rows: list[dict] = []
		total_d = total_c = 0.0
		for bal in self.account_balances(as_of=as_of):
			# Trial balance shows the raw debit/credit side of each account.
			diff = round(bal['total_debit'] - bal['total_credit'], 2)
			if abs(diff) <= _TOL:
				continue
			debit_bal, credit_bal = (diff, 0.0) if diff > 0 else (0.0, -diff)
			total_d, total_c = total_d + debit_bal, total_c + credit_bal
			rows.append({'code': bal['code'], 'name': bal['name'], 'type': bal['type'],
						 'debit_balance': debit_bal, 'credit_balance': credit_bal})
		return {'as_of': str(as_of)[:10] if as_of else _today(), 'rows': rows,
				'total_debits': round(total_d, 2), 'total_credits': round(total_c, 2),
				'balanced': abs(total_d - total_c) <= _TOL}

	def income_statement(self, start: str = '', end: str = '', month: str = '') -> dict:
		if month:
			m = str(month)[:7]
			start = f'{m}-01'
			y, mo = int(m[:4]), int(m[5:7])
			import calendar as _cal

			end = f'{y:04d}-{mo:02d}-{_cal.monthrange(y, mo)[1]:02d}'
		raw = self._raw_balances(start=str(start or '')[:10], end=str(end or '')[:10])
		income_rows, expense_rows = [], []
		for acc in self.list_accounts():
			debit, credit = raw.get(acc['code'], (0.0, 0.0))
			bal = self._normal_balance(acc['type'], debit, credit)
			if acc['type'] == 'income' and abs(bal) > _TOL:
				income_rows.append({**acc, 'amount': bal})
			elif acc['type'] == 'expense' and abs(bal) > _TOL:
				expense_rows.append({**acc, 'amount': bal})
		revenue = round(sum(r['amount'] for r in income_rows), 2)
		expenses = round(sum(r['amount'] for r in expense_rows), 2)
		return {'start': str(start or '')[:10], 'end': str(end or _today())[:10],
				'income': income_rows, 'revenue': revenue, 'expenses': expense_rows,
				'total_expenses': expenses, 'net_income': round(revenue - expenses, 2)}

	def balance_sheet(self, as_of: str = '') -> dict:
		end = str(as_of)[:10] if as_of else _today()
		raw = self._raw_balances(end=end)
		by_type: dict[str, list[dict]] = {t: [] for t in _ACCOUNT_TYPES}
		for acc in self.list_accounts():
			debit, credit = raw.get(acc['code'], (0.0, 0.0))
			bal = self._normal_balance(acc['type'], debit, credit)
			if abs(bal) > _TOL or acc['code'] in CASH_ACCOUNTS:
				by_type[acc['type']].append({**acc, 'amount': bal})
		# Current-period earnings roll into equity until formally closed.
		earnings = 0.0
		for acc in self.list_accounts():
			if acc['type'] in ('income', 'expense'):
				debit, credit = raw.get(acc['code'], (0.0, 0.0))
				earnings += self._normal_balance(acc['type'], debit, credit) \
					if acc['type'] == 'income' else -self._normal_balance(acc['type'], debit, credit)
		earnings = round(earnings, 2)
		assets = round(sum(r['amount'] for r in by_type['asset']), 2)
		liabilities = round(sum(r['amount'] for r in by_type['liability']), 2)
		equity_accounts = round(sum(r['amount'] for r in by_type['equity']), 2)
		equity_total = round(equity_accounts + earnings, 2)
		liab_equity = round(liabilities + equity_total, 2)
		return {'as_of': end, 'assets': by_type['asset'], 'total_assets': assets,
				'liabilities': by_type['liability'], 'total_liabilities': liabilities,
				'equity': by_type['equity'], 'equity_accounts_total': equity_accounts,
				'current_period_earnings': earnings, 'total_equity': equity_total,
				'total_liabilities_and_equity': liab_equity,
				'balanced': abs(assets - liab_equity) <= _TOL,
				'balance_difference': round(assets - liab_equity, 2),
				'net_worth': equity_total}

	def cashflow_statement(self, start: str = '', end: str = '') -> dict:
		"""Direct-method-ish cashflow over Cash/Bank accounts, classified
		by the type of the counterpart account in each entry."""
		start_s, end_s = str(start or '0000-01-01')[:10], str(end or _today())[:10]
		accounts = {a['code']: a for a in self.list_accounts()}
		flows = {'operating': 0.0, 'investing': 0.0, 'financing': 0.0}
		entries = self._query(
			'SELECT * FROM journal_entries WHERE entry_date >= ? AND entry_date <= ? ORDER BY entry_date',
			'SELECT * FROM journal_entries WHERE entry_date >= %s AND entry_date <= %s ORDER BY entry_date',
			(start_s, end_s))
		all_lines = self._query('SELECT * FROM journal_lines', 'SELECT * FROM journal_lines')
		lines_by_entry: dict[str, list[dict]] = {}
		for ln in all_lines:
			lines_by_entry.setdefault(str(ln['entry_id']), []).append(ln)
		for entry in entries:
			lines = lines_by_entry.get(str(entry['id']), [])
			for ln in lines:
				if ln['account_code'] not in CASH_ACCOUNTS:
					continue
				net = round(float(ln['debit']) - float(ln['credit']), 2)
				others = [o for o in lines if o['account_code'] not in CASH_ACCOUNTS]
				other_type = accounts.get(str(others[0]['account_code']), {}).get('type', '') if others else ''
				if other_type in ('income', 'expense'):
					flows['operating'] += net
				elif other_type == 'equity' or (other_type == 'liability' and net > 0):
					flows['financing'] += net
				elif other_type == 'asset':
					flows['investing'] += net
				elif other_type == 'liability':
					flows['financing'] += net
				else:
					flows['operating'] += net
		opening = round(sum(b['balance'] for b in self.account_balances()
							if b['code'] in CASH_ACCOUNTS), 2)  # all-time; adjusted below if start given
		if start_s > '0000-01-01':
			before = self._raw_balances(end=_day_before(start_s))
			opening = round(sum((before.get(c, (0.0, 0.0))[0] - before.get(c, (0.0, 0.0))[1])
								for c in CASH_ACCOUNTS), 2)
		closing = round(opening + sum(flows.values()), 2)
		return {'start': start_s if start_s > '0000-01-01' else '', 'end': end_s,
				'operating': round(flows['operating'], 2), 'investing': round(flows['investing'], 2),
				'financing': round(flows['financing'], 2),
				'net_change': round(sum(flows.values()), 2),
				'opening_cash': opening, 'closing_cash': closing}

	# -- finance_ledger bridge ----------------------------------------------

	def _post_ledger_pg(self, transactions: list[dict]) -> dict:
		"""PG bridge: validate everything first, then insert all entries
		in ONE transaction — the bridge is atomic (all-or-nothing),
		which the two-file SQLite layout could never promise."""
		planned: list[tuple] = []
		skipped = 0
		errors: list[str] = []
		with self._pg_connect() as conn, conn.cursor() as cur:
			cur.execute(
				"SELECT source_ref FROM journal_entries WHERE source = 'finance_ledger'")
			existing = {str(r[0]) for r in cur.fetchall()}
		for tx in transactions or []:
			amount = _amt(tx.get('amount'))
			if amount == 0:
				skipped += 1
				continue
			ref = f"finance_ledger:{tx.get('id') or ''}"
			if not str(tx.get('id') or '') or ref in existing:
				skipped += 1
				continue
			category = str(tx.get('category') or '').lower()
			memo = str(tx.get('description') or 'finance ledger transaction')[:500]
			if amount > 0:
				code = _INCOME_BY_CATEGORY.get(category, '4110')
				lines = [(BANK_ACCOUNT, amount, 0.0), (code, 0.0, amount)]
			else:
				code = _EXPENSE_BY_CATEGORY.get(category, '5090')
				lines = [(code, abs(amount), 0.0), (BANK_ACCOUNT, 0.0, abs(amount))]
			try:
				dt = _check_date(str(tx.get('tx_date') or '')[:10] or _today())
			except ValueError as exc:
				errors.append(str(exc)[:160])
				continue
			planned.append((uuid.uuid4().hex[:12], dt, memo,
							str(tx.get('currency') or '')[:20], ref, lines))
		if errors:
			return {'posted': 0, 'skipped': skipped, 'errors': errors[:5]}
		with _LOCK, self._pg_connect() as conn, conn.cursor() as cur:
			for eid, dt, memo, currency, ref, lines in planned:
				cur.execute(
					'INSERT INTO journal_entries (id, entry_date, memo, currency, source, source_ref, created_at) '
					'VALUES (%s, %s, %s, %s, %s, %s, %s)',
					(eid, dt, memo, currency, 'finance_ledger', ref, time.time()))
				cur.executemany(
					'INSERT INTO journal_lines (id, entry_id, account_code, debit, credit, memo) '
					'VALUES (%s, %s, %s, %s, %s, %s)',
					[(uuid.uuid4().hex[:12], eid, c, d, cr, '') for c, d, cr in lines])
			conn.commit()
		return {'posted': len(planned), 'skipped': skipped, 'errors': []}

	def post_ledger_transactions(self, transactions: list[dict]) -> dict:
		"""Post finance_ledger transactions into the journal, idempotently.

		income  (amount > 0): Dr Bank / Cr income account (by category)
		expense (amount < 0): Dr expense account (by category) / Cr Bank
		Zero-amount rows are skipped. Already-posted refs are skipped.
		"""
		self.seed_chart()
		if self._pg:
			return self._post_ledger_pg(transactions)
		posted = skipped = 0
		errors: list[str] = []
		for tx in transactions or []:
			amount = _amt(tx.get('amount'))
			if amount == 0:
				skipped += 1
				continue
			ref = f"finance_ledger:{tx.get('id') or ''}"
			if not str(tx.get('id') or ''):
				skipped += 1
				continue
			if self.entry_exists('finance_ledger', ref):
				skipped += 1
				continue
			category = str(tx.get('category') or '').lower()
			memo = str(tx.get('description') or 'finance ledger transaction')[:500]
			if amount > 0:
				income_code = _INCOME_BY_CATEGORY.get(category, '4110')
				lines = [{'account': BANK_ACCOUNT, 'debit': amount},
						 {'account': income_code, 'credit': amount}]
			else:
				expense_code = _EXPENSE_BY_CATEGORY.get(category, '5090')
				lines = [{'account': expense_code, 'debit': abs(amount)},
						 {'account': BANK_ACCOUNT, 'credit': abs(amount)}]
			try:
				self.post_entry(str(tx.get('tx_date') or '')[:10] or _today(), memo, lines,
								currency=str(tx.get('currency') or ''),
								source='finance_ledger', source_ref=ref)
				posted += 1
			except ValueError as exc:
				errors.append(str(exc)[:160])
		return {'posted': posted, 'skipped': skipped, 'errors': errors[:5]}

	def stats(self) -> dict:
		def _count(sql):
			row = self._query_one(sql, sql)
			return int(row['n']) if row else 0

		return {'accounts': _count('SELECT COUNT(*) AS n FROM accounts'),
				'entries': _count('SELECT COUNT(*) AS n FROM journal_entries'),
				'lines': _count('SELECT COUNT(*) AS n FROM journal_lines')}


def _day_before(iso: str) -> str:
	d = date.fromisoformat(str(iso)[:10])
	from datetime import timedelta

	return (d - timedelta(days=1)).isoformat()
