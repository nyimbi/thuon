# interfaces/route_modules/pipeline_helpers.py
"""Pipeline spec validation/loading helpers shared by the workflow,
pipeline-page and trigger route groups (extracted from web_app.py).
"""

import os
import re

from core.registry import CAPABILITY_REGISTRY


def capability_methods(cap: str) -> dict:
	import importlib as _il
	import inspect as _insp

	cfg = CAPABILITY_REGISTRY.get(cap) or {}
	if not cfg.get('builder') or not cfg.get('module'):
		return {}
	try:
		cls = getattr(_il.import_module(cfg['module']), cfg['class'])
	except Exception:
		return {}
	out: dict = {}
	for mname in dir(cls):
		if mname.startswith('_') or mname == 'status':
			continue
		fn = getattr(cls, mname, None)
		if not callable(fn):
			continue
		try:
			sig = _insp.signature(fn)
		except (TypeError, ValueError):
			continue
		params = []
		for pname, prm in sig.parameters.items():
			if pname == 'self' or prm.kind in (_insp.Parameter.VAR_KEYWORD, _insp.Parameter.VAR_POSITIONAL):
				continue
			required = prm.default is _insp.Parameter.empty
			default = '' if required else prm.default
			params.append({'name': pname, 'required': required,
			               'default': default if isinstance(default, (str, int, float, bool)) else '',
			               'type': 'int' if isinstance(default, int) and not isinstance(default, bool) else 'str',
			               'description': ''})
		out[mname] = params
	return out

def clean_triggers(raw) -> list:
	"""Sanitize a pipeline triggers list (webhook/schedule entries)."""
	out: list = []
	if not isinstance(raw, list):
		return out
	for entry in raw:
		if not isinstance(entry, dict):
			continue
		typ = str(entry.get('type') or '')
		if typ == 'webhook':
			respond = str(entry.get('respond') or 'result')
			out.append({'type': 'webhook', 'secret': str(entry.get('secret') or '')[:200],
			            'respond': respond if respond in ('result', 'immediate') else 'result'})
		elif typ == 'schedule':
			out.append({'type': 'schedule', 'spec': str(entry.get('spec') or entry.get('schedule') or '')[:200]})
	return out

def clean_destinations(raw) -> list:
	"""Sanitize post-run destinations: [{type: webhook, url} | {type: file, path}]."""
	out: list = []
	if not isinstance(raw, list):
		return out
	for entry in raw:
		if not isinstance(entry, dict):
			continue
		typ = str(entry.get('type') or '')
		if typ == 'webhook' and str(entry.get('url') or '').strip():
			out.append({'type': 'webhook', 'url': str(entry.get('url')).strip()[:2000]})
		elif typ == 'file' and str(entry.get('path') or '').strip():
			out.append({'type': 'file', 'path': str(entry.get('path')).strip()[:2000]})
	return out

def workflow_ordered_steps(body: dict):
	"""Validate builder steps and topologically order them by edges.

	Returns (steps, error): steps are spec-ready dicts with unique slug
	names; edges may reference nodes by id (preferred) or label.
	"""
	def _delay_of(v):
		try:
			return max(0.0, min(float(v or 0), 86400.0))
		except (TypeError, ValueError):
			return 0.0

	flow_window = str(body.get('active_window') or '').strip()
	environment = re.sub(r'[^A-Za-z0-9_-]', '', str(body.get('environment') or '').strip())
	if flow_window:
		try:
			from core.pipeline_runner import parse_active_window as _pawf
			_pawf(flow_window)
		except Exception as exc:
			return None, f'invalid active_window: {exc}'
	if body.get('environment') and not environment:
		return None, 'invalid environment name (allowed: letters, digits, underscore, hyphen)'
	raw_steps = body.get('steps') or []
	if not isinstance(raw_steps, list) or not raw_steps:
		return None, 'steps must be a non-empty list'
	steps: list[dict] = []
	by_key: dict[str, dict] = {}
	used_names: set[str] = set()
	for i, step in enumerate(raw_steps):
		if not isinstance(step, dict):
			return None, f'step {i} is not an object'
		cap = str(step.get('capability') or '')
		if cap not in CAPABILITY_REGISTRY:
			return None, f'unknown capability {cap!r}'
		params = step.get('params') if isinstance(step.get('params'), dict) else {}
		method = str(step.get('method') or '')
		if method and method not in capability_methods(cap):
			return None, f'capability {cap!r} has no builder-selectable method {method!r}'
		when = str(step.get('when') or '').strip()
		on_false = str(step.get('on_false') or 'skip').strip().lower() or 'skip'
		if on_false not in ('skip', 'stop', 'fail'):
			return None, f'step {i}: on_false must be skip|stop|fail, got {on_false!r}'
		if len(when) > 500:
			return None, f'step {i}: when condition too long (max 500 chars)'
		_retry_raw = step.get('retry') if isinstance(step.get('retry'), dict) else {}
		try:
			_retry_attempts = max(1, min(10, int(_retry_raw.get('max_attempts') or step.get('retry_attempts') or 1)))
		except (TypeError, ValueError):
			_retry_attempts = 1
		try:
			_retry_delay = max(0.0, min(float(_retry_raw.get('delay_s') or step.get('retry_delay_s') or 0), 3600.0))
		except (TypeError, ValueError):
			_retry_delay = 0.0
		_backoff = str(_retry_raw.get('backoff') or 'fixed').lower()
		if _backoff not in ('fixed', 'exponential'):
			return None, f'step {i}: retry backoff must be fixed|exponential'
		_continue_on_error = bool(step.get('continue_on_error'))
		_for_each = str(step.get('for_each') or '').strip()
		if len(_for_each) > 500:
			return None, f'step {i}: for_each too long (max 500 chars)'
		active_window = str(step.get('active_window') or '').strip()
		if active_window:
			if len(active_window) > 64:
				return None, f'step {i}: active_window too long'
			try:
				from core.pipeline_runner import parse_active_window as _paw
				_paw(active_window)
			except Exception as exc:
				return None, f'step {i}: invalid active_window: {exc}'
		base_label = str(step.get('label') or step.get('name') or cap)
		slug = re.sub(r'[^a-z0-9]+', '_', base_label.lower()).strip('_') or f'step_{i}'
		name, suffix = slug, 2
		while name in used_names:
			name = f'{slug}_{suffix}'
			suffix += 1
		used_names.add(name)
		rec = {'id': str(step.get('id') or name), 'name': name, 'label': base_label,
		       'capability': cap, 'method': method, 'when': when, 'on_false': on_false,
		       'active_window': active_window,
		       'retry': {'max_attempts': _retry_attempts, 'delay_s': _retry_delay, 'backoff': _backoff},
		       'continue_on_error': _continue_on_error, 'for_each': _for_each,
		       'params': params, 'delay_before_s': _delay_of(step.get('delay_before_s'))}
		steps.append(rec)
		by_key[rec['id']] = rec
		by_key[name] = rec
		by_key[base_label] = rec
	edges_in = body.get('edges') or []
	deps: dict[str, set[str]] = {s['name']: set() for s in steps}
	delays: dict[str, float] = {}
	for edge in edges_in if isinstance(edges_in, list) else []:
		if not isinstance(edge, dict):
			continue
		src = by_key.get(str(edge.get('from') or ''))
		dst = by_key.get(str(edge.get('to') or ''))
		if src is not None and dst is not None and src['name'] != dst['name']:
			deps[dst['name']].add(src['name'])
			_d = _delay_of(edge.get('delay_s'))
			if _d > delays.get(dst['name'], 0.0):
				delays[dst['name']] = _d
	for s in steps:
		if delays.get(s['name'], 0.0) > s.get('delay_before_s', 0.0):
			s['delay_before_s'] = delays[s['name']]

	ordered: list[dict] = []
	done: set[str] = set()
	remaining = list(steps)
	while remaining:
		ready = [s for s in remaining if deps[s['name']] <= done]
		if not ready:
			return None, 'Workflow connections contain a cycle'
		for s in ready:
			ordered.append(s)
			done.add(s['name'])
			remaining.remove(s)
	return ordered, None

def load_pipeline_spec(name: str):
	"""(spec, slug) for a saved pipeline by name, or (None, slug)."""
	import yaml as _yaml

	base = (name or '').replace('\\', '/').split('/')[-1]
	d = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'pipelines')
	for ext in ('.yaml', '.yml'):
		path = os.path.join(d, base + ext)
		if os.path.exists(path):
			with open(path) as f:
				return _yaml.safe_load(f), base
	return None, base

def trigger_params(spec: dict, kind: str) -> dict | None:
	"""Trigger params from step-form or top-level-form for `kind`
	('webhook' | 'chat' | 'form'), or None when absent."""
	for s in spec.get('steps') or []:
		if isinstance(s, dict) and (s.get('trigger') == kind or s.get('capability') == f'{kind}_trigger'):
			return s.get('params') or {}
	for entry in spec.get('triggers') or []:
		if isinstance(entry, dict) and entry.get('type') == kind:
			return entry
	return None

def webhook_trigger_params(spec: dict) -> dict | None:
	return trigger_params(spec, 'webhook')
