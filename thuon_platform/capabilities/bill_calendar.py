# capabilities/bill_calendar.py
"""Bill calendar: recurring bills with payment ledger and due radar.

Distinct from generic deadlines: amounts, recurrence anchoring,
autopay flags and cash-window totals (known amounts only).
"""

from core.capability_support import clamp, require_text
from core.bill_calendar import BillCalendarStore


class BillCalendarCap:
	def __init__(self, store: BillCalendarStore | None = None):
		self._store = store or BillCalendarStore()

	def add_bill(self, name: str = '', amount: str = '', currency: str = 'KES',
				 category: str = '', day_of_month: str = '',
				 recurrence: str = 'monthly', autopay: str = 'false',
				 next_due: str = '', notes: str = '') -> dict:
		require_text(name=name)
		try:
			row = self._store.add_bill(
				name, amount=amount or None, currency=currency, category=category,
				day_of_month=day_of_month or None, recurrence=recurrence,
				autopay=str(autopay or '').strip().lower() in ('true', '1', 'yes'),
				next_due=next_due, notes=notes)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'bill': row}

	def list_bills(self) -> dict:
		items = self._store.bills()
		return {'status': 'success', 'count': len(items), 'bills': items}

	def mark_paid(self, name: str = '', date: str = '', amount: str = '',
				  method: str = '', notes: str = '') -> dict:
		require_text(name=name)
		try:
			row = self._store.mark_paid(name, paid_date=date,
										amount=amount or None, method=method,
										notes=notes)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'payment': row}

	def payment_history(self, name: str = '', limit: str = '50') -> dict:
		items = self._store.payments(
			name, limit=int(clamp(limit, 1, 10000, default=50)))
		return {'status': 'success', 'count': len(items), 'payments': items}

	def radar(self, days: str = '30') -> dict:
		out = self._store.radar(days=int(clamp(days, 0, 3650, default=30)))
		return {'status': 'success', **out}


CAPABILITIES: dict[str, dict] = {
	'bill_calendar': {
		'description': 'Bill calendar: recurring bills (rent, utilities, subscriptions) with amounts, autopay flags, anchored next-due dates, a payment ledger, and an overdue/due-soon radar with known-amount window totals.',
		'method': 'radar',
		'params': [{'name': 'days', 'type': 'str', 'required': False, 'default': '30'}],
		'deps': [],
		'module': 'capabilities.bill_calendar',
		'class': 'BillCalendarCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_bill': 'write', 'mark_paid': 'write'},
	},
}
