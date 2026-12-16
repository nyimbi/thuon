# interfaces/route_modules/workspace_routes.py
"""Route group extracted from web_app.py (architecture principle 2)."""

import os
import re
import time
from pathlib import Path

import logging
from core.registry import CAPABILITY_REGISTRY
from core.ai_engine import OllamaModel
from core.rag_engine import RAGEngine
from core.settings_manager import get_settings

from .auth_routes import _passkey_enabled

logger = logging.getLogger('thuon.web')
from flask import Blueprint, Response, flash, jsonify, render_template, request, send_file

from .context import ctx

workspace_bp = Blueprint('workspace', __name__)


@workspace_bp.route('/api/feedback', methods=['POST'])
def submit_feedback():
	body = request.get_json(force=True, silent=True) or {}
	message = str(body.get('message') or '').strip()[:5000]
	if not message:
		return jsonify({'error': 'message is required'}), 400
	contact = str(body.get('contact') or '').strip()[:200]
	from core.bundle import writable_data_dir
	fb_dir = writable_data_dir() / 'feedback'
	fb_dir.mkdir(parents=True, exist_ok=True)
	stamp = time.strftime('%Y%m%d-%H%M%S')
	path = fb_dir / f'{stamp}.md'
	path.write_text(
		f'# Feedback\n\nContact: {contact or "(none)"}\n\n{message}\n',
		encoding='utf-8',
	)
	return jsonify({'saved': str(path)}), 201

@workspace_bp.route('/api/usage', methods=['GET'])
def usage_stats():
	from core.chat_store import get_chat_store
	from core.job_scheduler import get_job_store
	_days = request.args.get('days')
	stats = get_chat_store().usage_stats()
	try:
		_days_int = int(_days) if _days else None
		if _days_int is not None and not (0 < _days_int <= 3650):
			_days_int = None
	except Exception:
		_days_int = None
	try:
		stats['ollama'] = get_chat_store().ollama_usage_stats(days=_days_int)
	except Exception:
		pass
	try:
		jobs = get_job_store().list()
		stats['schedules_total'] = len(jobs)
		stats['schedules_enabled'] = sum(1 for j in jobs if j.get('enabled'))
	except Exception:
		stats['schedules_total'] = 0
		stats['schedules_enabled'] = 0
	from core.ollama_usage import is_cloud_model
	stats['model'] = get_settings().get_setting('ollama.model', '')
	stats['model_cloud'] = is_cloud_model(stats['model'],
	                                       get_settings().get_setting('ollama.endpoint', ''))
	stats['billing'] = 'Local-first: Thuon does not bill per token. Cloud models are billed by their provider (e.g. your Ollama Cloud subscription); local models cost only electricity.'
	return jsonify(stats)

@workspace_bp.route('/settings')
def settings_page():
	return render_template('settings.html', passkey_enabled=_passkey_enabled())

@workspace_bp.route('/api/models', methods=['GET'])
def list_models():
	import requests as _requests
	settings = get_settings()
	endpoint = settings.get_setting('ollama.endpoint', 'http://localhost:11434').rstrip('/')
	current = settings.get_setting('ollama.model', '')
	try:
		resp = _requests.get(endpoint + '/api/tags', timeout=10)
		resp.raise_for_status()
		raw = resp.json().get('models') or []
	except Exception as exc:
		return jsonify({'error': f'Ollama unreachable: {exc}', 'models': [], 'current': current}), 502
	models = []
	for m in raw:
		name = str(m.get('name') or '')
		if not name:
			continue
		lower = name.lower()
		kind = 'embedding' if any(k in lower for k in ('embed', 'bge-', 'nomic', 'paraphrase', 'minilm')) else 'chat'
		models.append({
			'name': name,
			'size': m.get('size'),
			'modified_at': m.get('modified_at', ''),
			'kind': kind,
			'cloud': name.endswith(':cloud'),
		})
	models.sort(key=lambda m: (m['kind'] != 'chat', not m['cloud'], m['name']))
	return jsonify({'models': models, 'current': current, 'ollama': 'connected'})

def _persist_ollama_model(name: str) -> bool:
	"""Update ollama.model/chat_model in config.yaml preserving comments."""
	settings = get_settings()
	path = getattr(settings, 'settings_file_path', None)
	if path is None:
		return False
	try:
		lines = Path(path).read_text(encoding='utf-8').splitlines()
	except Exception:
		return False
	in_ollama = False
	changed = False
	for i, line in enumerate(lines):
		if re.match(r'^ollama:\s*$', line):
			in_ollama = True
			continue
		if in_ollama and re.match(r'^[A-Za-z_][\w-]*:', line):
			break
		if in_ollama:
			m = re.match(r'^(\s*)(model|chat_model):(\s*).*$', line)
			if m:
				lines[i] = f"{m.group(1)}{m.group(2)}: '{name}'"
				changed = True
	if not changed:
		return False
	Path(path).write_text('\n'.join(lines) + '\n', encoding='utf-8')
	settings.settings.setdefault('ollama', {})['model'] = name
	settings.settings['ollama']['chat_model'] = name
	return True

@workspace_bp.route('/api/settings/model', methods=['POST'])
def set_model():
	import requests as _requests
	body = request.get_json(force=True, silent=True) or {}
	model = str(body.get('model') or '').strip()
	if not model:
		return jsonify({'error': 'model is required'}), 400
	settings = get_settings()
	previous = settings.get_setting('ollama.model', '')
	endpoint = settings.get_setting('ollama.endpoint', 'http://localhost:11434').rstrip('/')
	try:
		resp = _requests.get(endpoint + '/api/tags', timeout=10)
		resp.raise_for_status()
		available = {str(m.get('name') or '') for m in (resp.json().get('models') or [])}
	except Exception as exc:
		return jsonify({'error': f'Ollama unreachable: {exc}'}), 502
	if model not in available:
		return jsonify({'error': f'model {model!r} is not installed/available on Ollama'}), 400
	if not _persist_ollama_model(model):
		return jsonify({'error': 'failed to persist model to config.yaml'}), 500
	# Invalidate cached AI engine so the next call uses the new model.
	try:
		ctx.get_services()['ai_engine'] = OllamaModel()
		if ctx.get_services().get('rag_engine') is not None and ctx.get_services().get('kg_manager') is not None:
			ctx.get_services()['rag_engine'] = RAGEngine(ctx.get_services()['ai_engine'], ctx.get_services()['kg_manager'])
	except Exception:
		ctx.get_services().pop('ai_engine', None)
	return jsonify({'model': model, 'previous': previous})

@workspace_bp.route('/inbox')
def inbox_page():
	"""Unified inbox: pending approvals, failed runs, due schedules, open decisions."""
	import time as _time

	approvals: list = []
	failed_runs: list = []
	schedules: list = []
	open_decisions: list = []
	try:
		from core.approvals import get_approval_store

		approvals = get_approval_store().pending()
	except Exception:
		pass
	try:
		from core.pipeline_checkpoint_store import get_checkpoint_store

		failed_runs = get_checkpoint_store().list_runs(status='failed', limit=10)
	except Exception:
		pass
	try:
		from core.job_scheduler import JobStore

		now = _time.time()
		for job in JobStore().list():
			if not job.get('enabled'):
				continue
			nxt = job.get('next_run_at')
			if nxt is not None and nxt <= now + 86400:
				job['overdue'] = nxt < now
				schedules.append(job)
	except Exception:
		pass
	try:
		from capabilities.decision_log import DecisionStore

		open_decisions = DecisionStore().list(status='open', limit=10)
	except Exception:
		pass
	return render_template('inbox.html', pending_approvals=approvals, failed_runs=failed_runs,
	                       schedules=schedules, open_decisions=open_decisions)

@workspace_bp.route('/api/telegram/webhook', methods=['POST'])
def telegram_webhook():
	"""Telegram callback endpoint: inline Approve/Reject buttons decide
	pending approvals. FAILS CLOSED: without
	THUON_TELEGRAM_WEBHOOK_SECRET the route returns 503. The secret is
	the credential (Telegram echoes it in
	X-Telegram-Bot-Api-Secret-Token); THUON_TELEGRAM_CHAT_ID and
	THUON_TELEGRAM_USER_ID are additional allow-lists checked against
	message.chat.id / from.id (a group chat id admits every member —
	set THUON_TELEGRAM_USER_ID to pin a single approver)."""
	import hmac as _hmac

	from core import telegram as _tg

	def _d(value):
		return value if isinstance(value, dict) else {}

	secret = (os.environ.get('THUON_TELEGRAM_WEBHOOK_SECRET') or '').strip()
	if not secret:
		return jsonify({'error': 'telegram webhook not configured (set THUON_TELEGRAM_WEBHOOK_SECRET)'}), 503
	if not _hmac.compare_digest(request.headers.get('X-Telegram-Bot-Api-Secret-Token', ''), secret):
		return jsonify({'error': 'invalid webhook secret'}), 401
	update = _d(request.get_json(force=True, silent=True))
	cq = _d(update.get('callback_query'))
	if not cq.get('data'):
		return jsonify({'ok': True, 'ignored': True})
	# Decision logic shared with getUpdates polling (core.telegram).
	status, payload = _tg.decide_callback(cq)
	return jsonify(payload), status

@workspace_bp.route('/api/whatsapp/webhook', methods=['GET', 'POST'])
def whatsapp_webhook():
	"""Meta WhatsApp Cloud webhook: GET hub verification handshake,
	POST inbound messages (HMAC-verified; fail-closed 503 without
	THUON_WHATSAPP_APP_SECRET). Events are published to the
	notification bus as 'whatsapp_message'."""
	from capabilities.whatsapp import verify_signature as _wa_verify

	if request.method == 'GET':
		expected = str(os.environ.get('THUON_WHATSAPP_VERIFY_TOKEN') or '').strip()
		if expected and request.args.get('hub.verify_token') == expected:
			return str(request.args.get('hub.challenge') or ''), 200
		return jsonify({'error': 'verification failed'}), 403
	if not str(os.environ.get('THUON_WHATSAPP_APP_SECRET') or '').strip():
		return jsonify({'error': 'whatsapp webhook not configured (set THUON_WHATSAPP_APP_SECRET)'}), 503
	if not _wa_verify(request.get_data(cache=True) or b'', request.headers.get('X-Hub-Signature-256', '')):
		return jsonify({'error': 'invalid signature'}), 401
	payload = request.get_json(force=True, silent=True) or {}
	count = 0
	try:
		from core.notification_bus import get_notification_bus

		bus = get_notification_bus()
	except Exception:
		bus = None
	for entry in payload.get('entry') or []:
		if not isinstance(entry, dict):
			continue
		for change in entry.get('changes') or []:
			if not isinstance(change, dict):
				continue
			value = change.get('value') if isinstance(change.get('value'), dict) else {}
			for msg in value.get('messages') or []:
				if not isinstance(msg, dict):
					continue
				count += 1
				text = ((msg.get('text') or {}).get('body') or '') if isinstance(msg.get('text'), dict) else ''
				if bus is not None:
					bus.publish('whatsapp_message', f"WhatsApp from {msg.get('from') or '?'}",
						body=str(text)[:300], url='/inbox')
	return jsonify({'ok': True, 'events': count})

@workspace_bp.route('/api/clip', methods=['POST'])
def clip_ingest():
	"""Clip-to-KB: ingest {url,title,text} into the BM25 company KB via
	CompanyProfile.ingest_clip (persists a clip-*.md in the company dir
	so the hourly reload keeps it). Used by the browser extension and
	hotkey tool. Fields must be strings; body capped at ~1.1MB."""
	content_length = request.content_length or 0
	if content_length > 1_100_000:
		return jsonify({'error': 'clip body too large (max ~1.1MB)'}), 413
	body = request.get_json(force=True, silent=True)
	if not isinstance(body, dict):
		return jsonify({'error': 'JSON object body required'}), 400
	for field in ('text', 'url', 'title'):
		if field in body and body[field] is not None and not isinstance(body[field], str):
			return jsonify({'error': f'{field} must be a string'}), 400
	text = str(body.get('text') or '').strip()
	if not text:
		return jsonify({'error': 'text is required'}), 400
	url = str(body.get('url') or '').strip()
	if url and not url.startswith(('http://', 'https://')):
		return jsonify({'error': 'url must be http(s)'}), 400
	truncated = len(text) > 200_000
	text = text[:200_000]
	title = str(body.get('title') or 'Clip').strip()[:200] or 'Clip'
	from core.company_profile import get_company_profile

	try:
		result = get_company_profile().ingest_clip(title, url, text)
	except Exception as exc:
		return jsonify({'error': f'clip ingest failed: {exc}'}), 500
	return jsonify({'status': 'success', 'ingested': result.get('ingested'),
	                'chunks_added': result.get('chunks_added', 0),
		            'clip_file': result.get('clip_file'), 'truncated': truncated})

@workspace_bp.route('/api/wearables/events', methods=['GET', 'POST'])
def wearable_events_endpoint():
	"""Wearable micro-interactions. POST {type, text?, approval_id?, audio_path?, source?}
	types: capture (ingest text as KB clip), approve/reject (decide approval),
	dictate (transcribe audio_path then capture), status (counts), note (store only).
	POST accepts the scoped THUON_WEARABLE_TOKEN or the full API token; GET needs full auth."""
	from core.wearables import get_wearable_store

	store = get_wearable_store()
	if request.method == 'GET':
		try:
			limit = max(1, min(200, int(request.args.get('limit') or 50)))
		except (TypeError, ValueError):
			limit = 50
		return jsonify({'events': store.recent(limit=limit), 'count': store.count()})
	body = request.get_json(force=True, silent=True)
	if not isinstance(body, dict):
		return jsonify({'error': 'JSON object body required'}), 400
	type_ = str(body.get('type') or 'note').strip().lower()
	text = str(body.get('text') or '') if isinstance(body.get('text'), str) else ''
	approval_id = str(body.get('approval_id') or '') if isinstance(body.get('approval_id'), str) else ''
	source = str(body.get('source') or 'wearable')[:80]
	action: dict = {}
	if type_ == 'capture':
		if not text.strip():
			return jsonify({'error': 'text is required for capture'}), 400
		from core.company_profile import get_company_profile

		try:
			action = get_company_profile().ingest_clip('Wearable capture', '', text.strip()[:200000])
		except Exception as exc:
			return jsonify({'error': f'capture ingest failed: {exc}'}), 500
	elif type_ in ('approve', 'reject'):
		if not approval_id:
			return jsonify({'error': 'approval_id is required'}), 400
		from core.approvals import get_approval_store

		decided = get_approval_store().decide(approval_id, type_ == 'approve')
		action = {'decided': decided, 'approval_id': approval_id}
	elif type_ == 'dictate':
		audio_path = str(body.get('audio_path') or '') if isinstance(body.get('audio_path'), str) else ''
		if not audio_path:
			return jsonify({'error': 'audio_path is required for dictate'}), 400
		from tools.whisper_transcribe import WhisperTranscriber

		tr = WhisperTranscriber().transcribe(audio_path)
		if tr.get('status') != 'success':
			return jsonify({'error': tr.get('error', 'transcription failed')}), 502
		text = str(tr.get('text') or '')
		action = {'transcribed_chars': len(text), 'engine': tr.get('engine')}
		if text.strip():
			from core.company_profile import get_company_profile

			action['clip'] = get_company_profile().ingest_clip('Wearable dictation', '', text.strip()[:200000])
	elif type_ == 'status':
		from core.approvals import get_approval_store

		try:
			pending = len(get_approval_store().pending())
		except Exception:
			pending = None
		action = {'pending_approvals': pending, 'events_stored': store.count()}
	event = store.record(type_, text=text, approval_id=approval_id, source=source,
	                   result_status='success', result_detail=str(action.get('clip_file') or action.get('decided') or '')[:500])
	return jsonify({'status': 'success', 'event': event, 'action': action})

@workspace_bp.route('/rfps')
def rfps_index():
	from core.rfp_tracker import get_rfp_tracker, RFPStatus
	tracker = get_rfp_tracker()
	by_status = {s.value: tracker.all(status=s.value) for s in RFPStatus}
	return render_template('rfps.html', by_status=by_status, RFPStatus=RFPStatus)

@workspace_bp.route('/rfp/<rfp_id>')
def rfp_detail(rfp_id):
	from core.rfp_tracker import get_rfp_tracker
	tracker = get_rfp_tracker()
	record  = tracker.get(rfp_id)
	if record is None:
		flash(f'RFP {rfp_id!r} not found.', 'error')
		return render_template('rfps.html', by_status={}, RFPStatus=None), 404
	# Bid/no-bid checkpoint recommendation, so the detail page can show
	# whether the score already decides the call or needs a human.
	try:
		checkpoint = tracker.suggest_checkpoint_action(rfp_id)
	except Exception as exc:  # noqa: BLE001
		logger.debug('Checkpoint suggestion unavailable for %s: %s', rfp_id, exc)
		checkpoint = None
	return render_template('rfp_detail.html', record=record, checkpoint=checkpoint)

@workspace_bp.route('/api/rfp/discover', methods=['POST'])
def rfp_discover():
	body   = request.get_json(force=True, silent=True) or {}
	source = body.get('rfp_source', '')
	if not source:
		return jsonify({'error': 'rfp_source required'}), 400
	from core.rfp_tracker import get_rfp_tracker
	from core.notification_bus import get_notification_bus
	tracker = get_rfp_tracker()
	bus     = get_notification_bus()
	try:
		_gate = ctx.effects_gate('rfp_ingester', 'ingest',
								 CAPABILITY_REGISTRY.get('rfp_ingester') or {},
								 {'rfp_source': source})
		if _gate is not None:
			_code = 403 if (_gate.get('blocked_always_you') or _gate.get('blocked_budget')) else 202
			return jsonify(_gate), _code
		instance = ctx.build_instance('rfp_ingester')
		parsed   = instance.ingest(rfp_source=source)
		record   = tracker.create(
			title=parsed.get('title', 'Untitled RFP'),
			issuer=parsed.get('issuer', 'Unknown'),
			summary=parsed.get('scope_summary', ''),
			source_url=source,
			deadline=parsed.get('deadline'),
		)
		bus.publish('rfp_found', f'New RFP: {record.title}',
		            body=f'Issuer: {record.issuer}', url=f'/rfp/{record.id}')
		return jsonify({'rfp_id': record.id, 'title': record.title,
		                'issuer': record.issuer, 'status': record.status.value})
	except Exception as exc:
		return jsonify({'error': str(exc)}), 500

@workspace_bp.route('/api/rfp/<rfp_id>/approve', methods=['POST'])
def rfp_approve(rfp_id):
	from core.rfp_tracker import get_rfp_tracker
	body   = request.get_json(force=True, silent=True) or {}
	phase  = body.get('phase', '')
	tracker = get_rfp_tracker()
	record  = tracker.get(rfp_id)
	if record is None:
		return jsonify({'error': 'RFP not found'}), 404
	if phase not in ('bid', 'strategy', 'review', 'outcome'):
		return jsonify({'error': f'Unknown phase {phase!r}. Use: bid, strategy, review, outcome'}), 400
	try:
		if phase == 'outcome':
			outcome = str(body.get('outcome') or '')
			if outcome not in ('won', 'lost'):
				return jsonify({'error': "outcome must be 'won' or 'lost'"}), 400
			updated = tracker.advance_status(rfp_id, outcome)
		# 'bid' requires two FSM hops: discovered→evaluating→awaiting_strategy
		elif phase == 'bid':
			if record.status.value == 'discovered':
				tracker.advance_status(rfp_id, 'evaluating')
			updated = tracker.advance_status(rfp_id, 'awaiting_strategy')
		elif phase == 'strategy':
			updated = tracker.advance_status(rfp_id, 'responding')
		else:  # review
			updated = tracker.advance_status(rfp_id, 'submitted')
		if updated is None:
			return jsonify({'error': 'RFP not found'}), 404
		return jsonify(updated.to_dict())
	except ValueError as exc:
		return jsonify({'error': str(exc)}), 422

@workspace_bp.route('/api/rfp/<rfp_id>', methods=['PATCH'])
def rfp_update(rfp_id):
	from core.rfp_tracker import get_rfp_tracker
	body    = request.get_json(force=True, silent=True) or {}
	tracker = get_rfp_tracker()
	record  = tracker.get(rfp_id)
	if record is None:
		return jsonify({'error': 'RFP not found'}), 404
	allowed = {'title', 'issuer', 'summary', 'deadline', 'bid_score',
	           'bid_recommendation', 'response_dir', 'pipeline_step'}
	fields  = {k: v for k, v in body.items() if k in allowed}
	updated = tracker.update(rfp_id, **fields)
	if updated is None:
		return jsonify({'error': 'RFP not found'}), 404
	return jsonify(updated.to_dict())

@workspace_bp.route('/api/rfps')
def rfp_list_api():
	from core.rfp_tracker import get_rfp_tracker
	tracker = get_rfp_tracker()
	status  = request.args.get('status')
	return jsonify([r.to_dict() for r in tracker.all(status=status)])

# ── Content hub ────────────────────────────────────────────────────────────

@workspace_bp.route('/content')
def content_hub():
	from core.bundle import writable_data_dir as _wdd
	blog_posts = sorted((_wdd() / 'blog').glob('*.md'), reverse=True)[:10]
	posts = [{'name': p.stem, 'path': str(p)} for p in blog_posts]
	return render_template('content_hub.html', posts=posts)

@workspace_bp.route('/content/blog')
def content_blog():
	from core.bundle import writable_data_dir as _wdd
	blog_dir = _wdd() / 'blog'
	posts    = sorted(blog_dir.glob('*.md'), reverse=True)
	post_list = [{'name': p.stem, 'size': p.stat().st_size} for p in posts]
	return render_template('content_blog.html', posts=post_list)

@workspace_bp.route('/content/social')
def content_social():
	from core.bundle import writable_data_dir as _wdd
	ideas_dir = _wdd() / 'ideas'
	ideas     = []
	if ideas_dir.is_dir():
		ideas = [
			{'name': p.stem, 'text': p.read_text(encoding='utf-8')[:200]}
			for p in sorted(ideas_dir.glob('*.md'), reverse=True)
		]
	return render_template('content_social.html', ideas=ideas)

@workspace_bp.route('/content/website')
def content_website():
	from core.settings_manager import get_settings as _gs
	s     = _gs()
	url   = s.get_setting('website.url', '')
	pages = s.get_setting('website.pages_to_refresh', [])
	from core.bundle import writable_data_dir as _wdd
	out_dir  = _wdd() / 'website_output'
	outfiles = list(out_dir.glob('*.md')) if out_dir.is_dir() else []
	return render_template('content_website.html', url=url, pages=pages,
	                       outfiles=[f.name for f in outfiles])

@workspace_bp.route('/api/ideas', methods=['POST'])
def save_idea():
	import time as _time
	from core.bundle import writable_data_dir as _wdd
	body  = request.get_json(force=True, silent=True) or {}
	text  = (body.get('text') or '').strip()
	if not text:
		return jsonify({'error': 'text required'}), 400
	ideas_dir = _wdd() / 'ideas'
	ideas_dir.mkdir(parents=True, exist_ok=True)
	fname = ideas_dir / f'{_time.strftime("%Y%m%d-%H%M%S")}.md'
	fname.write_text(text, encoding='utf-8')
	return jsonify({'saved': str(fname)})

# ── Company settings ───────────────────────────────────────────────────────

@workspace_bp.route('/settings/company/wizard')
def company_wizard():
	return render_template('company_wizard.html')

@workspace_bp.route('/settings/company')
def company_settings():
	from core.company_kb_guide import KB_GUIDES, file_status
	from core.company_profile import get_company_profile
	profile = get_company_profile()
	files   = profile.list_files()
	selected = request.args.get('file', files[0] if files else '')
	if selected not in files:
		# Never pass a caller-supplied path through to the filesystem.
		selected = files[0] if files else ''
	_nolog = request.args.get('nolog') == '1'
	content  = profile.get_file(selected, log=not _nolog) if selected else ''
	stats = {f: file_status(profile.get_file(f, log=False)) for f in files}
	stub_count = sum(1 for s in stats.values() if s != 'filled')
	mtimes = {}
	for f in files:
		try:
			mtimes[f] = (profile.profile_dir / f).stat().st_mtime
		except Exception:
			pass
	kb_usage_top = sorted(profile.kb_usage_counts(days=7).items(), key=lambda kv: -kv[1])[:5]
	return render_template('company_settings.html',
	                       files=files, selected=selected, content=content,
	                       guides=KB_GUIDES, guide=KB_GUIDES.get(selected),
	                       file_stats=stats, stub_count=stub_count,
	                       file_mtimes=mtimes, kb_usage_top=kb_usage_top)

@workspace_bp.route('/settings/company/export.zip')
def company_kb_export():
	import io
	import zipfile


	from core.company_profile import get_company_profile

	profile = get_company_profile()
	buf = io.BytesIO()
	with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
		for f in profile.list_files():
			p = profile.profile_dir / f
			if p.is_file():
				zf.writestr(f, p.read_text(encoding='utf-8', errors='replace'))
	buf.seek(0)
	return send_file(buf, mimetype='application/zip',
	                 as_attachment=True, download_name='thuon-company-kb.zip')

@workspace_bp.route('/api/settings/company/extract', methods=['POST'])
def company_extract():
	from core.company_kb_guide import extract_company_fields, fetch_company_pages
	body = request.get_json(force=True, silent=True) or {}
	url = str(body.get('url') or '').strip()
	if not url:
		return jsonify({'error': 'url is required'}), 400
	text, pages, warnings = fetch_company_pages(url)
	if not text:
		return jsonify({'error': 'Could not fetch that website', 'warnings': warnings}), 502
	ai = ctx.get_services().get('ai_engine')
	fields, extract_warnings, status = extract_company_fields(text, ai)
	return jsonify({
		'fields': fields,
		'pages_fetched': pages,
		'text_chars': len(text),
		'status': status,
		'warnings': warnings + extract_warnings,
	})

@workspace_bp.route('/api/settings/company/<filename>', methods=['POST'])
def save_company_file(filename):
	import re as _re
	from core.company_profile import get_company_profile
	if not _re.match(r'^[\w\-]+\.md$', filename):
		return jsonify({'error': 'Invalid filename'}), 400
	body    = request.get_json(force=True, silent=True) or {}
	content = body.get('content', '')
	profile = get_company_profile()
	out     = profile.profile_dir / filename
	out.write_text(content, encoding='utf-8')
	profile.reload()
	return jsonify({'saved': filename})

# ── Notifications (SSE) ────────────────────────────────────────────────────

@workspace_bp.route('/api/notifications/stream')
def notifications_stream():
	from core.notification_bus import get_notification_bus
	bus = get_notification_bus()
	return Response(
		bus.stream(),
		mimetype='text/event-stream',
		headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'},
	)

@workspace_bp.route('/api/notifications')
def notifications_list():
	from core.notification_bus import get_notification_bus
	bus   = get_notification_bus()
	limit = int(request.args.get('limit', 20))
	return jsonify({
		'notifications': bus.history(limit=limit),
		'unread_count':  bus.unread_count(),
	})

@workspace_bp.route('/api/notifications/read', methods=['POST'])
def notifications_mark_read():
	from core.notification_bus import get_notification_bus
	get_notification_bus().mark_all_read()
	return jsonify({'ok': True})

# ── neditor webhook ────────────────────────────────────────────────────────

@workspace_bp.route('/api/neditor/webhook', methods=['POST'])
def neditor_webhook():
	import hashlib, hmac as _hmac
	from core.notification_bus import get_notification_bus
	from core.settings_manager import get_settings

	secret = str(get_settings().get_setting('neditor.webhook_secret') or '').encode()
	if secret:
		sig   = request.headers.get('X-Neditor-Signature', '')
		body_bytes = request.get_data(cache=True)
		expected = 'sha256=' + _hmac.new(secret, body_bytes, hashlib.sha256).hexdigest()
		if not _hmac.compare_digest(sig, expected):
			return jsonify({'error': 'invalid signature'}), 401
		body = (request.get_json(force=True, silent=True) or {})
	else:
		body = request.get_json(force=True, silent=True) or {}

	event = body.get('event', '')
	path  = body.get('path', '')
	bus   = get_notification_bus()
	if event == 'exported':
		bus.publish('neditor_exported', 'Document exported', body=path, url='/rfps')
	elif event == 'approved':
		bus.publish('neditor_approved', 'Document approved', body=path)
	return jsonify({'ok': True})

# ── Tasks ──────────────────────────────────────────────────────────────────

@workspace_bp.route('/tasks')
def tasks_view():
	from core.task_store import get_task_store
	from datetime import date
	store = get_task_store()
	return render_template(
		'tasks.html',
		by_status=store.by_status(),
		stats=store.stats(),
		now_date=date.today().isoformat(),
	)

@workspace_bp.route('/api/tasks', methods=['POST'])
def tasks_create():
	from core.task_store import get_task_store
	body = request.get_json(force=True, silent=True) or {}
	title = body.get('title', '').strip()
	if not title:
		return jsonify({'error': 'title required'}), 400
	task = get_task_store().create(
		title=title,
		notes=body.get('notes', ''),
		priority=int(body.get('priority', 2)),
		due_date=body.get('due_date') or None,
		project=body.get('project', ''),
		tags=body.get('tags', ''),
	)
	return jsonify(task)

@workspace_bp.route('/api/tasks/<task_id>', methods=['PATCH'])
def tasks_update(task_id: str):
	from core.task_store import get_task_store
	body = request.get_json(force=True, silent=True) or {}
	task = get_task_store().update(task_id, **body)
	if task is None:
		return jsonify({'error': 'not found'}), 404
	return jsonify(task)

@workspace_bp.route('/api/tasks/<task_id>', methods=['DELETE'])
def tasks_delete(task_id: str):
	from core.task_store import get_task_store
	ok = get_task_store().delete(task_id)
	return jsonify({'ok': ok})

@workspace_bp.route('/api/tasks')
def tasks_list():
	from core.task_store import get_task_store
	store  = get_task_store()
	status = request.args.get('status')
	tasks  = store.all(status=status, include_completed=request.args.get('all') == '1')
	return jsonify(tasks)

# ── Calendar ───────────────────────────────────────────────────────────────

@workspace_bp.route('/calendar')
def calendar_view():
	from core.calendar_store import get_calendar_store, EVENT_TYPES
	from datetime import date
	cal   = get_calendar_store()
	today = date.today()
	year  = int(request.args.get('year',  today.year))
	month = int(request.args.get('month', today.month))
	month_evs  = cal.for_month(year, month)
	upcoming   = cal.upcoming(days=30)
	past_cutoff = today.isoformat()
	overdue_evs = [e for e in cal.all(include_past=True) if e['date'] < past_cutoff][-5:]
	return render_template(
		'calendar.html',
		month_events=month_evs,
		upcoming=upcoming,
		overdue_events=overdue_evs,
		upcoming_count=len(upcoming),
		event_types=EVENT_TYPES,
		current_year=year,
		current_month=month,
	)

@workspace_bp.route('/api/events', methods=['GET'])
def events_list():
	from core.calendar_store import get_calendar_store
	cal   = get_calendar_store()
	year  = request.args.get('year')
	month = request.args.get('month')
	if year and month:
		return jsonify(cal.for_month(int(year), int(month)))
	return jsonify(cal.upcoming(days=60))

@workspace_bp.route('/api/events', methods=['POST'])
def events_create():
	from core.calendar_store import get_calendar_store
	body = request.get_json(force=True, silent=True) or {}
	if not body.get('title') or not body.get('date'):
		return jsonify({'error': 'title and date required'}), 400
	ev = get_calendar_store().create(
		title=body['title'],
		date=body['date'],
		event_type=body.get('event_type', 'other'),
		time=body.get('time'),
		end_date=body.get('end_date'),
		recurrence=body.get('recurrence') or None,
		notes=body.get('notes', ''),
		ref_id=body.get('ref_id'),
		ref_type=body.get('ref_type'),
		alert_days=body.get('alert_days', '7,1'),
	)
	return jsonify(ev)

@workspace_bp.route('/api/events/<event_id>', methods=['PATCH'])
def events_update(event_id: str):
	from core.calendar_store import get_calendar_store
	body = request.get_json(force=True, silent=True) or {}
	occ = str(body.pop('occ', '') or '')
	_store = get_calendar_store()
	ev = _store.detach_occurrence(event_id, occ, **body) if occ else _store.update(event_id, **body)
	if ev is None:
		return jsonify({'error': 'not found'}), 404
	return jsonify(ev)

@workspace_bp.route('/api/events/<event_id>', methods=['DELETE'])
def events_delete(event_id: str):
	from core.calendar_store import get_calendar_store
	occ = (request.args.get('occ') or '')
	_store = get_calendar_store()
	ok = _store.delete_occurrence(event_id, occ) if occ else _store.delete(event_id)
	return jsonify({'ok': ok})

@workspace_bp.route('/api/calendar/alerts')
def calendar_alerts():
	from core.calendar_store import get_calendar_store

	return jsonify({'alerts': get_calendar_store().due_alerts()})

@workspace_bp.route('/api/events/sync_rfp', methods=['POST'])
def events_sync_rfp():
	from core.calendar_store import get_calendar_store
	added = get_calendar_store().sync_rfp_deadlines()
	return jsonify({'added': added})

# ── Memory ─────────────────────────────────────────────────────────────────

@workspace_bp.route('/memory')
def memory_view():
	from core.memory_store import get_memory_store
	ms = get_memory_store()
	return render_template(
		'memory.html',
		user_content=ms.read_user(),
		mem_content=ms.read_memory(),
		episodes=ms.recent_episodes(limit=30),
		stats=ms.stats(),
	)

@workspace_bp.route('/api/memory/<mem_type>', methods=['POST'])
def memory_save(mem_type: str):
	from core.memory_store import get_memory_store
	if mem_type not in ('user', 'memory'):
		return jsonify({'error': 'invalid type'}), 400
	body    = request.get_json(force=True, silent=True) or {}
	content = body.get('content', '')
	ms      = get_memory_store()
	if mem_type == 'user':
		ms.write_user(content)
	else:
		ms.write_memory(content)
	return jsonify({'saved': mem_type})

@workspace_bp.route('/api/memory/<mem_type>/add_fact', methods=['POST'])
def memory_add_fact(mem_type: str):
	from core.memory_store import get_memory_store
	if mem_type not in ('user', 'memory'):
		return jsonify({'error': 'invalid type'}), 400
	body = request.get_json(force=True, silent=True) or {}
	fact = body.get('fact', '').strip()
	if not fact:
		return jsonify({'error': 'fact required'}), 400
	ms = get_memory_store()
	if mem_type == 'user':
		ms.add_user_fact(fact)
	else:
		ms.add_memory_fact(fact)
	return jsonify({'added': fact})

@workspace_bp.route('/api/memory/<mem_type>/delete_fact', methods=['POST'])
def memory_delete_fact(mem_type: str):
	from core.memory_store import get_memory_store
	if mem_type not in ('user', 'memory'):
		return jsonify({'error': 'invalid type'}), 400
	body = request.get_json(force=True, silent=True) or {}
	fact = body.get('fact', '')
	ms = get_memory_store()
	deleted = ms.delete_user_fact(fact) if mem_type == 'user' \
		else ms.delete_memory_fact(fact)
	if not deleted:
		return jsonify({'error': 'fact not found'}), 404
	return jsonify({'deleted': fact})

@workspace_bp.route('/api/memory/<mem_type>/replace_fact', methods=['POST'])
def memory_replace_fact(mem_type: str):
	from core.memory_store import get_memory_store
	if mem_type not in ('user', 'memory'):
		return jsonify({'error': 'invalid type'}), 400
	body = request.get_json(force=True, silent=True) or {}
	old, new = body.get('old', ''), body.get('new', '')
	if not str(old).strip() or not str(new).strip():
		return jsonify({'error': 'old and new required'}), 400
	ms = get_memory_store()
	replaced = ms.replace_user_fact(old, new) if mem_type == 'user' \
		else ms.replace_memory_fact(old, new)
	if not replaced:
		return jsonify({'error': 'fact not found'}), 404
	return jsonify({'replaced': new})

@workspace_bp.route('/api/memory/episodes/<int:episode_id>/delete', methods=['POST'])
def memory_delete_episode(episode_id: int):
	from core.memory_store import get_memory_store
	if not get_memory_store().delete_episode(episode_id):
		return jsonify({'error': 'episode not found'}), 404
	return jsonify({'deleted': episode_id})

@workspace_bp.route('/api/memory/episodes')
def memory_episodes():
	from core.memory_store import get_memory_store
	ms    = get_memory_store()
	query = request.args.get('q', '').strip()
	limit = int(request.args.get('limit', 20))
	if query:
		results = ms.search_episodes(query, limit=limit)
	else:
		results = ms.recent_episodes(limit=limit)
	return jsonify(results)

@workspace_bp.route('/api/memory/consolidate', methods=['POST'])
def memory_consolidate():
	body         = request.get_json(force=True, silent=True) or {}
	conversation = body.get('conversation', '')
	svc          = ctx.get_services()
	try:
		import importlib
		mod  = importlib.import_module('capabilities.memory_consolidator')
		inst = mod.MemoryConsolidator(ai_engine=svc['ai_engine'])
		result = inst.consolidate(
			conversation=conversation,
			force_full_scan=body.get('force_full_scan', not conversation),
		)
	except Exception as exc:
		return jsonify({'error': str(exc)}), 500
	return jsonify(result)

# ── CRM ────────────────────────────────────────────────────────────────────

@workspace_bp.route('/crm')
def crm_index():
	from core.crm_store import get_crm_store
	store = get_crm_store()
	contacts = store.search_contacts()[:50]
	last_touch: dict = {}
	for c in contacts:
		try:
			hist = store.get_contact_history(c['id'], limit=1)
			last_touch[c['id']] = hist[0].get('created_at') if hist else None
		except Exception:
			last_touch[c['id']] = None
	return render_template('crm.html', contacts=contacts, last_touch=last_touch)

@workspace_bp.route('/api/crm/contacts', methods=['GET'])
def crm_contacts_list():
	from core.crm_store import get_crm_store
	store = get_crm_store()
	q     = request.args.get('q', '')
	limit = int(request.args.get('limit', 50))
	contacts = store.search_contacts(query=q) if q else store.search_contacts()
	return jsonify({'contacts': contacts[:limit]})

@workspace_bp.route('/api/crm/contacts', methods=['POST'])
def crm_contact_create():
	from core.crm_store import get_crm_store
	body  = request.get_json(force=True, silent=True) or {}
	store = get_crm_store()
	cid   = store.upsert_contact(
		name=body.get('name', ''),
		role=body.get('role', ''),
		organization=body.get('organization') or body.get('org_name', ''),
		email=body.get('email', ''),
		phone=body.get('phone', ''),
		linkedin=body.get('linkedin', ''),
		notes=body.get('notes', ''),
	)
	return jsonify({'id': cid}), 201

@workspace_bp.route('/api/crm/contacts/<contact_id>', methods=['GET'])
def crm_contact_get(contact_id):
	from core.crm_store import get_crm_store
	c = get_crm_store().get_contact(contact_id)
	if c is None:
		return jsonify({'error': 'not found'}), 404
	return jsonify(c)

@workspace_bp.route('/api/crm/contacts/<contact_id>', methods=['PATCH'])
def crm_contact_patch(contact_id):
	from core.crm_store import get_crm_store

	body = request.get_json(force=True, silent=True) or {}
	fields = {}
	if 'name' in body: fields['name'] = str(body.get('name') or '')
	if 'role' in body: fields['role'] = str(body.get('role') or '')
	if 'org_name' in body: fields['organization'] = str(body.get('org_name') or '')
	if 'organization' in body: fields['organization'] = str(body.get('organization') or '')
	if 'email' in body: fields['email'] = str(body.get('email') or '')
	if 'phone' in body: fields['phone'] = str(body.get('phone') or '')
	if 'linkedin' in body: fields['linkedin'] = str(body.get('linkedin') or '')
	if 'notes' in body: fields['notes'] = str(body.get('notes') or '')
	if 'tags' in body: fields['tags'] = body.get('tags') if isinstance(body.get('tags'), list) else []
	updated = get_crm_store().update_contact(contact_id, **fields)
	if updated is None:
		return jsonify({'error': 'Contact not found'}), 404
	return jsonify(updated)

@workspace_bp.route('/api/crm/contacts/<contact_id>/interactions', methods=['POST'])
def crm_log_interaction(contact_id):
	from core.crm_store import get_crm_store
	body  = request.get_json(force=True, silent=True) or {}
	store = get_crm_store()
	iid   = store.log_interaction(
		contact_id=contact_id,
		interaction_type=body.get('type', 'note'),
		subject=body.get('subject', ''),
		notes=body.get('notes') or body.get('summary', ''),
		rfp_id=body.get('rfp_id', ''),
	)
	return jsonify({'id': iid}), 201

@workspace_bp.route('/api/crm/orgs', methods=['POST'])
def crm_org_upsert():
	from core.crm_store import get_crm_store
	body  = request.get_json(force=True, silent=True) or {}
	store = get_crm_store()
	oid   = store.upsert_org(
		name=body.get('name', ''),
		org_type=body.get('type', 'agency'),
		certifications=body.get('certifications', []),
		notes=body.get('notes', ''),
	)
	return jsonify({'id': oid}), 201

# ── Voice / audio intake ────────────────────────────────────────────────────

@workspace_bp.route('/api/transcribe/status')
def transcribe_status():
	from core.transcribe import status as _transcribe_status

	return jsonify(_transcribe_status())

@workspace_bp.route('/api/transcribe', methods=['POST'])
def transcribe_audio():
	"""Local dictation: Cohere Transcribe 2 Nano (open weights, on-device).

	Accepts multipart 'audio' (e.g. browser MediaRecorder webm/opus) plus
	an optional 'language' field ('auto' default). Returns the transcript.
	"""
	from core.transcribe import TranscribeUnavailable, transcribe_bytes

	upload = request.files.get('audio')
	if upload is None:
		return jsonify({'error': "multipart field 'audio' is required"}), 400
	data = upload.read()
	suffix = os.path.splitext(upload.filename or '')[1] or '.webm'
	language = (request.form.get('language') or 'auto')
	try:
		result = transcribe_bytes(data, suffix=suffix, language=language)
	except TranscribeUnavailable as exc:
		return jsonify({'error': str(exc)}), 503
	except Exception as exc:  # model load / inference failures surface cleanly
		return jsonify({'error': f'transcription failed: {exc}'}), 500
	result.pop('chunks', None)
	return jsonify(result)

@workspace_bp.route('/api/voice', methods=['POST'])
def voice_invoke():
	"""
	Transcribe an audio file then route the text through the SkillRegistry.
	Accepts multipart/form-data with an 'audio' file field, or JSON with
	{'audio_path': '/abs/path/to/file.wav'}.
	Returns the capability result plus the transcription.
	"""
	import tempfile, os
	from core.skill_registry import SkillRegistry

	# Resolve audio bytes or path
	audio_path: str | None = None
	tmp_path:   str | None = None

	if 'audio' in request.files:
		f = request.files['audio']
		suffix = os.path.splitext(f.filename or '.wav')[1] or '.wav'
		with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
			f.save(tmp)
			audio_path = tmp.name
			tmp_path   = tmp.name
	else:
		body = request.get_json(force=True, silent=True) or {}
		audio_path = body.get('audio_path')

	if not audio_path:
		return jsonify({'error': 'No audio provided. Send multipart audio field or JSON audio_path.'}), 400

	try:
		# Step 1: transcribe
		import importlib
		whisper_mod  = importlib.import_module('tools.whisper_transcribe')
		transcription = whisper_mod.WhisperTranscriber().transcribe(audio_path)
		if isinstance(transcription, dict) and transcription.get('status') == 'error':
			return jsonify({'error': transcription.get('error', 'transcription failed')}), 500
		text = transcription if isinstance(transcription, str) else transcription.get('text', '')
		if not text.strip():
			return jsonify({'transcription': text, 'error': 'Empty transcription'}), 200

		# Step 2: route through skill registry
		registry = SkillRegistry.get_instance()
		matches  = registry.search(text, top_k=1)
		if not matches:
			return jsonify({'transcription': text, 'error': 'No matching capability found'}), 200

		cap_name = matches[0].name
		if cap_name not in CAPABILITY_REGISTRY:
			return jsonify({'transcription': text, 'error': f'Capability {cap_name} not available'}), 200

		cfg = CAPABILITY_REGISTRY[cap_name]
		# Feed the transcript to the first required string parameter.
		first_param = next(
			(p['name'] for p in cfg['params'] if p.get('required') and p.get('type') == 'str'),
			None,
		)
		if first_param is None:
			return jsonify({'transcription': text, 'error': f'{cap_name} takes no text input'}), 200

		_gate = ctx.effects_gate(cap_name, cfg['method'], cfg, {first_param: text})
		if _gate is not None:
			_code = 403 if (_gate.get('blocked_always_you') or _gate.get('blocked_budget')) else 202
			return jsonify({'transcription': text, **_gate}), _code

		instance = ctx.build_instance(cap_name)
		result   = getattr(instance, cfg['method'])(**{first_param: text})
		return jsonify({
			'transcription': text,
			'capability':    cap_name,
			'result':        result if isinstance(result, dict) else {'output': str(result)},
		})
	finally:
		if tmp_path and os.path.exists(tmp_path):
			os.unlink(tmp_path)

@workspace_bp.route('/api/tts/engines')
def tts_engines():
	from core.tts import available_engines

	return jsonify({'engines': available_engines()})

@workspace_bp.route('/api/tts', methods=['POST'])
def tts():
	"""
	Render text to speech with the local engine.
	Body: {text, voice?, rate?}. Returns AIFF audio on success.
	"""
	body = request.get_json(force=True, silent=True) or {}
	text = str(body.get('text') or '').strip()
	if not text:
		return jsonify({'error': 'text is required'}), 400

	from core.tts import synthesize
	out = synthesize(text, voice=str(body.get('voice') or ''), rate=int(body.get('rate') or 0),
	                 engine=str(body.get('engine') or ''))
	if out.get('status') != 'success':
		return jsonify({'error': out.get('error', 'TTS failed')}), 503

	from flask import after_this_request
	path = out['path']

	@after_this_request
	def _cleanup(response):
		try:
			os.unlink(path)
		except OSError:
			pass
		return response

	_ext = {'edge-tts': 'mp3', 'gtts': 'mp3', 'pyttsx3': 'wav', 'say': 'aiff',
	       'espeak-ng': 'wav', 'espeak': 'wav'}.get(out.get('engine') or '', 'aiff')
	return send_file(path, mimetype='audio/' + ('mpeg' if _ext == 'mp3' else 'x-aiff' if _ext == 'aiff' else 'wav'),
	                 download_name=f'speech.{_ext}')

# ── Federated KB contribution ───────────────────────────────────────────────

@workspace_bp.route('/settings/company/contribute')
def kb_contribute_page():
	from core.company_profile import get_company_profile
	files = get_company_profile().list_files()
	return render_template('kb_contribute.html', files=files)

@workspace_bp.route('/api/kb/contribute', methods=['POST'])
def kb_contribute():
	"""
	Submit a proposed KB update for AI review before merging.
	Body: {file_name, proposed_content, contributor}
	Returns the KnowledgeReviewer verdict.
	"""
	body        = request.get_json(force=True, silent=True) or {}
	file_name   = body.get('file_name', '')
	proposed    = body.get('proposed_content', '')
	contributor = body.get('contributor', 'anonymous')

	if not file_name or not proposed:
		return jsonify({'error': 'file_name and proposed_content are required'}), 400

	svc = ctx.get_services()
	try:
		import importlib
		mod  = importlib.import_module('capabilities.knowledge_reviewer')
		inst = mod.KnowledgeReviewer(ai_engine=svc['ai_engine'])
		result = inst.review_contribution(
			file_name=file_name,
			proposed_content=proposed,
			contributor=contributor,
		)
	except Exception as exc:
		return jsonify({'error': str(exc)}), 500
	try:
		import json as _json

		from core.bundle import writable_data_dir as _wdd

		_log = _wdd() / 'kb_contributions.jsonl'
		with _log.open('a', encoding='utf-8') as fh:
			fh.write(_json.dumps({'ts': time.time(), 'file': file_name, 'contributor': contributor}) + '\n')
		result['queue_position'] = sum(1 for _ in _log.read_text(encoding='utf-8', errors='replace').splitlines() if _.strip())
		result['ref'] = _log.name[:-6] + '-' + str(result['queue_position'])
	except Exception:
		pass
	return jsonify(result)

# ── Pipeline resume ─────────────────────────────────────────────────────────


def register_workspace_blueprints(app) -> None:
	app.register_blueprint(workspace_bp)
