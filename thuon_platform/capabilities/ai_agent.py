# capabilities/ai_agent.py
"""In-flow AI agent node (n8n AI Agent-style): model + tools in one step.

The agent runs a bounded JSON-action loop: given a task and an explicit
allow-list of capability tools, the model replies with either
{"action":"tool","capability":<name>,"params":{...}} or
{"action":"finish","result":<any>}. Tool results are fed back as
observations. `memory` carries a plain-text scratchpad in and out so
downstream steps (or a later agent node) can continue the thread.
"""

import json
import re

from core.capability_support import clamp, require_text, text_engine


def _tool_catalog(names: list[str]) -> str:
	lines = []
	registry = {}
	try:
		from core.registry import CAPABILITY_REGISTRY

		registry = CAPABILITY_REGISTRY
	except Exception:
		try:
			from thuon import _REGISTRY

			registry = _REGISTRY
		except Exception:
			registry = {}
	for name in names:
		cfg = registry.get(name) or {}
		param_names = [p.get('name') for p in (cfg.get('params') or [])]
		lines.append(f"- {name}({', '.join(str(p) for p in param_names)}): {str(cfg.get('description') or '')[:160]}")
	return '\n'.join(lines) or '(no tool catalogue available)'


def _extract_json(text: str):
	raw = str(text or '').strip()
	try:
		return json.loads(raw)
	except Exception:
		pass
	match = re.search(r'\{.*\}', raw, re.S)
	if match:
		try:
			return json.loads(match.group(0))
		except Exception:
			return None
	return None


class AiAgentCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def run(self, task: str = '', tools: str = '', max_steps: int = 5, memory: str = '') -> dict:
		require_text(task=task)
		if self.ai_engine is None:
			return {'status': 'error', 'error': 'ai_agent needs an ai_engine (not available in this context)'}
		allowed: list[str] = []
		raw_tools = str(tools or '').strip()
		if raw_tools:
			try:
				parsed = json.loads(raw_tools)
				allowed = [str(x).strip() for x in parsed if str(x).strip()] if isinstance(parsed, list) else [raw_tools]
			except Exception:
				allowed = [x.strip() for x in raw_tools.split(',') if x.strip()]
		steps_cap = int(clamp(max_steps, 1, 20, default=5))
		engine = text_engine(self.ai_engine)
		from capabilities.sub_workflow import _PlatformShim

		shim = _PlatformShim()
		transcript: list[str] = []
		if memory:
			transcript.append(f'Memory from earlier:\n{str(memory)[:2000]}')
		system = (
			'You are an agent inside a workflow. Reply with ONLY one JSON object per turn:\n'
			'{"action":"tool","capability":"<tool>","params":{...}} to call a tool, or\n'
			'{"action":"finish","result":<any JSON value>} when the task is complete.\n'
			f'Allowed tools:\n{_tool_catalog(allowed)}\n'
		)
		for step in range(1, steps_cap + 1):
			prompt = system + '\nTask: ' + str(task) + '\n\n' + '\n\n'.join(transcript)
			try:
				raw = engine.generate_text(prompt)
			except Exception as exc:
				return {'status': 'error', 'error': f'agent model call failed: {exc}',
						'steps': step - 1, 'memory': '\n\n'.join(transcript)[:8000]}
			action = _extract_json(raw)
			if not isinstance(action, dict) or 'action' not in action:
				transcript.append(f'Assistant (unparsable, re-ask): {str(raw)[:500]}')
				continue
			if action.get('action') == 'finish':
				return {
					'status': 'success', 'result': action.get('result'),
					'finished': True, 'steps': step - 1,
					'memory': '\n\n'.join(transcript)[:8000],
				}
			if action.get('action') != 'tool':
				transcript.append(f'Assistant (unknown action {action.get("action")!r}): {str(raw)[:500]}')
				continue
			cap_name = str(action.get('capability') or '')
			params = action.get('params') if isinstance(action.get('params'), dict) else {}
			method = str(params.pop('method', '') or '')
			if cap_name not in allowed:
				transcript.append(f'Observation: tool {cap_name!r} is not in the allowed list {allowed}; choose an allowed tool.')
				continue
			try:
				proxy = shim.__getattr__(cap_name)
				if method:
					fn = getattr(proxy, method, None)
					if not callable(fn):
						raise ValueError(f'{cap_name} has no method {method!r}')
					outcome = fn(**params)
				else:
					outcome = proxy(**params)
				if hasattr(outcome, 'to_dict'):
					outcome = outcome.to_dict()
			except Exception as exc:
				outcome = {'status': 'error', 'error': str(exc)}
			observation = json.dumps(outcome, default=str)[:2000]
			transcript.append(f'Assistant: call {cap_name}({json.dumps(params, default=str)[:300]})\nObservation: {observation}')
		return {
			'status': 'error', 'error': f'agent did not finish within {steps_cap} steps',
			'finished': False, 'steps': steps_cap,
			'memory': '\n\n'.join(transcript)[:8000],
		}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'ai_agent': {'description': 'In-flow AI agent node: bounded JSON-action loop calling allow-listed capability '
	                'tools, returning result + memory scratchpad. Needs the ai_engine dep.',
	 'method': 'run',
	 'params': [{'name': 'task',
	             'type': 'str',
	             'required': True,
	             'default': '',
	             'description': 'Task for the agent'},
	            {'name': 'tools',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Comma-separated capability names the agent may call'},
	            {'name': 'max_steps',
	             'type': 'int',
	             'required': False,
	             'default': 5,
	             'description': 'Max model/tool turns (1-20)'},
	            {'name': 'memory',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Scratchpad carried in from an earlier agent node'}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.ai_agent',
	 'class': 'AiAgentCap',
	 'category': 'dev',
	 'builder': True,
	 'effects': 'write'},
}
