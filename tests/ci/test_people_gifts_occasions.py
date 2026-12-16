# tests/ci/test_people_gifts_occasions.py
"""Gift journal (people store, SQLite + PG parity), personal_crm gift
methods, proactive occasions/commitments sources, daily-brief people
section."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _birthday_in(days):
	return (_dt.date.today() + _dt.timedelta(days=days)).strftime('%m-%d')


def _exercise_gifts(store):
	from core.people import PeopleStore

	assert isinstance(store, PeopleStore)
	store.add_person('Amina Otieno', relation='cousin',
					 birthday=_birthday_in(5))
	given = store.log_gift('Amina Otieno', 'a novel', direction='given',
						   occasion='birthday')
	assert given['direction'] == 'given' and given['person_name'] == 'Amina Otieno'
	received = store.log_gift('Amina Otieno', 'scarf', direction='received',
							  occasion='gift exchange')
	assert received['gift'] == 'scarf'
	history = store.list_gifts()
	assert [g['gift'] for g in history] == ['scarf', 'a novel']  # newest date first (same day: created desc)
	assert [g['gift'] for g in store.list_gifts(person_name='amina otieno')] == \
		['scarf', 'a novel']
	assert store.list_gifts(person_name='nobody') == []
	occs = store.occasions(days=14)
	assert len(occs) == 1 and occs[0]['name'] == 'Amina Otieno'
	assert occs[0]['days_until'] == 5
	return store


class TestGiftJournal:
	def test_sqlite_store(self, tmp_path):
		import pytest

		from core.people import PeopleStore

		store = _exercise_gifts(PeopleStore(db_path=tmp_path / 'people.db'))
		with pytest.raises(ValueError):
			store.log_gift('Amina Otieno', 'x', direction='stole')
		with pytest.raises(ValueError):
			store.log_gift('Ghost Person', 'x')
		with pytest.raises(ValueError):
			store.log_gift('Amina Otieno', '   ')
		with pytest.raises(ValueError):
			store.log_gift('Amina Otieno', 'x', at_date='not-a-date')

	def test_pg_parity(self, pg_uri):
		from core.people import PeopleStore

		_exercise_gifts(PeopleStore(pg_uri=pg_uri))

	def test_cap_methods(self, tmp_path):
		from capabilities.personal_crm import PersonalCrmCap
		from core.people import PeopleStore

		cap = PersonalCrmCap(store=PeopleStore(db_path=tmp_path / 'p.db'))
		cap.add_person(name='Brian Mwangi', birthday=_birthday_in(2))
		out = cap.log_gift(name='Brian Mwangi', gift='board game',
						   direction='given', occasion='birthday')
		assert out['status'] == 'success' and out['gift']['gift'] == 'board game'
		bad = cap.log_gift(name='Brian Mwangi', gift='x', direction='borrowed')
		assert bad['status'] == 'error'
		hist = cap.gift_history(name='Brian Mwangi')
		assert hist['count'] == 1 and hist['gifts'][0]['gift'] == 'board game'


class TestOccasionsWiring:
	def _seed(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		from core.people import PeopleStore

		store = PeopleStore()
		store.add_person('Carol Njeri', birthday=_birthday_in(2))
		store.add_gift_idea('Carol Njeri', 'watercolour pencils')
		store.add_commitment('Carol Njeri', 'Send the photos',
							 due_date=(_dt.date.today()
									   - _dt.timedelta(days=1)).isoformat())
		store.add_commitment('Carol Njeri', 'Call about Saturday',
							 due_date=(_dt.date.today()
									   + _dt.timedelta(days=3)).isoformat())
		return store

	def test_proactive_sources(self, tmp_path, monkeypatch):
		self._seed(tmp_path, monkeypatch)
		from capabilities.proactive_scan import _default_sources

		sources = _default_sources()
		occs = sources['occasions']()
		assert len(occs) == 1 and occs[0]['kind'] == 'occasion'
		assert 'Carol Njeri' in occs[0]['message']
		assert 'watercolour pencils' in occs[0]['message']
		comms = sources['commitments']()
		kinds = {(c['kind'], c['severity']) for c in comms}
		assert ('commitment_overdue', 'high') in kinds
		assert ('commitment_due_soon', 'warning') in kinds
		assert any('Send the photos' in c['message'] for c in comms)

	def test_daily_brief_people_section(self, tmp_path, monkeypatch):
		self._seed(tmp_path, monkeypatch)
		from core.daily_brief_sections import people_part, people_section

		sec = people_section(_dt.date.today().isoformat())
		assert sec['status'] == 'ok'
		assert sec['occasion_count'] == 1
		assert sec['overdue_count'] == 1
		part = people_part(sec)
		assert part and 'Carol Njeri' in part and 'Send the photos' in part
