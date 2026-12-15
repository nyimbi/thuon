# capabilities/HumanResourceManager.py

import datetime as _dt

from core.ai_engine import AIModel
from core.capability_support import (
	clamp,
	persist_record,
	require_date,
	require_text,
	stable_id,
	structured_call,
)
from core.data_handler import DatabaseHandler

_ACCESS_LEVELS = ('read', 'write', 'admin')


def _schedule(raw, start: _dt.date) -> list[dict]:
	items: list[dict] = []
	for item in raw if isinstance(raw, list) else []:
		if not isinstance(item, dict):
			continue
		try:
			day = int(item.get('day') or 0)
		except (TypeError, ValueError):
			day = 0
		day = max(0, day)
		items.append({
			'day': day,
			'date': (start + _dt.timedelta(days=day)).isoformat(),
			'week': item.get('week') or '',
			'activities': item.get('activities') if isinstance(item.get('activities'), list) else [],
			'responsible_party': str(item.get('responsible_party') or ''),
		})
	return sorted(items, key=lambda i: i['day'])


def _goals(raw, start: _dt.date) -> dict:
	out: dict = {}
	raw = raw if isinstance(raw, dict) else {}
	for key, days in (('day_30', 30), ('day_60', 60), ('day_90', 90)):
		value = raw.get(key)
		items = value if isinstance(value, list) else ([value] if value else [])
		goals = []
		for item in items:
			if isinstance(item, dict):
				goal = str(item.get('goal') or item.get('text') or '').strip()
				measure = str(item.get('measure') or item.get('success_measure') or '')
			else:
				goal, measure = str(item).strip(), ''
			if goal:
				goals.append({
					'goal': goal,
					'measure': measure,
					'due_date': (start + _dt.timedelta(days=days)).isoformat(),
				})
		out[key] = goals
	return out


def _access(raw, start_date: str) -> list[dict]:
	out: list[dict] = []
	for item in raw if isinstance(raw, list) else []:
		if isinstance(item, str):
			item = {'system': item}
		if not isinstance(item, dict):
			continue
		system = str(item.get('system') or '').strip()
		if not system:
			continue
		level = str(item.get('access_level') or 'read').lower()
		if level not in _ACCESS_LEVELS:
			# Least privilege is the safe fallback for an unknown level.
			level = 'read'
		out.append({
			'system': system,
			'access_level': level,
			'request_date': str(item.get('request_date') or start_date),
			'owner': str(item.get('owner') or 'IT'),
			'sla_days': int(clamp(item.get('sla_days'), 1, 30, default=2)),
			'status': 'requested',
		})
	return out


def _compliance(raw) -> list[dict]:
	out: list[dict] = []
	for item in raw if isinstance(raw, list) else []:
		if isinstance(item, str):
			item = {'name': item}
		if not isinstance(item, dict):
			continue
		name = str(item.get('name') or item.get('document') or '').strip()
		if not name:
			continue
		try:
			retention = max(0, int(item.get('retention_years') or 7))
		except (TypeError, ValueError):
			retention = 7
		out.append({
			'name': name,
			'jurisdiction': str(item.get('jurisdiction') or ''),
			'retention_years': retention,
			'status': str(item.get('status') or 'pending'),
		})
	return out


def _training(raw) -> list[dict]:
	items = []
	for item in raw if isinstance(raw, list) else []:
		if isinstance(item, dict):
			items.append({**item, 'mandatory': bool(item.get('mandatory', False))})
		elif item:
			items.append({'course_name': str(item), 'mandatory': False})
	return items


class HumanResourceManager:
	def __init__(self, ai_engine: AIModel, data_handler: DatabaseHandler | None = None):
		self.ai_engine = ai_engine
		self.data_handler = data_handler

	def onboard_new_employee(self, employee_name: str, job_title: str, department: str, start_date: str) -> dict:
		require_text(employee_name=employee_name, job_title=job_title, department=department)
		start = require_date('start_date', start_date)

		prompt = (
			f'You are an HR specialist. Create a comprehensive onboarding plan.\n\n'
			f'Employee: {employee_name}\nJob Title: {job_title}\nDepartment: {department}\n'
			f'Start Date: {start_date}\n\n'
			f'Return JSON with keys: manager, employment_type (full_time/part_time/contract), '
			f'onboarding_schedule (list with: day (integer offset from start), week, activities '
			f'(list), responsible_party), required_training (list with: course_name, '
			f'duration_hours, deadline, mandatory (bool)), systems_access_needed (list with: '
			f'system, access_level (read/write/admin), request_date, owner), equipment_checklist '
			f'(list), buddy_program_suggestions, 30_60_90_day_goals (object with day_30, day_60, '
			f'day_90; each a list of {{goal, measure}}), key_contacts (list with: name, role, '
			f'contact_purpose), compliance_requirements (list with: name, jurisdiction, '
			f'retention_years), onboarding_completion_criteria (list).'
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['onboarding_schedule'],
			optional_keys=['required_training', '30_60_90_day_goals', 'systems_access_needed',
			               'compliance_requirements', 'manager', 'employment_type'],
		)

		plan: dict = {
			'employee_id': stable_id(employee_name, department),
			'employee_name': employee_name,
			'job_title': job_title,
			'department': department,
			'start_date': start_date,
			'lifecycle': {
				'stage': 'onboarding',
				'probation_end_date': (start + _dt.timedelta(days=90)).isoformat(),
				'manager': str(result.get('manager') or ''),
				'employment_type': str(result.get('employment_type') or 'full_time'),
			},
			'onboarding_schedule': _schedule(result.get('onboarding_schedule'), start),
			'required_training': _training(result.get('required_training')),
			'systems_access_needed': _access(result.get('systems_access_needed'), start_date),
			'equipment_checklist': result.get('equipment_checklist') or [],
			'buddy_program_suggestions': result.get('buddy_program_suggestions') or '',
			'30_60_90_day_goals': _goals(result.get('30_60_90_day_goals'), start),
			'key_contacts': result.get('key_contacts') or [],
			'compliance_requirements': _compliance(result.get('compliance_requirements')),
			'onboarding_completion_criteria': result.get('onboarding_completion_criteria') or [],
			'status': 'success',
			'warnings': list(result.get('warnings') or []),
		}
		if result.get('status') == 'degraded':
			plan['raw_response'] = result.get('raw_response', '')

		plan['persistence'] = persist_record(
			self.data_handler, 'employees',
			{
				'name': employee_name,
				'job_title': job_title,
				'department': department,
				'start_date': start_date,
			},
			context='human_resource_manager',
		)
		return plan


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'human_resource_manager': {'description': 'Onboards employees with structured plans, training schedules, and 30/60/90-day '
	                'goals.',
	 'method': 'onboard_new_employee',
	 'params': [{'name': 'employee_name', 'type': 'str', 'required': True},
	            {'name': 'job_title', 'type': 'str', 'required': True},
	            {'name': 'department', 'type': 'str', 'required': True},
	            {'name': 'start_date', 'type': 'str', 'required': True}],
	 'deps': ['ai_engine', 'db_handler'],
	 'module': 'capabilities.HumanResourceManager',
	 'class': 'HumanResourceManager',
	 'category': 'hr',
	 'builder': False,
	 'effects': 'write'},
}
