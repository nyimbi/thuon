# tests/ci/test_business_capabilities_upgrade.py
"""SOTA upgrades for the six thinnest business capabilities."""

import json

import pytest

from core.capability_support import CapabilityInputError
from capabilities.FinancialAccountant import FinancialAccountant
from capabilities.ProjectTaskManager import ProjectTaskManager
from capabilities.CustomerRelationshipManager import CustomerRelationshipManager
from capabilities.HumanResourceManager import HumanResourceManager
from capabilities.DataIntegrator import DataIntegrator
from capabilities.WorkflowAutomator import WorkflowAutomator


class _FakeAI:
	def __init__(self, response: str = ''):
		self.response = response
		self.prompts: list[str] = []

	def generate_text(self, prompt: str, generation_parameters: dict | None = None) -> str:
		self.prompts.append(prompt)
		return self.response


class _Handler:
	def __init__(self, fail: bool = False):
		self.rows: list[tuple[str, dict]] = []
		self.fail = fail

	def insert_data(self, table: str, data: dict) -> None:
		if self.fail:
			raise RuntimeError('db down')
		self.rows.append((table, data))


# ── financial_accountant ─────────────────────────────────────────────────────

class TestFinancialAccountant:
	def _invoice(self, ai, handler=None):
		return FinancialAccountant(ai, data_handler=handler).create_invoice(
			customer_id='cust-1',
			invoice_items=[
				{'description': 'Consulting', 'quantity': 2, 'unit_price': 100, 'tax_rate': 0.16},
				{'description': 'Hosting', 'quantity': 1, 'unit_price': 50},
			],
			invoice_date='2026-12-12',
			due_date='2027-01-11',
		)

	def test_money_is_recomputed_not_trusted(self):
		ai = _FakeAI(json.dumps({
			'line_items': [{'description': 'Consulting day'}],
			'subtotal': 1, 'total_amount': 999, 'discount_amount': 10,
			'currency': 'KES', 'payment_terms': 'Net 15', 'invoice_status': 'sent',
		}))
		inv = self._invoice(ai)

		assert inv['line_items'][0]['line_total'] == 200.0
		assert inv['line_items'][0]['tax_amount'] == 32.0
		assert inv['line_items'][1]['line_total'] == 50.0
		assert inv['subtotal'] == 250.0
		assert inv['tax_amount'] == 32.0
		assert inv['discount_amount'] == 10.0
		assert inv['total_amount'] == 272.0        # not the model's 999
		assert inv['invoice_number'].startswith('INV-20261212-')
		assert inv['currency'] == 'KES'

	def test_due_date_before_invoice_date_rejected(self):
		with pytest.raises(CapabilityInputError):
			FinancialAccountant(_FakeAI('{}')).create_invoice(
				'c', [{'quantity': 1, 'unit_price': 1}], '2026-12-12', '2026-12-01',
			)

	def test_invalid_item_rejected(self):
		with pytest.raises(CapabilityInputError):
			FinancialAccountant(_FakeAI('{}')).create_invoice(
				'c', [{'quantity': 0, 'unit_price': 5}], '2026-12-12', '2026-12-20',
			)

	def test_degraded_llm_still_produces_correct_totals(self):
		inv = self._invoice(_FakeAI('not json at all'))
		assert inv['status'] == 'success'
		assert inv['raw_response'] == 'not json at all'
		assert inv['total_amount'] == 282.0  # 250 + 32, no discount

	def test_persistence_failure_is_reported(self):
		inv = self._invoice(_FakeAI('{"line_items": []}'), _Handler(fail=True))
		assert inv['persistence'] == {'saved': False, 'table': 'invoices', 'error': 'db down'}


# ── project_task_manager ─────────────────────────────────────────────────────

class TestProjectTaskManager:
	def _tasks(self):
		return json.dumps({'tasks': [
			{'task_id': 'a', 'name': 'A', 'estimated_hours': '5', 'dependencies': ['b', 'zzz'], 'status': 'weird'},
			{'task_id': 'a', 'name': 'A2', 'estimated_hours': 3, 'dependencies': ['a'], 'status': 'done'},
			{'task_id': 'b', 'name': 'B', 'estimated_hours': 2, 'dependencies': ['a'], 'status': 'in_progress'},
		]})

	def test_tasks_are_normalised_and_cycles_broken(self):
		project = ProjectTaskManager(_FakeAI(self._tasks())).create_project(
			'Launch', 'Ship it', ['Ana', 'Bo'], '2030-01-01',
		)
		ids = [t['task_id'] for t in project['tasks']]
		assert len(ids) == len(set(ids)) == 3
		assert project['tasks'][1]['task_id'] == 'a-2'
		assert project['tasks'][0]['status'] == 'todo'
		assert project['estimated_total_hours'] == 10.0
		assert any('unknown dependency' in w for w in project['warnings'])
		assert any('cycle' in w for w in project['warnings'])
		assert project['project_id'] == 'launch'

	def test_past_deadline_rejected(self):
		with pytest.raises(CapabilityInputError):
			ProjectTaskManager(_FakeAI('{}')).create_project('P', 'D', ['x'], '2000-01-01')

	def test_persistence_failure_is_reported(self):
		project = ProjectTaskManager(_FakeAI(self._tasks()), _Handler(fail=True)).create_project(
			'Launch', 'Ship it', ['Ana'], '2030-01-01',
		)
		assert project['persistence']['saved'] is False
		assert project['persistence']['error'] == 'db down'


# ── customer_relationship_manager ───────────────────────────────────────────

class TestCustomerRelationshipManager:
	def test_profile_is_normalised(self):
		ai = _FakeAI(json.dumps({
			'key_pain_points': ['slow onboarding'],
			'buying_signals': 'high intent',
			'account_health_score': 150,
			'relationship_stage': 'bogus',
			'recommended_next_actions': ['call them'],
		}))
		handler = _Handler()
		profile = CustomerRelationshipManager(ai, handler).create_customer_profile(
			'Acme Corp', {'email': 'not-an-email'}, 'Manufacturing',
		)
		assert profile['customer_id'] == 'acme-corp'
		assert profile['account_health_score'] == 100.0
		assert profile['relationship_stage'] == 'prospect'
		assert profile['buying_signals'] == ['high intent']
		assert profile['next_activities'][0]['action'] == 'call them'
		assert any('malformed' in w for w in profile['warnings'])
		assert handler.rows[0][0] == 'customers'
		assert profile['persistence']['saved'] is True

	def test_missing_contact_details_rejected(self):
		with pytest.raises(CapabilityInputError):
			CustomerRelationshipManager(_FakeAI('{}')).create_customer_profile('A', 'x', 'Y')


# ── human_resource_manager ──────────────────────────────────────────────────

class TestHumanResourceManager:
	def test_plan_is_normalised(self):
		ai = _FakeAI(json.dumps({
			'onboarding_schedule': [
				{'day': 30, 'activities': ['review'], 'responsible_party': 'HR'},
				{'day': 1, 'activities': ['laptop'], 'responsible_party': 'IT'},
			],
			'required_training': [{'course_name': 'Security', 'mandatory': 'yes'}],
			'30_60_90_day_goals': {'day_30': 'learn', 'day_60': ['ship'], 'day_90': []},
		}))
		handler = _Handler()
		plan = HumanResourceManager(ai, handler).onboard_new_employee(
			'Ana', 'Engineer', 'R&D', '2027-01-05',
		)
		assert [s['day'] for s in plan['onboarding_schedule']] == [1, 30]
		assert plan['required_training'][0]['mandatory'] is True
		goals = plan['30_60_90_day_goals']
		assert [g['goal'] for g in goals['day_30']] == ['learn']
		assert [g['goal'] for g in goals['day_60']] == ['ship']
		assert goals['day_90'] == []
		assert goals['day_30'][0]['due_date'] == '2027-02-04'
		assert plan['employee_id'] == 'ana-r-d'
		assert plan['persistence']['saved'] is True

	def test_invalid_date_rejected(self):
		with pytest.raises(CapabilityInputError):
			HumanResourceManager(_FakeAI('{}')).onboard_new_employee(
				'Ana', 'Engineer', 'R&D', 'January 5th',
			)


# ── data_integrator ────────────────────────────────────────────────────────

class TestDataIntegrator:
	def test_nested_secrets_are_redacted_before_prompting(self):
		ai = _FakeAI(json.dumps({
			'schema_discovery': [
				{'name': 'orders', 'fields': ['id', 'total'], 'record_count_estimate': '-3'},
				{'fields': ['no-name']},
			],
		}))
		plan = DataIntegrator(ai).connect_to_data_source(
			'Warehouse', 'postgres',
			{
				'host': 'db.internal',
				'password': 'hunter2',
				'auth': {'api_key': 'k-123', 'nested': {'secret': 's-456'}},
			},
		)
		prompt = ai.prompts[0]
		for secret in ('hunter2', 'k-123', 's-456'):
			assert secret not in prompt
		assert plan['connection_id'] == 'warehouse-postgres'
		assert plan['schema_discovery'] == [
			{'name': 'orders', 'fields': ['id', 'total'], 'record_count_estimate': 0},
		]
		assert set(plan['redacted_fields']) == {'password', 'auth.api_key', 'auth.nested.secret'}
		assert plan['simulated'] is True

	def test_empty_parameters_rejected(self):
		with pytest.raises(CapabilityInputError):
			DataIntegrator(_FakeAI('{}')).connect_to_data_source('W', 'pg', {})

	def test_degraded_output_is_labelled(self):
		plan = DataIntegrator(_FakeAI('nope')).connect_to_data_source('W', 'pg', {'host': 'h'})
		assert plan['status'] == 'degraded'
		assert plan['raw_response'] == 'nope'


# ── workflow_automator ─────────────────────────────────────────────────────

class TestWorkflowAutomator:
	def test_steps_are_renumbered_deduped_and_defaulted(self):
		ai = _FakeAI(json.dumps({
			'workflow_steps': [
				{'step_name': 'fetch'},
				{'step_name': 'fetch'},
				{'name': 'parse'},
			],
			'decision_nodes': [
				{'condition': 'ok?', 'true_branch': 'parse', 'false_branch': 'ghost'},
			],
		}))
		wf = WorkflowAutomator(ai).create_workflow(
			'Nightly sync', 'Sync data', ['cron 2am'], ['fetch', 'parse'],
		)
		assert [s['step_name'] for s in wf['workflow_steps']] == ['fetch', 'parse']
		assert [s['step_number'] for s in wf['workflow_steps']] == [1, 2]
		assert wf['workflow_steps'][0]['retry_policy']
		assert wf['decision_nodes'][0]['false_branch'] == ''
		assert any('duplicate step' in w for w in wf['warnings'])
		assert any('unknown false_branch' in w for w in wf['warnings'])
		assert wf['workflow_id'] == 'nightly-sync'
		assert wf['portable_spec']['version'] == 2
		assert wf['trigger_count'] == 1 and wf['action_count'] == 2

	def test_empty_triggers_rejected(self):
		with pytest.raises(CapabilityInputError):
			WorkflowAutomator(_FakeAI('{}')).create_workflow('W', 'D', [], ['a'])
