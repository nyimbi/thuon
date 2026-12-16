# tests/ci/test_trip_expenses.py
"""Trip expenses cap: splits, settlements, validation."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path):
	from capabilities.trip_expenses import TripExpensesCap
	from core.trip_expenses import TripExpensesStore

	return TripExpensesCap(store=TripExpensesStore(db_path=tmp_path / 'tripexp.db'))


class TestTripExpensesCap:
	def test_split_and_settlement(self, tmp_path):
		cap = _cap(tmp_path)
		cap.add_expense(trip='Coast trip', amount='3000', paid_by='Ama',
						title='Hotel', split_among='Ama,Kofi,Zuri',
						category='stay')
		cap.add_expense(trip='Coast trip', amount='1200', paid_by='Kofi',
						title='Fuel', split_among='Ama,Kofi',
						category='transport')
		s = cap.summary(trip='Coast trip')
		assert s['by_currency'] == {'KES': 4200.0}
		assert s['by_category'] == {'stay': 3000.0, 'transport': 1200.0}
		ksh = s['settlements']['KES']
		# Ama paid 3000, share 1000+600 → net +1400; Kofi 1200-1600=-400; Zuri -1000.
		assert ksh['balances'] == {'Ama': 1400.0, 'Kofi': -400.0, 'Zuri': -1000.0}
		assert {'from': 'Zuri', 'to': 'Ama', 'amount': 1000.0,
				'currency': 'KES'} in ksh['transfers']
		assert {'from': 'Kofi', 'to': 'Ama', 'amount': 400.0,
				'currency': 'KES'} in ksh['transfers']

	def test_currencies_never_mix(self, tmp_path):
		cap = _cap(tmp_path)
		cap.add_expense(trip='T', amount='100', paid_by='Ama',
						currency='USD', split_among='Ama,Kofi')
		cap.add_expense(trip='T', amount='5000', paid_by='Ama',
						currency='KES', split_among='Ama,Kofi')
		s = cap.summary(trip='T')
		assert set(s['settlements']) == {'USD', 'KES'}
		assert s['settlements']['USD']['balances'] == {'Ama': 50.0, 'Kofi': -50.0}

	def test_personal_expense_no_split(self, tmp_path):
		cap = _cap(tmp_path)
		cap.add_expense(trip='T', amount='800', paid_by='Ama', title='Souvenir')
		s = cap.summary(trip='T')
		assert s['settlements'] == {} or \
			s['settlements']['KES']['balances'] == {}

	def test_validation(self, tmp_path):
		cap = _cap(tmp_path)
		assert cap.add_expense(trip='T', amount='0', paid_by='A')['status'] == 'error'
		assert cap.add_expense(trip='T', amount='-5', paid_by='A')['status'] == 'error'
		assert cap.add_expense(trip='T', amount='x', paid_by='A')['status'] == 'error'
		assert cap.add_expense(trip='T', amount='10', paid_by='A',
							   date='next week')['status'] == 'error'
