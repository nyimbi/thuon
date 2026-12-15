# interfaces/route_modules/chat_routes.py
"""Route group extracted from web_app.py (architecture principle 2)."""

import json
import re

from core.registry import CAPABILITY_REGISTRY
from core.settings_manager import get_settings

from .context import ctx
from flask import Blueprint, Response, jsonify, request, send_file


chat_bp = Blueprint('chat', __name__)


def _chat_events(body: dict):
	from core.chat_tools import stream_chat
	settings = get_settings()
	endpoint = settings.get_setting('ollama.endpoint', 'http://localhost:11434')
	model = settings.get_setting('ollama.model', 'deepseek-r1')
	messages = body.get('messages') or []
	conversation_id = str(body.get('conversation_id') or '')
	system_extra = str(body.get('system_extra') or '')
	store = None
	project_id = ''
	if conversation_id:
		try:
			from core.chat_store import get_chat_store
			store = get_chat_store()
			conv = store.get_conversation(conversation_id)
			if conv:
				project_id = conv['project_id']
				project = store.get_project(project_id)
				parts: list[str] = []
				if project and (project.get('instructions') or '').strip():
					parts.append('Project instructions:\n' + project['instructions'].strip())
				parts.append(store.project_context_text(conv['project_id']))
				context = '\n\n'.join(p for p in parts if p and p.strip())
				if context:
					system_extra = (system_extra + '\n\n' + context).strip()
		except Exception:
			store = None
	try:
		from core.rag_index import format_context, search_system
		last_user_text = next(
			(str(m.get('content') or '') for m in reversed(messages)
			 if isinstance(m, dict) and m.get('role') == 'user'),
			'',
		)
		wants_rag = bool(body.get('rag')) or bool(re.search(
			r'\b(capabilit|skills?|architect|how does|how do|which|workflow|pipeline|module|rag|config|endpoint|where is)\b',
			last_user_text.lower(),
		))
		if wants_rag and last_user_text:
			cap_name = str(body.get('capability_name') or '')
			rag_query = f'{cap_name} {last_user_text}'.strip() if cap_name else last_user_text
			hits = [h for h in search_system(rag_query, top_k=5) if h['score'] >= 2.0]
			if hits:
				system_extra = (
					system_extra
					+ '\n\nRetrieved Thuon system knowledge for this question (cite by title):\n'
					+ format_context(hits)
				).strip()
	except Exception:
		pass
	for event in stream_chat(
		messages, CAPABILITY_REGISTRY, ctx.execute_tool, endpoint, model,
		system_extra=system_extra,
	):
		if event.get('type') == 'done' and store is not None and conversation_id:
			try:
				last_user = next(
					(str(m.get('content') or '') for m in reversed(messages)
					 if isinstance(m, dict) and m.get('role') == 'user'),
					'',
				)
				if last_user:
					store.append_message(conversation_id, 'user', last_user)
				_raw_calls = event.get('calls') or []
				calls = [c for c in _raw_calls if isinstance(c, dict) and not c.get('meta')] if isinstance(_raw_calls, list) else []
				store.append_message(conversation_id, 'assistant', str(event.get('reply') or ''), tool_calls=calls)
				# Substantive tool results become project artifacts (documents).
				for call in calls:
					encoded = json.dumps(call.get('result'), default=str)
					if project_id and len(encoded) > 800:
						store.add_artifact(
							project_id, 'tool_result',
							f"{str(call.get('name') or 'tool').replace('_', ' ').title()} result",
							encoded,
							metadata={
								'capability': call.get('name'), 'status': call.get('status'),
								'elapsed': call.get('elapsed'), 'arguments': call.get('arguments'),
								'conversation_id': conversation_id,
							},
						)
			except Exception:
				pass
		yield event

@chat_bp.route('/api/chat', methods=['POST'])
def chat_tool_calling():
	body = request.get_json(force=True, silent=True) or {}
	try:
		events = list(_chat_events(body))
	except Exception as exc:
		return jsonify({'error': f'Chat model call failed: {exc}'}), 502
	done = next((e for e in reversed(events) if e.get('type') == 'done'), None)
	return jsonify(done or {'error': 'Chat produced no result'}), 200 if done else 502

@chat_bp.route('/api/chat/stream', methods=['POST'])
def chat_tool_calling_stream():
	body = request.get_json(force=True, silent=True) or {}

	def _gen():
		try:
			for event in _chat_events(body):
				yield 'data: ' + json.dumps(event, default=str) + '\n\n'
		except Exception as exc:
			yield 'data: ' + json.dumps({'type': 'error', 'message': f'Chat model call failed: {exc}'}) + '\n\n'

	return Response(_gen(), mimetype='text/event-stream')

# ── Chat organisation: projects, conversations, attachments ───────────

@chat_bp.route('/api/chat/projects', methods=['GET', 'POST'])
def chat_projects():
	from core.chat_store import get_chat_store
	store = get_chat_store()
	if request.method == 'POST':
		body = request.get_json(force=True, silent=True) or {}
		project = store.create_project(str(body.get('name') or 'Untitled project'), str(body.get('instructions') or ''))
		return jsonify(project), 201
	return jsonify({'projects': store.list_projects()})

@chat_bp.route('/api/chat/projects/<project_id>', methods=['GET'])
def chat_project_detail(project_id):
	from core.chat_store import get_chat_store
	project = get_chat_store().get_project(project_id)
	if project is None:
		return jsonify({'error': 'Project not found'}), 404
	return jsonify(project)

@chat_bp.route('/api/chat/projects/<project_id>/update', methods=['POST'])
def chat_project_update(project_id):
	from core.chat_store import get_chat_store
	body = request.get_json(force=True, silent=True) or {}
	project = get_chat_store().update_project(
		project_id,
		name=str(body['name']) if 'name' in body else None,
		instructions=str(body['instructions']) if 'instructions' in body else None,
	)
	if project is None:
		return jsonify({'error': 'Project not found'}), 404
	return jsonify(project)

@chat_bp.route('/api/chat/projects/<project_id>/delete', methods=['POST'])
def chat_project_delete(project_id):
	from core.chat_store import get_chat_store
	if not get_chat_store().delete_project(project_id):
		return jsonify({'error': 'Project not found'}), 404
	return jsonify({'deleted': project_id})

@chat_bp.route('/api/chat/conversations', methods=['GET', 'POST'])
def chat_conversations():
	from core.chat_store import get_chat_store
	store = get_chat_store()
	if request.method == 'POST':
		body = request.get_json(force=True, silent=True) or {}
		conv = store.create_conversation(str(body.get('project_id') or ''), str(body.get('title') or ''))
		if conv is None:
			return jsonify({'error': 'Project not found'}), 404
		return jsonify(conv), 201
	return jsonify({'conversations': store.list_conversations(request.args.get('project_id') or None)})

@chat_bp.route('/api/chat/conversations/<conversation_id>', methods=['GET'])
def chat_conversation_detail(conversation_id):
	from core.chat_store import get_chat_store
	conv = get_chat_store().get_conversation(conversation_id)
	if conv is None:
		return jsonify({'error': 'Conversation not found'}), 404
	return jsonify(conv)

@chat_bp.route('/api/chat/conversations/<conversation_id>/rename', methods=['POST'])
def chat_conversation_rename(conversation_id):
	from core.chat_store import get_chat_store
	body = request.get_json(force=True, silent=True) or {}
	conv = get_chat_store().rename_conversation(conversation_id, str(body.get('title') or ''))
	if conv is None:
		return jsonify({'error': 'Conversation not found'}), 404
	return jsonify(conv)

@chat_bp.route('/api/chat/conversations/<conversation_id>/duplicate', methods=['POST'])
def chat_conversation_duplicate(conversation_id):
	from core.chat_store import get_chat_store
	body = request.get_json(force=True, silent=True) or {}
	conv = get_chat_store().duplicate_conversation(conversation_id, str(body.get('title') or ''))
	if conv is None:
		return jsonify({'error': 'Conversation not found'}), 404
	return jsonify(conv), 201

@chat_bp.route('/api/chat/projects/<project_id>/export.zip')
def chat_project_export(project_id):
	import io
	import json as _json
	import zipfile


	from core.chat_store import get_chat_store

	store = get_chat_store()
	project = store.get_project(project_id)
	if project is None:
		return jsonify({'error': 'Project not found'}), 404
	buf = io.BytesIO()
	with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
		zf.writestr('project.json', _json.dumps(project, indent=2, default=str))
		for conv in store.list_conversations(project_id):
			full = store.get_conversation(conv['id'])
			if full is None:
				continue
			lines = ['# ' + (full.get('title') or 'Conversation'), '']
			for m in full.get('messages') or []:
				lines.append('## ' + str(m.get('role') or ''))
				lines.append('')
				lines.append(str(m.get('content') or ''))
				lines.append('')
			safe = ''.join(c if c.isalnum() or c in ' _-' else '_' for c in (full.get('title') or 'conversation'))[:60]
			zf.writestr(f'conversations/{conv["id"]}-{safe}.md', '\n'.join(lines))
		for art in store.list_artifacts(project_id):
			safe = ''.join(c if c.isalnum() or c in ' _-' else '_' for c in (art.get('title') or 'artifact'))[:60]
			zf.writestr(f'artifacts/{art["id"]}-{safe}.md', str(art.get('content') or ''))
	buf.seek(0)
	return send_file(buf, mimetype='application/zip', as_attachment=True,
	                 download_name=f'thuon-project-{project_id}.zip')

@chat_bp.route('/api/chat/conversations/<conversation_id>/delete', methods=['POST'])
def chat_conversation_delete(conversation_id):
	from core.chat_store import get_chat_store
	if not get_chat_store().delete_conversation(conversation_id):
		return jsonify({'error': 'Conversation not found'}), 404
	return jsonify({'deleted': conversation_id})

@chat_bp.route('/api/chat/attachments', methods=['GET', 'POST'])
def chat_attachments():
	from core.chat_store import get_chat_store
	store = get_chat_store()
	if request.method == 'POST':
		project_id = (request.form.get('project_id') or '')
		upload = request.files.get('file')
		if upload is None or not upload.filename:
			return jsonify({'error': 'No file provided'}), 400
		blob = upload.read()
		if len(blob) > 25 * 1024 * 1024:
			return jsonify({'error': 'Attachment exceeds the 25 MB limit'}), 413
		att = store.add_attachment(project_id, upload.filename, upload.mimetype or '', blob)
		if att is None:
			return jsonify({'error': 'Project not found'}), 404
		att.pop('extracted_text', None)
		return jsonify(att), 201
	return jsonify({'attachments': store.list_attachments(request.args.get('project_id') or None)})

@chat_bp.route('/api/chat/attachments/<attachment_id>/delete', methods=['POST'])
def chat_attachment_delete(attachment_id):
	from core.chat_store import get_chat_store
	if not get_chat_store().delete_attachment(attachment_id):
		return jsonify({'error': 'Attachment not found'}), 404
	return jsonify({'deleted': attachment_id})

@chat_bp.route('/api/chat/attachments/<attachment_id>/file', methods=['GET'])
def chat_attachment_file(attachment_id):
	from core.chat_store import get_chat_store
	att = get_chat_store().get_attachment(attachment_id, include_text=True)
	if att is None:
		return jsonify({'error': 'Attachment not found'}), 404
	return send_file(att['stored_path'], download_name=att['filename'])

# ── Project artifacts: documents, pipeline output, saved answers ──────

def _artifact_markdown(art: dict) -> str:
	content = art.get('content') or ''
	lines = [f"# {art.get('title') or 'Artifact'}", '']
	try:
		data = json.loads(content)
	except Exception:
		return '\n'.join(lines) + content
	if isinstance(data, dict):
		used = False
		for key, value in data.items():
			if isinstance(value, str) and len(value) > 40:
				lines += [f'## {str(key).replace("_", " ").title()}', '', value, '']
				used = True
		if not used:
			lines += ['```json', json.dumps(data, indent=2, default=str)[:20000], '```']
	else:
		lines.append(content[:20000])
	return '\n'.join(lines)

@chat_bp.route('/api/chat/projects/<project_id>/artifacts', methods=['GET', 'POST'])
def chat_project_artifacts(project_id):
	from core.chat_store import get_chat_store
	store = get_chat_store()
	if request.method == 'POST':
		body = request.get_json(force=True, silent=True) or {}
		content = body.get('content')
		if not isinstance(content, str):
			content = json.dumps(content, indent=2, default=str) if content is not None else ''
		art = store.add_artifact(
			project_id,
			str(body.get('kind') or 'document'),
			str(body.get('title') or 'Untitled document'),
			content,
			metadata=body.get('metadata') if isinstance(body.get('metadata'), dict) else {},
		)
		if art is None:
			return jsonify({'error': 'Project not found'}), 404
		return jsonify(art), 201
	if store.get_project(project_id) is None:
		return jsonify({'error': 'Project not found'}), 404
	return jsonify({'artifacts': store.list_artifacts(project_id)})

@chat_bp.route('/api/chat/artifacts/<artifact_id>', methods=['GET'])
def chat_artifact_detail(artifact_id):
	from core.chat_store import get_chat_store
	art = get_chat_store().get_artifact(artifact_id)
	if art is None:
		return jsonify({'error': 'Artifact not found'}), 404
	return jsonify(art)

@chat_bp.route('/api/chat/artifacts/<artifact_id>/download', methods=['GET'])
def chat_artifact_download(artifact_id):
	from core.chat_store import get_chat_store
	art = get_chat_store().get_artifact(artifact_id)
	if art is None:
		return jsonify({'error': 'Artifact not found'}), 404
	fmt = (request.args.get('format') or 'md').lower()
	stem = re.sub(r'[^A-Za-z0-9._-]+', '-', str(art.get('title') or 'artifact')).strip('-')[:60] or 'artifact'
	if fmt == 'json':
		payload, mime, ext = art.get('content') or '{}', 'application/json', 'json'
	elif fmt == 'txt':
		payload, mime, ext = art.get('content') or '', 'text/plain', 'txt'
	else:
		payload, mime, ext = _artifact_markdown(art), 'text/markdown', 'md'
	return Response(payload, mimetype=mime, headers={'Content-Disposition': f'attachment; filename="{stem}.{ext}"'})

@chat_bp.route('/api/chat/artifacts/<artifact_id>/delete', methods=['POST'])
def chat_artifact_delete(artifact_id):
	from core.chat_store import get_chat_store
	if not get_chat_store().delete_artifact(artifact_id):
		return jsonify({'error': 'Artifact not found'}), 404
	return jsonify({'deleted': artifact_id})

# ── User schedules: pipelines, capabilities, chat queries ─────────────

@chat_bp.route('/api/chat/schedules', methods=['GET', 'POST'])
def chat_schedules():
	from core.job_scheduler import get_job_store
	store = get_job_store()
	if request.method == 'POST':
		body = request.get_json(force=True, silent=True) or {}
		kind = str(body.get('kind') or '')
		if kind not in ('pipeline', 'capability', 'chat_query'):
			return jsonify({'error': "kind must be 'pipeline', 'capability' or 'chat_query'"}), 400
		params = body.get('params') if isinstance(body.get('params'), dict) else {}
		job = store.create(
			str(body.get('project_id') or ''), str(body.get('name') or 'Untitled schedule'),
			kind, str(body.get('target') or ''), params,
			str(body.get('schedule') or ''), enabled=bool(body.get('enabled', True)),
		)
		if job is None:
			return jsonify({'error': 'Invalid schedule spec (use every:30m, every:6h, daily:08:00, weekly:monday:09:00 or cron:m h dom mon dow)'}), 400
		return jsonify(job), 201
	return jsonify({'schedules': store.list(request.args.get('project_id') or None)})

@chat_bp.route('/api/chat/schedules/<job_id>/update', methods=['POST'])
def chat_schedule_update(job_id):
	from core.job_scheduler import get_job_store
	body = request.get_json(force=True, silent=True) or {}
	fields = {}
	for key in ('name', 'kind', 'target', 'params', 'schedule', 'enabled'):
		if key in body:
			fields[key] = body[key]
	job = get_job_store().update(job_id, **fields)
	if job is None:
		return jsonify({'error': 'Schedule not found or invalid spec'}), 404
	return jsonify(job)

@chat_bp.route('/api/chat/schedules/<job_id>/run', methods=['POST'])
def chat_schedule_run_now(job_id):
	from core.job_scheduler import get_job_runner, get_job_store
	job = get_job_store().get(job_id)
	if job is None:
		return jsonify({'error': 'Schedule not found'}), 404
	outcome = get_job_runner().run_job(job, scheduled=False)
	return jsonify({'outcome': outcome, 'schedule': get_job_store().get(job_id)})

@chat_bp.route('/api/chat/schedules/<job_id>/delete', methods=['POST'])
def chat_schedule_delete(job_id):
	from core.job_scheduler import get_job_store
	if not get_job_store().delete(job_id):
		return jsonify({'error': 'Schedule not found'}), 404
	return jsonify({'deleted': job_id})

# ── Agent terminals (tmux-backed coding-agent sessions) ────────────────


def register_chat_blueprints(app) -> None:
	app.register_blueprint(chat_bp)
