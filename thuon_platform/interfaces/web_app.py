# interfaces/web_app.py

import sys
import os
import json

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from flask import Flask, request, jsonify, render_template, flash, abort, redirect, session, url_for
from flask_cors import CORS

import collections
import hmac
import logging
import secrets
import time
from typing import Any
from urllib.parse import urlparse

logger = logging.getLogger('thuon.web')

from core.ai_engine import OllamaModel
from core.search_engine import DuckDuckGoSearch
from core.data_handler import DatabaseHandler
from core.rag_engine import RAGEngine
from core.knowledge_graph_manager import KnowledgeGraphManager
from core.template_manager import TemplateManager
from core.settings_manager import get_settings
from core.registry import CAPABILITY_REGISTRY, CATEGORY_MAP as _CATEGORY_MAP
from interfaces.route_modules import pipeline_helpers as _ph

_capability_methods = _ph.capability_methods
_clean_triggers = _ph.clean_triggers
_clean_destinations = _ph.clean_destinations
_workflow_ordered_steps = _ph.workflow_ordered_steps
_load_pipeline_spec = _ph.load_pipeline_spec
_trigger_params = _ph.trigger_params
_webhook_trigger_params = _ph.webhook_trigger_params

# Run history — last 50 entries, shared across requests
_run_history: collections.deque = collections.deque(maxlen=50)

# Lazy Thuon instance for NL routing
_thuon_router = None


def _get_router():
	global _thuon_router
	if _thuon_router is None:
		from thuon import Thuon as _Thuon
		_thuon_router = _Thuon()
	return _thuon_router


# ---------------------------------------------------------------------------
# Capability registry
# ---------------------------------------------------------------------------

_APP_STARTED_AT = time.time()


# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------



def create_app() -> Flask:
	settings = get_settings()
	app = Flask(__name__, template_folder='templates')
	# A fixed default secret means every install shares one signing key, so a
	# session cookie could be forged. Generate a per-process key instead: only
	# flash messages ride on the session, so losing it on restart is harmless.
	_secret = settings.get_setting('flask.secret_key', '')
	if not _secret:
		_secret = secrets.token_hex(32)
		logger.warning('flask.secret_key unset; using an ephemeral per-process key')
	app.secret_key = _secret
	app.permanent_session_lifetime = 30 * 24 * 3600  # 'remember this device'
	# Same-origin only. Thuon's API includes capabilities that SSH into the
	# fleet as root; a wildcard CORS policy lets any page in the browser drive
	# them. Opt into extra origins explicitly via flask.cors_origins.
	_origins = settings.get_setting('flask.cors_origins', []) or []
	if isinstance(_origins, str):
		_origins = [_origins]
	if isinstance(_origins, (list, tuple)) and _origins:
		CORS(app, origins=list(_origins))

	from core.capability_support import CapabilityInputError, filter_call_kwargs

	@app.errorhandler(CapabilityInputError)
	def _capability_input_error(exc: CapabilityInputError):
		"""JSON 400 contract for bad capability/query input (was HTML 500)."""
		return jsonify({'status': 'error', 'error': str(exc)}), 400

	def _arg_int(name: str, default: int) -> int:
		raw = request.args.get(name)
		if raw is None or raw == '':
			return default
		try:
			return int(raw)
		except (TypeError, ValueError):
			raise CapabilityInputError(f'{name} must be an integer') from None

	# The API is unauthenticated and reaches capabilities that execute code
	# and SSH to the fleet, so browser-driven requests need two extra checks
	# that CORS alone cannot provide.
	_LOOPBACK_HOSTS = {'localhost', '127.0.0.1', '::1'}

	@app.before_request
	def _same_origin_guard():
		# The Telegram webhook is machine-to-machine (no browser Origin,
		# public Host via tunnel/proxy) and is authenticated by its
		# mandatory shared-secret header instead — fail-closed there.
		if request.path in ('/api/telegram/webhook', '/api/whatsapp/webhook'):
			return None
		# 1) DNS-rebinding defence: while the server is loopback-bound, only
		#    loopback Host headers are legitimate. A public bind is an
		#    explicit opt-in (flask.allow_public_bind), matching run_app().
		hostname = urlparse(f'//{request.host}').hostname or ''
		if (hostname not in _LOOPBACK_HOSTS
				and not settings.get_setting('flask.allow_public_bind', False)):
			abort(403)
		# 2) CSRF defence: a cross-site page can send a "simple" POST
		#    (text/plain, no preflight) and request.get_json(force=True)
		#    would still parse it. Reject foreign Origins on state changes.
		#    Browser extensions post from chrome-extension:// origins;
		#    /api/clip accepts those (token auth still applies there).
		if request.method not in ('GET', 'HEAD', 'OPTIONS'):
			origin = request.headers.get('Origin')
			if origin and urlparse(origin).netloc != request.host:
				if not (request.path == '/api/clip' and origin.startswith('chrome-extension://')):
					abort(403)

	# Optional token auth. Off by default for loopback-only single-user use;
	# set flask.auth_token (or THUON_AUTH_TOKEN) before exposing the API.
	from interfaces.route_modules.auth_tokens import resolve_auth_token

	_auth_token = resolve_auth_token(settings)
	# Scoped token for the clip endpoint only (browser extension / hotkey
	# capture should hold this, not the full API token).
	_clip_token = (os.environ.get('THUON_CLIP_TOKEN') or '').strip()
	_wearable_token = (os.environ.get('THUON_WEARABLE_TOKEN') or '').strip()
	# Thuon is personal/single-user: one shared token (or passkey/SSO
	# session, which stores that same token) is the whole auth model.
	# There is intentionally no multi-user RBAC.

	@app.before_request
	def _require_token():
		# Resolved per request (same source as auth_routes login): token
		# rotation/revocation takes effect without restart, and the gate
		# can never disagree with the login check.
		_auth_token_now = resolve_auth_token(settings)
		if not _auth_token_now:
			return None
		if (request.path in ('/login', '/health') or request.path.startswith('/static')
				or request.path.startswith('/api/auth/passkey/login')
				or request.path == '/login/sso' or request.path.startswith('/login/sso/')
				or request.path.startswith('/api/connectors/google/')
				or request.path.startswith('/api/connectors/microsoft/')
				or request.path in ('/api/telegram/webhook', '/api/whatsapp/webhook')):
			return None
		auth_header = request.headers.get('Authorization', '')
		supplied = (
			request.headers.get('X-API-Token')
			or (auth_header[7:] if auth_header.startswith('Bearer ') else '')
			or str(session.get('thuon_token') or '')
		)
		if supplied and hmac.compare_digest(supplied, _auth_token_now):
			return None
		_clip_token_now = (os.environ.get('THUON_CLIP_TOKEN') or '').strip()
		if _clip_token_now and request.path in ('/api/clip', '/api/import') and supplied and hmac.compare_digest(supplied, _clip_token_now):
			return None
		_wearable_token_now = (os.environ.get('THUON_WEARABLE_TOKEN') or '').strip()
		if _wearable_token_now and request.method == 'POST' and request.path == '/api/wearables/events' and supplied and hmac.compare_digest(supplied, _wearable_token_now):
			return None
		if request.method == 'GET' and request.accept_mimetypes.accept_html and not request.path.startswith('/api/'):
			_kwargs = {'next': request.path}
			if session.get('thuon_token'):
				_kwargs['expired'] = '1'
			return redirect(url_for('auth.login', **_kwargs))
		return jsonify({'error': 'unauthorized'}), 401

	@app.context_processor
	def _inject_sidebar():
		from collections import defaultdict
		cats: dict[str, list[str]] = defaultdict(list)
		for name in CAPABILITY_REGISTRY:
			cat = _CATEGORY_MAP.get(name, 'other')
			cats[cat].append(name)
		_CAT_ORDER = ['research', 'content', 'strategy', 'analytics', 'hr', 'risk', 'data', 'dev', 'sysadmin', 'other']
		sidebar_groups = [
			(cat, sorted(cats[cat]))
			for cat in _CAT_ORDER
			if cat in cats
		]
		return dict(
			sidebar_groups=sidebar_groups,
			current_path=request.path,
			icon_map=_ICON_MAP,
		)

	@app.template_filter('categorize')
	def categorize_filter(cap_name: str) -> str:
		return _CATEGORY_MAP.get(cap_name, 'other')

	@app.template_filter('cap_icon')
	def cap_icon_filter(cap_name: str) -> str:
		cat = _CATEGORY_MAP.get(cap_name, 'other')
		return _ICON_MAP.get(cat, _ICON_MAP['other'])[0]

	@app.template_filter('cap_icon_style')
	def cap_icon_style_filter(cap_name: str) -> str:
		cat = _CATEGORY_MAP.get(cap_name, 'other')
		_, bg, color = _ICON_MAP.get(cat, _ICON_MAP['other'])
		return f'background:{bg};border-color:{color}33;'

	# Shared service instances (lazy — created once per process)
	_services: dict = {}

	def _get_services() -> dict:
		if _services:
			return _services
		_services['ai_engine'] = OllamaModel()
		_services['search_engine'] = DuckDuckGoSearch()
		_services['template_manager'] = TemplateManager()
		try:
			_services['db_handler'] = DatabaseHandler()
			_services['db_handler'].connect()
		except Exception:
			_services['db_handler'] = None
		try:
			_services['kg_manager'] = KnowledgeGraphManager.from_settings()
			_services['rag_engine'] = RAGEngine(_services['ai_engine'], _services['kg_manager'])
		except Exception:
			_services['rag_engine'] = None
		try:
			from core.company_profile import get_company_profile
			_services['company_profile'] = get_company_profile()
		except Exception:
			_services['company_profile'] = None
		try:
			from core.memory_store import get_memory_store
			_services['memory_store'] = get_memory_store()
		except Exception:
			_services['memory_store'] = None
		try:
			from core.calendar_store import CalendarStore
			_services['calendar_store'] = CalendarStore()
		except Exception:
			_services['calendar_store'] = None
		try:
			from core.notification_bus import get_notification_bus
			_services['notification_bus'] = get_notification_bus()
		except Exception:
			_services['notification_bus'] = None
		try:
			from core.session_store import SessionStore
			_services['session_store'] = SessionStore(data_handler=_services.get('db_handler'))
		except Exception:
			_services['session_store'] = None
		try:
			from core.market_signal_provider import get_market_signal_provider
			_services['market_signal_provider'] = get_market_signal_provider(
				search_engine=_services.get('search_engine'),
			)
		except Exception:
			_services['market_signal_provider'] = None
		return _services

	def _build_instance(cap_name: str, ai_engine_override=None):
		cfg = CAPABILITY_REGISTRY[cap_name]
		svc = _get_services()
		import importlib
		mod = importlib.import_module(cfg['module'])
		cls = getattr(mod, cfg['class'])

		# Route to the correct model tier when the skill declares one
		if ai_engine_override is None:
			try:
				from core.skill_registry import SkillRegistry
				from core.ai_engine import get_ai_engine
				manifest = SkillRegistry.get_instance().get(cap_name)
				tier = getattr(manifest, 'model_tier', 'standard') if manifest else 'standard'
				if tier and tier != 'standard':
					ai_engine_override = get_ai_engine(tier)
			except Exception:
				pass

		dep_map = {
			'ai_engine': ai_engine_override or svc.get('ai_engine'),
			'search_engine': svc.get('search_engine'),
			'db_handler': svc.get('db_handler'),
			'rag_engine': svc.get('rag_engine'),
			'template_manager': svc.get('template_manager'),
			'company_profile': svc.get('company_profile'),
			'market_signal_provider': svc.get('market_signal_provider'),
		}
		needed = {d: dep_map[d] for d in cfg['deps'] if d in dep_map and dep_map[d] is not None}

		# Map dep keys to constructor param names
		param_rename: dict[str, str] = {'db_handler': 'data_handler'}
		kwargs: dict[str, Any] = {
			param_rename.get(k, k): v for k, v in needed.items()
		}
		return cls(**kwargs)

	def _effects_gate(cap_name: str, method_name: str, cfg: dict, params: dict) -> dict | None:
		"""Effects policy at every dispatch seam (HTTP, chat tools,
		pipelines). Returns a result dict to short-circuit with
		(pending_approval / error), or None to proceed."""
		from core.approvals import get_approval_store
		from core.effects_policy import evaluate as _evaluate_effects

		decision, reason = _evaluate_effects(cap_name, method_name, cfg, get_approval_store())
		if decision == 'allow':
			return None
		if decision == 'block':
			return {'status': 'error', 'error': reason,
					'blocked_always_you': reason.startswith('always-you'),
					'blocked_budget': reason.startswith('llm budget'),
					'capability': cap_name, 'method': method_name}
		summary = ', '.join(f'{k}={str(v)[:80]!r}' for k, v in sorted((params or {}).items()))
		pending = get_approval_store().create(
			f'Irreversible action pending approval: {cap_name}.{method_name} '
			f'({reason}) params: {summary[:400]}')
		return {'status': 'pending_approval', 'approval_id': pending.id,
				'capability': cap_name, 'method': method_name, 'error': reason}

	def _execute_tool(cap_name: str, args: dict):
		"""Execute one capability by name with the same semantics as POST /api/<cap>."""
		cfg = CAPABILITY_REGISTRY[cap_name]
		params = dict(args or {})
		for p in cfg['params']:
			if params.get(p['name']) is None and not p.get('required') and 'default' in p:
				params[p['name']] = p['default']
		gate = _effects_gate(cap_name, str(cfg['method']), cfg, params)
		if gate is not None:
			return gate
		instance = _build_instance(cap_name)
		method = getattr(instance, cfg['method'])
		import inspect as _inspect
		sig = _inspect.signature(method)
		call_kwargs = filter_call_kwargs(sig, params)
		result = method(**call_kwargs)
		return result if isinstance(result, dict) else {'result': result}

	class _CapProxy:
		"""Callable proxy for one capability instance.

		Calling it runs the registry default method; attribute access
		delegates to a named method on the instance (signature-filtered),
		which is what PipelineRunner step ``method:`` dispatch needs.
		A plain closure has no ``.brief``/``.approval`` attributes, so
		non-default builder methods previously validated then failed.
		"""
		def __init__(self, instance, default_method_name: str, cap_name: str = '', cfg: dict | None = None):
			self._instance = instance
			self._default = default_method_name
			self._cap_name = cap_name
			self._cfg = cfg or {}

		def _filtered(self, method, method_name: str):
			import inspect

			try:
				sig = inspect.signature(method)
				allowed = set(sig.parameters)
				if any(p.kind is inspect.Parameter.VAR_KEYWORD
					   for p in sig.parameters.values()):
					allowed = None  # **kwargs delegate: pass everything
			except (TypeError, ValueError):
				allowed = None

			def _call(**kwargs):
				if self._cap_name:
					gate = _effects_gate(self._cap_name, method_name, self._cfg, kwargs)
					if gate is not None:
						return gate
				if allowed is None:
					return method(**kwargs)
				return method(**{k: v for k, v in kwargs.items() if k in allowed})

			return _call

		def __call__(self, **kwargs):
			return self._filtered(getattr(self._instance, self._default), self._default)(**kwargs)

		def __getattr__(self, name):
			if name.startswith('_'):
				raise AttributeError(name)
			method = getattr(self._instance, name, None)
			if not callable(method):
				raise AttributeError(name)
			return self._filtered(method, name)

	class _PlatformShim:
		"""
		Thin shim so PipelineRunner can call capabilities via _build_instance.

		PipelineRunner is annotated against Thuon; this duck-types the one
		method it uses (attribute access returning a callable proxy), so
		the cast at the construction site is deliberate rather than a
		widening.
		"""
		def __getattr__(self, name):
			if name in CAPABILITY_REGISTRY:
				cfg = CAPABILITY_REGISTRY[name]
				instance = _build_instance(name)
				return _CapProxy(instance, str(cfg['method']), cap_name=name, cfg=cfg)
			raise AttributeError(name)

	def _make_pipeline_runner():
		from core.pipeline_runner import PipelineRunner
		return PipelineRunner(_PlatformShim())  # type: ignore[arg-type]

	def _record_run(cap_name: str, params: dict, result, status: str, elapsed, http_status):
		"""Persist a capability run so it can be restored/exported later."""
		try:
			from core.chat_store import get_chat_store
			clean_params = {k: v for k, v in (params or {}).items() if not str(k).startswith('_')}
			return get_chat_store().record_capability_run(
				cap_name, clean_params, result, status=status,
				elapsed=elapsed, http_status=http_status,
				project_id=str((params or {}).get('_project_id') or ''),
			)
		except Exception:
			return None

	def _execute_scheduled_job(job: dict) -> dict:
		"""Run one scheduled job and store its output as a project artifact."""
		from core.chat_store import get_chat_store
		kind = str(job.get('kind') or '')
		target = str(job.get('target') or '')
		params = job.get('params') or {}
		if not isinstance(params, dict):
			params = {}
		metadata: dict = {'job_id': job.get('id'), 'job_name': job.get('name'), 'kind': kind, 'target': target, 'params': params}
		if kind == 'builtin':
			from core.scheduler import run_builtin

			result = run_builtin(target)
			content = json.dumps(result, indent=2, default=str)
		elif kind == 'pipeline':
			import yaml as _yaml
			pipelines_dir = os.path.join(os.path.dirname(__file__), '..', 'data', 'pipelines')
			spec = None
			for ext in ('.yaml', '.yml'):
				path = os.path.join(pipelines_dir, os.path.basename(target) + ext)
				if os.path.exists(path):
					with open(path) as f:
						spec = _yaml.safe_load(f)
					break
			if spec is None:
				raise ValueError(f'Pipeline {target!r} not found')
			result = _make_pipeline_runner().run(spec, params)
			if hasattr(result, 'to_dict'):
				result = result.to_dict()
			content = json.dumps(result if isinstance(result, dict) else {'result': result}, indent=2, default=str)
		elif kind == 'capability':
			result = _execute_tool(target, params)
			content = json.dumps(result, indent=2, default=str)
		elif kind == 'chat_query':
			prompt = str(params.get('prompt') or target or '').strip()
			if not prompt:
				raise ValueError('chat_query job needs a prompt (target or params.prompt)')
			from interfaces.route_modules.chat_routes import _chat_events

			events = list(_chat_events({'messages': [{'role': 'user', 'content': prompt}]}))
			done = next((e for e in reversed(events) if e.get('type') == 'done'), None)
			if done is None:
				raise RuntimeError('chat query produced no result')
			content = str(done.get('reply') or '')
			_raw_calls = done.get('calls') or []
			metadata['calls'] = [c.get('name') for c in _raw_calls if isinstance(c, dict)] if isinstance(_raw_calls, list) else []
			metadata['model'] = done.get('model')
		else:
			raise ValueError(f'Unknown job kind {kind!r}')
		artifact_id = None
		if job.get('project_id'):
			art = get_chat_store().add_artifact(
				job['project_id'], 'scheduled_run', f"{job.get('name') or target} — run", content, metadata=metadata,
			)
			artifact_id = art['id'] if art else None
		return {'artifact_id': artifact_id, 'kind': kind, 'target': target}

	# Register and start the user-schedule runner (idempotent per process)
	try:
		from core.job_scheduler import get_job_runner
		_runner = get_job_runner()
		_runner.register_executor(_execute_scheduled_job)
		_runner.start()
	except Exception:
		pass

	# Register MCP blueprint — exposes all capabilities as MCP tools at POST /mcp
	from core.mcp_server import build_mcp_blueprint
	app.register_blueprint(build_mcp_blueprint(_build_instance))
	from interfaces.route_modules.approvals_routes import approvals_bp
	from interfaces.route_modules.kb_routes import kb_bp

	app.register_blueprint(approvals_bp)
	app.register_blueprint(kb_bp)
	from interfaces.route_modules.demo_routes import demo_bp

	app.register_blueprint(demo_bp)
	from interfaces.route_modules.runs_routes import runs_bp

	app.register_blueprint(runs_bp)
	from interfaces.route_modules.discovery_routes import discovery_bp

	app.register_blueprint(discovery_bp)
	from interfaces.route_modules.strategy_routes import strategy_bp

	app.register_blueprint(strategy_bp)
	# Expose factory so the stdio MCP transport (main.py mcp) can reuse it
	app.instance_factory = _build_instance  # type: ignore[attr-defined]

	# ---------------------------------------------------------------------------
	# Routes
	# ---------------------------------------------------------------------------

	@app.route('/')
	def index():
		return render_template('index.html', capabilities=CAPABILITY_REGISTRY, category_map=_CATEGORY_MAP)

	@app.route('/capability/<cap_name>')
	def capability_page(cap_name):
		if cap_name not in CAPABILITY_REGISTRY:
			flash(f'Capability "{cap_name}" not found.', 'error')
			return render_template('index.html', capabilities=CAPABILITY_REGISTRY), 404
		from datetime import date as _date
		from core.skill_registry import SkillRegistry as _SR

		_manifest = _SR.get_instance().get(cap_name)
		_tier = (_manifest.model_tier if _manifest else None) or CAPABILITY_REGISTRY[cap_name].get('model_tier') or 'standard'
		return render_template('capability.html', cap_name=cap_name, cap_info=CAPABILITY_REGISTRY[cap_name], today=_date.today().isoformat(), model_tier=_tier)

	@app.route('/api/capabilities')
	def list_capabilities():
		from core.skill_registry import SkillRegistry

		registry = SkillRegistry.get_instance()
		out = {}
		for name, cfg in CAPABILITY_REGISTRY.items():
			manifest = registry.get(name) if registry is not None else None
			out[name] = {
				'description': cfg['description'],
				'method': cfg['method'],
				'params': cfg['params'],
				'endpoint': f'/api/{name}',
				'model_tier': (manifest.model_tier if manifest else None) or cfg.get('model_tier') or 'standard',
			}
		return jsonify(out)

	@app.route('/api/<cap_name>', methods=['POST'])
	def run_capability(cap_name):
		if cap_name not in CAPABILITY_REGISTRY:
			return jsonify({'error': f'Capability "{cap_name}" not found'}), 404

		cfg = CAPABILITY_REGISTRY[cap_name]
		body = request.get_json(force=True, silent=True) or {}

		# Coerce types for list params that arrive as JSON strings
		for p in cfg['params']:
			val = body.get(p['name'])
			if val is not None and p['type'] == 'list' and isinstance(val, str):
				try:
					body[p['name']] = json.loads(val)
				except Exception:
					body[p['name']] = [v.strip() for v in val.split(',') if v.strip()]
				val = body[p['name']]
			elif p['name'] == 'contact_details' and isinstance(val, str):
				try:
					body[p['name']] = json.loads(val)
				except Exception:
					body[p['name']] = {}
			elif p['name'] == 'connection_parameters' and isinstance(val, str):
				try:
					body[p['name']] = json.loads(val)
				except Exception:
					body[p['name']] = {}
			if val is None and not p['required'] and 'default' in p:
				body[p['name']] = p['default']

		t0 = time.time()
		try:
			instance = _build_instance(cap_name)
			# Builder-method dispatch: caps in _BUILDER_METHOD_CAPS expose
			# their non-default methods over HTTP via {"method": "..."} so
			# e.g. POST /api/notebook {method:'audio_overview', ...} works
			# outside pipelines (the notebook page relies on this).
			method_name = str(body.pop('method', '') or '')
			if method_name:
				if cap_name not in _BUILDER_METHOD_CAPS or method_name not in _capability_methods(cap_name):
					raise CapabilityInputError(f'capability {cap_name!r} has no method {method_name!r}')
			else:
				method_name = cfg['method']
			# Effects policy at every dispatch seam (HTTP here; chat tools
			# and pipeline proxies share _effects_gate).
			_gate = _effects_gate(cap_name, method_name, cfg, body)
			if _gate is not None:
				_code = 403 if (_gate.get('blocked_always_you') or _gate.get('blocked_budget')) else 202
				return jsonify(_gate), _code
			method = getattr(instance, method_name)
			import inspect
			sig = inspect.signature(method)
			call_kwargs = filter_call_kwargs(sig, body)
			result = method(**call_kwargs)
			elapsed = round(time.time() - t0, 2)

			# Annotate with a confidence block. Results are plain dicts; a
			# capability returning something else is left untouched.
			if isinstance(result, dict) and '_confidence' not in result:
				try:
					from core.confidence import ConfidenceCalibrator
					result = ConfidenceCalibrator().annotate(result)
				except Exception as exc:  # noqa: BLE001
					logger.debug('Confidence scoring skipped for %s: %s', cap_name, exc)

			_run_history.appendleft({
				'cap_name': cap_name, 'params': body,
				'status': 'success', 'elapsed': elapsed,
				'ts': time.time(),
			})
			run_rec = _record_run(cap_name, body, result, 'success', elapsed, 200)
			if isinstance(result, dict) and run_rec:
				result = {**result, '_run_id': run_rec['id']}
			return jsonify(result)
		except CapabilityInputError as exc:
			return jsonify({'status': 'error', 'error': str(exc), 'capability': cap_name}), 400
		except Exception as exc:
			elapsed = round(time.time() - t0, 2)
			_run_history.appendleft({
				'cap_name': cap_name, 'params': body,
				'status': 'error', 'elapsed': elapsed,
				'ts': time.time(),
			})
			_record_run(cap_name, body, {'error': str(exc)}, 'error', elapsed, 500)
			return jsonify({'error': str(exc), 'capability': cap_name}), 500

	@app.route('/health')
	def health():
		svc = _get_services()
		settings = get_settings()
		from core.ollama_usage import is_cloud_model
		_model_name = settings.get_setting('ollama.model', '')
		_ollama_ok = False
		if svc.get('ai_engine'):
			_cache = app.config.setdefault('ollama_ping_cache', {})
			_now = time.time()
			if _now - float(_cache.get('ts') or 0) >= 10:
				try:
					import requests as _rq

					_ep = settings.get_setting('ollama.endpoint', 'http://localhost:11434').rstrip('/')
					_ollama_ok = _rq.get(_ep + '/api/tags', timeout=1.5).ok
				except Exception:
					_ollama_ok = False
				_cache['ts'] = _now
				_cache['ok'] = _ollama_ok
			else:
				_ollama_ok = bool(_cache.get('ok'))
		status: dict[str, Any] = {
			'uptime_s': int(time.time() - _APP_STARTED_AT),
			'status': 'ok',
			'ollama': 'connected' if _ollama_ok else 'unavailable',
			'model': _model_name,
			'model_cloud': is_cloud_model(_model_name, settings.get_setting('ollama.endpoint', '')),
			'postgres': 'connected' if svc.get('db_handler') else 'unavailable',
			'weaviate': 'connected' if svc.get('rag_engine') else 'unavailable',
			'capabilities_registered': len(CAPABILITY_REGISTRY),
			'registry_load_errors': list(__import__('core.registry', fromlist=['_LOAD_ERRORS'])._LOAD_ERRORS),
		}
		_failures = app.config.setdefault('health_down_since', {})
		for _svc, _key in (('ollama', 'ollama'), ('postgres', 'postgres'), ('weaviate', 'weaviate')):
			_is_up = status.get(_key) == 'connected'
			if _is_up:
				_failures.pop(_svc, None)
			else:
				_failures.setdefault(_svc, time.time())
				status[f'{_key}_down_since'] = int(_failures[_svc])
		try:
			from core.chat_store import get_chat_store
			_u = get_chat_store().ollama_usage_stats()
			status['ollama_usage'] = {
				'events': _u['events'], 'total_tokens': _u['total_tokens'],
				'output_tokens': _u['output_tokens'], 'cloud_output_tokens': _u['cloud_output_tokens'],
				'avg_output_tok_per_sec': _u['avg_output_tok_per_sec'],
				'cache_hit_ratio': _u['cache_hit_ratio'],
			}
		except Exception:
			status['ollama_usage'] = None
		if 'text/html' in (request.headers.get('Accept') or ''):
			return render_template('health.html', health=status)
		return jsonify(status)

	# ── Natural-language dispatch ──────────────────────────────────────────

	@app.route('/api/do', methods=['POST'])
	def nl_dispatch():
		import inspect
		from core.skill_context import build_context
		from core.skill_router import SkillRouter

		body = request.get_json(force=True, silent=True) or {}
		instruction = (body.get('instruction') or '').strip()
		if not instruction:
			return jsonify({'error': 'instruction is required'}), 400

		svc = _get_services()
		router = SkillRouter(ai_engine=svc.get('ai_engine'))

		# Single call returns both name and params atomically — avoids the split-brain
		# where route() and route_with_params() could independently resolve different caps.
		cap_name, params = router.route_with_params(
			instruction,
			allowed_names=set(CAPABILITY_REGISTRY),
		)

		from core.skill_registry import SkillRegistry
		manifest = SkillRegistry.get_instance().get(cap_name)
		skill_only = manifest is not None and bool(manifest.body) and cap_name not in CAPABILITY_REGISTRY
		if cap_name not in CAPABILITY_REGISTRY and not skill_only:
			return jsonify({
				'error': 'Could not route instruction to a known capability',
				'instruction': instruction,
			}), 422

		cfg = CAPABILITY_REGISTRY[cap_name]
		for p in cfg['params']:
			if p['name'] not in params and not p.get('required') and 'default' in p:
				params[p['name']] = p['default']

		if not skill_only:
			_gate = _effects_gate(cap_name, str(cfg['method']), cfg, params)
			if _gate is not None:
				_code = 403 if (_gate.get('blocked_always_you') or _gate.get('blocked_budget')) else 202
				return jsonify(_gate), _code

		# Render SKILL.md body — substitute $ARGUMENTS with the original instruction
		# and inject into any 'prompt' param the capability accepts.
		from core.skill_registry import SkillRegistry
		manifest   = SkillRegistry.get_instance().get(cap_name)
		skill_prompt: str | None = None
		if manifest and manifest.body:
			skill_prompt = manifest.body.replace('$ARGUMENTS', instruction)

		t0 = time.time()
		if skill_only:
			from core.skill_runner import SkillRunner
			try:
				svc = _get_services()
				ai = svc.get('ai_engine')
				res = SkillRunner(cap_name, ai).run(instruction=instruction)
				skill_prompt = manifest.body.replace('$ARGUMENTS', instruction) if manifest and manifest.body else None
				return jsonify({'capability': cap_name, 'params': params, 'result': res, 'elapsed': round(time.time() - t0, 2), 'routed_by': 'markdown_skill', 'skill_prompt': skill_prompt})
			except Exception as exc:
				return jsonify({'error': str(exc), 'capability': cap_name}), 500

		try:
			instance = _build_instance(cap_name)
			method   = getattr(instance, cfg['method'])
			sig      = inspect.signature(method)

			# Inject SkillContext if the method declares a `context` parameter
			call_kwargs = filter_call_kwargs(sig, params)
			# Inject rendered SKILL.md body as 'prompt' without polluting params
			if skill_prompt and 'prompt' in sig.parameters and 'prompt' not in call_kwargs:
				call_kwargs['prompt'] = skill_prompt
			if 'context' in sig.parameters:
				session_id = request.headers.get('X-Session-Id', '')
				call_kwargs['context'] = build_context(svc, session_id=session_id)

			result  = method(**call_kwargs)
			elapsed = round(time.time() - t0, 2)
			_run_history.appendleft({
				'cap_name': cap_name, 'params': params,
				'status': 'success', 'elapsed': elapsed,
				'ts': time.time(),
			})
			return jsonify({
				'capability':   cap_name,
				'params':       params,
				'result':       result,
				'elapsed':      elapsed,
				'routed_by':    'skill_router',
				'skill_prompt': skill_prompt,
			})
		except Exception as exc:
			elapsed = round(time.time() - t0, 2)
			_run_history.appendleft({
				'cap_name': cap_name, 'params': params,
				'status': 'error', 'elapsed': elapsed,
				'ts': time.time(),
			})
			return jsonify({'error': str(exc), 'capability': cap_name}), 500

	# ── Model tool-calling chat ────────────────────────────────────────────
	# The model (not the platform router) chooses tools and arguments;
	# stream_chat yields tool_start/tool_end/done events as it works.

	# Bootstrap unified skill registry from both hardcoded dicts + SKILL.md discovery
	from core.skill_registry import SkillRegistry
	SkillRegistry.get_instance().bootstrap(CAPABILITY_REGISTRY, _CATEGORY_MAP)

	# Start background scheduler (idempotent)
	from core.scheduler import start as _start_scheduler
	_start_scheduler(app)

	# Telegram delivery is a notification-bus subscriber (principle 5):
	# system-originated notifications publish once; channels subscribe.
	from core.notification_bus import get_notification_bus as _get_bus
	from core.telegram import handle_notification as _telegram_bus_handler

	_get_bus().subscribe_handler(_telegram_bus_handler)

	_ICON_MAP = {
		'research':  ('○', 'rgba(124,106,247,0.15)', '#7c6af7'),
		'content':   ('◇', 'rgba(62,207,207,0.12)',  '#3ecfcf'),
		'analytics': ('△', 'rgba(251,191,36,0.12)',  '#d97706'),
		'hr':        ('◎', 'rgba(52,211,153,0.12)',  '#059669'),
		'risk':      ('◈', 'rgba(248,113,113,0.12)', '#dc2626'),
		'strategy':  ('◆', 'rgba(167,139,250,0.12)', '#7c3aed'),
		'data':      ('□', 'rgba(96,165,250,0.12)',  '#2563eb'),
		'dev':       ('◻', 'rgba(100,116,139,0.12)', '#475569'),
		'sysadmin':  ('◉', 'rgba(20,184,166,0.12)',  '#0f766e'),
		'personal':  ('✿', 'rgba(236,72,153,0.12)', '#db2777'),
		'other':     ('·', 'rgba(100,116,139,0.12)', '#64748b'),
	}

	_BUILDER_METHOD_CAPS = {name for name, cfg in CAPABILITY_REGISTRY.items() if cfg.get('builder')}

	# ── Jinja2 filters ─────────────────────────────────────────────────────────

	@app.template_filter('todelta')
	def todelta_filter(date_str: str) -> int:
		from datetime import date
		try:
			return (date.fromisoformat(date_str) - date.today()).days
		except Exception:
			return 0

	@app.template_filter('fromts')
	def fromts_filter(ts: int) -> str:
		from datetime import datetime
		try:
			return datetime.fromtimestamp(ts).strftime('%Y-%m-%d %H:%M')
		except Exception:
			return ''

	# Populate the shared ctx for blueprint route modules, then register
	# the ctx-dependent blueprints (auth/chat/workflow/terminals/
	# connectors/triggers/workspace/misc/pipelines/rfps/content).
	from interfaces.route_modules.context import ctx as _route_ctx

	_route_ctx.build_instance = _build_instance
	_route_ctx.execute_tool = _execute_tool
	_route_ctx.effects_gate = _effects_gate
	from interfaces.route_modules.chat_routes import _chat_events as _moved_chat_events

	_route_ctx.chat_events = _moved_chat_events
	_route_ctx.make_pipeline_runner = _make_pipeline_runner
	_route_ctx.record_run = _record_run
	_route_ctx.get_services = _get_services
	_route_ctx.arg_int = _arg_int
	_route_ctx.pipeline_shim = _PlatformShim
	_route_ctx.require_token = _require_token
	_route_ctx.get_settings = lambda: get_settings()
	_route_ctx.settings_obj = settings
	_route_ctx.run_history = _run_history
	from interfaces.route_modules.auth_routes import register_auth_blueprints
	from interfaces.route_modules.chat_routes import register_chat_blueprints
	from interfaces.route_modules.connectors_routes import register_connectors_blueprints
	from interfaces.route_modules.pipeline_routes import register_pipeline_blueprints
	from interfaces.route_modules.terminals_routes import register_terminals_blueprints
	from interfaces.route_modules.workspace_routes import register_workspace_blueprints

	for _register in (register_auth_blueprints, register_chat_blueprints,
					  register_connectors_blueprints, register_pipeline_blueprints,
					  register_terminals_blueprints, register_workspace_blueprints):
		_register(app)

	return app


def run_app(host: str | None = None, port: int = 5000, debug: bool = False):
	"""
	Serve the web UI.

	Binds to loopback by default. The API is unauthenticated and reaches
	capabilities that run as root across the fleet, so exposing it on a
	public interface is an explicit decision: pass host='0.0.0.0' or set
	flask.host in config.yaml, and put an authenticating proxy in front.
	"""
	settings = get_settings()
	if host is None:
		host = settings.get_setting('flask.host', '127.0.0.1')
	if host not in ('127.0.0.1', 'localhost', '::1') and not settings.get_setting('flask.allow_public_bind', False):
		logger.warning(
			'Binding Thuon to %s — the API is unauthenticated. '
			'Set flask.allow_public_bind: true to silence this.', host,
		)
	app = create_app()
	app.run(host=host, port=port, debug=debug)


if __name__ == '__main__':
	run_app(debug=True)
