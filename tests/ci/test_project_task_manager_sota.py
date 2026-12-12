# tests/ci/test_project_task_manager_sota.py
"""Project plans: hierarchy, Kanban state groups, blocked-by, critical path."""

import json

from capabilities.ProjectTaskManager import ProjectTaskManager

_TASKS = [
	{'task_id': 'A', 'name': 'Discovery', 'estimated_hours': 5, 'status': 'done', 'assignee': 'Ana'},
	{'task_id': 'B', 'name': 'Build', 'estimated_hours': 3, 'dependencies': ['A'],
	 'parent_task_id': 'A', 'assignee': 'Bo'},
	{'task_id': 'C', 'name': 'Launch', 'estimated_hours': 4, 'dependencies': ['B'],
	 'parent_task_id': 'ghost', 'assignee': 'Zed'},
	{'task_id': 'D', 'name': 'Docs', 'estimated_hours': 1, 'parent_task_id': 'D',
	 'status': 'in_progress'},
]


class _FakeAI:
	def __init__(self, tasks: list[dict]):
		self.payload = json.dumps({'tasks': tasks})

	def generate_text(self, prompt: str, generation_parameters: dict | None = None) -> str:
		return self.payload


def _project(tasks: list[dict] | None = None) -> dict:
	return ProjectTaskManager(_FakeAI(tasks if tasks is not None else _TASKS)).create_project(
		'Launch', 'Ship it', ['Ana', 'Bo'], '2030-01-01',
	)


def _by_id(project: dict) -> dict:
	return {t['task_id']: t for t in project['tasks']}


class TestHierarchy:
	def test_parent_links_validated(self):
		project = _project()
		by_id = _by_id(project)
		assert by_id['B']['parent_task_id'] == 'A'
		assert by_id['C']['parent_task_id'] == ''
		assert by_id['D']['parent_task_id'] == ''
		assert project['task_hierarchy'] == {'A': ['B']}
		assert any('unknown parent' in w for w in project['warnings'])
		assert any('self-parent' in w for w in project['warnings'])

	def test_hierarchy_cycle_broken(self):
		project = _project([
			{'task_id': 'E', 'parent_task_id': 'F'},
			{'task_id': 'F', 'parent_task_id': 'E'},
		])
		assert any('hierarchy cycle' in w for w in project['warnings'])
		assert sum(1 for t in project['tasks'] if t['parent_task_id']) == 1


class TestStateGroups:
	def test_status_maps_to_kanban_group(self):
		by_id = _by_id(_project())
		assert by_id['A']['state_group'] == 'completed'
		assert by_id['B']['state_group'] == 'unstarted'
		assert by_id['D']['state_group'] == 'started'


class TestBlockedBy:
	def test_only_incomplete_dependencies_block(self):
		project = _project()
		by_id = _by_id(project)
		assert by_id['B']['blocked_by'] == []      # A is done
		assert by_id['C']['blocked_by'] == ['B']
		assert project['blocked_tasks'] == ['C']


class TestCriticalPath:
	def test_longest_chain_by_hours(self):
		project = _project()
		assert project['critical_path'] == ['A', 'B', 'C']
		assert project['critical_path_hours'] == 12.0

	def test_empty_when_no_tasks(self):
		project = _project([])
		assert project['critical_path'] == []
		assert project['critical_path_hours'] == 0.0


class TestAssignees:
	def test_unknown_assignee_warns(self):
		project = _project()
		assert any("assignee 'Zed'" in w for w in project['warnings'])
		assert not any("assignee 'Ana'" in w for w in project['warnings'])
