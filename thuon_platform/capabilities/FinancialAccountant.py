# capabilities/FinancialAccountant.py

import datetime as _dt
import hashlib
import json
import re
from decimal import Decimal, ROUND_HALF_UP

from core.ai_engine import AIModel
from core.capability_support import (
	CapabilityInputError,
	persist_record,
	require_date,
	require_list,
	require_text,
	structured_call,
)
from core.data_handler import DatabaseHandler

_CENT = Decimal('0.01')
_INVOICE_STATUSES = ('draft', 'sent', 'paid', 'void')
_STATUS_TRANSITIONS = {
	'draft': ['sent', 'void'],
	'sent': ['paid', 'void'],
	'paid': [],
	'void': [],
}


def _money(value) -> Decimal:
	try:
		return Decimal(str(value))
	except Exception:
		return Decimal('0')


def _round(value: Decimal) -> Decimal:
	return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def _invoice_number(customer_id: str, invoice_date: str, items: list) -> str:
	digest = hashlib.sha1(
		json.dumps(
			{'customer': customer_id, 'date': invoice_date, 'items': items},
			sort_keys=True, default=str,
		).encode()
	).hexdigest()[:6].upper()
	return f'INV-{invoice_date.replace("-", "")}-{digest}'


def _tax_lines(lines: list[dict]) -> list[dict]:
	"""Group tax by rate so each rate gets its own accounting line."""
	buckets: dict[float, dict] = {}
	for line in lines:
		rate = float(line['tax_rate'])
		bucket = buckets.setdefault(rate, {'rate': rate, 'taxable_base': 0.0, 'tax_amount': 0.0})
		bucket['taxable_base'] = round(bucket['taxable_base'] + line['line_total'], 2)
		bucket['tax_amount'] = round(bucket['tax_amount'] + line['tax_amount'], 2)
	return [buckets[r] for r in sorted(buckets)]


def _journal_lines(total: Decimal, subtotal: Decimal, tax_total: Decimal, discount: Decimal) -> list[dict]:
	"""Balanced double-entry postings for one invoice (debits == credits)."""
	lines = [
		{'account': '1200 Accounts Receivable', 'debit': float(total), 'credit': 0.0},
		{'account': '4000 Revenue', 'debit': 0.0, 'credit': float(subtotal)},
		{'account': '2200 Tax Payable', 'debit': 0.0, 'credit': float(tax_total)},
	]
	if discount > 0:
		lines.append({'account': '4900 Discounts', 'debit': float(discount), 'credit': 0.0})
	debits = round(sum(line['debit'] for line in lines), 2)
	credits = round(sum(line['credit'] for line in lines), 2)
	assert debits == credits, f'journal does not balance: {debits} != {credits}'
	return lines


def _terms_days(terms: str) -> int | None:
	match = re.search(r'net\s*(\d+)', str(terms), re.I)
	return int(match.group(1)) if match else None


class FinancialAccountant:
	def __init__(self, ai_engine: AIModel, data_handler: DatabaseHandler | None = None):
		self.ai_engine = ai_engine
		self.data_handler = data_handler

	def create_invoice(self, customer_id: str, invoice_items: list, invoice_date: str, due_date: str) -> dict:
		require_text(customer_id=customer_id)
		require_list('invoice_items', invoice_items)
		issued = require_date('invoice_date', invoice_date)
		due = require_date('due_date', due_date)
		if due < issued:
			raise CapabilityInputError('due_date must be on or after invoice_date')

		for i, item in enumerate(invoice_items):
			if not isinstance(item, dict):
				raise CapabilityInputError(f'invoice_items[{i}] must be an object')
			try:
				qty = float(item.get('quantity', 0))
				price = float(item.get('unit_price', 0))
			except (TypeError, ValueError):
				raise CapabilityInputError(
					f'invoice_items[{i}] has a non-numeric quantity or unit_price'
				) from None
			if qty <= 0 or price < 0:
				raise CapabilityInputError(
					f'invoice_items[{i}] needs quantity > 0 and unit_price >= 0'
				)

		prompt = (
			f'You are a financial accountant writing the descriptive parts of an invoice.\n\n'
			f'Customer ID: {customer_id}\nInvoice Date: {invoice_date}\nDue Date: {due_date}\n'
			f'Items:\n{json.dumps(invoice_items, indent=2)[:4000]}\n\n'
			f'The totals are computed by the system from the items; do NOT calculate money.\n'
			f'Return ONLY a JSON object with: payment_terms, payment_methods_accepted (list), '
			f'late_payment_penalty_percent, currency, discount_amount, amount_paid, accounting_codes (list with code, description), '
			f'notes, invoice_status (draft|sent|paid), and line_items (list with description only, '
			f'in the same order as the input items).'
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=[],
			optional_keys=['payment_terms', 'line_items', 'accounting_codes', 'notes', 'discount_amount'],
		)
		ok = result.get('status') == 'success'
		model_lines = result.get('line_items') if ok else None

		# The model writes prose; it never decides the money.
		lines: list[dict] = []
		subtotal = Decimal('0')
		tax_total = Decimal('0')
		for i, item in enumerate(invoice_items):
			qty = Decimal(str(item.get('quantity')))
			price = Decimal(str(item.get('unit_price')))
			rate = Decimal(str(item.get('tax_rate', 0) or 0))
			line_total = _round(qty * price)
			tax = _round(line_total * rate)
			desc = str(item.get('description') or '')
			if isinstance(model_lines, list) and i < len(model_lines) and isinstance(model_lines[i], dict):
				desc = str(model_lines[i].get('description') or desc)
			lines.append({
				'description': desc or f'Item {i + 1}',
				'quantity': float(qty),
				'unit_price': float(price),
				'tax_rate': float(rate),
				'line_total': float(line_total),
				'tax_amount': float(tax),
			})
			subtotal += line_total
			tax_total += tax

		gross = subtotal + tax_total
		discount = _round(max(Decimal('0'), min(_money(result.get('discount_amount')), gross)))
		total = _round(gross - discount)
		subtotal = _round(subtotal)
		tax_total = _round(tax_total)

		number = _invoice_number(customer_id, invoice_date, invoice_items)
		warnings = list(result.get('warnings') or [])

		invoice_status = str(result.get('invoice_status') or 'draft').strip().lower()
		if invoice_status not in _INVOICE_STATUSES:
			warnings.append(f'unknown invoice_status {invoice_status!r} replaced with draft')
			invoice_status = 'draft'

		paid = min(total, max(Decimal('0'), _money(result.get('amount_paid'))))
		balance = _round(total - paid)
		payment_status = 'paid' if balance == 0 else ('partial' if paid > 0 else 'unpaid')

		invoice: dict = {
			'invoice_number': number,
			'customer_id': customer_id,
			'invoice_date': invoice_date,
			'due_date': due_date,
			'line_items': lines,
			'subtotal': float(subtotal),
			'tax_amount': float(tax_total),
			'tax_lines': _tax_lines(lines),
			'discount_amount': float(discount),
			'total_amount': float(total),
			'currency': str(result.get('currency') or 'USD'),
			'payment_terms': result.get('payment_terms') or 'Net 30',
			'payment_methods_accepted': result.get('payment_methods_accepted') or [],
			'amount_paid': float(paid),
			'balance_due': float(balance),
			'payment_status': payment_status,
			'late_payment_penalty_percent': result.get('late_payment_penalty_percent') or 0,
			'accounting_codes': result.get('accounting_codes') or [],
			'notes': result.get('notes') or '',
			'invoice_status': invoice_status,
			'allowed_transitions': _STATUS_TRANSITIONS[invoice_status],
			'journal_entry': {
				'journal_id': f'JE-{number}',
				'lines': _journal_lines(total, subtotal, tax_total, discount),
				'balanced': True,
			},
			'status': 'success',
			'warnings': warnings,
		}

		term_days = _terms_days(invoice['payment_terms'])
		if term_days is not None:
			expected = issued + _dt.timedelta(days=term_days)
			if due != expected:
				invoice['warnings'].append(
					f'due_date {due_date} does not match {invoice["payment_terms"]} '
					f'(expected {expected.isoformat()})'
				)
		if not ok:
			invoice['raw_response'] = result.get('raw_response', '')

		codes = invoice['accounting_codes']
		if isinstance(codes, list) and codes:
			code_total = sum(
				_money(c.get('amount')) for c in codes if isinstance(c, dict)
			)
			if _round(code_total) != total:
				invoice['warnings'].append(
					f'accounting codes sum to {_round(code_total)}, invoice total is {total}'
				)

		invoice['persistence'] = persist_record(
			self.data_handler, 'invoices',
			{
				'customer_id': customer_id,
				'invoice_number': invoice['invoice_number'],
				'invoice_date': invoice_date,
				'due_date': due_date,
				'total_amount': invoice['total_amount'],
				'status': invoice['invoice_status'],
			},
			context='financial_accountant',
		)
		return invoice


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'financial_accountant': {'description': 'Creates detailed invoices with line items, taxes, and accounting codes.',
	 'method': 'create_invoice',
	 'params': [{'name': 'customer_id', 'type': 'str', 'required': True},
	            {'name': 'invoice_items', 'type': 'list', 'required': True},
	            {'name': 'invoice_date', 'type': 'str', 'required': True},
	            {'name': 'due_date', 'type': 'str', 'required': True}],
	 'deps': ['ai_engine', 'db_handler'],
	 'module': 'capabilities.FinancialAccountant',
	 'class': 'FinancialAccountant',
	 'category': 'analytics',
	 'builder': False,
	 'effects': 'write'},
}
