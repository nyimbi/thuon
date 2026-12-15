# tests/ci/test_bill_calendar.py
"""Bill calendar cap: schedules, anchored payments, radar totals."""
import datetime as _dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path):
	from capabilities.bill_calendar import BillCalendarCap
	from core.bill_calendar import BillCalendarStore

	return BillCalendarCap(store=BillCalendarStore(db_path=tmp_path / 'bills.db'))


class TestBillCalendarCap:
	def test_monthly_anchor_and_payment_advance(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today()
		row = cap.add_bill(name='Rent', amount='1500', day_of_month='1',
						   recurrence='monthly')
		assert row['status'] == 'success'
		due = row['bill']['next_due']
		assert due.endswith('-01')
		# Paying advances from the schedule anchor (+1 month), not paid date.
		pay = cap.mark_paid(name='rent', date=today.isoformat())
		assert pay['status'] == 'success'
		y, m, _ = map(int, due.split('-'))
		exp_y, exp_m = (y + 1, 1) if m == 12 else (y, m + 1)
		assert pay['payment']['next_due'] == (
			f'{exp_y:04d}-{exp_m:02d}-01')
		# Feb clamp: day 31 monthly → Feb 29/28 then back to 31 in March.
		from core.bill_calendar import add_months, next_occurrence
		assert add_months(_dt.date(2026, 1, 31), 1) == _dt.date(2026, 2, 28)
		assert add_months(_dt.date(2026, 2, 28), 1) == _dt.date(2026, 3, 28)
		assert next_occurrence(31, 'monthly', _dt.date(2026, 2, 10)) == \
			_dt.date(2026, 2, 28)

	def test_radar_buckets_and_window_total(self, tmp_path):
		cap = _cap(tmp_path)
		today = _dt.date.today()

		def iso(offset):
			return (today + _dt.timedelta(days=offset)).isoformat()

		cap.add_bill(name='Overdue util', amount='100', next_due=iso(-2))
		cap.add_bill(name='Rent soon', amount='1500', next_due=iso(5))
		cap.add_bill(name='Mystery fee', next_due=iso(3))  # amount unknown
		cap.add_bill(name='Far tax', amount='900', next_due=iso(90))
		r = cap.radar(days='30')
		assert [b['name'] for b in r['overdue']] == ['Overdue util']
		assert {b['name'] for b in r['due_soon']} == {'Rent soon', 'Mystery fee'}
		# Window total counts known amounts only (100 + 1500), far bill excluded.
		assert r['window_total_known'] == 1600.0
		assert r['window_unknown_amount'] == ['Mystery fee']

	def test_one_off_payment_exhausts_schedule(self, tmp_path):
		cap = _cap(tmp_path)
		cap.add_bill(name='Visa renewal', amount='200', recurrence='one_off',
					 next_due='2027-01-01')
		out = cap.mark_paid(name='Visa renewal', amount='200')
		assert out['payment']['next_due'] is None
		assert cap.list_bills()['count'] == 0
		assert cap.payment_history(limit='5')['count'] == 1

	def test_validation(self, tmp_path):
		cap = _cap(tmp_path)
		cap.add_bill(name='Rent', amount='100', day_of_month='1')
		assert cap.add_bill(name='Rent', amount='100')['status'] == 'error'
		assert cap.add_bill(name='X', recurrence='weekly')['status'] == 'error'
		assert cap.add_bill(name='Y', amount='-5')['status'] == 'error'
		assert cap.add_bill(name='Z', recurrence='one_off')['status'] == 'error'
		assert cap.mark_paid(name='Nope')['status'] == 'error'
		assert cap.mark_paid(name='Rent', amount='-1')['status'] == 'error'
