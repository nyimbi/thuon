# tests/ci/test_pet_care.py
"""Pet care cap: pets, health events, care-task radar."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path):
	from capabilities.pet_care import PetCareCap
	from core.pet_care import PetCareStore

	return PetCareCap(store=PetCareStore(db_path=tmp_path / 'pets.db'))


class TestPetCareCap:
	def test_pet_and_health_timeline(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today()
		born = (today - _dt.timedelta(days=730)).isoformat()
		assert cap.add_pet(name='Miso', species='cat', breed='DSH',
						   birth_date=born, vet='Riverside')['status'] == 'success'
		assert cap.add_pet(name='Miso')['status'] == 'error'  # duplicate
		cap.log_event(pet='miso', kind='vet', date=born, notes='checkup')
		cap.log_event(pet='Miso', kind='weight', weight='4.2',
					  date=(today - _dt.timedelta(days=30)).isoformat())
		hist = cap.pet_history(pet='Miso')
		assert hist['count'] == 2
		assert hist['summary']['age_days'] == 730
		assert hist['summary']['last_weight'] == 4.2
		# Vet visit was at birth (730d ago) → stale.
		assert hist['summary']['vet_stale'] is True

	def test_task_radar_and_completion(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today()

		def iso(offset):
			return (today + _dt.timedelta(days=offset)).isoformat()

		cap.add_pet(name='Rex', species='dog')
		cap.add_task(pet='Rex', task='Flea treatment', interval_days='30',
					 next_due=iso(-2))
		cap.add_task(pet='Rex', task='Grooming', interval_days='60',
					 next_due=iso(10))
		r = cap.radar(days='30')
		assert [t['task'] for t in r['overdue_tasks']] == ['Flea treatment']
		assert [t['task'] for t in r['due_soon_tasks']] == ['Grooming']
		assert r['stale_vet_count'] == 1  # Rex never saw a vet
		out = cap.complete_task(pet='Rex', task='flea treatment', date=iso(0))
		assert out['status'] == 'success'
		assert out['task']['next_due'] == iso(30)
		assert cap.radar(days='30')['overdue_count'] == 0

	def test_validation(self, tmp_path):
		cap = _cap(tmp_path)
		cap.add_pet(name='Rex', species='dog')
		assert cap.add_pet(name='Bad', birth_date='a while ago')['status'] == 'error'
		assert cap.log_event(pet='Nope', kind='vet')['status'] == 'error'
		assert cap.log_event(pet='Rex', kind='surgery')['status'] == 'error'
		assert cap.log_event(pet='Rex', kind='weight', weight='-1')['status'] == 'error'
		assert cap.log_event(pet='Rex', kind='weight', weight='heavy')['status'] == 'error'
		assert cap.add_task(pet='Rex', task='X', interval_days='0')['status'] == 'error'
		assert cap.add_task(pet='Nope', task='X', interval_days='30')['status'] == 'error'
		cap.add_task(pet='Rex', task='Flea treatment', interval_days='30')
		assert cap.add_task(pet='Rex', task='Flea Treatment',
							interval_days='30')['status'] == 'error'
		assert cap.complete_task(pet='Rex', task='Nope')['status'] == 'error'
		assert cap.pet_history(pet='Nope')['status'] == 'error'
