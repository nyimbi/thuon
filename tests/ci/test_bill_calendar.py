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

	def test_ingest_email_harvests_bill(self, tmp_path):
		cap = _cap(tmp_path)
		email = (
			'From: Nairobi Water <billing@water.example>\n'
			'Subject: Your water bill is ready\n'
			'Date: Mon, 01 Dec 2026 09:00:00 +0300\n\n'
			'Dear customer, total amount due is KES 4,250.00.\n'
			'Please pay by 15 January 2027 to avoid disconnection.\n')
		out = cap.ingest_email(email_text=email, category='utilities')
		assert out['status'] == 'success' and out['duplicate'] is False
		bill = out['bill']
		assert bill['name'] == 'Your water bill is ready'
		assert bill['amount'] == 4250.0 and bill['currency'] == 'KES'
		assert bill['next_due'] == '2027-01-15'
		assert 'water.example' in bill['notes']
		# Re-ingest dedupes by bill name.
		again = cap.ingest_email(email_text=email)
		assert again['duplicate'] is True and again['bill']['id'] == bill['id']
		assert cap.list_bills()['count'] == 1

	def test_ingest_email_iso_due_and_no_date_refused(self, tmp_path):
		cap = _cap(tmp_path)
		out = cap.ingest_email(
			email_text='Subject: Rent reminder\n\nAmount due: KES 85,000.00\n'
					   'Due date: 2027-02-01\n', name='Rent')
		assert out['status'] == 'success'
		assert out['bill']['next_due'] == '2027-02-01'
		no_date = cap.ingest_email(
			email_text='Subject: Hello\n\nNo dates or amounts here.')
		assert no_date['status'] == 'error' and 'no due date' in no_date['error']

	def test_sync_reminder_deadlines_dedupes(self, tmp_path):
		from core.deadlines import DeadlineStore

		cap = _cap(tmp_path)
		today = _dt.date.today()
		soon = (today + _dt.timedelta(days=3)).isoformat()
		cap.add_bill(name='Rent', amount='1500', next_due=soon)
		cap.add_bill(name='Far tax', amount='900',
					 next_due=(today + _dt.timedelta(days=90)).isoformat())
		deadlines = DeadlineStore(db_path=tmp_path / 'deadlines.db')
		out = cap._store.sync_reminder_deadlines(days=7,
												 deadline_store=deadlines,
												 today=today)
		assert out['created'] == 1
		assert out['deadlines'][0]['title'] == 'Pay Rent'
		assert out['deadlines'][0]['kind'] == 'bill'
		again = cap._store.sync_reminder_deadlines(days=7,
												   deadline_store=deadlines,
												   today=today)
		assert again['created'] == 0 and again['skipped_duplicates'] == 1
		assert len(deadlines.list_all(kind='bill')) == 1

	def test_validation(self, tmp_path):
		cap = _cap(tmp_path)
		cap.add_bill(name='Rent', amount='100', day_of_month='1')
		assert cap.add_bill(name='Rent', amount='100')['status'] == 'error'
		assert cap.add_bill(name='X', recurrence='weekly')['status'] == 'error'
		assert cap.add_bill(name='Y', amount='-5')['status'] == 'error'
		assert cap.add_bill(name='Z', recurrence='one_off')['status'] == 'error'
		assert cap.mark_paid(name='Nope')['status'] == 'error'
		assert cap.mark_paid(name='Rent', amount='-1')['status'] == 'error'
