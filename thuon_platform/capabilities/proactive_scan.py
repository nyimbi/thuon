# capabilities/proactive_scan.py
"""Proactive scan: read-only sweep across every life radar.

Aggregates fridge/bills/follow-through/insurance/school/pets/
home/screening/inbox signals into severity-ranked findings.
The sweep never writes to those stores — only the scan-run
record is persisted here.
"""

import datetime as _dt
from typing import Any, Callable

from core.capability_support import clamp
from core.proactive_scan import ProactiveScanStore, run_sweep


def _default_sources() -> dict[str, Callable[[], list[dict]]]:
	def fridge() -> list[dict]:
		from core.fridge_expiry import FridgeExpiryStore

		r = FridgeExpiryStore().radar(days=7)
		return [{'kind': 'fridge_expired', 'severity': 'warning',
				 'message': f"{i['name']} expired {abs(i['days_until'])}d ago"}
				for i in r['expired']] + [
				{'kind': 'fridge_expiring', 'severity': 'info',
				 'message': f"{i['name']} expires in {i['days_until']}d"}
				for i in r['expiring_soon']]

	def bills() -> list[dict]:
		from core.bill_calendar import BillCalendarStore

		r = BillCalendarStore().radar(days=14)
		return [{'kind': 'bill_overdue', 'severity': 'high',
				 'message': f"{b['name']} overdue since {b['next_due']}"}
				for b in r['overdue']] + [
				{'kind': 'bill_due_soon', 'severity': 'info',
				 'message': f"{b['name']} due {b['next_due']}"}
				for b in r['due_soon']]

	def followthrough() -> list[dict]:
		from core.meeting_followthrough import MeetingFollowthroughStore

		r = MeetingFollowthroughStore().radar(days=7)
		return [{'kind': 'action_overdue', 'severity': 'high',
				 'message': f"{a['text']} (owner {a.get('owner') or 'unassigned'})"}
				for a in r['overdue']]

	def insurance() -> list[dict]:
		from core.insurance_vault import InsuranceVaultStore

		r = InsuranceVaultStore().renewal_radar(days=60)
		return [{'kind': 'policy_lapsed', 'severity': 'high',
				 'message': f"{p['name']} lapsed {p['renewal_date']}"}
				for p in r['lapsed']]

	def school() -> list[dict]:
		from core.school_radar import SchoolRadarStore

		r = SchoolRadarStore().radar(days=14)
		return [{'kind': 'school_overdue', 'severity': 'warning',
				 'message': f"{e['title']} was due {e['event_date']}"}
				for e in r['overdue']]

	def pets() -> list[dict]:
		from core.pet_care import PetCareStore

		r = PetCareStore().radar(days=14)
		return [{'kind': 'pet_task_overdue', 'severity': 'warning',
				 'message': f"{t.get('pet_name')}: {t['task']} overdue"}
				for t in r['overdue_tasks']] + [
				{'kind': 'pet_vet_stale', 'severity': 'info',
				 'message': f"{s['pet']} vet visit stale (last: {s['last_vet_visit'] or 'never'})"}
				for s in r['stale_vet']]

	def home() -> list[dict]:
		from core.home_maintenance import HomeMaintenanceStore

		r = HomeMaintenanceStore().radar(days=14)
		return [{'kind': 'home_overdue', 'severity': 'warning',
				 'message': f"{s['name']} was due {s['next_due']}"}
				for s in r['overdue']]

	def screening() -> list[dict]:
		from core.screening_radar import ScreeningRadarStore

		r = ScreeningRadarStore().radar(days=30)
		return [{'kind': 'screening_overdue', 'severity': 'warning',
				 'message': f"{s['person']}: {s['name']} overdue since {s['next_due']}"}
				for s in r['overdue']]

	def assets() -> list[dict]:
		from core.assets_register import AssetsRegisterStore

		r = AssetsRegisterStore().radar(days=30)
		return [{'kind': 'asset_warranty_expiring', 'severity': 'warning',
				 'message': f"{a['name']} warranty expires {a['warranty_until']}"}
				for a in r['warranty_expiring']] + [
				{'kind': 'asset_warranty_expired', 'severity': 'info',
				 'message': f"{a['name']} warranty expired {a['warranty_until']}"}
				for a in r['warranty_expired']]

	def labs() -> list[dict]:
		from core.lab_trends import LabTrendsStore

		return [{'kind': 'lab_out_of_range', 'severity': 'warning',
				 'message': (f"{t.get('person')}: {t['test_name']} "
							 f"{t['latest_value']} {t.get('unit') or ''} "
							 f"({t['latest_flag']}, {t['latest_date']})")}
				for t in LabTrendsStore().out_of_range()]

	def habits() -> list[dict]:
		from core.habit_tracker import HabitTrackerStore

		due = HabitTrackerStore().summary().get('due_today') or []
		return [{'kind': 'habit_due_today', 'severity': 'info',
				 'message': f'Habit due today: {name}'} for name in due]

	def energy() -> list[dict]:
		from core.energy_dashboard import EnergyDashboardStore

		out = []
		for util, info in EnergyDashboardStore().summary()['utilities'].items():
			if info.get('spike_count'):
				out.append({'kind': 'energy_spike', 'severity': 'warning',
							'message': (f"{util} usage spiked "
										f"({info['spike_count']} reading(s) "
										f">30% over trailing mean)")})
		return out

	def groceries() -> list[dict]:
		import time as _time

		from core.grocery_list import GroceryListStore

		rows = GroceryListStore().list_items(status='pending')
		stale = [r for r in rows
				 if _time.time() - float(r.get('added_at') or 0) > 7 * 86400]
		if not stale:
			return []
		names = ', '.join(str(r.get('display_name') or '') for r in stale[:3])
		return [{'kind': 'grocery_stale', 'severity': 'info',
				 'message': f'{len(stale)} grocery item(s) pending >7d: {names}'}]

	def deadlines() -> list[dict]:
		from core.deadlines import DeadlineStore

		store = DeadlineStore()
		overdue = store.upcoming(days=0)
		soon = [d for d in store.upcoming(days=7)
				if str(d.get('due_date') or '') >= _dt.date.today().isoformat()]
		out = [{'kind': 'deadline_overdue', 'severity': 'high',
				'message': f"{d.get('title')} was due {d.get('due_date')}"}
			   for d in overdue[:5]]
		out += [{'kind': 'deadline_due_soon', 'severity': 'info',
				 'message': f"{d.get('title')} due {d.get('due_date')}"}
				for d in soon[:5]]
		return out

	def reading() -> list[dict]:
		from core.reading_queue import ReadingQueueStore

		stats = ReadingQueueStore().stats()
		oldest = stats.get('oldest_queued_days')
		if oldest is not None and oldest > 14:
			return [{'kind': 'reading_stale', 'severity': 'info',
					 'message': (f"{stats.get('by_status', {}).get('queue', 0)} "
								 f"queued item(s), oldest {oldest}d")}]
		return []

	def meals() -> list[dict]:
		from core.meal_planner import MealPlannerStore

		store = MealPlannerStore()
		today = _dt.date.today()
		recent = store.entries_between(
			(today - _dt.timedelta(days=7)).isoformat(), days=7)
		if not recent:
			return []
		if store.entries_between(today.isoformat(), days=1):
			return []
		return [{'kind': 'meal_plan_gap', 'severity': 'info',
				 'message': 'No meals planned for today '
							'(planner was active this week)'}]

	def finance() -> list[dict]:
		from core.finance_ledger import FinanceLedgerStore

		store = FinanceLedgerStore()
		status = store.budget_status()
		out = []
		balance = store.balance()
		if balance < 0:
			out.append({'kind': 'finance_negative_balance',
						'severity': 'high',
						'message': f'Ledger balance negative: {balance}'})
		for a in status.get('alerts') or []:
			over = str(a.get('state') or '') == 'over'
			out.append({'kind': 'budget_over' if over else 'budget_warning',
						'severity': 'high' if over else 'warning',
						'message': (f"Budget {a.get('category')}: spent "
									f"{a.get('spent')} of {a.get('limit_amount')} "
									f"({a.get('pct_used')}%)")})
		return out[:5]

	def flights() -> list[dict]:
		from core.flight_price_watch import FlightPriceWatchStore

		return [{'kind': 'flight_below_target', 'severity': 'high',
				 'message': (f"{w['origin']}->{w['destination']} "
							 f"{w['depart_date']} at {w['last_price']} "
							 f"{w.get('currency') or ''} "
							 f"(target {w.get('target_price')})")}
				for w in FlightPriceWatchStore().watches()
				if w.get('below_target')][:5]

	def receipts() -> list[dict]:
		from core.receipt_vault import ReceiptVaultStore

		r = ReceiptVaultStore().radar(days=30)
		return [{'kind': 'receipt_warranty_expiring', 'severity': 'warning',
				 'message': (f"{i.get('vendor') or 'receipt'} warranty "
							 f"expires {i['warranty_until']}")}
				for i in (r.get('warranty_expiring') or [])[:5]]

	def hosting() -> list[dict]:
		from core.hosting_planner import HostingPlannerStore

		store = HostingPlannerStore()
		out = []
		for ev in store.events(limit=100):
			day = str(ev.get('event_date') or '')[:10]
			try:
				days_until = (_dt.date.fromisoformat(day) - _dt.date.today()).days \
					if day else None
			except ValueError:
				days_until = None
			if days_until is None or not (0 <= days_until <= 14):
				continue
			summary = store.summary(str(ev['id']))
			pending = int(summary.get('by_status', {}).get('invited') or 0)
			if pending:
				out.append({'kind': 'hosting_rsvp_pending',
							'severity': 'info',
							'message': (f"{pending} invited guest(s) not yet "
										f"responded for {ev.get('title')} "
										f"on {day}")})
		return out[:5]

	def workouts() -> list[dict]:
		from core.workout_planner import WorkoutPlannerStore

		today = _dt.date.today()
		start = today - _dt.timedelta(days=7)
		entries = WorkoutPlannerStore().entries_between(start.isoformat(), days=7)
		missed = [e for e in entries
				  if str(e.get('entry_date') or '') < today.isoformat()
				  and not e.get('done')]
		if not missed:
			return []
		names = ', '.join(str(e.get('exercise_name') or '') for e in missed[:3])
		return [{'kind': 'workout_missed', 'severity': 'info',
				 'message': f'{len(missed)} planned workout(s) missed '
							f'in the last 7d: {names}'}]

	def nutrition() -> list[dict]:
		from core.nutrition_log import NutritionLogStore

		yesterday = (_dt.date.today() - _dt.timedelta(days=1)).isoformat()
		cal = (NutritionLogStore().day_summary(yesterday)
			   .get('vs_targets', {}).get('calories') or {})
		pct = cal.get('pct_of_target')
		if pct is not None and pct > 100:
			return [{'kind': 'nutrition_over_target', 'severity': 'info',
					 'message': (f"Yesterday at {pct}% of calorie target "
								 f"({cal.get('actual')} of "
								 f"{cal.get('target')})")}]
		return []

	def trips() -> list[dict]:
		from core.trip_expenses import TripExpensesStore

		store = TripExpensesStore()
		out = []
		for trip in store.trips():
			summary = store.summary(trip)
			pending = []
			for cur, sett in (summary.get('settlements') or {}).items():
				for t in sett.get('transfers') or []:
					pending.append(f"{t['from']}->{t['to']} "
								   f"{t['amount']} {cur}")
			if pending:
				out.append({'kind': 'trip_settlement_pending',
							'severity': 'info',
							'message': f"Trip {trip}: unsettled "
									   f"{', '.join(pending[:3])}"})
		return out[:5]

	def watches() -> list[dict]:
		import time as _time

		from core.watches import WatchStore

		out = []
		now = _time.time()
		for w in WatchStore().list_all():
			anchor = float(w.get('last_run_at') or w.get('created_at') or 0)
			cadence_s = int(w.get('cadence_minutes') or 60) * 60
			if anchor and now - anchor > cadence_s:
				overdue_h = round((now - anchor - cadence_s) / 3600.0, 1)
				out.append({'kind': 'watch_due', 'severity': 'info',
							'message': (f"Watch {w.get('name')} due "
										f"({overdue_h}h past cadence)")})
		return out[:5]

	def inbox() -> list[dict]:
		from core.inbox_triage import InboxTriageStore

		store = InboxTriageStore()
		stats = store.stats()
		out = []
		high_new = store.items(bucket='high', status='new', limit=1000)
		if high_new:
			out.append({'kind': 'inbox_high_priority', 'severity': 'high',
						'message': f"{len(high_new)} high-priority untriaged "
								   f"message(s), top: "
								   f"{high_new[0].get('subject') or ''}"[:160]})
		elif stats.get('new'):
			out.append({'kind': 'inbox_new', 'severity': 'info',
						'message': f"{stats['new']} untriaged message(s)"})
		return out

	def occasions() -> list[dict]:
		from core.people import PeopleStore

		out = []
		for p in PeopleStore().occasions(days=14):
			d = int(p.get('days_until') or 0)
			sev = 'warning' if d == 0 else ('warning' if d <= 3 else 'info')
			when = 'today' if d == 0 else f'in {d}d'
			ideas = [x for x in str(p.get('gift_ideas') or '').split('\n') if x.strip()]
			hint = f" (idea: {ideas[0][:60]})" if ideas else ''
			out.append({'kind': 'occasion', 'severity': sev,
						'message': f"{p['name']}'s birthday {when} "
								   f"({p.get('occasion_date')}){hint}"})
		return out

	def commitments() -> list[dict]:
		from core.people import PeopleStore

		store = PeopleStore()
		out = [{'kind': 'commitment_overdue', 'severity': 'high',
				'message': f"{c['person_name']}: {c['text'][:80]} "
						   f"(due {c.get('due_date')})"}
			   for c in store.overdue_commitments()]
		today = _dt.date.today()
		for c in store.list_commitments(status='open'):
			due = str(c.get('due_date') or '')[:10]
			if not due:
				continue
			try:
				days = (_dt.date.fromisoformat(due) - today).days
			except ValueError:
				continue
			if 0 <= days <= 7:
				out.append({'kind': 'commitment_due_soon', 'severity': 'warning',
							'message': f"{c['person_name']}: {c['text'][:80]} "
									   f"(due {due})"})
		return out

	def vehicle() -> list[dict]:
		from core.vehicle_log import VehicleLogStore

		r = VehicleLogStore().radar(days=30)
		return [{'kind': 'vehicle_due_overdue', 'severity': 'high',
				 'message': f"{e.get('vehicle_name')}: {e.get('kind')} was due "
							f"{e.get('next_due')} ({e.get('description') or ''})".strip()}
				for e in r['overdue']] + [
				{'kind': 'vehicle_due_soon', 'severity': 'warning',
				 'message': f"{e.get('vehicle_name')}: {e.get('kind')} due "
							f"{e.get('next_due')} ({e.get('description') or ''})".strip()}
				for e in r['due_soon']]

	def sleep() -> list[dict]:
		from core.sleep_log import SleepLogStore

		s = SleepLogStore().summary(days=7)
		out = []
		if s['nights_with_hours'] >= 3 and (s['avg_hours'] or 99) < 6.5:
			out.append({'kind': 'sleep_short_week', 'severity': 'warning',
						'message': f"Avg sleep {s['avg_hours']}h over "
								   f"{s['nights_with_hours']} logged night(s) "
								   f"(debt {s['sleep_debt_hours']}h)"})
		for r in SleepLogStore().entries(days=3):
			if r.get('duration_hours') is not None \
					and float(r['duration_hours']) < 5.0:
				out.append({'kind': 'sleep_short_night', 'severity': 'info',
							'message': f"Short night {r['sleep_date']}: "
									   f"{r['duration_hours']}h"})
		return out

	def contracts() -> list[dict]:
		from core.contracts_register import ContractsRegisterStore

		r = ContractsRegisterStore().radar(days=30)
		out = [{'kind': 'contract_expired', 'severity': 'high',
				'message': f"{c['name']} ({c.get('counterparty') or 'counterparty'}) "
						   f"ended {c.get('end_date')}"}
			   for c in r['expired']]
		out += [{'kind': 'contract_notice', 'severity': 'warning',
				 'message': f"{c['name']}: notice by {c.get('notice_by')} "
							f"(ends {c.get('end_date')})"}
				for c in r['notice_due']
				if c.get('days_until_end', 0) > 30]
		return out

	def domains() -> list[dict]:
		from core.domain_radar import DomainRadarStore

		r = DomainRadarStore().radar(days=30)
		out = [{'kind': 'domain_expired', 'severity': 'high',
				'message': f"{d['domain']} expired {d.get('expiry_date')} "
						   f"({d.get('registrar') or 'registrar unknown'})"}
			   for d in r['expired']]
		out += [{'kind': 'domain_expiring', 'severity': 'warning',
				 'message': f"{d['domain']} expires {d.get('expiry_date')}"
							+ (' (auto-renew on)' if int(d.get('auto_renew') or 0)
							   else ' (auto-renew OFF)')}
				for d in r['expiring']]
		return out

	def garden() -> list[dict]:
		from core.garden_log import GardenLogStore

		r = GardenLogStore().radar(thirsty_days=7)
		out = []
		for p in r['thirsty']:
			days = p.get('days_since_water')
			sev = 'warning' if days is None or days >= 10 else 'info'
			when = 'never watered' if days is None else f'not watered in {days}d'
			out.append({'kind': 'plant_thirsty', 'severity': sev,
						'message': f"{p['name']} ({p.get('location') or 'no bed set'}): "
								   f"{when}"})
		return out

	return {'fridge': fridge, 'bills': bills, 'followthrough': followthrough,
			'occasions': occasions, 'commitments': commitments,
			'vehicle': vehicle, 'sleep': sleep, 'contracts': contracts,
			'domains': domains, 'garden': garden,
			'insurance': insurance, 'school': school, 'pets': pets,
			'home': home, 'screening': screening, 'inbox': inbox,
			'assets': assets, 'labs': labs, 'habits': habits,
			'energy': energy, 'groceries': groceries,
			'deadlines': deadlines, 'reading': reading, 'finance': finance,
			'flights': flights, 'receipts': receipts, 'hosting': hosting,
			'workouts': workouts, 'nutrition': nutrition, 'trips': trips,
			'meals': meals, 'watches': watches}


class ProactiveScanCap:
	def __init__(self, store: ProactiveScanStore | None = None,
				 sources: dict[str, Callable[[], list[dict]]] | None = None):
		self._store = store or ProactiveScanStore()
		self._sources = sources

	def run_scan(self) -> dict:
		sources: dict[str, Any] = self._sources or _default_sources()
		findings = run_sweep(sources)
		row = self._store.record_run(findings)
		by_sev: dict[str, int] = {}
		for f in findings:
			by_sev[f['severity']] = by_sev.get(f['severity'], 0) + 1
		return {'status': 'success', 'scan_id': row['id'],
				'findings_count': len(findings), 'by_severity': by_sev,
				'findings': findings}

	def list_scans(self, limit: str = '20') -> dict:
		items = self._store.runs(limit=int(clamp(limit, 1, 1000, default=20)))
		return {'status': 'success', 'count': len(items), 'scans': items}

	def latest_scan(self) -> dict:
		row = self._store.latest()
		if row is None:
			return {'status': 'success', 'scan': None}
		return {'status': 'success', 'scan': row}


CAPABILITIES: dict[str, dict] = {
	'proactive_scan': {
		'description': 'Proactive scan: read-only sweep over every life radar (fridge, bills, follow-through, insurance, school, pets, home, screenings, inbox priority, asset warranties, lab flags, habit due-today, energy spikes, stale grocery items, deadlines, stale reading queue, budget alerts + negative balance, flight fare drops, receipt warranties, hosting RSVPs, missed workouts, nutrition over target, unsettled trip balances, unplanned meals today, due watches) producing severity-ranked findings; runs are recorded.',
		'method': 'run_scan',
		'params': [],
		'deps': [],
		'module': 'capabilities.proactive_scan',
		'class': 'ProactiveScanCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'run_scan': 'write'},
	},
}
