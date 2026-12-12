# tests/ci/test_financial_accountant_sota.py
"""Invoice ledger invariants, tax breakdown, lifecycle and payment state."""

import json

from capabilities.FinancialAccountant import FinancialAccountant


class _FakeAI:
	def __init__(self, payload: dict):
		self.payload = json.dumps(payload)

	def generate_text(self, prompt: str, generation_parameters: dict | None = None) -> str:
		return self.payload


def _invoice(**overrides) -> dict:
	payload = {
		'line_items': [],
		'payment_terms': 'Net 30',
		'discount_amount': 0,
		'amount_paid': 0,
		'invoice_status': 'sent',
	}
	payload.update(overrides)
	return FinancialAccountant(_FakeAI(payload)).create_invoice(
		'cust-1',
		[
			{'description': 'Consulting', 'quantity': 2, 'unit_price': 100, 'tax_rate': 0.16},
			{'description': 'Hosting', 'quantity': 1, 'unit_price': 50},
		],
		'2026-12-12',
		'2027-01-11',
	)


class TestJournalEntry:
	def test_journal_balances_and_is_deterministic(self):
		inv = _invoice()
		journal = inv['journal_entry']
		assert journal['journal_id'] == f"JE-{inv['invoice_number']}"
		assert journal['balanced'] is True
		assert sum(line['debit'] for line in journal['lines']) == 282.0
		assert sum(line['credit'] for line in journal['lines']) == 282.0
		assert {line['account'] for line in journal['lines']} == {
			'1200 Accounts Receivable', '4000 Revenue', '2200 Tax Payable',
		}

	def test_discount_is_a_debit_and_still_balances(self):
		inv = _invoice(discount_amount=10)
		assert inv['total_amount'] == 272.0
		lines = inv['journal_entry']['lines']
		discount = next(line for line in lines if line['account'] == '4900 Discounts')
		assert discount == {'account': '4900 Discounts', 'debit': 10.0, 'credit': 0.0}
		assert sum(line['debit'] for line in lines) == sum(line['credit'] for line in lines)


class TestTaxBreakdown:
	def test_tax_grouped_by_rate(self):
		assert _invoice()['tax_lines'] == [
			{'rate': 0.0, 'taxable_base': 50.0, 'tax_amount': 0.0},
			{'rate': 0.16, 'taxable_base': 200.0, 'tax_amount': 32.0},
		]


class TestLifecycle:
	def test_status_whitelist_and_transitions(self):
		inv = _invoice(invoice_status='bogus')
		assert inv['invoice_status'] == 'draft'
		assert inv['allowed_transitions'] == ['sent', 'void']
		assert any('unknown invoice_status' in w for w in inv['warnings'])

	def test_paid_status_has_no_transitions(self):
		assert _invoice(invoice_status='paid')['allowed_transitions'] == []


class TestPaymentState:
	def test_amount_paid_is_clamped_to_total(self):
		inv = _invoice(amount_paid=500)
		assert inv['amount_paid'] == 282.0
		assert inv['balance_due'] == 0.0
		assert inv['payment_status'] == 'paid'

	def test_partial_payment(self):
		inv = _invoice(amount_paid=100)
		assert inv['balance_due'] == 182.0
		assert inv['payment_status'] == 'partial'

	def test_unpaid_by_default(self):
		assert _invoice()['payment_status'] == 'unpaid'


class TestPaymentTerms:
	def test_due_date_mismatch_warns(self):
		inv = FinancialAccountant(_FakeAI({'payment_terms': 'Net 30'})).create_invoice(
			'c', [{'quantity': 1, 'unit_price': 10}], '2026-12-12', '2026-12-20',
		)
		assert any('does not match Net 30' in w for w in inv['warnings'])

	def test_matching_due_date_does_not_warn(self):
		assert not any('does not match' in w for w in _invoice()['warnings'])
