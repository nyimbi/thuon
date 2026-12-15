# capabilities/WorkflowAutomator.py

from core.ai_engine import AIModel
from core.capability_support import (
	clamp,
	require_list,
	require_text,
	stable_id,
	structured_call,
)

_BACKOFFS = ('fixed', 'linear', 'exponential')
_ON_ERROR = ('stop', 'continue', 'branch')
_APPROVAL_HINTS = ('approval', 'approve', 'sign-off', 'signoff', 'human')

_DEFAULT_RETRY = {
	'max_attempts': 3,
	'backoff': 'exponential',
	'initial_delay_seconds': 5,
	'retry_on': ['timeout', 'transient_error'],
}


def _retry_policy(value) -> dict:
	"""Structured retry policy; unparseable model text becomes a note."""
	policy = {**_DEFAULT_RETRY, 'retry_on': list(_DEFAULT_RETRY['retry_on'])}
	if isinstance(value, dict):
		policy['max_attempts'] = int(clamp(value.get('max_attempts'), 1, 10, default=3))
		backoff = str(value.get('backoff') or '').lower()
		if backoff in _BACKOFFS:
			policy['backoff'] = backoff
		policy['initial_delay_seconds'] = int(
			clamp(value.get('initial_delay_seconds'), 0, 3600, default=5)
		)
		retry_on = value.get('retry_on')
		if isinstance(retry_on, list) and retry_on:
			policy['retry_on'] = [str(r) for r in retry_on]
	elif value:
		policy['note'] = str(value)[:300]
	return policy


def _error_handling(value, step_names: set[str]) -> tuple[dict, list[str]]:
	handling = {'on_error': 'stop', 'fallback_step': '', 'notify': True}
	warnings: list[str] = []
	if isinstance(value, dict):
		mode = str(value.get('on_error') or value.get('mode') or '').lower()
		if mode in _ON_ERROR:
			handling['on_error'] = mode
		fallback = str(value.get('fallback_step') or '')
		if fallback:
			if fallback in step_names:
				handling['fallback_step'] = fallback
			else:
				warnings.append(f'dropped unknown fallback step {fallback!r}')
		handling['notify'] = bool(value.get('notify', True))
	elif value:
		handling['note'] = str(value)[:300]
	return handling, warnings


def _topological(steps: list[dict]) -> tuple[list[dict], list[str]]:
	"""Order steps by depends_on, keeping declared order for ties."""
	by_name = {s['step_name']: s for s in steps}
	pending = {s['step_name']: set(s['depends_on']) for s in steps}
	ordered: list[dict] = []
	while pending:
		ready = [name for name in pending if not pending[name]]
		if not ready:
			return steps, ['dependency cycle detected in workflow steps; keeping declared order']
		for name in ready:
			ordered.append(by_name[name])
			del pending[name]
		for deps in pending.values():
			deps.difference_update(ready)
	return ordered, []


def _normalise_steps(raw, workflow_id: str) -> tuple[list[dict], list[str]]:
	warnings: list[str] = []
	steps: list[dict] = []
	seen: set[str] = set()

	for item in raw if isinstance(raw, list) else []:
		if not isinstance(item, dict):
			warnings.append('dropped non-object workflow step')
			continue
		name = str(item.get('step_name') or item.get('name') or '').strip()
		if not name:
			warnings.append('dropped workflow step without a name')
			continue
		if name.lower() in seen:
			warnings.append(f'duplicate step {name!r} removed')
			continue
		seen.add(name.lower())

		deps = item.get('depends_on')
		step = dict(item)
		step['step_name'] = name
		step['action_type'] = str(item.get('action_type') or 'task')
		step['depends_on'] = (
			[str(d) for d in deps] if isinstance(deps, list)
			else ([str(deps)] if deps else [])
		)
		step['retry_policy'] = _retry_policy(item.get('retry_policy'))
		step['timeout_seconds'] = int(clamp(item.get('timeout_seconds'), 1, 86400, default=300))
		requires_approval = any(
			hint in f"{step['action_type']} {name}".lower() for hint in _APPROVAL_HINTS
		)
		step['requires_approval'] = requires_approval
		step['checkpoint'] = bool(item.get('checkpoint', False)) or requires_approval
		steps.append(step)

	# Dependencies: drop unknown and self references, then order.
	names = {s['step_name'] for s in steps}
	for step in steps:
		kept = []
		for dep in step['depends_on']:
			if dep == step['step_name']:
				warnings.append(f'step {step["step_name"]}: dropped self-dependency')
			elif dep not in names:
				warnings.append(f'step {step["step_name"]}: dropped unknown dependency {dep!r}')
			else:
				kept.append(dep)
		step['depends_on'] = kept

	steps, order_warnings = _topological(steps)
	warnings += order_warnings

	# Error handling only after the final step names are known.
	for step in steps:
		step['error_handling'], eh_warnings = _error_handling(
			step.get('error_handling'), names
		)
		warnings += eh_warnings

	for i, step in enumerate(steps, 1):
		step['step_number'] = i
		step['idempotency_key'] = f'{workflow_id}:{i}:{stable_id(step["step_name"])}'
	return steps, warnings


def _normalise_decisions(raw, step_names: set[str]) -> tuple[list[dict], list[str]]:
	decisions: list[dict] = []
	warnings: list[str] = []
	for item in raw if isinstance(raw, list) else []:
		if not isinstance(item, dict):
			continue
		condition = str(item.get('condition') or '').strip()
		if not condition:
			continue
		branches = {}
		for key in ('true_branch', 'false_branch'):
			target = str(item.get(key) or '')
			if target and target not in step_names:
				warnings.append(f'decision {condition!r}: dropped unknown {key} {target!r}')
				target = ''
			branches[key] = target
		decisions.append({'condition': condition, **branches})
	return decisions, warnings


class WorkflowAutomator:
	def __init__(self, ai_engine: AIModel):
		self.ai_engine = ai_engine

	def create_workflow(self, workflow_name: str, description: str, triggers: list, actions: list) -> dict:
		require_text(workflow_name=workflow_name, description=description)
		require_list('triggers', triggers)
		require_list('actions', actions)

		triggers_str = '\n'.join(f'- {t}' for t in triggers)
		actions_str = '\n'.join(f'- {a}' for a in actions)
		prompt = (
			f'You are a workflow automation architect. Design a detailed automated workflow.\n\n'
			f'Workflow Name: {workflow_name}\nDescription: {description}\n'
			f'Triggers:\n{triggers_str}\nActions:\n{actions_str}\n\n'
			f'Return JSON with keys: trigger_conditions (list with: trigger_type, condition, '
			f'data_inputs (list)), workflow_steps (list with: step_name, action_type, '
			f'depends_on (list of step names), input_mapping, output_mapping, retry_policy '
			f'(object: max_attempts, backoff, initial_delay_seconds, retry_on), error_handling '
			f'(object: on_error (stop/continue/branch), fallback_step, notify), timeout_seconds, '
			f'decision_nodes (list with: condition, true_branch, false_branch), data_flow '
			f'(description), integration_requirements (list), monitoring_alerts (list), '
			f'estimated_time_saved_hours_per_month.'
		)
		result = structured_call(
			self.ai_engine, prompt,
			required_keys=['workflow_steps'],
			optional_keys=['decision_nodes', 'trigger_conditions'],
		)

		workflow_id = stable_id(workflow_name)
		steps, warnings = _normalise_steps(result.get('workflow_steps'), workflow_id)
		step_names = {s['step_name'] for s in steps}
		decisions, decision_warnings = _normalise_decisions(result.get('decision_nodes'), step_names)
		warnings += decision_warnings + list(result.get('warnings') or [])

		depended_on = {d for s in steps for d in s['depends_on']}
		workflow: dict = {
			'workflow_id': workflow_id,
			'workflow_name': workflow_name,
			'description': description,
			'trigger_conditions': result.get('trigger_conditions') or [
				{'trigger_type': 'manual', 'condition': str(t), 'data_inputs': []} for t in triggers
			],
			'workflow_steps': steps,
			'decision_nodes': decisions,
			'entry_steps': [s['step_name'] for s in steps if not s['depends_on']],
			'terminal_steps': [s['step_name'] for s in steps if s['step_name'] not in depended_on],
			'approval_steps': [s['step_name'] for s in steps if s['requires_approval']],
			'checkpoint_steps': [s['step_name'] for s in steps if s['checkpoint']],
			'data_flow': result.get('data_flow') or '',
			'integration_requirements': result.get('integration_requirements') or [],
			'monitoring_alerts': result.get('monitoring_alerts') or [],
			'estimated_time_saved_hours_per_month': result.get('estimated_time_saved_hours_per_month'),
			'trigger_count': len(triggers),
			'action_count': len(actions),
			'portable_spec': {
				'version': 2,
				'triggers': triggers,
				'steps': [
					{
						'step_number': s['step_number'],
						'step_name': s['step_name'],
						'action_type': s['action_type'],
						'depends_on': s['depends_on'],
						'retry_policy': s['retry_policy'],
						'error_handling': s['error_handling'],
						'timeout_seconds': s['timeout_seconds'],
						'idempotency_key': s['idempotency_key'],
						'checkpoint': s['checkpoint'],
					}
					for s in steps
				],
				'decisions': decisions,
			},
			'status': 'success' if result.get('status') == 'success' else 'degraded',
			'warnings': warnings,
		}
		if result.get('status') == 'degraded':
			workflow['raw_response'] = result.get('raw_response', '')
		return workflow


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'workflow_automator': {'description': 'Designs automated workflow definitions with triggers, actions, and decision '
	                'nodes.',
	 'method': 'create_workflow',
	 'params': [{'name': 'workflow_name', 'type': 'str', 'required': True},
	            {'name': 'description', 'type': 'str', 'required': True},
	            {'name': 'triggers', 'type': 'list', 'required': True},
	            {'name': 'actions', 'type': 'list', 'required': True}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.WorkflowAutomator',
	 'class': 'WorkflowAutomator',
	 'category': 'strategy',
	 'builder': False,
	 'effects': 'write'},
}
