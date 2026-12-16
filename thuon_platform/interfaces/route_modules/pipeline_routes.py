# interfaces/route_modules/pipeline_routes.py
"""Route group extracted from web_app.py (architecture principle 2)."""

import hmac
import json
import os
import re
import time

from core.capability_support import filter_call_kwargs
from core.registry import CAPABILITY_REGISTRY
from core.registry import CATEGORY_MAP as _CATEGORY_MAP

_BUILDER_METHOD_CAPS_DERIVED = {n for n, c in CAPABILITY_REGISTRY.items() if c.get('builder')}
from flask import Blueprint, Response, flash, jsonify, render_template, request, send_file

from .context import ctx
from .pipeline_helpers import (capability_methods, clean_destinations,
							   clean_triggers, load_pipeline_spec,
							   trigger_params, webhook_trigger_params, workflow_ordered_steps)

pipelines_bp = Blueprint('pipelines', __name__)


@pipelines_bp.route('/capabilities')
def capabilities_page():
	try:
		from thuon import _REGISTRY as _facade
	except Exception:
		_facade = {}
	_fallback_use = {
		'research': 'Research, intelligence and market questions',
		'content': 'Drafting, optimising or publishing content',
		'strategy': 'Proposals, bids and business strategy',
		'analytics': 'Numbers, forecasts and financial analysis',
		'hr': 'Hiring, people and project staffing',
		'risk': 'Compliance, legal and security checks',
		'data': 'Moving, cleaning or querying data',
		'dev': 'Code, deploys and developer tooling',
		'sysadmin': 'Server and fleet operations',
	}
	enriched = {}
	for name, cfg in CAPABILITY_REGISTRY.items():
		keywords = list((_facade.get(name) or {}).get('keywords') or [])
		use_when = ', '.join(keywords) if keywords else _fallback_use.get(_CATEGORY_MAP.get(name, 'other'), 'General business tasks')
		enriched[name] = {**cfg, 'use_when': use_when, 'keywords': keywords}
	return render_template('capabilities.html', capabilities=enriched, category_map=_CATEGORY_MAP)

# ── Visual workflow IDE backend ───────────────────────────────────────

# Capabilities whose non-default methods the Workflow Builder exposes
# as selectable node operations (connectors act through methods:
# reads feed steps, writes consume them). Params are derived from the
# live signatures so the builder form can never drift from the code.

@pipelines_bp.route('/api/webhooks/<pipeline_name>', methods=['POST'])
def pipeline_webhook(pipeline_name: str):
	"""Run a pipeline from an authenticated webhook POST.

	The pipeline must declare a webhook trigger (step-form
	(`trigger: webhook` / capability `webhook_trigger`) or top-level
	`triggers: [{type: webhook, ...}]`); the JSON body becomes the
	workflow inputs and is captured for replay. Trigger params:
	`secret` (requires X-Thuon-Webhook-Secret header),
	`respond: result` (sync, returns run output) or `immediate`
	(202 ack, runs in a background thread).
	"""
	import threading as _threading

	spec, slug = load_pipeline_spec(pipeline_name)
	if not spec:
		return jsonify({'error': f'pipeline {slug!r} not found'}), 404
	tparams = webhook_trigger_params(spec)
	if tparams is None:
		return jsonify({'error': f'pipeline {slug!r} has no webhook trigger'}), 400
	secret = str(tparams.get('secret') or '')
	if secret and not hmac.compare_digest(request.headers.get('X-Thuon-Webhook-Secret', ''), secret):
		return jsonify({'error': 'invalid webhook secret'}), 401
	body = request.get_json(force=True, silent=True)
	inputs = body if isinstance(body, dict) else {'body': body if body is not None else request.get_data(as_text=True)}
	from core.webhook_events import get_webhook_event_store

	event_id = get_webhook_event_store().record(slug, inputs, bool(secret))
	runner = ctx.make_pipeline_runner()
	if str(tparams.get('respond') or 'result') == 'immediate':
		def _bg_run():
			try:
				runner.run(spec, inputs)
			except Exception:
				import logging as _logging

				_logging.getLogger('thuon.webhooks').exception('background webhook run failed for %s', slug)

		_threading.Thread(target=_bg_run, daemon=True).start()
		return jsonify({'received': True, 'pipeline': slug, 'event_id': event_id}), 202
	result = runner.run(spec, inputs)
	data = result.to_dict() if hasattr(result, 'to_dict') else result
	if isinstance(data, dict):
		data['webhook_event_id'] = event_id
	return jsonify(data if isinstance(data, dict) else {'result': data})

@pipelines_bp.route('/api/webhooks/<pipeline_name>/replay/<event_id>', methods=['POST'])
def pipeline_webhook_replay(pipeline_name: str, event_id: str):
	"""Re-execute a pipeline with a previously captured webhook payload."""
	spec, slug = load_pipeline_spec(pipeline_name)
	if not spec:
		return jsonify({'error': f'pipeline {slug!r} not found'}), 404
	if webhook_trigger_params(spec) is None:
		return jsonify({'error': f'pipeline {slug!r} has no webhook trigger'}), 400
	from core.webhook_events import get_webhook_event_store

	event = get_webhook_event_store().get(event_id)
	if event is None or event.get('pipeline') != slug:
		return jsonify({'error': f'unknown webhook event {event_id!r} for {slug!r}'}), 404
	result = ctx.make_pipeline_runner().run(spec, event.get('payload') or {})
	data = result.to_dict() if hasattr(result, 'to_dict') else result
	if isinstance(data, dict):
		data['replayed_from'] = event_id
	return jsonify(data if isinstance(data, dict) else {'result': data})

@pipelines_bp.route('/api/chat-triggers/<pipeline_name>', methods=['POST'])
def pipeline_chat_trigger(pipeline_name: str):
	"""Run a pipeline from a chat message: JSON body becomes inputs
	(`message` key normalised from `text` when absent)."""
	spec, slug = load_pipeline_spec(pipeline_name)
	if not spec:
		return jsonify({'error': f'pipeline {slug!r} not found'}), 404
	if trigger_params(spec, 'chat') is None:
		return jsonify({'error': f'pipeline {slug!r} has no chat trigger'}), 400
	body = request.get_json(force=True, silent=True)
	if isinstance(body, dict):
		inputs = dict(body)
		if 'message' not in inputs and 'text' in inputs:
			inputs['message'] = inputs['text']
	else:
		inputs = {'message': '' if body is None else str(body)}
	result = ctx.make_pipeline_runner().run(spec, inputs)
	data = result.to_dict() if hasattr(result, 'to_dict') else result
	return jsonify(data if isinstance(data, dict) else {'result': data})

def _form_fields(spec: dict) -> list[str]:
	return sorted(set(re.findall(r'\{input\.(\w+)\}', str(spec))))

@pipelines_bp.route('/api/forms/<pipeline_name>', methods=['GET', 'POST'])
def pipeline_form(pipeline_name: str):
	"""Generated form surface for a pipeline: GET renders fields from
	its {input.*} references; POST (form data or JSON) runs it."""
	spec, slug = load_pipeline_spec(pipeline_name)
	if not spec:
		return jsonify({'error': f'pipeline {slug!r} not found'}), 404
	if trigger_params(spec, 'form') is None:
		return jsonify({'error': f'pipeline {slug!r} has no form trigger'}), 400
	fields = _form_fields(spec)
	if request.method == 'GET':
		return render_template('forms.html', pipeline=slug, fields=fields, result=None)
	is_json = request.is_json
	inputs = (request.get_json(force=True, silent=True) or {}) if is_json else dict(request.form)
	if not isinstance(inputs, dict):
		inputs = {'value': inputs}
	result = ctx.make_pipeline_runner().run(spec, inputs)
	data = result.to_dict() if hasattr(result, 'to_dict') else result
	if is_json:
		return jsonify(data if isinstance(data, dict) else {'result': data})
	return render_template('forms.html', pipeline=slug, fields=fields,
	                       result=data if isinstance(data, dict) else {'result': data})

def _run_detail_data(run_id: str) -> dict | None:
	from core.pipeline_checkpoint_store import get_checkpoint_store

	store = get_checkpoint_store()
	run = store.get_run(run_id)
	if run is None:
		return None
	steps = []
	for sname, row in (store.get_step_results(run_id) or {}).items():
		steps.append({'step_name': sname, 'capability': row.get('cap_name'),
		              'elapsed': row.get('elapsed'), 'completed_at': row.get('completed_at'),
		              'result': row.get('result'), 'params': row.get('params') or {}})
	steps.sort(key=lambda s: s.get('completed_at') or 0)
	return {'run_id': run_id, 'pipeline': run.get('pipeline_name'), 'status': run.get('status'),
	        'current_step': run.get('current_step'), 'error': run.get('error'),
	        'started_at': run.get('started_at'), 'updated_at': run.get('updated_at'),
	        'inputs': run.get('inputs') or {}, 'steps': steps}

@pipelines_bp.route('/api/pipeline-runs/<run_id>', methods=['GET'])
def pipeline_run_detail(run_id: str):
	detail = _run_detail_data(run_id)
	if detail is None:
		return jsonify({'error': f'unknown run {run_id!r}'}), 404
	return jsonify(detail)

@pipelines_bp.route('/pipelines/runs/<run_id>')
def pipeline_run_inspector(run_id: str):
	return render_template('run_inspector.html', detail=_run_detail_data(run_id))

@pipelines_bp.route('/api/pipeline-runs/<run_id>/retry-from/<step_name>', methods=['POST'])
def pipeline_run_retry_from(run_id: str, step_name: str):
	"""Re-run a checkpointed pipeline from a chosen step; earlier steps
	replay from checkpoint without re-executing."""
	from core.pipeline_checkpoint_store import get_checkpoint_store

	store = get_checkpoint_store()
	run = store.get_run(run_id)
	if run is None:
		return jsonify({'error': f'unknown run {run_id!r}'}), 404
	step_name = (step_name or '')
	spec = run.get('spec')
	if not isinstance(spec, dict) or not spec.get('steps'):
		return jsonify({'error': 'run has no stored spec to retry from'}), 400
	names = [(s.get('name') or s.get('capability')) for s in spec['steps'] if isinstance(s, dict)]
	if step_name not in names:
		return jsonify({'error': f'unknown step {step_name!r} (steps: {", ".join(str(n) for n in names)})'}), 400
	result = ctx.make_pipeline_runner().run(spec, run.get('inputs') or {}, run_id=run_id, resume_from_step=step_name)
	data = result.to_dict() if hasattr(result, 'to_dict') else result
	return jsonify(data if isinstance(data, dict) else {'result': data})

@pipelines_bp.route('/api/workflow/run', methods=['POST'])
def workflow_run():
	body = request.get_json(force=True, silent=True) or {}
	project_id = str(body.pop('_project_id', '') or body.pop('project_id', '') or '')
	dry_run = bool(body.pop('dry_run', False) or body.pop('dry', False))
	ordered, error = workflow_ordered_steps(body)
	flow_window = str(body.get('active_window') or '').strip()
	environment = re.sub(r'[^A-Za-z0-9_-]', '', str(body.get('environment') or '').strip())
	triggers = clean_triggers(body.get('triggers'))
	destinations = clean_destinations(body.get('destinations'))
	on_error_pipeline = re.sub(r'[^A-Za-z0-9_.-]', '', str(body.get('on_error_pipeline') or '')).strip()
	if error:
		return jsonify({'error': error}), 400
	inputs = body.get('inputs') if isinstance(body.get('inputs'), dict) else {}
	if dry_run:
		# Validate + plan only: no capability executes, no AI calls are made.
		plan: list[dict] = []
		errors: list[str] = []
		for s in ordered:
			if s.get('method'):
				_defs = capability_methods(s['capability']).get(s['method']) or []
			else:
				_defs = CAPABILITY_REGISTRY[s['capability']]['params']
			missing = [
				p['name'] for p in _defs
				if p.get('required') and (s['params'].get(p['name']) in (None, '', []))
			]
			encoded = json.dumps(s['params'], default=str)
			refs = sorted(set(re.findall(r'\{(?:steps|input)\.([^}]+)\}', encoded)))
			if missing:
				errors.append(f"{s['label']}: missing required params {', '.join(missing)}")
			plan.append({
				'name': s['name'], 'label': s['label'], 'capability': s['capability'],
				'params': s['params'], 'missing_required': missing, 'references': refs,
				'delay_before_s': s.get('delay_before_s', 0),
				'when': s.get('when', ''), 'on_false': s.get('on_false', 'skip'),
				'active_window': s.get('active_window', ''),
				'retry': s.get('retry'), 'continue_on_error': s.get('continue_on_error', False),
				'for_each': s.get('for_each', ''),
			})
		return jsonify({
			'active_window': flow_window, 'on_error_pipeline': on_error_pipeline,
			'dry_run': True,
			'workflow': str(body.get('name') or 'visual_workflow'),
			'valid': not errors,
			'errors': errors,
			'steps': plan,
			'elapsed': 0,
		})
	spec = {
		'name': str(body.get('name') or 'visual_workflow'),
		'description': 'Built in the Thuon visual workflow IDE',
		**({'active_window': flow_window} if flow_window else {}),
		**({'on_error_pipeline': on_error_pipeline} if on_error_pipeline else {}),
		**({'triggers': triggers} if triggers else {}),
		**({'environment': environment} if environment else {}),
		**({'destinations': destinations} if destinations else {}),
		'steps': [{'name': s['name'], 'capability': s['capability'], **({'method': s['method']} if s.get('method') else {}), **({'delay_before_s': s['delay_before_s']} if s.get('delay_before_s') else {}), **({'when': s['when']} if s.get('when') else {}), **({'on_false': s['on_false']} if s.get('when') and s.get('on_false') != 'skip' else {}), **({'active_window': s['active_window']} if s.get('active_window') else {}), **({'retry': s['retry']} if s.get('retry') and (s['retry'].get('max_attempts', 1) > 1 or s['retry'].get('delay_s') or s['retry'].get('backoff') != 'fixed') else {}), **({'continue_on_error': True} if s.get('continue_on_error') else {}), **({'for_each': s['for_each']} if s.get('for_each') else {}), 'params': s['params']} for s in ordered],
	}
	inputs = body.get('inputs') if isinstance(body.get('inputs'), dict) else {}
	results: dict[str, object] = {}
	try:
		from core.pipeline_hooks import PipelineHooks
		from core.pipeline_runner import PipelineRunner
		hooks = PipelineHooks()
		hooks.after_step.append(lambda event: results.__setitem__(event.step_name, event.result))
		runner = PipelineRunner(ctx.pipeline_shim(), hooks=hooks)  # type: ignore[arg-type]
		t0 = time.time()
		runner.run(spec, inputs)
		elapsed = round(time.time() - t0, 2)
	except Exception as exc:
		return jsonify({'error': str(exc), 'steps': results}), 500
	out = {'workflow': spec['name'], 'steps': results, 'elapsed': elapsed}
	if project_id:
		try:
			from core.chat_store import get_chat_store
			art = get_chat_store().add_artifact(
				project_id, 'pipeline_output', f"{spec['name']} run",
				json.dumps(out, indent=2, default=str),
				metadata={'workflow': spec['name'], 'inputs': inputs, 'elapsed': elapsed, 'source': 'workflow_ide'},
			)
			if art:
				out['artifact_id'] = art['id']
		except Exception:
			pass
	return jsonify(out)

@pipelines_bp.route('/api/workflow/save', methods=['POST'])
def workflow_save():
	import yaml as _yaml
	body = request.get_json(force=True, silent=True) or {}
	ordered, error = workflow_ordered_steps(body)
	flow_window = str(body.get('active_window') or '').strip()
	environment = re.sub(r'[^A-Za-z0-9_-]', '', str(body.get('environment') or '').strip())
	triggers = clean_triggers(body.get('triggers'))
	destinations = clean_destinations(body.get('destinations'))
	on_error_pipeline = re.sub(r'[^A-Za-z0-9_.-]', '', str(body.get('on_error_pipeline') or '')).strip()
	if error:
		return jsonify({'error': error}), 400
	slug = re.sub(r'[^a-z0-9]+', '-', str(body.get('name') or 'workflow').lower()).strip('-') or 'workflow'
	pipelines_dir = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'pipelines')
	os.makedirs(pipelines_dir, exist_ok=True)
	spec = {
		'name': slug,
		'description': 'Built in the Thuon visual workflow IDE',
		**({'active_window': flow_window} if flow_window else {}),
		**({'on_error_pipeline': on_error_pipeline} if on_error_pipeline else {}),
		**({'triggers': triggers} if triggers else {}),
		**({'environment': environment} if environment else {}),
		**({'destinations': destinations} if destinations else {}),
		'steps': [{'name': s['name'], 'capability': s['capability'], **({'method': s['method']} if s.get('method') else {}), **({'delay_before_s': s['delay_before_s']} if s.get('delay_before_s') else {}), **({'when': s['when']} if s.get('when') else {}), **({'on_false': s['on_false']} if s.get('when') and s.get('on_false') != 'skip' else {}), **({'active_window': s['active_window']} if s.get('active_window') else {}), **({'retry': s['retry']} if s.get('retry') and (s['retry'].get('max_attempts', 1) > 1 or s['retry'].get('delay_s') or s['retry'].get('backoff') != 'fixed') else {}), **({'continue_on_error': True} if s.get('continue_on_error') else {}), **({'for_each': s['for_each']} if s.get('for_each') else {}), 'params': s['params']} for s in ordered],
	}
	path = os.path.join(pipelines_dir, slug + '.yaml')
	with open(path, 'w') as f:
		_yaml.safe_dump(spec, f, sort_keys=False)
	layout = body.get('layout')
	if isinstance(layout, dict):
		with open(os.path.join(pipelines_dir, slug + '.builder.json'), 'w') as f:
			json.dump(layout, f)
	_snapshot_workflow(slug)
	return jsonify({'name': slug, 'path': path}), 201

def _snapshot_workflow(slug: str) -> str | None:
	"""Copy the live YAML (+layout) into .versions/<slug>/<ms>.yaml."""
	import shutil as _shutil

	pipelines_dir = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'pipelines')
	src = os.path.join(pipelines_dir, slug + '.yaml')
	if not os.path.exists(src):
		return None
	ver = str(int(time.time() * 1000))
	dest_dir = os.path.join(pipelines_dir, '.versions', slug)
	os.makedirs(dest_dir, exist_ok=True)
	_shutil.copyfile(src, os.path.join(dest_dir, ver + '.yaml'))
	layout_src = os.path.join(pipelines_dir, slug + '.builder.json')
	if os.path.exists(layout_src):
		_shutil.copyfile(layout_src, os.path.join(dest_dir, ver + '.builder.json'))
	return ver

@pipelines_bp.route('/api/workflows/<slug>/versions', methods=['GET'])
def workflow_versions(slug: str):
	slug = re.sub(r'[^a-z0-9-]+', '-', slug.lower()).strip('-')
	d = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'pipelines', '.versions', slug)
	versions = []
	if os.path.isdir(d):
		for fname in sorted(os.listdir(d), reverse=True):
			if fname.endswith('.yaml'):
				ver = fname[:-len('.yaml')]
				if ver.isdigit():
					versions.append({'version': ver, 'created_at': int(ver) / 1000.0})
	return jsonify({'name': slug, 'versions': versions})

@pipelines_bp.route('/api/workflows/<slug>/versions/<version>', methods=['GET'])
def workflow_version_get(slug: str, version: str):
	import yaml as _yaml

	slug = re.sub(r'[^a-z0-9-]+', '-', slug.lower()).strip('-')
	version = (version or '')
	if not version.isdigit():
		return jsonify({'error': 'invalid version'}), 400
	path = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'pipelines', '.versions', slug, version + '.yaml')
	if not os.path.exists(path):
		return jsonify({'error': 'version not found'}), 404
	with open(path) as f:
		spec = _yaml.safe_load(f) or {}
	return jsonify({'name': slug, 'version': version, 'steps': spec.get('steps') or [],
	                'triggers': spec.get('triggers') or [],
	                'active_window': spec.get('active_window') or '',
	                'on_error_pipeline': spec.get('on_error_pipeline') or ''})

@pipelines_bp.route('/api/workflows/<slug>/rollback/<version>', methods=['POST'])
def workflow_rollback(slug: str, version: str):
	import shutil as _shutil

	slug = re.sub(r'[^a-z0-9-]+', '-', slug.lower()).strip('-')
	version = (version or '')
	if not version.isdigit():
		return jsonify({'error': 'invalid version'}), 400
	base = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'pipelines')
	snap = os.path.join(base, '.versions', slug, version + '.yaml')
	if not os.path.exists(snap):
		return jsonify({'error': 'version not found'}), 404
	_snapshot_workflow(slug)  # preserve pre-rollback state first
	_shutil.copyfile(snap, os.path.join(base, slug + '.yaml'))
	snap_layout = os.path.join(base, '.versions', slug, version + '.builder.json')
	live_layout = os.path.join(base, slug + '.builder.json')
	if os.path.exists(snap_layout):
		_shutil.copyfile(snap_layout, live_layout)
	elif os.path.exists(live_layout):
		os.remove(live_layout)
	return jsonify({'name': slug, 'rolled_back_to': version})

@pipelines_bp.route('/api/workflow/<name>', methods=['GET'])
def workflow_load(name):
	import yaml as _yaml
	slug = re.sub(r'[^a-z0-9]+', '-', str(name).lower()).strip('-')
	pipelines_dir = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'pipelines')
	path = os.path.join(pipelines_dir, slug + '.yaml')
	if not os.path.exists(path):
		return jsonify({'error': f'Workflow {name!r} not found'}), 404
	with open(path) as f:
		spec = _yaml.safe_load(f) or {}
	layout = None
	layout_path = os.path.join(pipelines_dir, slug + '.builder.json')
	if os.path.exists(layout_path):
		try:
			with open(layout_path) as f:
				layout = json.load(f)
		except Exception:
			layout = None
	return jsonify({'name': slug, 'steps': spec.get('steps') or [], 'layout': layout,
	               'active_window': spec.get('active_window') or '',
	               'on_error_pipeline': spec.get('on_error_pipeline') or '',
	               'triggers': spec.get('triggers') or [],
	               'destinations': spec.get('destinations') or [],
	               'environment': spec.get('environment') or ''})

@pipelines_bp.route('/api/workflows', methods=['GET'])
def workflows_list():
	pipelines_dir = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'pipelines')
	names = []
	if os.path.isdir(pipelines_dir):
		for fname in sorted(os.listdir(pipelines_dir)):
			if fname.endswith(('.yaml', '.yml')):
				names.append(fname.rsplit('.', 1)[0])
	return jsonify({'workflows': names})

@pipelines_bp.route('/workflow')
def workflow_builder_page():
	return render_template('workflow.html', capabilities=CAPABILITY_REGISTRY, category_map=_CATEGORY_MAP,
	                       capability_methods={c: capability_methods(c) for c in _BUILDER_METHOD_CAPS_DERIVED if c in CAPABILITY_REGISTRY})

# ── Run history ────────────────────────────────────────────────────────

@pipelines_bp.route('/api/history')
def run_history():
	return jsonify(list(ctx.run_history))

# ── Streaming SSE ──────────────────────────────────────────────────────

@pipelines_bp.route('/api/stream/<cap_name>', methods=['POST'])
def stream_capability(cap_name):
	if cap_name not in CAPABILITY_REGISTRY:
		return jsonify({'error': f'Capability "{cap_name}" not found'}), 404

	cfg  = CAPABILITY_REGISTRY[cap_name]
	body = request.get_json(force=True, silent=True) or {}
	for p in cfg['params']:
		val = body.get(p['name'])
		if val is None and not p['required'] and 'default' in p:
			body[p['name']] = p['default']

	_gate = ctx.effects_gate(cap_name, cfg['method'], cfg, body)
	if _gate is not None:
		_code = 403 if (_gate.get('blocked_always_you') or _gate.get('blocked_budget')) else 202
		return jsonify(_gate), _code

	def _generate():
		import json as _json, inspect as _inspect

		class _StreamProxy:
			"""Wraps an AIModel; intercepts generate_text to emit live tokens."""
			def __init__(self, real_engine, token_buf: list):
				self._real    = real_engine
				self._buf     = token_buf
			def generate_text(self, prompt, generation_parameters={}):
				if hasattr(self._real, 'generate_stream'):
					full = ''
					for tok in self._real.generate_stream(prompt):
						full += tok
						self._buf.append(tok)
					return full
				return self._real.generate_text(prompt, generation_parameters)
			def __getattr__(self, name):
				return getattr(self._real, name)

		yield f"data: {_json.dumps({'type': 'start', 'capability': cap_name})}\n\n"
		t0 = time.time()
		token_buf: list[str] = []
		real_engine = ctx.get_services().get('ai_engine')
		proxy = _StreamProxy(real_engine, token_buf) if real_engine is not None else None
		try:
			instance    = ctx.build_instance(cap_name, ai_engine_override=proxy)
			method      = getattr(instance, cfg['method'])
			sig         = _inspect.signature(method)
			call_kwargs = filter_call_kwargs(sig, body)

			# For live streaming: run the capability and interleave tokens as they arrive
			# token_buf is populated by _StreamProxy.generate_text during method execution
			result = method(**call_kwargs)
			elapsed = round(time.time() - t0, 2)
			ctx.run_history.appendleft({
				'cap_name': cap_name, 'params': body,
				'status': 'success', 'elapsed': elapsed,
				'ts': time.time(),
			})
			ctx.record_run(cap_name, body, result, 'success', elapsed, 200)
			# Emit tokens collected during generation (live if model streamed, post-hoc otherwise)
			if token_buf:
				for tok in token_buf:
					if tok:
						yield f"data: {_json.dumps({'type': 'token', 'text': tok})}\n\n"
			elif isinstance(result, dict):
				# Fallback chunking for non-streaming engines
				for _k in ('content', 'report', 'analysis', 'result', 'text', 'summary', 'answer', 'brief'):
					_v = result.get(_k)
					if isinstance(_v, str) and _v:
						for _i in range(0, len(_v), 80):
							yield f"data: {_json.dumps({'type': 'token', 'text': _v[_i:_i+80]})}\n\n"
						break
			yield f"data: {_json.dumps({'type': 'done', 'result': result, 'elapsed': elapsed})}\n\n"
		except Exception as exc:
			yield f"data: {_json.dumps({'type': 'error', 'message': str(exc)})}\n\n"

	return Response(_generate(), mimetype='text/event-stream',
	                headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})

# ── Export (download file) ─────────────────────────────────────────────

@pipelines_bp.route('/api/export', methods=['POST'])
def export_result():
	import tempfile, os as _os
	body   = request.get_json(force=True, silent=True) or {}
	fmt    = body.get('format', 'docx').lower()
	data   = body.get('data') or {}
	allowed = {'docx', 'pdf', 'xlsx', 'pptx'}
	if fmt not in allowed:
		return jsonify({'error': f'Unsupported format: {fmt}'}), 400

	try:
		from core.result import ThuonResult
		from flask import after_this_request
		result = ThuonResult(data, 'export')
		import os as _os
		_fd, tmp = tempfile.mkstemp(suffix=f'.{fmt}')
		_os.close(_fd)
		@after_this_request
		def _remove_tmp(response):
			try: _os.unlink(tmp)
			except OSError: pass
			return response
		if fmt == 'docx':
			result.to_docx(tmp)
		elif fmt == 'pdf':
			result.to_pdf(tmp)
		elif fmt == 'xlsx':
			result.to_xlsx(output_path=tmp)
		elif fmt == 'pptx':
			result.to_slides(tmp)
		mime_map = {'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
		            'pdf':  'application/pdf',
		            'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
		            'pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation'}
		return send_file(tmp, mimetype=mime_map[fmt],
		                 as_attachment=True,
		                 download_name=f'thuon_export.{fmt}')
	except Exception as exc:
		return jsonify({'error': str(exc)}), 500

# ── Pipelines UI ───────────────────────────────────────────────────────

@pipelines_bp.route('/pipelines')
def pipelines_index():
	import glob, yaml as _yaml
	pipelines_dir = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'pipelines')
	specs = []
	for path in sorted(glob.glob(os.path.join(pipelines_dir, '*.yaml')) +
	                   glob.glob(os.path.join(pipelines_dir, '*.yml'))):
		try:
			with open(path) as f:
				spec = _yaml.safe_load(f)
			import re as _re

			def _inputs_of(obj):
				found = []
				if isinstance(obj, dict):
					for v in obj.values():
						found.extend(_inputs_of(v))
				elif isinstance(obj, list):
					for v in obj:
						found.extend(_inputs_of(v))
				elif isinstance(obj, str):
					found.extend(_re.findall(r'\{input\.(\w+)\}', obj))
				return found

			_steps = spec.get('steps', []) or []
			specs.append({'name': spec.get('name', os.path.basename(path)),
			              'description': spec.get('description', ''),
			              'steps': _steps,
			              'inputs': sorted(set(_inputs_of(_steps)))})
		except Exception:
			pass
	last_runs: dict = {}
	try:
		from core.pipeline_checkpoint_store import get_checkpoint_store

		_durations: dict[str, list[float]] = {}
		for run in get_checkpoint_store().list_runs(limit=300):
			name = run.get('pipeline_name')
			if not name:
				continue
			if name not in last_runs:
				last_runs[name] = {'started_at': run.get('started_at'), 'status': run.get('status')}
			try:
				dur = float(run.get('updated_at') or 0) - float(run.get('started_at') or 0)
				if dur > 0:
					_durations.setdefault(name, []).append(dur)
			except Exception:
				pass
		for name, ds in _durations.items():
			if name in last_runs and ds:
				last_runs[name]['avg_s'] = round(sum(ds[:5]) / len(ds[:5]), 1)
	except Exception:
		pass
	return render_template('pipelines.html', pipelines=specs, last_runs=last_runs)

@pipelines_bp.route('/pipeline/<pipe_name>')
def pipeline_page(pipe_name):
	import yaml as _yaml
	# Defence in depth: the default converter already rejects slashes.
	pipe_name = os.path.basename(pipe_name)
	pipelines_dir = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'pipelines')
	for ext in ('.yaml', '.yml'):
		path = os.path.join(pipelines_dir, pipe_name + ext)
		if os.path.exists(path):
			with open(path) as f:
				spec = _yaml.safe_load(f)
			# Extract {input.x} template vars
			import re
			raw = str(spec)
			inputs = sorted(set(re.findall(r'\{input\.(\w+)\}', raw)))
			return render_template('pipeline_run.html', spec=spec, inputs=inputs, pipe_name=pipe_name)
	flash(f'Pipeline "{pipe_name}" not found.', 'error')
	return render_template('pipelines.html', pipelines=[]), 404

@pipelines_bp.route('/api/pipeline/<pipe_name>', methods=['POST'])
def run_pipeline(pipe_name):
	import yaml as _yaml
	pipe_name = os.path.basename(pipe_name)
	body = request.get_json(force=True, silent=True) or {}
	project_id = str(body.pop('_project_id', '') or body.pop('project_id', '') or '')
	pipelines_dir = os.path.join(os.path.dirname(__file__), '..', '..', 'data', 'pipelines')
	spec = None
	for ext in ('.yaml', '.yml'):
		path = os.path.join(pipelines_dir, pipe_name + ext)
		if os.path.exists(path):
			with open(path) as f:
				spec = _yaml.safe_load(f)
			break
	if spec is None:
		return jsonify({'error': f'Pipeline "{pipe_name}" not found'}), 404

	try:
		runner = ctx.make_pipeline_runner()
		t0 = time.time()
		step_results = runner.run(spec, body)
		# runner.run returns a ThuonResult wrapper; unwrap before
		# jsonify (previously real runs 500'd after succeeding).
		if hasattr(step_results, 'to_dict'):
			step_results = step_results.to_dict()
		elapsed = round(time.time() - t0, 2)
		out = {'pipeline': pipe_name, 'steps': step_results, 'elapsed': elapsed}
		_run_id = getattr(runner, 'last_run_id', None)
		if _run_id:
			out['run_id'] = _run_id
			try:
				from core.pipeline_checkpoint_store import get_checkpoint_store as _gcs

				_timings = _gcs().get_step_results(_run_id)
				out['step_timings'] = {
					n: round(float(d.get('elapsed') or 0), 3) for n, d in _timings.items()
				}
			except Exception:
				pass
		artifact_id = None
		if project_id:
			try:
				from core.chat_store import get_chat_store
				art = get_chat_store().add_artifact(
					project_id, 'pipeline_output', f'{pipe_name} run',
					json.dumps(out, indent=2, default=str),
					metadata={'pipeline': pipe_name, 'inputs': body, 'elapsed': elapsed},
				)
				artifact_id = art['id'] if art else None
			except Exception:
				artifact_id = None
		if artifact_id:
			out['artifact_id'] = artifact_id
		try:
			from core.notification_bus import get_notification_bus

			get_notification_bus().publish(
				'pipeline_done', f'Pipeline finished: {pipe_name}',
				body=f'{elapsed}s · {len(step_results) if isinstance(step_results, dict) else "?"} steps',
				url=f'/pipeline/{pipe_name}')
		except Exception:
			pass
		return jsonify(out)
	except Exception as exc:
		return jsonify({'error': str(exc), 'pipeline': pipe_name}), 500

# ── RFP tracker ────────────────────────────────────────────────────────────

@pipelines_bp.route('/api/pipeline/<run_id>/resume', methods=['POST'])
def pipeline_resume(run_id):
	"""Resume a checkpointed pipeline run from the last successful step."""
	from core.pipeline_checkpoint_store import get_checkpoint_store
	store = get_checkpoint_store()
	run   = store.get_run(run_id)
	if run is None:
		return jsonify({'error': f'Run {run_id} not found'}), 404

	pipeline_name = run['pipeline_name']
	inputs        = run.get('inputs') or {}
	try:
		result = ctx.make_pipeline_runner().run(
			pipeline_name,
			inputs=inputs,
			run_id=run_id,
		)
	except Exception as exc:
		return jsonify({'error': str(exc)}), 500

	return jsonify({'run_id': run_id, 'result': result if isinstance(result, dict) else {'output': str(result)}})

# Opt-in Telegram getUpdates polling (THUON_TELEGRAM_POLLING=1):
# outbound-only approval decisions, no public webhook needed.
try:
	from core.telegram import start_polling as _start_tg_polling

	_start_tg_polling()
except Exception:
	pass


def register_pipeline_blueprints(app) -> None:
	app.register_blueprint(pipelines_bp)
