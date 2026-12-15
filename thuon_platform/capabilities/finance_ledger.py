# capabilities/finance_ledger.py
"""Finance ledger capability over core/finance_ledger.py.

Imports (CSV statements, M-Pesa SMS text), manual + natural-language
entry, receipt capture (OCR text or pasted receipt text), persisted
budgets with variance alerts, debt payoff projection, savings goals
and cashflow forecast. Design adapted from PersonalOS
domains/finance (import dedup, budgets/debt/goals) — clean-room.
Amounts signed: + income, - expense. Informational only.
"""

import csv
import hashlib
import io
import re
import time
from pathlib import Path

from core.capability_support import clamp, require_text
from core.finance_ledger import FinanceLedgerStore

_CATEGORY_KEYWORDS = {
	'groceries': ('grocer', 'supermarket', 'market', 'food', 'shoprite', 'carrefour', 'naivas'),
	'transport': ('fuel', 'petrol', 'uber', 'taxi', 'bus', 'matatu', 'transport'),
	'rent': ('rent', 'housing'),
	'dining': ('restaurant', 'cafe', 'coffee', 'eat'),
	'utilities': ('electric', 'water', 'internet', 'airtime', 'data', 'power'),
	'salary': ('salary', 'payroll', 'wages'),
	'health': ('pharmacy', 'hospital', 'clinic', 'doctor', 'medical'),
	'shopping': ('clothes', 'shoes', 'amazon', 'jumia'),
}
_INCOME_WORDS = ('received', 'earned', 'salary', 'paid me', 'got paid', 'income', 'refund')
_EXPENSE_WORDS = ('spent', 'paid', 'bought', 'purchase', 'sent', 'withdrew')


def _guess_category(text: str) -> str:
	low = str(text or '').lower()
	for cat, words in _CATEGORY_KEYWORDS.items():
		if any(w in low for w in words):
			return cat
	return 'uncategorized'


def _money(value: object) -> float:
	s = re.sub(r'[^0-9.\-]', '', str(value or ''))
	try:
		return round(float(s), 2)
	except ValueError:
		return 0.0


def _parse_signed(value: object) -> float:
	"""Statement amount parsing: parenthesised negatives, DR/CR suffixes
	and European decimal format (1.234,56) all keep their sign."""
	s = str(value or '').strip()
	neg = False
	if s.startswith('(') and s.endswith(')'):
		neg = True
		s = s[1:-1]
	low = s.lower()
	if low.endswith(' dr'):
		neg = True
		s = s[:-3]
	elif low.endswith(' cr'):
		s = s[:-3]
	if re.fullmatch(r'-?\d{1,3}(\.\d{3})+,\d+', s.strip()):
		s = s.replace('.', '').replace(',', '.')
	v = _money(s)
	return -abs(v) if neg else v


class FinanceLedgerCap:
	def __init__(self, store: FinanceLedgerStore | None = None):
		self._store = store or FinanceLedgerStore()

	def summary(self, month: str = '') -> dict:
		m = str(month or time.strftime('%Y-%m'))[:7]
		return {'status': 'success', 'month': m,
				'totals': self._store.month_totals(m),
				'balance': self._store.balance(),
				'budgets': self._store.budget_status(m),
				'goals': self._store.goals(),
				'debt_total': round(sum(float(d['balance']) for d in self._store.debts()), 2),
				'forecast': self._store.forecast(months=3)}

	# -- imports ------------------------------------------------------------

	def import_csv(self, csv_text: str = '', csv_path: str = '', source: str = 'csv-import') -> dict:
		"""Import a bank statement CSV (flexible headers: date, description,
		amount or debit/credit). Deduped by content hash."""
		raw = ''
		if str(csv_path or '').strip():
			p = Path(str(csv_path)).expanduser()
			if not p.is_file():
				return {'status': 'error', 'error': f'csv_path not found: {csv_path}'}
			raw = p.read_text(encoding='utf-8', errors='replace')
		elif str(csv_text or '').strip():
			raw = str(csv_text)
		else:
			require_text(csv_text=csv_text)
		reader = csv.DictReader(io.StringIO(raw))
		if not reader.fieldnames:
			return {'status': 'error', 'error': 'CSV has no header row'}
		def pick(row, *names):
			lower = {str(k).strip().lower(): v for k, v in row.items() if k}
			for n in names:
				if n in lower and str(lower[n] or '').strip():
					return str(lower[n])
			return ''

		rows: list[dict] = []
		for row in reader:
			dt = pick(row, 'date', 'value date', 'posted date', 'transaction date', 'txn date')
			desc = pick(row, 'description', 'narrative', 'memo', 'name', 'details', 'particulars')
			amt_raw = pick(row, 'amount', 'value')
			debit = pick(row, 'debit', 'withdrawal', 'money out', 'paid out')
			credit = pick(row, 'credit', 'deposit', 'money in', 'paid in')
			if amt_raw:
				amount = _parse_signed(amt_raw)
			elif debit or credit:
				# Debit columns may already be signed (many exports are):
				# take magnitude explicitly instead of negating twice.
				amount = abs(_parse_signed(credit)) - abs(_parse_signed(debit))
			else:
				continue
			# normalize dd/mm/yyyy or dd-mm-yyyy dates
			m = re.match(r'^(\d{1,2})[/\-](\d{1,2})[/\-](\d{4})$', dt.strip())
			if m:
				dt = f'{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}'
			rows.append({'date': dt, 'description': desc or 'transaction',
						 'amount': amount, 'category': _guess_category(desc)})
		if not rows:
			return {'status': 'error', 'error': 'no transaction rows parsed (check headers: date/description/amount)'}
		out = self._store.import_rows(rows, source=str(source or 'csv-import'))
		return {'status': 'success', **out}

	def import_mpesa(self, messages: str = '') -> dict:
		"""Import M-Pesa SMS text (one message per line) using the
		extract_to_table parser; deduped by transaction code."""
		require_text(messages=messages)
		from capabilities.extract_to_table import parse_mpesa_message

		rows: list[dict] = []
		for line in str(messages).splitlines():
			parsed = parse_mpesa_message(line)
			if not parsed:
				continue
			low_raw = str(parsed.get('raw_text') or '').lower()
			sign = 1 if (parsed['type'] in ('received', 'deposit')
						 or 'you have received' in low_raw or 'credited' in low_raw) else -1
			rows.append({
				'date': parsed.get('date') or time.strftime('%Y-%m-%d'),
				'description': (parsed.get('counterparty') or parsed['type']).strip() or parsed['type'],
				'amount': sign * abs(float(parsed.get('amount') or 0)),
				'category': _guess_category(parsed.get('raw_text') or ''),
				'currency': parsed.get('currency') or 'KES',
				'external_id': parsed.get('code') or '',
			})
		out = self._store.import_rows(rows, source='mpesa')
		return {'status': 'success', 'parsed': len(rows), **out}

	def capture_receipt(self, text: str = '', image_path: str = '') -> dict:
		"""Book a receipt: paste OCR/email text, or pass a receipt photo
		path (tesseract OCR when available). Expense = receipt total."""
		raw = str(text or '')
		if str(image_path or '').strip():
			from core.image_index import ocr_image

			raw = ocr_image(str(image_path))
			if not str(raw or '').strip():
				return {'status': 'error', 'error': 'no text could be OCRd from the image (tesseract installed?)'}
		if not raw.strip():
			require_text(text=text)
		found = [(m.start(), abs(_parse_signed(m.group(0))))
				 for m in re.finditer(r'\d{1,3}(?:,\d{3})+(?:\.\d{2})?|\d+\.\d{2}', raw)]
		found = [(pos, a) for pos, a in found if a > 0]
		if not found:
			return {'status': 'error', 'error': 'no amount found in receipt text'}
		# Prefer the first amount AFTER the word "total"; else the largest.
		total_at = raw.lower().find('total')
		after_total = [pa for pa in found if pa[0] >= total_at] if total_at >= 0 else []
		if after_total:
			total = min(after_total)[1]
		else:
			total = max(a for _, a in found)
		lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
		merchant = (lines[0] if lines else 'receipt')[:120]
		dm = re.search(r'(\d{4})-(\d{2})-(\d{2})', raw) or re.search(r'(\d{1,2})[/\-](\d{1,2})[/\-](\d{4})', raw)
		if dm and len(dm.group(0)) == 10 and dm.group(0)[4] == '-':
			tx_date = dm.group(0)
		elif dm:
			tx_date = f'{dm.group(3)}-{int(dm.group(2)):02d}-{int(dm.group(1)):02d}'
		else:
			tx_date = time.strftime('%Y-%m-%d')
		ext = 'rcpt-' + hashlib.sha1(raw.encode()).hexdigest()[:12]
		row, inserted = self._store.add_transaction(
			tx_date, f'Receipt: {merchant}', -total,
			category=_guess_category(raw), source='receipt', external_id=ext)
		return {'status': 'success', 'inserted': inserted, 'transaction': row}

	# -- entry --------------------------------------------------------------

	def add_transaction(self, date: str = '', description: str = '', amount: str = '',
						category: str = 'uncategorized') -> dict:
		require_text(date=date, description=description, amount=amount)
		try:
			row, inserted = self._store.add_transaction(
				date, description, _money(amount), category=category, source='manual')
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'inserted': inserted, 'transaction': row}

	def natural_entry(self, text: str = '') -> dict:
		"""Parse 'spent 2500 on groceries at Naivas' / 'received salary 90000'
		style sentences into a ledger entry."""
		require_text(text=text)
		raw = str(text)
		matches = list(re.finditer(r'\d{1,3}(?:,\d{3})+(?:\.\d{2})?|\d+(?:\.\d{2})?', raw))
		if not matches:
			return {'status': 'error', 'error': 'no amount found in text'}
		# Prefer a currency-adjacent amount; otherwise the LAST amount
		# ("bought 2 pizzas for 1500" — totals come last in sentences).
		chosen = None
		for m in matches:
			window = raw[max(0, m.start() - 8):m.start()].lower()
			if any(t in window for t in ('kes', 'ksh', '$', '€', '£', 'usd', 'eur', 'gbp')):
				chosen = m
				break
		if chosen is None:
			chosen = matches[-1]
		amount = abs(_money(chosen.group(0)))
		low = raw.lower()
		is_income = any(w in low for w in _INCOME_WORDS) and not any(
			w in low for w in ('spent', 'bought', 'paid for'))
		signed = amount if is_income else -amount
		category = _guess_category(raw)
		desc = re.sub(r'\d{1,3}(?:,\d{3})+(?:\.\d{2})?|\d+(?:\.\d{2})?', '', raw)
		desc = re.sub(r'\b(spent|paid|bought|received|earned|salary|got|me|on|for|at|kes|usd|eur|gbp|sh)\b',
					  ' ', desc, flags=re.I)
		desc = re.sub(r'\s+', ' ', desc).strip(' :-')[:200] or category
		row, inserted = self._store.add_transaction(
			time.strftime('%Y-%m-%d'), desc, signed, category=category, source='natural')
		return {'status': 'success', 'inserted': inserted, 'transaction': row}

	def list_transactions(self, month: str = '', category: str = '', limit: str = '200') -> dict:
		lim = int(clamp(limit, 1, 1000, default=200))
		rows = self._store.list_transactions(month=month, category=category, limit=lim)
		return {'status': 'success', 'count': len(rows), 'transactions': rows}

	# -- budgets / debts / goals -------------------------------------------

	def set_budget(self, category: str = '', limit_amount: str = '') -> dict:
		require_text(category=category, limit_amount=limit_amount)
		try:
			row = self._store.set_budget(category, _money(limit_amount))
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'budget': row}

	def budget_status(self, month: str = '') -> dict:
		out = self._store.budget_status(month or time.strftime('%Y-%m'))
		return {'status': 'success', **out}

	def add_debt(self, name: str = '', balance: str = '', apr_percent: str = '0',
				 min_payment: str = '0') -> dict:
		require_text(name=name, balance=balance)
		try:
			row = self._store.add_debt(name, _money(balance), apr_percent=_money(apr_percent),
									   min_payment=_money(min_payment))
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'debt': row}

	def debt_plan(self, extra_monthly: str = '0') -> dict:
		out = self._store.debt_plan(extra_monthly=_money(extra_monthly))
		return {'status': 'success', **out}

	def add_goal(self, name: str = '', target_amount: str = '', target_date: str = '') -> dict:
		require_text(name=name, target_amount=target_amount)
		try:
			row = self._store.add_goal(name, _money(target_amount), target_date=target_date)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'goal': row}

	def contribute_goal(self, id: str = '', amount: str = '') -> dict:
		require_text(id=id, amount=amount)
		try:
			row = self._store.contribute_goal(id, _money(amount))
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'goal': row}

	def forecast(self, months: str = '3') -> dict:
		out = self._store.forecast(months=int(clamp(months, 1, 24, default=3)))
		return {'status': 'success', **out}


CAPABILITIES: dict[str, dict] = {
	'finance_ledger': {
		'description': 'Persisted finance ledger: import CSV/M-Pesa statements (deduped), manual + natural-language entry, receipt capture, budgets with variance alerts, debt payoff projection, savings goals, cashflow forecast.',
		'method': 'summary',
		'params': [
			{'name': 'month', 'type': 'str', 'required': False, 'default': '',
			 'description': 'Month YYYY-MM (default current)'},
		],
		'deps': [],
		'module': 'capabilities.finance_ledger',
		'class': 'FinanceLedgerCap',
		'category': 'analytics',
		'builder': True,
		'effects': 'read',
		'method_effects': {'import_csv': 'write', 'import_mpesa': 'write', 'capture_receipt': 'write',
						   'add_transaction': 'write', 'natural_entry': 'write', 'set_budget': 'write',
						   'add_debt': 'write', 'add_goal': 'write', 'contribute_goal': 'write'},
	},
}
