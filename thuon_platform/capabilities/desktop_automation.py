# capabilities/desktop_automation.py
"""Desktop automation node (RPA): drive native GUI apps via cua-driver.

Actions are raw cua-driver tool calls: [{tool: 'launch_app', args: {...}},
{tool: 'get_window_state', args: {pid, window_id}}, {tool: 'click',
args: {pid, element_token}}, ...] executed in order through the
`cua-driver call` CLI against the running daemon. find/list helpers
cover the common discovery calls. Observe-before-act and token
freshness are the caller's workflow design (build it with
get_window_state + click/type_text steps); this node is the executor.
"""

import json
import shutil
import subprocess

from core.capability_support import clamp


def _coerce_list(value) -> list:
	if isinstance(value, list):
		return value
	if isinstance(value, str) and value.strip():
		try:
			parsed = json.loads(value)
			return parsed if isinstance(parsed, list) else []
		except Exception:
			return []
	return []


class DesktopAutomationCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def _call(self, tool: str, args: dict, timeout_s: float) -> dict:
		binary = shutil.which('cua-driver')
		if not binary:
			return {'ok': False, 'error': 'cua-driver binary not found on PATH'}
		try:
			proc = subprocess.run(
				[binary, 'call', str(tool), json.dumps(args or {})],
				capture_output=True, text=True, timeout=max(1.0, timeout_s),
			)
		except subprocess.TimeoutExpired:
			return {'ok': False, 'error': f'cua-driver call {tool} timed out after {timeout_s}s'}
		text = (proc.stdout or '').strip()
		if proc.returncode != 0:
			return {'ok': False, 'error': (proc.stderr or text)[:2000]}
		try:
			parsed = json.loads(text) if text else {}
		except Exception:
			parsed = {'text': text[:2000]}
		return {'ok': True, 'result': parsed}

	def act(self, app: str = '', actions: str = '', timeout_s: int = 120) -> dict:
		"""Optionally launch `app` (name or bundle id), then run cua tool calls."""
		timeout = float(clamp(timeout_s, 5, 600, default=120))
		steps: list[dict] = []
		launched = None
		if str(app or '').strip():
			launch_args = {'bundle_id': app} if '.' in str(app) and ' ' not in str(app) else {'name': str(app)}
			result = self._call('launch_app', launch_args, timeout)
			steps.append({'tool': 'launch_app', 'ok': result['ok'], 'result': result.get('result') or result.get('error')})
			if not result['ok']:
				return {'status': 'error', 'error': f'launch_app failed: {result.get("error")}', 'steps': steps}
			launched = result.get('result')
		for entry in _coerce_list(actions):
			if not isinstance(entry, dict) or not entry.get('tool'):
				steps.append({'tool': None, 'ok': False, 'error': f'invalid action {entry!r} (expected tool/args keys)'})
				return {'status': 'error', 'error': f'invalid action {entry!r} (expected tool/args keys)', 'steps': steps, 'launched': launched}
			tool = str(entry['tool'])
			args = entry.get('args') if isinstance(entry.get('args'), dict) else {}
			result = self._call(tool, args, timeout)
			steps.append({'tool': tool, 'ok': result['ok'], 'result': result.get('result') or result.get('error')})
			if not result['ok']:
				return {'status': 'error', 'error': f'{tool} failed: {result.get("error")}',
						'steps': steps, 'launched': launched}
		return {'status': 'success', 'launched': launched, 'steps': steps, 'executed': len(steps)}

	def list_apps(self, query: str = '') -> dict:
		result = self._call('list_apps', {}, 60)
		if not result['ok']:
			return {'status': 'error', 'error': result.get('error')}
		payload = result.get('result')
		text = json.dumps(payload, default=str) if not isinstance(payload, str) else payload
		return {'status': 'success', 'apps_text': text[:8000], 'query': str(query or '')}

	def status(self) -> dict:
		binary = shutil.which('cua-driver')
		if not binary:
			return {'status': 'success', 'configured': False, 'binary': None}
		try:
			proc = subprocess.run([binary, 'status'], capture_output=True, text=True, timeout=30)
			return {'status': 'success', 'configured': proc.returncode == 0,
					'binary': binary, 'daemon_output': (proc.stdout or proc.stderr)[:1000]}
		except Exception as exc:
			return {'status': 'success', 'configured': False, 'binary': binary, 'error': str(exc)}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'desktop_automation': {'description': 'Desktop RPA node via cua-driver: optionally launch an app (name or bundle id), '
	                'then execute raw cua tool calls [{tool,args}] in order '
	                '(get_window_state/click/type_text/hotkey...).',
	 'method': 'act',
	 'params': [{'name': 'app',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'App name or bundle id to launch first'},
	            {'name': 'actions',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'JSON list of {tool,args} cua-driver calls'},
	            {'name': 'timeout_s',
	             'type': 'int',
	             'required': False,
	             'default': 120,
	             'description': 'Per-call timeout seconds (5-600)'}],
	 'deps': [],
	 'module': 'capabilities.desktop_automation',
	 'class': 'DesktopAutomationCap',
	 'category': 'dev',
	 'builder': True,
	 'effects': 'irreversible'},
}
