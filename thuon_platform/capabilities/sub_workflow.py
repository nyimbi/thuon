# capabilities/sub_workflow.py
"""Sub-workflow node: run another saved pipeline as one step.

Inside a pipeline the runner intercepts capability `sub_workflow`
(and step key `pipeline:`) and recurses with the live platform +
depth guard. This class implements the standalone path (direct API /
chat calls) with a small facade shim over the capability registry.
"""

import importlib
import json

from core.bundle import pipelines_dir
from core.capability_support import require_text


class _Proxy:
	def __init__(self, cap_name: str, cfg: dict):
		self._cap = cap_name
		self._cfg = cfg

	def _instance(self):
		cls = getattr(importlib.import_module(self._cfg['module']), self._cfg['class'])
		return cls()

	def _gate(self, method_name: str, kwargs: dict) -> dict | None:
		# Same effects policy as every other dispatch seam: this proxy
		# backs standalone sub-workflow and ai_agent tool calls.
		from core.approvals import get_approval_store
		from core.effects_policy import evaluate

		decision, reason = evaluate(self._cap, method_name, self._cfg, get_approval_store())
		if decision == 'allow':
			return None
		if decision == 'block':
			return {'status': 'error', 'error': reason, 'blocked_always_you': True}
		pending = get_approval_store().create(
			f'Irreversible action pending approval: {self._cap}.{method_name} ({reason})')
		return {'status': 'pending_approval', 'approval_id': pending.id, 'error': reason}

	def __call__(self, **kwargs):
		gate = self._gate(str(self._cfg['method']), kwargs)
		if gate is not None:
			return gate
		inst = self._instance()
		fn = getattr(inst, self._cfg['method'])
		raw = fn(**kwargs)
		return raw if isinstance(raw, dict) else {'result': raw}

	def __getattr__(self, method_name):
		if method_name.startswith('_'):
			raise AttributeError(method_name)

		def _call(**kwargs):
			gate = self._gate(method_name, kwargs)
			if gate is not None:
				return gate
			inst = self._instance()
			raw = getattr(inst, method_name)(**kwargs)
			return raw if isinstance(raw, dict) else {'result': raw}

		return _call


class _PlatformShim:
	def __getattr__(self, cap_name):
		# The thuon facade registry is a subset; fall back to the full
		# web registry so every registered capability resolves here too.
		cfg = None
		try:
			from thuon import _REGISTRY

			cfg = _REGISTRY.get(cap_name)
		except Exception:
			cfg = None
		if cfg is None:
			from core.registry import CAPABILITY_REGISTRY

			cfg = CAPABILITY_REGISTRY.get(cap_name)
		if cfg is None:
			raise AttributeError(cap_name)
		return _Proxy(cap_name, cfg)


def _parse_inputs(value) -> dict:
	if isinstance(value, dict):
		return value
	if isinstance(value, str) and value.strip():
		try:
			parsed = json.loads(value)
			return parsed if isinstance(parsed, dict) else {'value': parsed}
		except Exception:
			return {'value': value}
	return {}


class SubWorkflowCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def run(self, pipeline: str = '', inputs: str = '') -> dict:
		require_text(pipeline=pipeline)
		import yaml as _yaml

		from core.pipeline_runner import PipelineRunner

		name = str(pipeline).strip()
		spec = None
		for ext in ('.yaml', '.yml'):
			path = pipelines_dir() / f'{name}{ext}'
			if path.exists():
				spec = _yaml.safe_load(path.read_text(encoding='utf-8'))
				break
		if not spec:
			return {'status': 'error', 'error': f'pipeline {name!r} not found'}
		result = PipelineRunner(_PlatformShim()).run(spec, _parse_inputs(inputs))
		data = result.to_dict() if hasattr(result, 'to_dict') else result
		return data if isinstance(data, dict) else {'result': data}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'sub_workflow': {'description': 'Run another saved pipeline as a single step (inputs as JSON object). Nesting up '
	                'to 5 deep; the runner intercepts this capability in pipelines.',
	 'method': 'run',
	 'params': [{'name': 'pipeline',
	             'type': 'str',
	             'required': True,
	             'default': '',
	             'description': 'Saved pipeline name (data/pipelines/<name>.yaml)'},
	            {'name': 'inputs',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'JSON object of workflow inputs for the sub-pipeline'}],
	 'deps': [],
	 'module': 'capabilities.sub_workflow',
	 'class': 'SubWorkflowCap',
	 'category': 'dev',
	 'builder': True,
	 'effects': 'write'},
}
