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


class _CondPlatform:
	def __init__(self, count=3):
		self.count = count
		self.calls = []

	def check(self, **kw):
		self.calls.append(('check', kw))
		return {'status': 'success', 'count': self.count}

	def send(self, **kw):
		self.calls.append(('send', kw))
		return {'status': 'success', 'sent': True}


def _cond_runner(platform):
	return PipelineRunner(platform, checkpoint_store=_NoopStore())


def test_when_false_skips_and_complementary_when_chooses():
	platform = _CondPlatform(count=3)
	spec = {'name': 'choice', 'steps': [
		{'name': 'check', 'capability': 'check', 'params': {}},
		{'name': 'branch_a', 'capability': 'send', 'when': '{steps.check.count} > 0', 'params': {}},
		{'name': 'branch_b', 'capability': 'send', 'when': '{steps.check.count} == 0', 'params': {}},
	]}
	result = _cond_runner(platform).run(spec, {})
	assert [c[0] for c in platform.calls] == ['check', 'send']  # branch_b never ran
	assert result['steps']['branch_a']['sent'] is True
	assert result['steps']['branch_b']['skipped'] is True


def test_when_false_with_stop_terminates_flow_successfully():
	platform = _CondPlatform(count=3)
	spec = {'name': 'gated', 'steps': [
		{'name': 'check', 'capability': 'check', 'params': {}},
		{'name': 'gate', 'capability': 'send', 'when': '{steps.check.count} > 100', 'on_false': 'stop', 'params': {}},
		{'name': 'after', 'capability': 'send', 'params': {}},
	]}
	result = _cond_runner(platform).run(spec, {})
	assert [c[0] for c in platform.calls] == ['check']  # nothing after the gate ran
	assert result['status'] == 'stopped'
	assert result['stopped_at'] == 'gate'


def test_when_false_with_fail_aborts():
	platform = _CondPlatform(count=0)
	spec = {'name': 'strict', 'steps': [
		{'name': 'check', 'capability': 'check', 'params': {}},
		{'name': 'must', 'capability': 'send', 'when': '{steps.check.count} > 0', 'on_false': 'fail', 'params': {}},
	]}
	with pytest.raises(RuntimeError, match='condition false'):
		_cond_runner(platform).run(spec, {})


def test_unsafe_condition_syntax_is_rejected():
	platform = _CondPlatform()
	spec = {'name': 'evil', 'steps': [
		{'name': 'check', 'capability': 'check', 'params': {}},
		{'name': 'x', 'capability': 'send', 'when': "{steps.check.count} == len('abc')", 'params': {}},
	]}
	with pytest.raises(ValueError, match='unsupported syntax'):
		_cond_runner(platform).run(spec, {})


def test_in_active_window_boundaries_and_overnight():
	from datetime import datetime

	from core.pipeline_runner import in_active_window

	at = lambda h, m=0: datetime(2026, 12, 13, h, m)
	assert in_active_window('08:00-11:00', at(8, 0)) is True   # start inclusive
	assert in_active_window('08:00-11:00', at(10, 59)) is True
	assert in_active_window('08:00-11:00', at(11, 0)) is False  # end exclusive
	assert in_active_window('08:00-11:00', at(7, 59)) is False
	assert in_active_window('22:00-06:00', at(23, 0)) is True  # overnight wrap
	assert in_active_window('22:00-06:00', at(5, 0)) is True
	assert in_active_window('22:00-06:00', at(12, 0)) is False
	assert in_active_window({'start': '08:00', 'end': '11:00'}, at(9, 0)) is True
	assert in_active_window('', at(3, 0)) is True  # no window = always in
	with pytest.raises(ValueError):
		in_active_window('soon-ish', at(9, 0))


def test_step_outside_active_window_is_skipped():
	from datetime import datetime, timedelta

	now = datetime.now()
	start = (now - timedelta(hours=3)).strftime('%H:%M')
	end = (now - timedelta(hours=2)).strftime('%H:%M')
	platform = _CondPlatform(count=3)
	spec = {'name': 'windowed', 'steps': [
		{'name': 'check', 'capability': 'check', 'params': {}},
		{'name': 'gated', 'capability': 'send', 'active_window': f'{start}-{end}', 'params': {}},
	]}
	result = _cond_runner(platform).run(spec, {})
	assert [c[0] for c in platform.calls] == ['check']
	assert result['steps']['gated']['skipped'] is True
	assert 'outside active window' in result['steps']['gated']['reason']


def test_flow_level_window_gates_steps():
	from datetime import datetime, timedelta

	now = datetime.now()
	start = (now - timedelta(hours=3)).strftime('%H:%M')
	end = (now - timedelta(hours=2)).strftime('%H:%M')
	platform = _CondPlatform(count=3)
	spec = {'name': 'flowwindow', 'active_window': f'{start}-{end}', 'steps': [
		{'name': 'check', 'capability': 'check', 'params': {}},
	]}
	result = _cond_runner(platform).run(spec, {})
	assert platform.calls == []
	assert result['steps']['check']['skipped'] is True


class _FlakyPlatform:
	def __init__(self, failures=1):
		self.failures = failures
		self.calls = []

	def flaky(self, **kw):
		self.calls.append(kw)
		if len(self.calls) <= self.failures:
			raise RuntimeError('boom')
		return {'status': 'success', 'attempt': len(self.calls)}


def test_retry_eventual_success_with_exponential_backoff(monkeypatch):
	sleeps = []
	monkeypatch.setattr('core.pipeline_runner.time.sleep', lambda s: sleeps.append(s))
	platform = _FlakyPlatform(failures=2)
	spec = {'name': 'retrying', 'steps': [
		{'name': 'f', 'capability': 'flaky', 'retry': {'max_attempts': 3, 'delay_s': 2, 'backoff': 'exponential'}, 'params': {}},
	]}
	result = _cond_runner(platform).run(spec, {})
	assert result['steps']['f']['attempt'] == 3
	assert sleeps == [2.0, 4.0]


def test_continue_on_error_records_and_proceeds():
	platform = _CondPlatform()
	platform.check = lambda **kw: (_ for _ in ()).throw(RuntimeError('kaput'))
	spec = {'name': 'tolerant', 'steps': [
		{'name': 'bad', 'capability': 'check', 'continue_on_error': True, 'params': {}},
		{'name': 'good', 'capability': 'send', 'params': {}},
	]}
	result = _cond_runner(platform).run(spec, {})
	assert result['steps']['bad']['status'] == 'error'
	assert result['steps']['bad']['continued'] is True
	assert result['steps']['good']['sent'] is True


def test_for_each_repeats_step_per_item(monkeypatch):
	platform = _CondPlatform(count=3)
	seen_items = []
	orig_send = platform.send

	def _send(**kw):
		seen_items.append(kw.get('payload'))
		return orig_send(**kw)

	platform.send = _send
	spec = {'name': 'looping', 'steps': [
		{'name': 'check', 'capability': 'check', 'params': {}},
		{'name': 'each', 'capability': 'send', 'for_each': '{steps.check.items}',
		 'params': {'payload': '{input.item}'}},
	]}
	platform.check = lambda **kw: {'status': 'success', 'items': ['a', 'b', 'c']}
	result = _cond_runner(platform).run(spec, {})
	assert seen_items == ['a', 'b', 'c']
	assert result['steps']['each']['count'] == 3
	assert len(result['steps']['each']['results']) == 3


def test_sub_workflow_and_error_pipeline(tmp_path, monkeypatch):
	monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
	monkeypatch.setattr('core.pipeline_runner._PIPELINES_DIR', str(tmp_path))
	(tmp_path / 'subby.yaml').write_text(
		'name: subby\nsteps:\n  - name: inner\n    capability: send\n    params: {payload: "{input.msg}"}\n',
		encoding='utf-8')
	(tmp_path / 'errhandler.yaml').write_text(
		'name: errhandler\nsteps:\n  - name: handle\n    capability: send\n    params: {payload: "error-handled"}\n',
		encoding='utf-8')
	platform = _CondPlatform()
	result = _cond_runner(platform).run({'name': 'outer', 'steps': [
		{'name': 'sub', 'capability': 'sub_workflow', 'params': {'pipeline': 'subby', 'inputs': {'msg': 'hello'}}},
	]}, {})
	assert result['steps']['sub']['steps']['inner']['sent'] is True
	assert platform.calls[-1][1].get('payload') == 'hello'

	boom = _CondPlatform()
	boom.check = lambda **kw: (_ for _ in ()).throw(RuntimeError('kaput'))
	try:
		_cond_runner(boom).run({'name': 'outer2', 'on_error_pipeline': 'errhandler', 'steps': [
			{'name': 'bad', 'capability': 'check', 'params': {}},
		]}, {})
		raise AssertionError('expected the original error to propagate')
	except RuntimeError as exc:
		assert 'kaput' in str(exc)
	assert boom.calls and boom.calls[-1][1].get('payload') == 'error-handled'


def test_webhook_trigger_step_injects_inputs():
	platform = _CondPlatform()
	spec = {'name': 'hooked', 'steps': [
		{'name': 'hook', 'capability': 'webhook_trigger', 'params': {}},
		{'name': 'after', 'capability': 'send', 'params': {'payload': '{steps.hook.x}'}},
	]}
	result = _cond_runner(platform).run(spec, {'x': '2+3'})
	assert result['steps']['hook']['trigger'] == 'webhook'
	assert result['steps']['hook']['x'] == '2+3'
	assert platform.calls[-1][1]['payload'] == '2+3'


def test_for_each_when_filters_per_item():
	platform = _CondPlatform()
	platform.check = lambda **kw: {'status': 'success', 'items': [1, 2, 3]}
	seen = []
	orig_send = platform.send

	def _send(**kw):
		seen.append(kw.get('payload'))
		return orig_send(**kw)

	platform.send = _send
	spec = {'name': 'filtered', 'steps': [
		{'name': 'check', 'capability': 'check', 'params': {}},
		{'name': 'each', 'capability': 'send', 'for_each': '{steps.check.items}',
		 'when': '{input.item} > 1', 'params': {'payload': '{input.item}'}},
	]}
	result = _cond_runner(platform).run(spec, {})
	assert seen == ['2', '3']
	assert result['steps']['each']['results'][0]['skipped'] is True
	assert result['steps']['each']['count'] == 3


def test_spec_environment_recorded_on_run_payload():
	platform = _CondPlatform()
	spec = {'name': 'envrun', 'environment': 'staging', 'steps': [
		{'name': 'check', 'capability': 'check', 'params': {}},
	]}
	result = _cond_runner(platform).run(spec, {})
	assert result['environment'] == 'staging'


def test_pipeline_planner_registered_in_facade():
	from thuon import _REGISTRY

	meta = _REGISTRY['pipeline_planner']
	assert meta['module'] == 'capabilities.pipeline_planner'
	assert meta['class'] == 'PipelinePlanner'
	assert meta['method'] == 'plan'
	assert meta['deps'] == ['ai_engine']


def test_s3_destination_puts_payload(monkeypatch, tmp_path):
	import sys
	import types as _types

	put_calls = []

	class _FakeS3:
		def put_object(self, Bucket, Key, Body):
			put_calls.append({'bucket': Bucket, 'key': Key, 'body': Body})

	fake_boto3 = _types.ModuleType('boto3')
	fake_boto3.client = lambda *a, **kw: _FakeS3()
	monkeypatch.setitem(sys.modules, 'boto3', fake_boto3)

	platform = _CondPlatform()
	spec = {'name': 'destpipe', 'destinations': [{'type': 's3', 'bucket': 'my-bucket', 'key': 'runs/x.json'}],
	        'steps': [{'name': 'check', 'capability': 'check', 'params': {}}]}
	result = _cond_runner(platform).run(spec, {})
	assert result['steps']['check']['count'] == 3
	assert put_calls and put_calls[0]['bucket'] == 'my-bucket' and put_calls[0]['key'] == 'runs/x.json'


def test_sub_workflow_depth_guard(tmp_path, monkeypatch):
	monkeypatch.setattr('core.pipeline_runner._PIPELINES_DIR', str(tmp_path))
	(tmp_path / 'selfish.yaml').write_text(
		'name: selfish\nsteps:\n  - name: again\n    capability: sub_workflow\n    params: {pipeline: selfish}\n',
		encoding='utf-8')
	platform = _CondPlatform()
	with pytest.raises(ValueError, match='nesting deeper'):
		_cond_runner(platform).run({'name': 'outer', 'steps': [
			{'name': 'sub', 'capability': 'sub_workflow', 'params': {'pipeline': 'selfish'}},
		]}, {})
