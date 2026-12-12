# tests/ci/test_pipeline_dynamic.py
"""Dynamic pipelines: pipeline_planner compiles a task, pipeline_runner executes it."""

import pytest

from core.pipeline_runner import PipelineRunner
from core.result import ThuonResult


class _NoopStore:
	"""Checkpoint store stand-in so tests never touch the real SQLite file."""

	def start_run(self, *a, **kw) -> str:
		return 'run-1'

	def save_step(self, *a, **kw) -> None:
		pass

	def mark_completed(self, *a, **kw) -> None:
		pass

	def mark_failed(self, *a, **kw) -> None:
		pass

	def get_step_results(self, run_id: str) -> dict:
		return {}

	def resume_run(self, run_id: str) -> dict | None:
		return None


class _FakePlatform:
	def __init__(self, plan=None, results: dict | None = None):
		self.plan = plan
		self.results = results or {}
		self.calls: list[tuple[str, dict]] = []

	def pipeline_planner(self, **kwargs):
		self.calls.append(('pipeline_planner', kwargs))
		return self.plan

	def research_assistant(self, **kwargs):
		self.calls.append(('research_assistant', kwargs))
		return self.results.get('research_assistant', {'summary': 'done'})


class _BarePlatform:
	"""No pipeline_planner attribute at all."""


PLAN = {
	'pipeline_name': 'demo',
	'description': 'demo plan',
	'steps': [
		{
			'name': 'research',
			'capability': 'research_assistant',
			'params': {'research_query': '{input.topic}'},
		},
	],
	'warnings': [],
}


class TestDynamicPipeline:
	def test_compiles_and_executes(self):
		platform = _FakePlatform(plan=PLAN)
		runner = PipelineRunner(platform, checkpoint_store=_NoopStore())

		result = runner.run_dynamic('research AI', {'topic': 'AI'})

		assert platform.calls[0] == (
			'pipeline_planner',
			{'task': 'research AI', 'context': {'topic': 'AI'}, 'max_steps': 10},
		)
		assert ('research_assistant', {'research_query': 'AI'}) in platform.calls
		assert result['summary'] == 'done'

	def test_accepts_thuon_result_plan(self):
		platform = _FakePlatform(plan=ThuonResult(PLAN, 'pipeline_planner'))
		runner = PipelineRunner(platform, checkpoint_store=_NoopStore())

		runner.run_dynamic('research AI')

		assert any(name == 'research_assistant' for name, _ in platform.calls)

	def test_injected_planner_bypasses_platform(self):
		def planner(task, context, max_steps):
			return PLAN

		platform = _FakePlatform()
		runner = PipelineRunner(platform, checkpoint_store=_NoopStore())

		runner.run_dynamic('research AI', planner=planner)

		assert platform.calls[0][0] == 'research_assistant'

	def test_empty_task_rejected(self):
		runner = PipelineRunner(_FakePlatform(plan=PLAN), checkpoint_store=_NoopStore())
		with pytest.raises(AssertionError):
			runner.run_dynamic('')

	def test_empty_plan_rejected(self):
		platform = _FakePlatform(
			plan={'pipeline_name': 'x', 'steps': [], 'warnings': ['no good steps']}
		)
		runner = PipelineRunner(platform, checkpoint_store=_NoopStore())
		with pytest.raises(ValueError, match='no executable steps'):
			runner.run_dynamic('impossible task')

	def test_missing_planner_raises_runtime_error(self):
		runner = PipelineRunner(_BarePlatform(), checkpoint_store=_NoopStore())
		with pytest.raises(RuntimeError, match='pipeline_planner'):
			runner.run_dynamic('anything')

	def test_non_dict_plan_rejected(self):
		runner = PipelineRunner(_FakePlatform(plan=['not', 'a', 'dict']), checkpoint_store=_NoopStore())
		with pytest.raises(ValueError, match='expected a dict'):
			runner.run_dynamic('anything')


def test_pipeline_planner_registered_in_facade():
	from thuon import _REGISTRY

	meta = _REGISTRY['pipeline_planner']
	assert meta['module'] == 'capabilities.pipeline_planner'
	assert meta['class'] == 'PipelinePlanner'
	assert meta['method'] == 'plan'
	assert meta['deps'] == ['ai_engine']
