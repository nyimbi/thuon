# capabilities/insurance_vault.py
"""Insurance vault: policies, claims, renewal radar, premium/gap view.

No credential fields by design — policy numbers are vault
identifiers the user records locally. Unknown renewal dates are
reported as unknown, never guessed.
"""

from core.capability_support import clamp, require_text
from core.insurance_vault import InsuranceVaultStore


class InsuranceVaultCap:
	def __init__(self, store: InsuranceVaultStore | None = None):
		self._store = store or InsuranceVaultStore()

	def add_policy(self, name: str = '', kind: str = 'other', insurer: str = '',
				   policy_no: str = '', premium: str = '',
				   premium_period: str = 'annual', renewal_date: str = '',
				   coverage_notes: str = '', document_path: str = '') -> dict:
		require_text(name=name)
		try:
			row = self._store.add_policy(
				name, kind=kind, insurer=insurer, policy_no=policy_no,
				premium=premium or None, premium_period=premium_period,
				renewal_date=renewal_date, coverage_notes=coverage_notes,
				document_path=document_path)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'policy': row}

	def list_policies(self, kind: str = '') -> dict:
		items = self._store.policies(kind=kind)
		return {'status': 'success', 'count': len(items), 'policies': items}

	def log_claim(self, policy: str = '', date: str = '', amount: str = '',
				  status: str = 'filed', description: str = '') -> dict:
		require_text(policy=policy)
		try:
			row = self._store.log_claim(policy, claim_date=date,
										amount=amount or None, status=status,
										description=description)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'claim': row}

	def list_claims(self, policy: str = '', limit: str = '50') -> dict:
		try:
			items = self._store.claims(
				policy_name=policy, limit=int(clamp(limit, 1, 10000, default=50)))
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'count': len(items), 'claims': items}

	def renewal_radar(self, days: str = '60') -> dict:
		out = self._store.renewal_radar(days=int(clamp(days, 0, 3650, default=60)))
		return {'status': 'success', **out}

	def premium_summary(self) -> dict:
		return {'status': 'success', **self._store.premium_summary()}

	def coverage_gaps(self, required: str = 'health,auto,home,life') -> dict:
		kinds = [k.strip() for k in str(required or '').split(',') if k.strip()]
		return {'status': 'success', **self._store.coverage_gaps(kinds)}


CAPABILITIES: dict[str, dict] = {
	'insurance_vault': {
		'description': 'Insurance vault: policies by kind with premiums (annualized summary), renewal radar (lapsed/soon/unknown), claims log, and coverage-gap check. No credential fields.',
		'method': 'renewal_radar',
		'params': [{'name': 'days', 'type': 'str', 'required': False, 'default': '60'}],
		'deps': [],
		'module': 'capabilities.insurance_vault',
		'class': 'InsuranceVaultCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'add_policy': 'write', 'log_claim': 'write'},
	},
}
