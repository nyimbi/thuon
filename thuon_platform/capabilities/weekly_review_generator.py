"""
Generates an executive weekly review: pipeline, financials, tasks, risks, wins.
Aggregates data from RFP tracker, task store, calendar, and memory — no inputs required.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta
from typing import Any

from core.capability_support import require_date, structured_call, text_engine


class WeeklyReviewGenerator:
	def __init__(self, ai_engine: Any, company_profile: Any | None = None) -> None:
		self._ai      = ai_engine
		self._profile = company_profile

	def generate(self, week_ending: str = '') -> dict[str, Any]:
		"""
		Generate a comprehensive weekly review.
		week_ending: ISO date string (defaults to last Friday).
		"""
		if not week_ending:
			today = date.today()
			days_since_friday = (today.weekday() - 4) % 7
			last_friday = today - timedelta(days=days_since_friday)
			week_ending = last_friday.isoformat()
		else:
			require_date('week_ending', week_ending)

		self._unavailable: list[str] = []
		week_start = (date.fromisoformat(week_ending) - timedelta(days=6)).isoformat()

		# Gather data from all stores
		context_parts: list[str] = []

		# RFP pipeline
		rfp_summary = self._gather_rfp_context()
		if rfp_summary:
			context_parts.append(f'## RFP PIPELINE\n{rfp_summary}')

		# Tasks
		task_summary = self._gather_task_context()
		if task_summary:
			context_parts.append(f'## TASKS\n{task_summary}')

		# Calendar upcoming
		cal_summary = self._gather_calendar_context()
		if cal_summary:
			context_parts.append(f'## UPCOMING DATES\n{cal_summary}')

		# Memory context
		memory_summary = self._gather_memory_context()
		if memory_summary:
			context_parts.append(f'## RECENT ACTIVITY / CONTEXT\n{memory_summary}')

		# Decisions & obligations follow-through
		decisions_summary = self._gather_decisions_context()
		if decisions_summary:
			context_parts.append(f'## DECISIONS & OBLIGATIONS\n{decisions_summary}')

		# Life context: habits, follow-ups, bills, latest proactive scan
		life_summary = self._gather_life_context()
		if life_summary:
			context_parts.append(f'## LIFE & COMMITMENTS\n{life_summary}')

		# Company context
		company_context = ''
		if self._profile:
			try:
				company_context = self._profile.get_context('pipeline revenue staffing')[:600]
			except Exception as exc:
				self._unavailable.append(f'company_profile: {exc}')

		context_block = '\n\n'.join(context_parts) if context_parts else 'No data available yet.'

		prompt = f"""Generate a comprehensive executive weekly review.

Week ending: {week_ending}
Week start: {week_start}

COMPANY CONTEXT:
{company_context or 'Not configured'}

CURRENT DATA:
{context_block}

Generate a structured weekly review in JSON format:
{{
  "week_ending": "{week_ending}",
  "headline": "one-sentence characterization of the week",
  "wins": ["notable achievements this week"],
  "pipeline": {{
    "summary": "2-3 sentence pipeline status",
    "active_rfps": 0,
    "upcoming_deadlines": ["deadline description"],
    "opportunities_added": 0,
    "opportunities_advanced": 0
  }},
  "tasks": {{
    "completed_this_week": 0,
    "overdue": 0,
    "due_next_week": 0,
    "top_priorities": ["task 1", "task 2", "task 3"]
  }},
  "upcoming_key_dates": [
    {{"date": "YYYY-MM-DD", "event": "description", "action_required": "what to do"}}
  ],
  "risks_and_blockers": [
    {{"risk": "description", "severity": "high|medium|low", "mitigation": "what to do about it"}}
  ],
  "focus_next_week": ["top 3 priorities for next week"],
  "metrics_snapshot": {{
    "rfps_active": 0,
    "tasks_pending": 0,
    "tasks_overdue": 0,
    "days_until_next_deadline": null
  }},
  "notes": "any additional context or observations"
}}

Return only the JSON object."""

		response = structured_call(
			text_engine(self._ai), prompt,
			required_keys=['headline', 'pipeline', 'tasks'],
			optional_keys=['wins', 'risks_and_blockers', 'metrics_snapshot', 'focus_next_week'],
		)
		return self._normalise(response, week_ending, week_start)

	def _normalise(self, result: dict, week_ending: str, week_start: str) -> dict[str, Any]:
		"""Force deterministic fields and bound the model-written ones."""
		def _count(value) -> int:
			try:
				return max(0, int(value))
			except (TypeError, ValueError):
				return 0

		def _list(value) -> list:
			return value if isinstance(value, list) else []

		pipeline = result.get('pipeline') if isinstance(result.get('pipeline'), dict) else {}
		tasks = result.get('tasks') if isinstance(result.get('tasks'), dict) else {}
		metrics = result.get('metrics_snapshot') if isinstance(result.get('metrics_snapshot'), dict) else {}

		risks = []
		for risk in _list(result.get('risks_and_blockers')):
			if not isinstance(risk, dict):
				continue
			severity = str(risk.get('severity') or 'medium').lower()
			risks.append({**risk, 'severity': severity if severity in ('high', 'medium', 'low') else 'medium'})

		out: dict[str, Any] = {
			'week_ending': week_ending,
			'week_start':  week_start,
			'headline':    str(result.get('headline') or 'Weekly review'),
			'wins':        _list(result.get('wins')),
			'pipeline': {
				'summary':               str(pipeline.get('summary') or ''),
				'active_rfps':           _count(pipeline.get('active_rfps')),
				'upcoming_deadlines':    _list(pipeline.get('upcoming_deadlines')),
				'opportunities_added':   _count(pipeline.get('opportunities_added')),
				'opportunities_advanced': _count(pipeline.get('opportunities_advanced')),
			},
			'tasks': {
				'completed_this_week': _count(tasks.get('completed_this_week')),
				'overdue':             _count(tasks.get('overdue')),
				'due_next_week':       _count(tasks.get('due_next_week')),
				'top_priorities':      _list(tasks.get('top_priorities')),
			},
			'upcoming_key_dates':   [e for e in _list(result.get('upcoming_key_dates')) if isinstance(e, dict)],
			'risks_and_blockers':   risks,
			'focus_next_week':      _list(result.get('focus_next_week')),
			'metrics_snapshot': {
				'rfps_active':              _count(metrics.get('rfps_active')),
				'tasks_pending':            _count(metrics.get('tasks_pending')),
				'tasks_overdue':            _count(metrics.get('tasks_overdue')),
				'days_until_next_deadline': metrics.get('days_until_next_deadline'),
			},
			'notes':     str(result.get('notes') or ''),
			'status':    'success' if result.get('status') == 'success' else 'degraded',
			'unavailable_sources': self._unavailable,
		}
		if result.get('status') == 'degraded':
			out['raw_response'] = result.get('raw_response', '')
		return out

	def _gather_rfp_context(self) -> str:
		try:
			from core.rfp_tracker import get_rfp_tracker
			tracker = get_rfp_tracker()
			records = tracker.all()
			if not records:
				return 'No RFPs tracked yet.'
			lines = []
			active_statuses = {'discovered', 'evaluating', 'awaiting_strategy', 'responding', 'in_review'}
			for r in records:
				if r.status.value in active_statuses:
					deadline = f" | Deadline: {r.deadline}" if r.deadline else ''
					lines.append(f"- [{r.status.value}] {r.title} ({r.issuer}){deadline}")
			return '\n'.join(lines) if lines else 'No active RFPs.'
		except Exception as exc:
			self._unavailable.append('rfp_tracker: ' + str(exc))
			return ''

	def _gather_task_context(self) -> str:
		try:
			from core.task_store import get_task_store
			store = get_task_store()
			stats = store.stats()
			overdue = store.overdue()
			due_soon = store.due_soon(days=7)
			lines = [
				f"Pending: {stats['pending']} | In Progress: {stats['in_progress']} | "
				f"Completed: {stats['completed']} | Overdue: {stats['overdue']}"
			]
			if overdue:
				lines.append('OVERDUE:')
				lines.extend(f"  - {t['title']} (was due {t['due_date']})" for t in overdue[:5])
			if due_soon:
				lines.append('DUE THIS WEEK:')
				lines.extend(f"  - {t['title']} (due {t['due_date']})" for t in due_soon[:5])
			return '\n'.join(lines)
		except Exception as exc:
			self._unavailable.append('task_store: ' + str(exc))
			return ''

	def _gather_calendar_context(self) -> str:
		try:
			from core.calendar_store import get_calendar_store
			cal = get_calendar_store()
			upcoming = cal.upcoming(days=14)
			if not upcoming:
				return 'No upcoming events in next 14 days.'
			lines = []
			for ev in upcoming[:8]:
				icon = ev['_type_meta']['icon']
				lines.append(f"- {ev['date']}: {icon} {ev['title']}")
			return '\n'.join(lines)
		except Exception as exc:
			self._unavailable.append('calendar_store: ' + str(exc))
			return ''

	def _gather_decisions_context(self) -> str:
		try:
			from capabilities.decision_log import DecisionStore
			from core.obligations import ObligationStore

			today = date.today().isoformat()
			obl = ObligationStore()
			obl.sweep_lapsed(today)
			comp = obl.compliance()
			lines = [
				f"Obligation compliance: {comp['compliance_pct']}% "
				f"({comp['done']}/{comp['total']} done, {comp['lapsed']} lapsed, {comp['open']} open)"
			]
			for d in DecisionStore().list(status='open', limit=50):
				if d.get('review_at'):
					lines.append(
						f"- decision review {d['review_at']}: {str(d.get('decision') or '')[:80]}")
			for ob in obl.open_obligations()[:10]:
				lines.append(
					f"- open obligation (due {ob.get('due_date') or 'no date'}): {ob.get('title')}")
			return '\n'.join(lines)
		except Exception as exc:
			self._unavailable.append('decisions_context: ' + str(exc))
			return ''

	def _gather_life_context(self) -> str:
		"""Habits + meeting follow-ups + bills + latest proactive scan.

		Best-effort per sub-source: one failing store degrades to a
		note in _unavailable, never an exception (same pattern as the
		other gatherers). Returns '' when every source is empty.
		"""
		lines: list[str] = []
		try:
			from core.habit_tracker import HabitTrackerStore

			summary = HabitTrackerStore().summary()
			for h in (summary.get('habits') or [])[:5]:
				adh = (h.get('adherence_7d') or {}).get('adherence')
				lines.append(
					f"- habit {h.get('name')}: streak {h.get('current_streak')}d, "
					f"7d adherence {adh}")
			if summary.get('due_today'):
				lines.append(f"- habits due today: {', '.join(summary['due_today'])}")
		except Exception as exc:
			self._unavailable.append('habits_context: ' + str(exc))
		try:
			from core.meeting_followthrough import MeetingFollowthroughStore

			r = MeetingFollowthroughStore().radar(days=14)
			if r.get('overdue_count') or r.get('due_soon_count'):
				lines.append(
					f"- follow-ups: {r.get('overdue_count', 0)} overdue, "
					f"{r.get('due_soon_count', 0)} due within 14d")
				for a in (r.get('overdue') or [])[:3]:
					lines.append(f"  - OVERDUE {a.get('text')} "
								 f"(owner {a.get('owner') or 'unassigned'})")
		except Exception as exc:
			self._unavailable.append('followthrough_context: ' + str(exc))
		try:
			from core.bill_calendar import BillCalendarStore

			r = BillCalendarStore().radar(days=14)
			if r.get('overdue_count') or r.get('due_today_count') \
					or r.get('due_soon_count'):
				lines.append(
					f"- bills: {r.get('overdue_count', 0)} overdue, "
					f"{r.get('due_today_count', 0)} due today, "
					f"known due within 14d: {r.get('window_total_known', 0)}")
		except Exception as exc:
			self._unavailable.append('bills_context: ' + str(exc))
		try:
			from core.proactive_scan import ProactiveScanStore

			latest = ProactiveScanStore().latest()
			if latest and latest.get('findings'):
				lines.append(f"- proactive scan: {len(latest['findings'])} finding(s)")
				for f in latest['findings'][:3]:
					lines.append(f"  - [{f.get('severity')}] {f.get('message')}")
		except Exception as exc:
			self._unavailable.append('proactive_context: ' + str(exc))
		return '\n'.join(lines)

	def _gather_memory_context(self) -> str:
		try:
			from core.memory_store import get_memory_store
			ms = get_memory_store()
			episodes = ms.recent_episodes(limit=8)
			if not episodes:
				return ''
			return '\n'.join(f"- [{e['type']}] {e['content'][:150]}" for e in episodes)
		except Exception as exc:
			self._unavailable.append('memory_store: ' + str(exc))
			return ''

	@staticmethod
	def _parse_json(text: str) -> dict[str, Any]:
		text = text.strip()
		m = re.search(r'\{.*\}', text, re.DOTALL)
		if m:
			try:
				return json.loads(m.group())
			except json.JSONDecodeError:
				pass
		return {'headline': 'Weekly review generated', 'notes': text[:1000]}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'weekly_review_generator': {'description': 'Generate an executive weekly review aggregating RFP pipeline, tasks, calendar, '
	                'and memory.',
	 'method': 'generate',
	 'params': [{'name': 'week_ending', 'type': 'string', 'required': False, 'default': ''}],
	 'deps': ['ai_engine', 'company_profile'],
	 'module': 'capabilities.weekly_review_generator',
	 'class': 'WeeklyReviewGenerator',
	 'category': 'research',
	 'builder': False,
	 'effects': 'write'},
}
