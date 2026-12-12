# tests/ci/test_hr_sota.py
"""HR onboarding: lifecycle, calendar-aware schedule, objectives, access, compliance."""

import datetime as _dt
import json

from capabilities.HumanResourceManager import HumanResourceManager

START = '2027-01-05'
START_DATE = _dt.date(2027, 1, 5)

_PAYLOAD = {
	'manager': 'Grace',
	'employment_type': 'contract',
	'onboarding_schedule': [
		{'day': 14, 'activities': ['team intro']},
		{'day': 1, 'activities': ['laptop'], 'responsible_party': 'IT'},
	],
	'systems_access_needed': [
		{'system': 'GitHub', 'access_level': 'ADMIN'},
		{'system': 'Payroll', 'access_level': 'bogus', 'sla_days': 99},
		{'system': 'Email'},
		'Slack',
		{'system': ''},
	],
	'required_training': [{'course_name': 'Security', 'mandatory': 'yes'}],
	'30_60_90_day_goals': {
		'day_30': [{'goal': 'learn', 'measure': 'pass quiz'}],
		'day_60': 'ship',
	},
	'compliance_requirements': [
		'Background check',
		{'name': 'Right to work', 'jurisdiction': 'KE', 'retention_years': -2},
	],
}


class _FakeAI:
	def __init__(self, payload: dict):
		self.payload = json.dumps(payload)

	def generate_text(self, prompt: str, generation_parameters: dict | None = None) -> str:
		return self.payload


def _plan() -> dict:
	return HumanResourceManager(_FakeAI(_PAYLOAD)).onboard_new_employee(
		'Ana Lima', 'Engineer', 'R&D', START,
	)


def _plus(days: int) -> str:
	return (START_DATE + _dt.timedelta(days=days)).isoformat()


class TestLifecycle:
	def test_lifecycle_block(self):
		lifecycle = _plan()['lifecycle']
		assert lifecycle == {
			'stage': 'onboarding',
			'probation_end_date': _plus(90),
			'manager': 'Grace',
			'employment_type': 'contract',
		}


class TestSchedule:
	def test_offsets_become_dates_and_are_sorted(self):
		schedule = _plan()['onboarding_schedule']
		assert [item['day'] for item in schedule] == [1, 14]
		assert schedule[0]['date'] == _plus(1)
		assert schedule[1]['date'] == _plus(14)
		assert schedule[0]['responsible_party'] == 'IT'


class TestObjectives:
	def test_goals_have_measures_and_due_dates(self):
		goals = _plan()['30_60_90_day_goals']
		assert goals['day_30'] == [{
			'goal': 'learn', 'measure': 'pass quiz', 'due_date': _plus(30),
		}]
		assert goals['day_60'] == [{
			'goal': 'ship', 'measure': '', 'due_date': _plus(60),
		}]
		assert goals['day_90'] == []


class TestAccessProvisioning:
	def test_least_privilege_defaults_and_clamps(self):
		access = _plan()['systems_access_needed']
		by_system = {item['system']: item for item in access}
		assert set(by_system) == {'GitHub', 'Payroll', 'Email', 'Slack'}

		assert by_system['GitHub']['access_level'] == 'admin'
		assert by_system['Payroll']['access_level'] == 'read'   # unknown -> least privilege
		assert by_system['Payroll']['sla_days'] == 30           # clamped
		assert by_system['Email']['access_level'] == 'read'
		assert by_system['Email']['owner'] == 'IT'
		assert by_system['Email']['request_date'] == START
		assert by_system['Slack'] == {
			'system': 'Slack', 'access_level': 'read', 'request_date': START,
			'owner': 'IT', 'sla_days': 2, 'status': 'requested',
		}


class TestCompliance:
	def test_records_normalised(self):
		# string entries and negative retention are both normalised
		items = _plan()['compliance_requirements']
		assert items[0] == {
			'name': 'Background check', 'jurisdiction': '',
			'retention_years': 7, 'status': 'pending',
		}
		assert items[1] == {
			'name': 'Right to work', 'jurisdiction': 'KE',
			'retention_years': 0, 'status': 'pending',
		}

	def test_training_mandatory_is_boolean(self):
		training = _plan()['required_training']
		assert training[0]['mandatory'] is True
