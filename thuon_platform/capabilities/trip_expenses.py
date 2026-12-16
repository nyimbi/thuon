# capabilities/trip_expenses.py
"""Trip expenses: shared trip costs split by traveller, settled."""

from core.capability_support import clamp, require_text
from core.trip_expenses import TripExpensesStore


class TripExpensesCap:
	def __init__(self, store: TripExpensesStore | None = None):
		self._store = store or TripExpensesStore()

	def add_expense(self, trip: str = '', amount: str = '', paid_by: str = '',
					title: str = '', currency: str = 'KES',
					split_among: str = '', date: str = '', category: str = '',
					receipt_id: str = '') -> dict:
		require_text(trip=trip, paid_by=paid_by)
		if not str(amount or '').strip():
			return {'status': 'error', 'error': 'amount is required'}
		try:
			row = self._store.add_expense(
				trip, amount, paid_by, title=title, currency=currency,
				split_among=split_among, expense_date=date, category=category,
				receipt_id=receipt_id)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'expense': row}

	def list_expenses(self, trip: str = '', limit: str = '200') -> dict:
		items = self._store.expenses(
			trip, limit=int(clamp(limit, 1, 10000, default=200)))
		return {'status': 'success', 'count': len(items), 'expenses': items}

	def list_trips(self) -> dict:
		items = self._store.trips()
		return {'status': 'success', 'count': len(items), 'trips': items}

	def summary(self, trip: str = '') -> dict:
		require_text(trip=trip)
		return {'status': 'success', **self._store.summary(str(trip))}


CAPABILITIES: dict[str, dict] = {
	'trip_expenses': {
		'description': 'Trip expenses: record who paid what on a trip, split by traveller (optionally linked to receipt_vault receipts), with per-currency totals and greedy settlement transfers.',
		'method': 'list_trips',
		'params': [],
		'deps': [],
		'module': 'capabilities.trip_expenses',
		'class': 'TripExpensesCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_expense': 'write'},
	},
}
