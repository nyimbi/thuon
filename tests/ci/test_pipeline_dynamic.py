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


class _FakeGoogleWorkspace:
	def __init__(self):
		self.calls = []

	def calendar_create_meeting(self, summary, start, end, calendar_id='primary', description=''):
		self.calls.append(('calendar_create_meeting', {'summary': summary, 'start': start, 'end': end}))
		return {'status': 'success', 'meet_link': 'https://meet.google.com/abc-defg-hij'}

	def gmail_send(self, to, subject, body='', cc=''):
		self.calls.append(('gmail_send', {'to': to, 'subject': subject, 'body': body}))
		return {'status': 'success', 'id': 'msg-1'}


class _SchedulingPlatform:
	def __init__(self):
		self.google_workspace = _FakeGoogleWorkspace()


def test_pipeline_step_method_dispatch_schedules_meet_and_emails_link():
	"""A `method:` step calls that named method, and later steps can
	interpolate its result ({steps.meet.meet_link}) — the schedule-a-Meet
	pipeline shape, with Zoom/Teams as drop-in methods on their caps."""
	platform = _SchedulingPlatform()
	runner = PipelineRunner(platform, checkpoint_store=_NoopStore())
	spec = {
		'name': 'schedule_meeting',
		'steps': [
			{'name': 'meet', 'capability': 'google_workspace', 'method': 'calendar_create_meeting',
			 'params': {'summary': '{input.summary}', 'start': '{input.start}', 'end': '{input.end}',
			            'description': '{input.description}'}},
			{'name': 'announce', 'capability': 'google_workspace', 'method': 'gmail_send',
			 'params': {'to': '{input.attendees}', 'subject': 'Meeting: {input.summary}',
			            'body': 'Join: {steps.meet.meet_link}'}},
		],
	}
	result = runner.run(spec, {
		'summary': 'Sprint review', 'start': '2026-12-20T09:00:00Z', 'end': '2026-12-20T09:30:00Z',
		'description': 'Weekly', 'attendees': 'team@example.com',
	})
	calls = platform.google_workspace.calls
	assert calls[0][0] == 'calendar_create_meeting'
	assert calls[0][1]['summary'] == 'Sprint review'
	assert calls[1][0] == 'gmail_send'
	assert calls[1][1]['body'] == 'Join: https://meet.google.com/abc-defg-hij'
	assert result is not None


def test_pipeline_step_unknown_method_raises():
	platform = _SchedulingPlatform()
	runner = PipelineRunner(platform, checkpoint_store=_NoopStore())
	spec = {'name': 'bad', 'steps': [
		{'name': 'meet', 'capability': 'google_workspace', 'method': 'nope_method', 'params': {}},
	]}
	with pytest.raises(ValueError, match='has no method'):
		runner.run(spec, {})


def test_step_delay_before_s_waits_before_executing(monkeypatch):
	"""delay_before_s (builder connection timing / YAML) pauses before
	the step runs; zero/absent delay never sleeps."""
	sleeps = []
	monkeypatch.setattr('core.pipeline_runner.time.sleep', lambda s: sleeps.append(s))
	platform = _FakePlatform()
	runner = PipelineRunner(platform, checkpoint_store=_NoopStore())
	spec = {
		'name': 'timed', 'steps': [
			{'name': 'first', 'capability': 'research_assistant', 'params': {'research_query': 'a'}},
			{'name': 'second', 'capability': 'research_assistant', 'delay_before_s': 7,
			 'params': {'research_query': 'b'}},
		],
	}
	runner.run(spec, {})
	assert sleeps == [7.0]


def test_pipeline_planner_registered_in_facade():
	from thuon import _REGISTRY

	meta = _REGISTRY['pipeline_planner']
	assert meta['module'] == 'capabilities.pipeline_planner'
	assert meta['class'] == 'PipelinePlanner'
	assert meta['method'] == 'plan'
	assert meta['deps'] == ['ai_engine']
