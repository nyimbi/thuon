# tests/ci/test_workflow_automator_sota.py
"""WorkflowAutomator: structured retries, error policy, DAG ordering, checkpoints."""

import json

from capabilities.WorkflowAutomator import WorkflowAutomator


class _FakeAI:
	def __init__(self, payload):
		self.payload = json.dumps(payload) if not isinstance(payload, str) else payload

	def generate_text(self, prompt: str, generation_parameters: dict | None = None) -> str:
		return self.payload


def _run(steps, **extra):
	payload = {'workflow_steps': steps, **extra}
	return WorkflowAutomator(_FakeAI(payload)).create_workflow('Nightly Sync', 'Sync data', ['cron'], ['notify'])


class TestWorkflowDefaults:
	def test_step_defaults_are_structured(self):
		wf = _run([{'step_name': 'fetch'}])
		step = wf['workflow_steps'][0]
		assert step['retry_policy'] == {
			'max_attempts': 3, 'backoff': 'exponential',
			'initial_delay_seconds': 5, 'retry_on': ['timeout', 'transient_error'],
		}
		assert step['error_handling'] == {'on_error': 'stop', 'fallback_step': '', 'notify': True}
		assert step['timeout_seconds'] == 300
		assert step['idempotency_key'] == 'nightly-sync:1:fetch'
		assert step['checkpoint'] is False

	def test_retry_policy_is_clamped(self):
		wf = _run([{
			'step_name': 'fetch',
			'retry_policy': {
				'max_attempts': 99, 'backoff': 'bogus',
				'initial_delay_seconds': -5, 'retry_on': ['rate_limit'],
			},
		}])
		retry = wf['workflow_steps'][0]['retry_policy']
		assert retry['max_attempts'] == 10
		assert retry['backoff'] == 'exponential'
		assert retry['initial_delay_seconds'] == 0
		assert retry['retry_on'] == ['rate_limit']

	def test_unparseable_retry_text_becomes_note(self):
		wf = _run([{'step_name': 'fetch', 'retry_policy': 'exponential backoff max 5'}])
		retry = wf['workflow_steps'][0]['retry_policy']
		assert retry['max_attempts'] == 3
		assert retry['note'] == 'exponential backoff max 5'


class TestWorkflowOrdering:
	def test_dependencies_determine_order(self):
		wf = _run([
			{'step_name': 'C', 'depends_on': ['B']},
			{'step_name': 'A'},
			{'step_name': 'B', 'depends_on': ['A']},
		])
		names = [s['step_name'] for s in wf['workflow_steps']]
		assert names == ['A', 'B', 'C']
		assert [s['step_number'] for s in wf['workflow_steps']] == [1, 2, 3]
		assert wf['entry_steps'] == ['A']
		assert wf['terminal_steps'] == ['C']

	def test_cycle_is_reported_and_declared_order_kept(self):
		wf = _run([
			{'step_name': 'A', 'depends_on': ['B']},
			{'step_name': 'B', 'depends_on': ['A']},
		])
		assert [s['step_name'] for s in wf['workflow_steps']] == ['A', 'B']
		assert any('cycle' in w for w in wf['warnings'])

	def test_unknown_and_self_dependencies_dropped(self):
		wf = _run([{'step_name': 'A', 'depends_on': ['A', 'ghost']}])
		assert wf['workflow_steps'][0]['depends_on'] == []
		assert any('self-dependency' in w for w in wf['warnings'])
		assert any('unknown dependency' in w for w in wf['warnings'])


class TestWorkflowApprovals:
	def test_approval_steps_are_checkpointed(self):
		wf = _run([
			{'step_name': 'draft', 'action_type': 'task'},
			{'step_name': 'manager approval', 'action_type': 'approval'},
		])
		approval = wf['workflow_steps'][1]
		assert approval['requires_approval'] is True
		assert approval['checkpoint'] is True
		assert wf['approval_steps'] == ['manager approval']
		assert wf['checkpoint_steps'] == ['manager approval']

	def test_error_policy_fallback_validated(self):
		wf = _run([
			{'step_name': 'A', 'error_handling': {'on_error': 'branch', 'fallback_step': 'B'}},
			{'step_name': 'B'},
			{'step_name': 'C', 'error_handling': {'on_error': 'nonsense', 'fallback_step': 'ghost'}},
		])
		assert wf['workflow_steps'][0]['error_handling']['fallback_step'] == 'B'
		assert wf['workflow_steps'][2]['error_handling']['on_error'] == 'stop'
		assert wf['workflow_steps'][2]['error_handling']['fallback_step'] == ''
		assert any('unknown fallback step' in w for w in wf['warnings'])


class TestWorkflowPortableSpec:
	def test_spec_version_2_carries_operational_fields(self):
		wf = _run([{'step_name': 'fetch', 'depends_on': []}])
		spec = wf['portable_spec']
		assert spec['version'] == 2
		step = spec['steps'][0]
		assert set(step) >= {
			'step_number', 'step_name', 'action_type', 'depends_on', 'retry_policy',
			'error_handling', 'timeout_seconds', 'idempotency_key', 'checkpoint',
		}

	def test_degraded_workflow_is_labelled(self):
		wf = WorkflowAutomator(_FakeAI('not json')).create_workflow('W', 'D', ['t'], ['a'])
		assert wf['status'] == 'degraded'
		assert wf['workflow_steps'] == []
		assert wf['raw_response'] == 'not json'
