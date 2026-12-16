# capabilities/ProjectTaskManager.py

import datetime as _dt
import json

from core.ai_engine import AIModel
from core.capability_support import (
	CapabilityInputError,
	persist_record,
	require_date,
	require_list,
	require_text,
	stable_id,
	structured_call,
)
from core.data_handler import DatabaseHandler

_VALID_STATUS = ('todo', 'in_progress', 'blocked', 'done')
# Kanban state groups, as Plane/OpenProject model them.
_STATE_GROUPS = {
	'todo': 'unstarted',
	'in_progress': 'started',
	'blocked': 'started',
	'done': 'completed',
}


def _normalise_tasks(raw, team_names: list[str]) -> tuple[list[dict], list[str]]:
	warnings: list[str] = []
	tasks: list[dict] = []
	if not isinstance(raw, list):
		return tasks, ['model returned no task list']

	seen: set[str] = set()
	for i, item in enumerate(raw):
		if not isinstance(item, dict):
			warnings.append(f'dropped non-object task at index {i}')
			continue
		original = str(item.get('task_id') or stable_id(item.get('name') or f'task-{i + 1}'))
		task_id = original
		suffix = 2
		while task_id in seen:
			task_id = f'{original}-{suffix}'
			suffix += 1
		if task_id != original:
			warnings.append(f'duplicate task id {original!r} renamed to {task_id!r}')
		seen.add(task_id)

		status = str(item.get('status') or 'todo').strip().lower()
		if status not in _VALID_STATUS:
			warnings.append(f'task {task_id}: unknown status {status!r} replaced with todo')
			status = 'todo'

		try:
			hours = max(0.0, float(item.get('estimated_hours') or 0))
		except (TypeError, ValueError):
			hours = 0.0
			warnings.append(f'task {task_id}: non-numeric estimated_hours reset to 0')

		deps = item.get('dependencies') or []
		assignee = str(item.get('assignee') or '')
		if assignee and team_names and not any(
			name.lower() in assignee.lower() or assignee.lower() in name.lower()
			for name in team_names
		):
			warnings.append(f'task {task_id}: assignee {assignee!r} is not a team member')
		tasks.append({
			'task_id': task_id,
			'name': str(item.get('name') or task_id),
			'description': str(item.get('description') or ''),
			'assignee': assignee,
			'priority': str(item.get('priority') or 'medium'),
			'estimated_hours': hours,
			'dependencies': [str(d) for d in deps if str(d)] if isinstance(deps, list) else [],
			'parent_task_id': str(item.get('parent_task_id') or ''),
			'status': status,
			'state_group': _STATE_GROUPS[status],
		})
	return tasks, warnings


def _has_cycle(start: str, graph: dict[str, list[str]]) -> bool:
	stack: list[tuple[str, iter]] = [(start, iter(graph[start]))]
	seen = {start}
	while stack:
		node, children = stack[-1]
		for nxt in children:
			if nxt == start:
				return True
			if nxt not in seen:
				seen.add(nxt)
				stack.append((nxt, iter(graph[nxt])))
				break
		else:
			stack.pop()
	return False


def _repair_dependencies(tasks: list[dict]) -> list[str]:
	warnings: list[str] = []
	ids = {t['task_id'] for t in tasks}
	for task in tasks:
		kept = []
		for dep in task['dependencies']:
			if dep == task['task_id']:
				warnings.append(f'task {task["task_id"]}: dropped self-dependency')
			elif dep not in ids:
				warnings.append(f'task {task["task_id"]}: dropped unknown dependency {dep!r}')
			else:
				kept.append(dep)
		task['dependencies'] = kept

	graph = {t['task_id']: list(t['dependencies']) for t in tasks}
	for task in tasks:
		guard = 0
		while graph[task['task_id']] and _has_cycle(task['task_id'], graph) and guard < 20:
			dropped = graph[task['task_id']].pop()
			warnings.append(
				f'task {task["task_id"]}: dropped dependency {dropped!r} to break a cycle'
			)
			guard += 1
		task['dependencies'] = graph[task['task_id']]
	return warnings


def _normalise_hierarchy(tasks: list[dict]) -> list[str]:
	"""Validate parent links: existing, not self, and acyclic."""
	warnings: list[str] = []
	by_id = {t['task_id']: t for t in tasks}

	for task in tasks:
		parent = task['parent_task_id']
		if parent == task['task_id']:
			warnings.append(f'task {task["task_id"]}: dropped self-parent')
			task['parent_task_id'] = ''
		elif parent and parent not in by_id:
			warnings.append(f'task {task["task_id"]}: dropped unknown parent {parent!r}')
			task['parent_task_id'] = ''

	for task in tasks:
		seen = {task['task_id']}
		node = task['parent_task_id']
		while node:
			if node in seen:
				warnings.append(
					f'task {task["task_id"]}: dropped parent '
					f'{task["parent_task_id"]!r} to break hierarchy cycle'
				)
				task['parent_task_id'] = ''
				break
			seen.add(node)
			node = by_id[node]['parent_task_id']
	return warnings


def _hierarchy_map(tasks: list[dict]) -> dict[str, list[str]]:
	children: dict[str, list[str]] = {}
	for task in tasks:
		if task['parent_task_id']:
			children.setdefault(task['parent_task_id'], []).append(task['task_id'])
	return children


def _critical_path(tasks: list[dict]) -> tuple[list[str], float]:
	"""Longest dependency chain by estimated hours (Gantt-style scheduling)."""
	by_id = {t['task_id']: t for t in tasks}
	remaining = {t['task_id']: set(t['dependencies']) for t in tasks}
	order: list[str] = []
	while remaining:
		ready = [name for name in remaining if not remaining[name]]
		if not ready:
			return [], 0.0
		for name in ready:
			order.append(name)
			del remaining[name]
		for deps in remaining.values():
			deps.difference_update(ready)

	finish: dict[str, float] = {}
	chain: dict[str, list[str]] = {}
	for task_id in order:
		best, best_chain = 0.0, []
		for dep in by_id[task_id]['dependencies']:
			if finish[dep] > best:
				best, best_chain = finish[dep], chain[dep]
		finish[task_id] = round(best + by_id[task_id]['estimated_hours'], 2)
		chain[task_id] = best_chain + [task_id]

	if not order:
		return [], 0.0
	end = max(order, key=lambda name: finish[name])
	return chain[end], finish[end]


class ProjectTaskManager:
	def __init__(self, ai_engine: AIModel, data_handler: DatabaseHandler | None = None):
		self.ai_engine = ai_engine
		self.data_handler = data_handler

	def create_project(self, project_name: str, description: str, team_members: list, deadline: str) -> dict:
		require_text(project_name=project_name, description=description)
		require_list('team_members', team_members)
		deadline_date = require_date('deadline', deadline)
		if deadline_date < _dt.date.today():
			raise CapabilityInputError('deadline must not be in the past')

		team_names = [
			str(m.get('name') if isinstance(m, dict) else m).strip()
			for m in team_members
		]
		team_names = [name for name in team_names if name]

		prompt = (
			f'You are a project management expert. Create a detailed project plan.\n\n'
			f'Project: {project_name}\nDescription: {description}\n'
			f'Team: {", ".join(str(m) for m in team_members)}\nDeadline: {deadline}\n\n'
			f'Return JSON with keys: project_name, description, '
			f'team_members (list with: name, role, responsibilities (list)), '
			f'milestones (list with: name, due_date, deliverables (list), owner), '
			f'tasks (list with: task_id, name, description, assignee, priority, '
			f'estimated_hours, dependencies (list of task_ids), parent_task_id, status), '
			f'risks (list with: risk, probability, impact, mitigation), '
			f'communication_plan (meeting_cadence, reporting_format, escalation_path), '
			f'success_criteria (list), project_health_indicators (list).'
		)
		result = structured_call(self.ai_engine, prompt, required_keys=['tasks'], optional_keys=['milestones'])

		warnings = list(result.get('warnings') or [])
		tasks, task_warnings = _normalise_tasks(result.get('tasks'), team_names)
		warnings += task_warnings
		warnings += _repair_dependencies(tasks)
		warnings += _normalise_hierarchy(tasks)

		by_id = {t['task_id']: t for t in tasks}
		for task in tasks:
			task['blocked_by'] = [
				dep for dep in task['dependencies'] if by_id[dep]['status'] != 'done'
			]
		critical_path, critical_hours = _critical_path(tasks)

		milestones = result.get('milestones')
		if not isinstance(milestones, list) or not milestones:
			milestones = [{
				'name': 'Delivery',
				'due_date': deadline,
				'deliverables': [t['name'] for t in tasks],
				'owner': '',
			}]

		project: dict = {
			'project_id': stable_id(project_name),
			'project_name': project_name,
			'description': description,
			'team_members': team_members,
			'deadline': deadline,
			'milestones': milestones,
			'tasks': tasks,
			'task_hierarchy': _hierarchy_map(tasks),
			'blocked_tasks': [t['task_id'] for t in tasks if t['blocked_by']],
			'critical_path': critical_path,
			'critical_path_hours': critical_hours,
			'risks': result.get('risks') or [],
			'communication_plan': result.get('communication_plan') or {},
			'success_criteria': result.get('success_criteria') or [],
			'project_health_indicators': result.get('project_health_indicators') or [],
			'estimated_total_hours': round(sum(t['estimated_hours'] for t in tasks), 2),
			'status': 'success',
			'warnings': warnings,
		}
		if result.get('status') == 'degraded':
			project['raw_response'] = result.get('raw_response', '')

		project['persistence'] = persist_record(
			self.data_handler, 'projects',
			{
				'name': project_name,
				'description': description,
				'deadline': deadline,
				'team_members': json.dumps(team_members),
				'status': 'active',
			},
			context='project_task_manager',
		)
		return project

	def forecast_milestones(self, milestones: str = '', today: str = '') -> dict:
		"""Deterministic pace forecast per milestone (no LLM).

		Spec: 'Name|start|due|pct_complete;…' — returns per-milestone
		progress vs linear expectation, status, completion
		probability band, and projected completion date.
		"""
		require_text(milestones=milestones)
		from core.okr_forecast import forecast_items, parse_milestones

		try:
			day = _dt.date.fromisoformat(str(today)[:10]) if str(today or '').strip() \
				else _dt.date.today()
			items = parse_milestones(str(milestones))
			if not items:
				return {'status': 'error', 'error': 'no milestones parsed from spec'}
			out = forecast_items(items, today=day)
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', **out}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'project_task_manager': {'description': 'Creates project plans with tasks, milestones, risk register, and team '
	                'assignments.',
	 'method': 'create_project',
	 'params': [{'name': 'project_name', 'type': 'str', 'required': True},
	            {'name': 'description', 'type': 'str', 'required': True},
	            {'name': 'team_members', 'type': 'list', 'required': True},
	            {'name': 'deadline', 'type': 'str', 'required': True}],
	 'deps': ['ai_engine', 'db_handler'],
	 'module': 'capabilities.ProjectTaskManager',
	 'class': 'ProjectTaskManager',
	 'category': 'hr',
	 'builder': False,
	 'effects': 'write',
	 'method_effects': {'forecast_milestones': 'read'}},
}
