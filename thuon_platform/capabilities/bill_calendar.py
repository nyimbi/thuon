# capabilities/bill_calendar.py
"""Bill calendar: recurring bills with payment ledger and due radar.

Distinct from generic deadlines: amounts, recurrence anchoring,
autopay flags and cash-window totals (known amounts only).
"""

from core.capability_support import clamp, require_text
from core.bill_calendar import BillCalendarStore, parse_bill_email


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

	def ingest_email(self, email_text: str = '', name: str = '',
					 category: str = '', recurrence: str = 'monthly',
					 autopay: str = 'false') -> dict:
		"""Harvest a bill from an email (.eml text or pasted message).

		Parses From/Subject headers, the largest currency amount,
		and the due date anchored near due-markers in the body.
		No due date found → structured error (never guessed).
		Duplicate bill names return the existing row flagged.
		"""
		require_text(email_text=email_text)
		parsed = parse_bill_email(str(email_text))
		if parsed['due_date'] is None:
			return {'status': 'error',
					'error': 'no due date found in email; pass add_bill with next_due'}
		bill_name = str(name or parsed['subject'] or parsed['name_hint']).strip()
		if not bill_name:
			return {'status': 'error',
					'error': 'no bill name (subject/From empty); pass name='}
		existing = next(
			(b for b in self._store.bills()
			 if str(b.get('name') or '').lower() == bill_name.lower()), None)
		if existing is not None:
			return {'status': 'success', 'bill': existing, 'duplicate': True,
					'extracted_amount': parsed['amount'] is not None}
		try:
			row = self._store.add_bill(
				bill_name, amount=parsed['amount'],
				currency=parsed['currency'] or 'KES', category=category,
				recurrence=recurrence,
				autopay=str(autopay or '').strip().lower() in ('true', '1', 'yes'),
				next_due=parsed['due_date'].isoformat(),
				notes=f"from email: {parsed['sender']}"[:1000])
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'bill': row, 'duplicate': False,
				'extracted_amount': parsed['amount'] is not None,
				'email_subject': parsed['subject'],
				'email_sender': parsed['sender']}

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

	def sync_reminders(self, days: str = '7') -> dict:
		"""Create deadline reminders for bills due within `days`."""
		try:
			out = self._store.sync_reminder_deadlines(
				days=int(clamp(days, 0, 3650, default=7)))
		except Exception as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', **out}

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
		'method_effects': {'add_bill': 'write', 'mark_paid': 'write',
						   'ingest_email': 'write', 'sync_reminders': 'write'},
	},
}
