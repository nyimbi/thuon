# core/daily_brief_sections.py
"""Daily-brief section builders extracted from the cap (800-line rule).

Each builder is best-effort: failures return an error-shaped section
instead of breaking the brief. Synthesis helpers render a section
dict to one context part (or None when there is nothing to say).
"""

from __future__ import annotations

import datetime as _dt


def _parse_day(date_str: str) -> _dt.date:
	return _dt.datetime.strptime(str(date_str)[:10], '%Y-%m-%d').date()


def habits_section(date_str: str) -> dict:
	try:
		from core.habit_tracker import HabitTrackerStore

		summary = HabitTrackerStore().summary(today=_parse_day(date_str))
		return {'status': 'ok', **summary}
	except Exception:
		return {'status': 'error', 'habits': [], 'due_today': []}


def followthrough_section(date_str: str) -> dict:
	try:
		from core.meeting_followthrough import MeetingFollowthroughStore

		summary = MeetingFollowthroughStore().radar(
			days=14, today=_parse_day(date_str))
		return {'status': 'ok', **summary}
	except Exception:
		return {'status': 'error', 'overdue': [], 'due_soon': [],
				'overdue_count': 0, 'due_soon_count': 0}


def bills_section(date_str: str) -> dict:
	try:
		from core.bill_calendar import BillCalendarStore

		summary = BillCalendarStore().radar(days=14, today=_parse_day(date_str))
		return {'status': 'ok', **summary}
	except Exception:
		return {'status': 'error', 'overdue': [], 'due_today': [],
				'due_soon': [], 'overdue_count': 0, 'window_total_known': 0.0}


def people_section(date_str: str) -> dict:
	try:
		from core.people import PeopleStore

		store = PeopleStore()
		occasions = store.occasions(days=14)
		overdue = store.overdue_commitments()
		return {'status': 'ok', 'occasions': occasions,
				'occasion_count': len(occasions),
				'overdue_commitments': overdue,
				'overdue_count': len(overdue)}
	except Exception:
		return {'status': 'error', 'occasions': [], 'occasion_count': 0,
				'overdue_commitments': [], 'overdue_count': 0}


def people_part(sec: dict) -> str | None:
	if not sec.get('occasions') and not sec.get('overdue_commitments'):
		return None
	parts = []
	if sec.get('occasions'):
		rows = '; '.join(
			f"{p.get('name')} in {p.get('days_until')}d" for p in sec['occasions'][:3])
		parts.append(f"Birthdays within 14d: {rows}.")
	if sec.get('overdue_commitments'):
		rows = '; '.join(
			f"{c.get('person_name')}: {str(c.get('text') or '')[:50]}"
			for c in sec['overdue_commitments'][:3])
		parts.append(f"Overdue commitments to people ({sec.get('overdue_count', 0)}): {rows}.")
	return 'People: ' + ' '.join(parts)


def proactive_section(date_str: str) -> dict:
	"""Latest proactive-scan findings; best-effort, date-independent."""
	try:
		from core.proactive_scan import ProactiveScanStore

		latest = ProactiveScanStore().latest()
		if latest is None:
			return {'status': 'ok', 'findings': [], 'findings_count': 0,
					'scan_id': None, 'scan_created_at': None}
		return {'status': 'ok', 'findings': latest.get('findings') or [],
				'findings_count': int(latest.get('findings_count') or 0),
				'scan_id': latest.get('id'),
				'scan_created_at': latest.get('created_at')}
	except Exception:
		return {'status': 'error', 'findings': [], 'findings_count': 0,
				'scan_id': None, 'scan_created_at': None}


def proactive_part(sec: dict) -> str | None:
	findings = sec.get('findings') or []
	if not findings:
		return None
	rows = '; '.join(str(f.get('message') or '')[:80] for f in findings[:3])
	return f'Proactive scan: {len(findings)} finding(s). {rows}'


def habits_part(sec: dict) -> str | None:
	if not sec.get('habits'):
		return None
	rows = '; '.join(
		f"{h.get('name')}: streak {h.get('current_streak')}d, "
		f"7d adherence {round(float(h.get('adherence_7d', {}).get('adherence', 0)) * 100)}%"
		for h in sec['habits'][:5])
	return (f'Habits: {rows}. Due today: '
			f"{', '.join(sec.get('due_today') or []) or 'none'}")


def followthrough_part(sec: dict) -> str | None:
	if not sec.get('overdue') and not sec.get('due_soon'):
		return None
	rows = '; '.join(
		f"{a.get('text')[:50]} (owner {a.get('owner') or 'unassigned'}, "
		f"due {a.get('due_date')})"
		for a in (sec.get('overdue') or [])[:3])
	return (f"Follow-through: {sec.get('overdue_count', 0)} overdue, "
			f"{sec.get('due_soon_count', 0)} due within 14d."
			+ (f' Overdue: {rows}' if rows else ''))


def bills_part(sec: dict) -> str | None:
	if not sec.get('overdue') and not sec.get('due_today') \
			and not sec.get('due_soon'):
		return None
	rows = '; '.join(
		f"{b.get('name')} ({b.get('amount')} {b.get('currency') or ''}, "
		f"due {b.get('next_due')})"
		for b in (sec.get('overdue') or [])[:3])
	currency = (sec.get('due_soon') or [{}])[0].get('currency') or ''
	return (f"Bills: {sec.get('overdue_count', 0)} overdue, "
			f"{sec.get('due_today_count', 0)} due today, "
			f"known due within 14d: {sec.get('window_total_known', 0)} {currency}."
			+ (f' Overdue: {rows}' if rows else ''))
