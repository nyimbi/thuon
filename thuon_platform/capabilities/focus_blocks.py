# capabilities/focus_blocks.py
"""Focus blocks: timebox tasks into calendar gaps.

Busy time comes from the shared CalendarStore (same treatment as
scheduler_assistant). Tasks are explicit specs
(``Title|estimate_min|due_date|priority;…``) or pulled from the
task store with a default estimate per task.
"""

import datetime as _dt

from core.capability_support import clamp, require_text
from core.focus_blocks import FocusBlocksStore, parse_tasks, plan_blocks


class FocusBlocksCap:
	def __init__(self, store: FocusBlocksStore | None = None,
				 calendar_store=None, task_store=None):
		self._store = store or FocusBlocksStore()
		self._calendar_store = calendar_store
		self._task_store = task_store

	def _cal(self):
		if self._calendar_store is not None:
			return self._calendar_store
		from core.calendar_store import get_calendar_store

		return get_calendar_store()

	def _busy(self) -> list[tuple[_dt.datetime, _dt.datetime]]:
		from capabilities.scheduler_assistant import _calendar_busy

		return _calendar_busy(self._cal())

	def _run_plan(self, tasks: list[dict], day: _dt.date, block_minutes: int,
				  work_start: int, work_end: int, horizon: int) -> dict:
		result = plan_blocks(tasks, self._busy(), day, horizon_days=horizon,
							 block_minutes=block_minutes,
							 work_start=work_start, work_end=work_end)
		stored = self._store.add_blocks(result['blocks'])
		return {'status': 'success', 'planned': len(stored),
				'blocks': stored, 'unscheduled': result['unscheduled']}

	def plan_day(self, tasks: str = '', date: str = '', block_minutes: str = '25',
				 work_start: str = '9', work_end: str = '17',
				 horizon_days: str = '5') -> dict:
		require_text(tasks=tasks, date=date)
		try:
			day = _dt.date.fromisoformat(str(date)[:10])
		except ValueError:
			return {'status': 'error',
					'error': f'invalid date (want YYYY-MM-DD): {date!r}'}
		parsed = parse_tasks(str(tasks))
		if not parsed:
			return {'status': 'error', 'error': 'no tasks parsed from spec'}
		return self._run_plan(parsed, day,
							  int(clamp(block_minutes, 5, 480, default=25)),
							  int(clamp(work_start, 0, 23, default=9)),
							  int(clamp(work_end, 1, 24, default=17)),
							  int(clamp(horizon_days, 1, 31, default=5)))

	def plan_from_tasks(self, date: str = '', estimate_minutes: str = '25',
						block_minutes: str = '25') -> dict:
		require_text(date=date)
		try:
			day = _dt.date.fromisoformat(str(date)[:10])
		except ValueError:
			return {'status': 'error',
					'error': f'invalid date (want YYYY-MM-DD): {date!r}'}
		store = self._task_store
		if store is None:
			from core.task_store import TaskStore

			store = TaskStore()
		est = int(clamp(estimate_minutes, 1, 1440, default=25))
		tasks = [{'title': str(t.get('title') or ''), 'estimate_minutes': est,
				  'due_date': str(t.get('due_date') or '')[:10],
				  'priority': int(t.get('priority') or 3),
				  'task_id': str(t.get('id') or '')}
				 for t in (store.all() or []) if str(t.get('title') or '').strip()]
		if not tasks:
			return {'status': 'error', 'error': 'no pending tasks in task store'}
		return self._run_plan(tasks, day,
							  int(clamp(block_minutes, 5, 480, default=25)),
							  9, 17, 5)

	def list_blocks(self, date: str = '') -> dict:
		require_text(date=date)
		items = self._store.blocks_on(str(date))
		return {'status': 'success', 'count': len(items), 'blocks': items}

	def mark_block(self, block_id: str = '', status: str = 'done') -> dict:
		require_text(block_id=block_id)
		try:
			if not self._store.set_status(block_id, status):
				return {'status': 'error',
						'error': f'unknown block_id: {block_id}'}
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', 'block_id': block_id, 'block_status': status}

	def day_summary(self, date: str = '') -> dict:
		require_text(date=date)
		return {'status': 'success', **self._store.day_summary(str(date))}


CAPABILITIES: dict[str, dict] = {
	'focus_blocks': {
		'description': 'Focus blocks: timebox tasks (explicit estimates or pulled from the task store) into free calendar gaps inside a work window, split into focus blocks and never past deadlines; unscheduled remainder reported.',
		'method': 'list_blocks',
		'params': [{'name': 'date', 'type': 'str', 'required': True, 'default': ''}],
		'deps': [],
		'module': 'capabilities.focus_blocks',
		'class': 'FocusBlocksCap',
		'category': 'personal',
		'builder': True,
		'effects': 'read',
		'method_effects': {'plan_day': 'write', 'plan_from_tasks': 'write',
						   'mark_block': 'write'},
	},
}
