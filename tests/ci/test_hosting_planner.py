# tests/ci/test_hosting_planner.py
"""Hosting planner cap: events, RSVPs, headcount, invites, menu."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path):
	from capabilities.hosting_planner import HostingPlannerCap
	from core.hosting_planner import HostingPlannerStore

	return HostingPlannerCap(store=HostingPlannerStore(db_path=tmp_path / 'hosting.db'))


class TestHostingPlannerCap:
	def test_event_guests_headcount(self, tmp_path):
		cap = _cap(tmp_path)
		ev = cap.create_event(title='Dinner party', date='2026-12-24',
							  location='Home', expected_guests='6')['event']
		g1 = cap.add_guest(event_id=ev['id'], name='Ama', contact='ama@x.com')[
			'guest']
		g2 = cap.add_guest(event_id=ev['id'], name='Kofi')['guest']
		cap.add_guest(event_id=ev['id'], name='Zuri')
		cap.set_rsvp(guest_id=g1['id'], status='accepted', plus_ones='1')
		cap.set_rsvp(guest_id=g2['id'], status='declined')
		out = cap.guest_list(event_id=ev['id'])
		assert out['guest_count'] == 3
		assert out['by_status']['accepted'] == 1
		assert out['by_status']['declined'] == 1
		assert out['by_status']['invited'] == 1
		assert out['confirmed_headcount'] == 2  # Ama + 1 plus-one

	def test_invite_text_composed(self, tmp_path):
		cap = _cap(tmp_path)
		ev = cap.create_event(title='Housewarming', date='2027-01-10',
							  location='Riverside Apt')['event']
		g = cap.add_guest(event_id=ev['id'], name='Ama',
						  contact='ama@x.com')['guest']
		out = cap.invite_text(guest_id=g['id'])
		assert 'Ama' in out['invite_text']
		assert '2027-01-10' in out['invite_text']
		assert 'Riverside Apt' in out['invite_text']
		assert out['contact'] == 'ama@x.com'

	def test_menu_items_link_recipes(self, tmp_path):
		cap = _cap(tmp_path)
		ev = cap.create_event(title='Dinner')['event']
		cap.add_menu_item(event_id=ev['id'], text='Pilau', kind='food',
						  recipe_id='recipe-123')
		cap.add_menu_item(event_id=ev['id'], text='Tamarind juice', kind='drink')
		menu = cap.menu(event_id=ev['id'])
		assert menu['count'] == 2
		pilau = next(m for m in menu['menu'] if m['text'] == 'Pilau')
		assert pilau['recipe_id'] == 'recipe-123'

	def test_validation(self, tmp_path):
		import pytest
		from core.capability_support import CapabilityInputError

		cap = _cap(tmp_path)
		ev = cap.create_event(title='X')['event']
		g = cap.add_guest(event_id=ev['id'], name='Ama')['guest']
		with pytest.raises(CapabilityInputError):
			cap.create_event(title='')
		assert cap.add_guest(event_id='nope', name='A')['status'] == 'error'
		with pytest.raises(CapabilityInputError):
			cap.add_guest(event_id=ev['id'], name='')
		assert cap.set_rsvp(guest_id=g['id'], status='coming')['status'] == 'error'
		assert cap.set_rsvp(guest_id='nope', status='accepted')['status'] == 'error'
		assert cap.invite_text(guest_id='nope')['status'] == 'error'
		with pytest.raises(CapabilityInputError):
			cap.add_menu_item(event_id=ev['id'], text='')
		assert cap.guest_list(event_id='nope')['status'] == 'error'
