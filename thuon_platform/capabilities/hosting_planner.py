# capabilities/hosting_planner.py
"""Hosting planner: events, guest RSVPs, menus.

Invite texts are composed here; sending them is chat/messaging-cap
dispatch. Menu items may link meal_planner recipes by id.
"""

from core.capability_support import clamp, require_text
from core.hosting_planner import HostingPlannerStore


class HostingPlannerCap:
	def __init__(self, store: HostingPlannerStore | None = None):
		self._store = store or HostingPlannerStore()

	def create_event(self, title: str = '', date: str = '', location: str = '',
					 expected_guests: str = '', notes: str = '') -> dict:
		require_text(title=title)
		try:
			row = self._store.create_event(title, event_date=date,
										   location=location,
										   expected_guests=expected_guests or None,
										   notes=notes)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'event': row}

	def list_events(self, limit: str = '50') -> dict:
		items = self._store.events(limit=int(clamp(limit, 1, 10000, default=50)))
		return {'status': 'success', 'count': len(items), 'events': items}

	def add_guest(self, event_id: str = '', name: str = '', contact: str = '',
				  plus_ones: str = '0') -> dict:
		require_text(event_id=event_id, name=name)
		try:
			row = self._store.add_guest(
				event_id, name, contact=contact,
				plus_ones=int(clamp(plus_ones, 0, 100, default=0)))
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'guest': row}

	def set_rsvp(self, guest_id: str = '', status: str = '',
				 plus_ones: str = '') -> dict:
		require_text(guest_id=guest_id, status=status)
		try:
			row = self._store.set_rsvp(guest_id, status,
									   plus_ones=plus_ones or None)
		except (ValueError, TypeError) as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'guest': row}

	def guest_list(self, event_id: str = '') -> dict:
		require_text(event_id=event_id)
		try:
			summary = self._store.summary(event_id)
			guests = self._store.guests(event_id)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'guests': guests, **summary}

	def invite_text(self, guest_id: str = '') -> dict:
		require_text(guest_id=guest_id)
		try:
			out = self._store.invite_text(guest_id)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', **out}

	def add_menu_item(self, event_id: str = '', text: str = '', kind: str = 'food',
					  recipe_id: str = '') -> dict:
		require_text(event_id=event_id, text=text)
		try:
			row = self._store.add_menu_item(event_id, text, kind=kind,
											recipe_id=recipe_id)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'menu_item': row}

	def menu(self, event_id: str = '') -> dict:
		require_text(event_id=event_id)
		try:
			items = self._store.menu(event_id)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'count': len(items), 'menu': items}


CAPABILITIES: dict[str, dict] = {
	'hosting_planner': {
		'description': 'Hosting planner: gatherings with guest lists and RSVP tracking (confirmed headcount incl. plus-ones), composed invite texts, and menus linkable to meal_planner recipes.',
		'method': 'list_events',
		'params': [{'name': 'limit', 'type': 'str', 'required': False, 'default': '50'}],
		'deps': [],
		'module': 'capabilities.hosting_planner',
		'class': 'HostingPlannerCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'create_event': 'write', 'add_guest': 'write',
						   'set_rsvp': 'write', 'add_menu_item': 'write'},
	},
}
