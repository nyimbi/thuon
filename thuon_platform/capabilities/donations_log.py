# capabilities/donations_log.py
"""Donations log: giving record with yearly tax-ready summaries."""

from core.capability_support import require_text
from core.donations_log import DonationsLogStore

_TRUTHY = ('true', '1', 'yes', 'y')


class DonationsLogCap:
	def __init__(self, store: DonationsLogStore | None = None):
		self._store = store or DonationsLogStore()

	def yearly_summary(self, year: str = '') -> dict:
		return {'status': 'success',
				**self._store.yearly_summary(year=str(year or ''))}

	def log_donation(self, recipient: str = '', amount: str = '',
					 currency: str = '', at_date: str = '', method: str = '',
					 category: str = 'charity', tax_deductible: str = 'false',
					 receipt_ref: str = '', notes: str = '') -> dict:
		require_text(recipient=recipient)
		try:
			value = float(amount)
		except (TypeError, ValueError):
			return {'status': 'error', 'error': 'amount must be a number'}
		try:
			row = self._store.log_donation(
				recipient, value, currency=currency, at_date=at_date,
				method=method, category=category,
				tax_deductible=str(tax_deductible or '').strip().lower()
				in _TRUTHY,
				receipt_ref=receipt_ref, notes=notes)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'donation': row}

	def list_donations(self, year: str = '', category: str = '') -> dict:
		rows = self._store.list_donations(year=str(year or ''),
										  category=str(category or ''))
		return {'status': 'success', 'count': len(rows), 'donations': rows}

	def delete_donation(self, donation_id: str = '') -> dict:
		require_text(donation_id=donation_id)
		if not self._store.delete_donation(donation_id):
			return {'status': 'error',
					'error': f'unknown donation_id: {donation_id}'}
		return {'status': 'success', 'deleted': donation_id}


CAPABILITIES: dict[str, dict] = {
	'donations_log': {
		'description': 'Donations and giving log: recipient, amount, currency, date, method, category and tax-deductible flag, with yearly summaries grouped by currency (totals, deductible totals, top recipients).',
		'method': 'yearly_summary',
		'params': [
			{'name': 'year', 'type': 'str', 'required': False, 'default': '',
			 'description': 'Year to summarise (default: current year)'},
		],
		'deps': [],
		'module': 'capabilities.donations_log',
		'class': 'DonationsLogCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'log_donation': 'write',
						   'delete_donation': 'irreversible'},
	},
}
