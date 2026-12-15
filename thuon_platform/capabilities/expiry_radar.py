# capabilities/expiry_radar.py
"""Expiry radar over the shared deadlines store (core/deadlines.py).

Tracks things that expire — passports, licences, insurance, warranties,
vehicle inspections, subscriptions you mean to cancel — and surfaces
what is overdue or due soon. Design adapted from PersonalOS
domains/documents/renewal_service (clean-room, Thuon idiom).
"""

from core.capability_support import clamp, require_text
from core.deadlines import DeadlineStore


class ExpiryRadarCap:
	def __init__(self, store: DeadlineStore | None = None):
		self._store = store or DeadlineStore()

	def radar(self, days: str = '30') -> dict:
		"""Open expiries due within `days` days (overdue first)."""
		window = int(clamp(days, 0, 3650, default=30))
		items = self._store.upcoming(days=window)
		overdue = [i for i in items if (i.get('days_until') or 0) < 0]
		return {'status': 'success', 'days': window, 'count': len(items),
				'overdue_count': len(overdue), 'items': items}

	def add_expiry(self, title: str = '', expires_on: str = '', kind: str = 'document',
				   notes: str = '') -> dict:
		"""Register an expiry (expires_on = YYYY-MM-DD)."""
		require_text(title=title, expires_on=expires_on)
		try:
			row = self._store.add(title, expires_on, kind=kind, notes=notes)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'item': row}

	def list_expiries(self, kind: str = '', status: str = 'open') -> dict:
		items = self._store.list_all(status=status, kind=kind)
		return {'status': 'success', 'count': len(items), 'items': items}

	def mark_done(self, id: str = '') -> dict:
		require_text(id=id)
		row = self._store.set_status(id, 'done')
		if row is None:
			return {'status': 'error', 'error': f'no such deadline: {id}'}
		return {'status': 'success', 'item': row}

	def delete_expiry(self, id: str = '') -> dict:
		require_text(id=id)
		if not self._store.delete(id):
			return {'status': 'error', 'error': f'no such deadline: {id}'}
		return {'status': 'success', 'deleted': id}


CAPABILITIES: dict[str, dict] = {
	'expiry_radar': {'description': 'Expiry radar over the shared deadlines store: track passports, licences, '
	                'insurance, warranties and other dated documents; radar surfaces overdue and '
	                'due-soon items.',
	 'method': 'radar',
	 'params': [{'name': 'days',
	             'type': 'str',
	             'required': False,
	             'default': '30',
	             'description': 'Window in days (overdue always included)'}],
	 'deps': [],
	 'module': 'capabilities.expiry_radar',
	 'class': 'ExpiryRadarCap',
	 'category': 'personal',
	 'builder': True,
	 'effects': 'read',
	 'method_effects': {'add_expiry': 'write', 'mark_done': 'write', 'delete_expiry': 'write'}},
}
