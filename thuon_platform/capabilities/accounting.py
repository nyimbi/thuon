# capabilities/accounting.py
"""Comprehensive accounting capability over core/accounting.py.

position() answers "what is my current financial position?" in one
call: cash (finance ledger balance, optionally bridged into the
journal first), balance sheet (assets/liabilities/equity/net worth),
income statement, cashflow, debts, goals and forecast. Every journal
entry must balance at post time; the finance-ledger bridge is
idempotent, so position() can safely sync on every call.
"""

import json
import time

from core.accounting import AccountingStore
from core.capability_support import clamp, require_text


def _truthy(value: object) -> bool:
	return str(value or '').strip().lower() in ('1', 'true', 'yes', 'on')


class AccountingCap:
	def __init__(self, store: AccountingStore | None = None, ledger_store=None):
		self._store = store or AccountingStore()
		self._ledger_store = ledger_store

	def _ledger(self):
		if self._ledger_store is not None:
			return self._ledger_store
		from core.finance_ledger import FinanceLedgerStore

		return FinanceLedgerStore()

	def _sync_ledger(self, limit: int = 1000) -> dict:
		txs = self._ledger().list_transactions(limit=limit)
		return self._store.post_ledger_transactions(txs)

	# -- headline -----------------------------------------------------------

	def position(self, month: str = '', sync_ledger: str = 'true', as_of: str = '') -> dict:
		"""Current financial position: ledger cash + debts/goals/forecast
		plus accounting balance sheet, income statement and cashflow."""
		m = str(month or time.strftime('%Y-%m'))[:7]
		ledger = self._ledger()
		sync = self._sync_ledger() if _truthy(sync_ledger) else {'posted': 0, 'skipped': 0, 'errors': []}
		balance_sheet = self._store.balance_sheet(as_of=as_of)
		income = self._store.income_statement(month=m)
		totals = ledger.month_totals(m)
		debts = ledger.debts()
		debt_total = round(sum(float(d['balance']) for d in debts), 2)
		cash_balance = ledger.balance()
		return {
			'status': 'success',
			'as_of': str(as_of or time.strftime('%Y-%m-%d'))[:10],
			'month': m,
			'ledger_sync': sync,
			'cash_balance': cash_balance,
			'month_totals': totals,
			'debt_total': debt_total,
			'debts': debts,
			'goals': ledger.goals(),
			'forecast': ledger.forecast(months=3),
			'balance_sheet': {
				'total_assets': balance_sheet['total_assets'],
				'total_liabilities': balance_sheet['total_liabilities'],
				'total_equity': balance_sheet['total_equity'],
				'current_period_earnings': balance_sheet['current_period_earnings'],
				'net_worth': balance_sheet['net_worth'],
				'balanced': balance_sheet['balanced'],
				'assets': balance_sheet['assets'],
				'liabilities': balance_sheet['liabilities'],
				'equity': balance_sheet['equity'],
			},
			'income_statement': income,
			'cashflow': self._store.cashflow_statement(
				start=f'{m}-01', end=str(as_of or time.strftime('%Y-%m-%d'))[:10]),
			'trial_balance_balanced': self._store.trial_balance(as_of=as_of)['balanced'],
			'accounting_stats': self._store.stats(),
		}

	# -- chart & journal ------------------------------------------------------

	def seed_chart(self) -> dict:
		out = self._store.seed_chart()
		return {'status': 'success', **out}

	def add_account(self, code: str = '', name: str = '', type: str = '', currency: str = '') -> dict:
		require_text(code=code, name=name, type=type)
		try:
			row = self._store.add_account(code, name, type, currency=currency)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'account': row}

	def post_entry(self, entry_date: str = '', memo: str = '', lines: str = '') -> dict:
		"""Post a balanced entry. lines = JSON list of
		{"account": "1010", "debit": "100"} / {"account": "4100", "credit": "100"}."""
		require_text(entry_date=entry_date, lines=lines)
		try:
			parsed = json.loads(lines)
		except (TypeError, ValueError) as exc:
			return {'status': 'error', 'error': f'lines must be a JSON list: {exc}'}
		if not isinstance(parsed, list):
			return {'status': 'error', 'error': 'lines must be a JSON list of {account, debit|credit}'}
		clean = []
		for ln in parsed:
			if not isinstance(ln, dict):
				return {'status': 'error', 'error': 'each line must be an object {account, debit|credit}'}
			clean.append({
				'account': str(ln.get('account') or ln.get('account_code') or ''),
				'debit': float(ln.get('debit') or 0) if str(ln.get('debit') or '').strip() else 0.0,
				'credit': float(ln.get('credit') or 0) if str(ln.get('credit') or '').strip() else 0.0,
				'memo': str(ln.get('memo') or ''),
			})
		try:
			row = self._store.post_entry(entry_date, memo, clean)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'entry': row}

	def post_ledger_transactions(self, limit: str = '1000') -> dict:
		lim = int(clamp(limit, 1, 100000, default=1000))
		out = self._sync_ledger(limit=lim)
		return {'status': 'success', **out}

	# -- statements -----------------------------------------------------------

	def trial_balance(self, as_of: str = '') -> dict:
		return {'status': 'success', **self._store.trial_balance(as_of=as_of)}

	def income_statement(self, month: str = '', start: str = '', end: str = '') -> dict:
		out = self._store.income_statement(start=start, end=end, month=month)
		return {'status': 'success', **out}

	def balance_sheet(self, as_of: str = '') -> dict:
		return {'status': 'success', **self._store.balance_sheet(as_of=as_of)}

	def cashflow_statement(self, start: str = '', end: str = '') -> dict:
		return {'status': 'success', **self._store.cashflow_statement(start=start, end=end)}

	def account_balances(self, as_of: str = '') -> dict:
		rows = self._store.account_balances(as_of=as_of)
		return {'status': 'success', 'count': len(rows), 'accounts': rows}


CAPABILITIES: dict[str, dict] = {
	'accounting': {
		'description': 'Comprehensive double-entry accounting: chart of accounts, balanced journal entries, trial balance, income statement, balance sheet and cashflow statement, bridged idempotently from the finance ledger. position() answers "what is my current financial position?" (cash, assets, liabilities, net worth, debts, goals, forecast).',
		'method': 'position',
		'params': [
			{'name': 'month', 'type': 'str', 'required': False, 'default': '',
			 'description': 'Month YYYY-MM for the income statement (default current)'},
			{'name': 'sync_ledger', 'type': 'str', 'required': False, 'default': 'true',
			 'description': 'true (default): bridge finance-ledger transactions into the journal first (idempotent)'},
			{'name': 'as_of', 'type': 'str', 'required': False, 'default': '',
			 'description': 'Balance-sheet date YYYY-MM-DD (default today)'},
		],
		'deps': [],
		'module': 'capabilities.accounting',
		'class': 'AccountingCap',
		'category': 'analytics',
		'builder': True,
		'effects': 'read',
		'method_effects': {'position': 'write', 'seed_chart': 'write', 'add_account': 'write',
						   'post_entry': 'write', 'post_ledger_transactions': 'write'},
	},
}
