# capabilities/contracts_register.py
"""Contracts register: terms, notice deadlines, expiry radar."""

from core.capability_support import clamp, require_text
from core.contracts_register import ContractsRegisterStore


class ContractsRegisterCap:
	def __init__(self, store: ContractsRegisterStore | None = None):
		self._store = store or ContractsRegisterStore()

	def radar(self, days: str = '90') -> dict:
		window = int(clamp(days, 0, 3660, default=90))
		return {'status': 'success', **self._store.radar(days=window)}

	def add_contract(self, name: str = '', counterparty: str = '',
					 kind: str = 'other', value_amount: str = '',
					 currency: str = '', start_date: str = '', end_date: str = '',
					 notice_days: str = '30', notes: str = '') -> dict:
		require_text(name=name)
		value = None
		if str(value_amount or '').strip():
			try:
				value = float(value_amount)
			except (TypeError, ValueError):
				return {'status': 'error',
						'error': 'value_amount must be a number'}
		try:
			notice = int(clamp(notice_days, 0, 3660, default=30))
		except (TypeError, ValueError):
			return {'status': 'error', 'error': 'notice_days must be a number'}
		try:
			row = self._store.add_contract(
				name, counterparty=counterparty, kind=kind,
				value_amount=value, currency=currency, start_date=start_date,
				end_date=end_date, notice_days=notice, notes=notes)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'contract': row}

	def list_contracts(self, status: str = '') -> dict:
		rows = self._store.list_contracts(status=str(status or ''))
		return {'status': 'success', 'count': len(rows), 'contracts': rows}

	def end_contract(self, contract_id: str = '', status: str = 'ended') -> dict:
		require_text(contract_id=contract_id)
		try:
			row = self._store.set_status(contract_id, status)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'contract': row}


CAPABILITIES: dict[str, dict] = {
	'contracts_register': {
		'description': 'Register of contracts you are party to: counterparty, value, term and notice period, with a radar for expired contracts, notice deadlines and upcoming expiries.',
		'method': 'radar',
		'params': [
			{'name': 'days', 'type': 'str', 'required': False, 'default': '90',
			 'description': 'Radar window in days'},
		],
		'deps': [],
		'module': 'capabilities.contracts_register',
		'class': 'ContractsRegisterCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_contract': 'write', 'end_contract': 'write'},
	},
}
