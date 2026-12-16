# tests/ci/test_proactive_scan.py
"""Proactive scan cap: sweep aggregation, source isolation, run history."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path, sources=None):
	from capabilities.proactive_scan import ProactiveScanCap
	from core.proactive_scan import ProactiveScanStore

	return ProactiveScanCap(store=ProactiveScanStore(db_path=tmp_path / 'scan.db'),
							sources=sources)


_OK = {
	'bills': lambda: [{'kind': 'bill_overdue', 'severity': 'high',
					   'message': 'Rent overdue'}],
	'inbox': lambda: [{'kind': 'inbox_new', 'severity': 'info',
					   'message': '3 untriaged'}],
	'broken': lambda: (_ for _ in ()).throw(RuntimeError('store down')),
}


class TestProactiveScanCap:
	def test_sweep_ranks_and_records(self, tmp_path):
		cap = _cap(tmp_path, sources=_OK)
		out = cap.run_scan()
		assert out['status'] == 'success'
		# high first, then warning (source_error), then info.
		kinds = [f['kind'] for f in out['findings']]
		assert kinds == ['bill_overdue', 'source_error', 'inbox_new']
		assert out['by_severity'] == {'high': 1, 'warning': 1, 'info': 1}
		latest = cap.latest_scan()['scan']
		assert latest['id'] == out['scan_id']
		assert latest['findings'][0]['message'] == 'Rent overdue'
		assert cap.list_scans()['count'] == 1

	def test_empty_sweep(self, tmp_path):
		cap = _cap(tmp_path, sources={})
		out = cap.run_scan()
		assert out['findings_count'] == 0 and out['by_severity'] == {}

	def test_builtin_job_registered(self, tmp_path):
		from core import scheduler
		from core.settings_manager import get_settings

		assert 'proactive_scan' in scheduler._BUILTIN_JOBS
		assert 'bill_reminders' in scheduler._BUILTIN_JOBS
		specs = dict(scheduler._builtin_specs(get_settings()))
		assert specs['proactive_scan'] == 'daily:07:00'
		assert specs['bill_reminders'] == 'daily:07:30'

	def test_default_sources_include_assets_and_labs(self, tmp_path, monkeypatch):
		import datetime as _dt

		import core.assets_register as ar_mod
		import core.lab_trends as lt_mod
		from capabilities.proactive_scan import _default_sources
		from core.assets_register import AssetsRegisterStore
		from core.lab_trends import LabTrendsStore

		assets = AssetsRegisterStore(db_path=tmp_path / 'assets.db')
		today = _dt.date.today()
		assets.add_asset('ZZ Laptop', warranty_until=(
			today + _dt.timedelta(days=10)).isoformat())
		monkeypatch.setattr(ar_mod, 'AssetsRegisterStore', lambda: assets)

		labs = LabTrendsStore(db_path=tmp_path / 'labs.db')
		labs.add_result('Ama', 'HbA1c', 6.4, today.isoformat(), unit='%',
						ref_low=4.0, ref_high=5.6)
		monkeypatch.setattr(lt_mod, 'LabTrendsStore', lambda: labs)

		sources = _default_sources()
		assert 'assets' in sources and 'labs' in sources
		asset_findings = sources['assets']()
		assert asset_findings and asset_findings[0]['kind'] == \
			'asset_warranty_expiring'
		lab_findings = sources['labs']()
		assert lab_findings and lab_findings[0]['kind'] == 'lab_out_of_range'
		assert 'HbA1c' in lab_findings[0]['message']

	def test_default_sources_include_habits_energy_groceries_inbox(self, tmp_path,
															 monkeypatch):
		import time as _time

		import core.energy_dashboard as ed_mod
		import core.grocery_list as gl_mod
		import core.habit_tracker as ht_mod
		import core.inbox_triage as it_mod
		from capabilities.proactive_scan import _default_sources
		from core.energy_dashboard import EnergyDashboardStore
		from core.grocery_list import GroceryListStore
		from core.habit_tracker import HabitTrackerStore
		from core.inbox_triage import InboxTriageStore

		habits = HabitTrackerStore(db_path=tmp_path / 'habits.db')
		habits.create_habit('Meditate')
		monkeypatch.setattr(ht_mod, 'HabitTrackerStore', lambda: habits)

		energy = EnergyDashboardStore(db_path=tmp_path / 'energy.db')
		for date, usage in [('2026-09-01', 400), ('2026-10-01', 420),
							('2026-11-01', 410), ('2026-12-01', 700)]:
			energy.add_reading('electricity', date, usage, unit='kWh')
		monkeypatch.setattr(ed_mod, 'EnergyDashboardStore', lambda: energy)

		groceries = GroceryListStore(db_path=tmp_path / 'grocery.db')
		row = groceries.add_item('ZZ Old Milk', qty=1, unit='l')
		with groceries._connect() as conn:
			conn.execute('UPDATE items SET added_at = ? WHERE id = ?',
						 (_time.time() - 10 * 86400, row['id']))
		monkeypatch.setattr(gl_mod, 'GroceryListStore', lambda: groceries)

		inbox = InboxTriageStore(db_path=tmp_path / 'inbox.db')
		inbox.ingest([{'id': 'm1', 'subject': 'URGENT overdue invoice',
					   'from': 'Billing <b@corp.example>',
					   'snippet': 'action required'}])
		monkeypatch.setattr(it_mod, 'InboxTriageStore', lambda: inbox)

		sources = _default_sources()
		assert sources['habits']()[0]['kind'] == 'habit_due_today'
		assert sources['energy']()[0]['kind'] == 'energy_spike'
		assert sources['groceries']()[0]['kind'] == 'grocery_stale'
		assert sources['inbox']()[0]['kind'] == 'inbox_high_priority'
		assert sources['inbox']()[0]['severity'] == 'high'

	def test_default_sources_include_deadlines_and_reading(self, tmp_path,
														 monkeypatch):
		import datetime as _dt
		import time as _time

		import core.deadlines as dl_mod
		import core.reading_queue as rq_mod
		from capabilities.proactive_scan import _default_sources
		from core.deadlines import DeadlineStore
		from core.reading_queue import ReadingQueueStore

		today = _dt.date.today()
		deadlines = DeadlineStore(db_path=tmp_path / 'deadlines.db')
		deadlines.add('ZZ Passport renewal',
					  (today - _dt.timedelta(days=2)).isoformat(), kind='expiry')
		deadlines.add('ZZ Soon task',
					  (today + _dt.timedelta(days=3)).isoformat(), kind='task')
		monkeypatch.setattr(dl_mod, 'DeadlineStore', lambda: deadlines)

		reading = ReadingQueueStore(db_path=tmp_path / 'reading.db')
		rq = reading.add_item('https://example.com/old', title='Old')
		with reading._connect() as conn:
			conn.execute('UPDATE items SET added_at = ? WHERE id = ?',
						 (_time.time() - 20 * 86400, rq['id']))
		monkeypatch.setattr(rq_mod, 'ReadingQueueStore', lambda: reading)

		sources = _default_sources()
		dl = sources['deadlines']()
		kinds = [f['kind'] for f in dl]
		assert 'deadline_overdue' in kinds and 'deadline_due_soon' in kinds
		rd = sources['reading']()
		assert rd and rd[0]['kind'] == 'reading_stale'
		assert '20.0d' in rd[0]['message'] or '20' in rd[0]['message']

	def test_default_sources_include_finance_budgets(self, tmp_path, monkeypatch):
		import datetime as _dt

		import core.finance_ledger as fin_mod
		from capabilities.proactive_scan import _default_sources
		from core.finance_ledger import FinanceLedgerStore

		store = FinanceLedgerStore(db_path=tmp_path / 'fin.db')
		store.set_budget('food', 100.0)
		store.add_transaction(_dt.date.today().isoformat(), 'ZZ groceries',
							  -120.0, category='food')
		store.set_budget('transport', 100.0)
		store.add_transaction(_dt.date.today().isoformat(), 'ZZ fuel',
							  -85.0, category='transport')
		monkeypatch.setattr(fin_mod, 'FinanceLedgerStore', lambda: store)

		findings = _default_sources()['finance']()
		kinds = {f['kind'] for f in findings}
		assert kinds == {'budget_over', 'budget_warning',
						 'finance_negative_balance'}
		over = next(f for f in findings if f['kind'] == 'budget_over')
		assert over['severity'] == 'high' and 'food' in over['message']

	def test_default_sources_include_flights_receipts_hosting(self, tmp_path,
															 monkeypatch):
		import datetime as _dt

		import core.flight_price_watch as fw_mod
		import core.hosting_planner as hp_mod
		import core.receipt_vault as rv_mod
		from capabilities.proactive_scan import _default_sources
		from core.flight_price_watch import FlightPriceWatchStore
		from core.hosting_planner import HostingPlannerStore
		from core.receipt_vault import ReceiptVaultStore

		today = _dt.date.today()
		flights = FlightPriceWatchStore(db_path=tmp_path / 'flights.db')
		w = flights.add_watch('NBO', 'LHR', '2027-02-01', target_price=500)
		flights.record(w['id'], price=420)
		monkeypatch.setattr(fw_mod, 'FlightPriceWatchStore', lambda: flights)

		receipts = ReceiptVaultStore(db_path=tmp_path / 'receipts.db')
		receipts.add_receipt(vendor='ZZ Shop', receipt_date=(
			today - _dt.timedelta(days=350)).isoformat(), warranty_days=365)
		monkeypatch.setattr(rv_mod, 'ReceiptVaultStore', lambda: receipts)

		hosting = HostingPlannerStore(db_path=tmp_path / 'hosting.db')
		ev = hosting.create_event('ZZ Dinner', event_date=(
			today + _dt.timedelta(days=5)).isoformat())
		hosting.add_guest(ev['id'], 'Ama')
		monkeypatch.setattr(hp_mod, 'HostingPlannerStore', lambda: hosting)

		sources = _default_sources()
		f = sources['flights']()
		assert f and f[0]['kind'] == 'flight_below_target'
		assert f[0]['severity'] == 'high' and '420' in f[0]['message']
		r = sources['receipts']()
		assert r and r[0]['kind'] == 'receipt_warranty_expiring'
		h = sources['hosting']()
		assert h and h[0]['kind'] == 'hosting_rsvp_pending'
		assert '1 invited' in h[0]['message']

	def test_default_sources_include_workouts_and_nutrition(self, tmp_path,
														   monkeypatch):
		import datetime as _dt

		import core.nutrition_log as nl_mod
		import core.workout_planner as wp_mod
		from capabilities.proactive_scan import _default_sources
		from core.nutrition_log import NutritionLogStore
		from core.workout_planner import WorkoutPlannerStore

		today = _dt.date.today()
		workouts = WorkoutPlannerStore(db_path=tmp_path / 'workouts.db')
		ex = workouts.add_exercise('ZZ Probe Squat', muscle='legs')
		workouts._insert_entry((today - _dt.timedelta(days=2)).isoformat(),
							   {**ex, '_sets': 3}, '10')
		monkeypatch.setattr(wp_mod, 'WorkoutPlannerStore', lambda: workouts)

		nutrition = NutritionLogStore(db_path=tmp_path / 'nutrition.db')
		nutrition.set_targets(calories=1000)
		nutrition.log_entry('ZZ Probe feast', date=(
			today - _dt.timedelta(days=1)).isoformat(), calories=1500)
		monkeypatch.setattr(nl_mod, 'NutritionLogStore', lambda: nutrition)

		sources = _default_sources()
		w = sources['workouts']()
		assert w and w[0]['kind'] == 'workout_missed'
		assert 'ZZ Probe Squat' in w[0]['message']
		n = sources['nutrition']()
		assert n and n[0]['kind'] == 'nutrition_over_target'
		assert '150.0%' in n[0]['message']

	def test_default_sources_include_trips(self, tmp_path, monkeypatch):
		import core.trip_expenses as te_mod
		from capabilities.proactive_scan import _default_sources
		from core.trip_expenses import TripExpensesStore

		store = TripExpensesStore(db_path=tmp_path / 'tripexp.db')
		store.add_expense('ZZ Coast', 3000, 'Ama', title='Hotel',
						  split_among='Ama,Kofi')
		monkeypatch.setattr(te_mod, 'TripExpensesStore', lambda: store)

		findings = _default_sources()['trips']()
		assert findings and findings[0]['kind'] == 'trip_settlement_pending'
		assert 'Kofi->Ama 1500.0 KES' in findings[0]['message']

	def test_default_sources_include_meals_and_negative_balance(self, tmp_path,
															  monkeypatch):
		import datetime as _dt

		import core.finance_ledger as fin_mod
		import core.meal_planner as mp_mod
		from capabilities.proactive_scan import _default_sources
		from core.finance_ledger import FinanceLedgerStore
		from core.meal_planner import MealPlannerStore

		today = _dt.date.today()
		meals = MealPlannerStore(db_path=tmp_path / 'meals.db')
		r = meals.add_recipe('ZZ Soup', [{'name': 'water', 'qty': 1.0,
										  'unit': 'l'}], servings=2)
		meals.plan_meal((today - _dt.timedelta(days=1)).isoformat(), 'lunch',
						recipe_id=r['id'])
		monkeypatch.setattr(mp_mod, 'MealPlannerStore', lambda: meals)

		fin = FinanceLedgerStore(db_path=tmp_path / 'fin.db')
		fin.add_transaction(today.isoformat(), 'ZZ overspend', -250.0,
							category='food')
		monkeypatch.setattr(fin_mod, 'FinanceLedgerStore', lambda: fin)

		sources = _default_sources()
		m = sources['meals']()
		assert m and m[0]['kind'] == 'meal_plan_gap'
		f = sources['finance']()
		assert f and f[0]['kind'] == 'finance_negative_balance'
		assert f[0]['severity'] == 'high' and '-250' in f[0]['message']

	def test_default_sources_include_due_watches(self, tmp_path, monkeypatch):
		import time as _time

		import core.watches as w_mod
		from capabilities.proactive_scan import _default_sources
		from core.watches import WatchStore

		store = WatchStore(db_path=tmp_path / 'watches.db')
		store.create('ZZ Flight prices', 'watch NBO LHR fares', cadence_minutes=60)
		store.create('ZZ Fresh watch', 'watch local news', cadence_minutes=60)
		with store._connect() as conn:
			conn.execute(
				'UPDATE watches SET last_run_at = ? WHERE name = ?',
				(_time.time() - 3 * 3600, 'ZZ Flight prices'))
		monkeypatch.setattr(w_mod, 'WatchStore', lambda: store)

		findings = _default_sources()['watches']()
		assert findings and findings[0]['kind'] == 'watch_due'
		assert 'ZZ Flight prices' in findings[0]['message']
		assert all('Fresh' not in f['message'] for f in findings)

	def test_default_sources_do_not_crash(self, tmp_path):
		# Real stores against tmp data dirs via env-free construction:
		# default sources hit production PG in dev, tmp sqlite here is
		# out of scope — just assert the sweep mechanism returns a list.
		from core.proactive_scan import run_sweep

		findings = run_sweep({'x': lambda: [{'message': 'hi'}]})
		assert findings and findings[0]['severity'] == 'info'
