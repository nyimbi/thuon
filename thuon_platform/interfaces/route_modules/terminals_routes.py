# interfaces/route_modules/terminals_routes.py
"""Route group extracted from web_app.py (architecture principle 2)."""

from pathlib import Path
from typing import Any

from flask import Blueprint, Response, jsonify, render_template, request


terminals_bp = Blueprint('terminals', __name__)


def _term_manager():
	from core.agent_terminal import get_agent_terminal_manager
	return get_agent_terminal_manager()

def _term_error(exc):
	if isinstance(exc, ValueError):
		return jsonify({'error': str(exc)}), 400
	return jsonify({'error': str(exc)}), 502

def _term_bool(value: Any, default: bool = False) -> bool:
	if value is None:
		return default
	if isinstance(value, bool):
		return value
	return str(value).strip().lower() in ('true', '1', 'yes', 'on')

@terminals_bp.route('/terminals')
def terminals_page():
	return render_template('terminals.html')

@terminals_bp.route('/terminals/share/<session_id>')
def terminals_share_page(session_id):
	return render_template('terminals.html')

@terminals_bp.route('/api/fs/list-dir', methods=['GET'])
def fs_list_dir():
	"""List subdirectories of a path (for the anchored folder picker)."""
	raw = (request.args.get('path') or '~').strip() or '~'
	target = Path(raw).expanduser()
	prefix = ''
	if not target.is_dir():
		prefix = target.name
		target = target.parent
	if not target.is_dir():
		return jsonify({'error': f'not a directory: {target}'}), 400
	include_files = (request.args.get('files') or '').lower() in ('1', 'true', 'yes')
	entries = []
	try:
		for child in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
			if child.name.startswith('.'):
				continue
			if prefix and not child.name.lower().startswith(prefix.lower()):
				continue
			try:
				if child.is_dir():
					entries.append({'name': child.name, 'path': str(child), 'type': 'dir'})
				elif include_files and child.is_file():
					entries.append({'name': child.name, 'path': str(child), 'type': 'file'})
			except OSError:
				continue
	except OSError as exc:
		return jsonify({'error': str(exc)}), 400
	return jsonify({
		'path': str(target),
		'parent': str(target.parent) if target.parent != target else '',
		'prefix': prefix,
		'entries': entries[:200],
	})

@terminals_bp.route('/api/fs/open', methods=['POST'])
def fs_open():
	"""Open a local path in Finder or the editor (local-first app)."""
	import subprocess
	body = request.get_json(force=True, silent=True) or {}
	raw = str(body.get('path') or '').strip()
	if not raw:
		return jsonify({'error': 'path is required'}), 400
	target = Path(raw).expanduser()
	if not target.exists():
		return jsonify({'error': f'path does not exist: {target}'}), 404
	mode = str(body.get('target') or 'finder').lower()
	try:
		if mode == 'editor':
			editor = str(body.get('editor') or 'Visual Studio Code')
			try:
				subprocess.run(['open', '-a', editor, str(target)], timeout=10, check=True,
				               capture_output=True, text=True)
			except Exception:
				subprocess.run(['code', str(target)], timeout=10, check=True,
				               capture_output=True, text=True)
		elif mode == 'reveal':
			subprocess.run(['open', '-R', str(target)], timeout=10, check=True,
			               capture_output=True, text=True)
		else:
			subprocess.run(['open', str(target)], timeout=10, check=True,
			               capture_output=True, text=True)
	except Exception as exc:
		return jsonify({'error': str(exc)[:300]}), 502
	return jsonify({'opened': str(target), 'target': mode})

@terminals_bp.route('/api/agent-terminals', methods=['GET', 'POST'])
def agent_terminals():
	mgr = _term_manager()
	if request.method == 'POST':
		body = request.get_json(force=True, silent=True) or {}
		if not mgr.available():
			return jsonify({'error': 'tmux is not available on this machine'}), 503
		try:
			common: dict[str, Any] = dict(
				label=str(body.get('label') or ''),
				command=body.get('command') or None, cwd=str(body.get('cwd') or ''),
				worktree=_term_bool(body.get('worktree'), False),
				branch=str(body.get('branch') or ''),
				cols=int(body.get('cols') or 120), rows=int(body.get('rows') or 36),
				env=body.get('env') if isinstance(body.get('env'), dict) else None,
				project_id=str(body.get('project_id') or ''),
				harness_session_id=str(body.get('harness_session_id') or ''),
				auto_continue=_term_bool(body.get('auto_continue'), False),
				auto_continue_text=str(body.get('auto_continue_text') or 'continue'),
				auto_resume_goal=_term_bool(body.get('auto_resume_goal'), True),
				idle_seconds=int(body.get('idle_seconds') if body.get('idle_seconds') is not None else 20),
				auto_resume_dead=_term_bool(body.get('auto_resume_dead'), False),
				stalled_seconds=int(body.get('stalled_seconds') if body.get('stalled_seconds') is not None else 180),
				max_auto_per_hour=int(body.get('max_auto_per_hour') if body.get('max_auto_per_hour') is not None else 20),
				initial_prompt=str(body.get('initial_prompt') or ''),
				supervisor_enabled=_term_bool(body.get('supervisor_enabled'), False),
				supervisor_threshold=float(body.get('supervisor_threshold') if body.get('supervisor_threshold') is not None else 0.75),
				supervisor_dry_run=_term_bool(body.get('supervisor_dry_run'), False),
				supervisor_model=str(body.get('supervisor_model') or ''),
				supervisor_proactive=_term_bool(body.get('supervisor_proactive'), True),
				plan_first=_term_bool(body.get('plan_first'), False),
				plan_max_rounds=int(body.get('plan_max_rounds') if body.get('plan_max_rounds') is not None else 3),
				plan_ready_threshold=float(body.get('plan_ready_threshold') if body.get('plan_ready_threshold') is not None else 0.75),
				spec_first=_term_bool(body.get('spec_first'), False),
				spec_max_rounds=int(body.get('spec_max_rounds') if body.get('spec_max_rounds') is not None else 4),
				spec_ready_threshold=float(body.get('spec_ready_threshold') if body.get('spec_ready_threshold') is not None else 0.8),
				competitive_research_level=str(body.get('competitive_research_level') or 'deep'),
				domain_research_level=str(body.get('domain_research_level') or 'deep'),
			)
			kind = str(body.get('kind') or 'shell')
			if body.get('template_id'):
				overrides = {k: body[k] for k in mgr._TEMPLATE_KEYS if k in body}
				overrides.pop('initial_prompt', None)
				if body.get('initial_prompt'):
					overrides['initial_prompt'] = body['initial_prompt']
				rec = mgr.create_from_template(str(body['template_id']), overrides)
			else:
				rec = mgr.create_session(kind=kind, **common)
			sessions = [rec]
			for extra_kind in body.get('matrix_kinds') or []:
				extra_kind = str(extra_kind).strip()
				if not extra_kind or extra_kind == kind:
					continue
				kw: dict[str, Any] = {**common, 'label': f"{common['label'] or kind} · {extra_kind}"}
				sessions.append(mgr.create_session(kind=extra_kind, **kw))
			if len(sessions) > 1:
				rec = {**rec, 'sessions': sessions}
		except ValueError as exc:
			return _term_error(exc)
		except Exception as exc:
			return _term_error(exc)
		return jsonify(rec), 201
	sessions = mgr.list_sessions(
		request.args.get('project_id') or None,
		q=(request.args.get('q') or ''), state=(request.args.get('state') or ''),
		harness=(request.args.get('harness') or ''),
		include_archived=_term_bool(request.args.get('include_archived'), False),
		include_deleted=_term_bool(request.args.get('include_deleted'), False),
	)
	return jsonify({'sessions': sessions, 'tmux_available': mgr.available(),
	                'harnesses': mgr.available_harnesses(),
	                'autopilot_paused': mgr.get_autopilot_paused()})

@terminals_bp.route('/api/agent-terminals/<session_id>', methods=['GET'])
def agent_terminal_detail(session_id):
	try:
		return jsonify(_term_manager().capture(session_id))
	except ValueError as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/prompt', methods=['POST'])
def agent_terminal_prompt(session_id):
	body = request.get_json(force=True, silent=True) or {}
	try:
		return jsonify(_term_manager().prompt(session_id, str(body.get('text') or ''), enter=body.get('enter', True) is not False))
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/keys', methods=['POST'])
def agent_terminal_keys(session_id):
	body = request.get_json(force=True, silent=True) or {}
	try:
		return jsonify(_term_manager().send_keys(session_id, list(body.get('keys') or [])))
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/type', methods=['POST'])
def agent_terminal_type(session_id):
	body = request.get_json(force=True, silent=True) or {}
	try:
		return jsonify(_term_manager().send_text(session_id, str(body.get('text') or '')))
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/select-options', methods=['POST'])
def agent_terminal_select_options(session_id):
	body = request.get_json(force=True, silent=True) or {}
	try:
		return jsonify(_term_manager().apply_selection(
			session_id, list(body.get('indexes') or []), source='manual'))
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/interrupt', methods=['POST'])
def agent_terminal_interrupt(session_id):
	try:
		return jsonify(_term_manager().interrupt(session_id))
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/resize', methods=['POST'])
def agent_terminal_resize(session_id):
	body = request.get_json(force=True, silent=True) or {}
	try:
		return jsonify(_term_manager().resize(session_id, int(body.get('cols') or 120), int(body.get('rows') or 36)))
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/kill', methods=['POST'])
def agent_terminal_kill(session_id):
	try:
		return jsonify(_term_manager().kill_session(session_id))
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/resume', methods=['POST'])
def agent_terminal_resume(session_id):
	try:
		return jsonify(_term_manager().resume(session_id))
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/restart', methods=['POST'])
def agent_terminal_restart(session_id):
	try:
		return jsonify(_term_manager().restart(session_id))
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/clear-history', methods=['POST'])
def agent_terminal_clear_history(session_id):
	try:
		return jsonify(_term_manager().clear_history(session_id))
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/restore', methods=['POST'])
def agent_terminal_restore(session_id):
	try:
		return jsonify(_term_manager().restore_session(session_id))
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/delete', methods=['POST'])
def agent_terminal_delete(session_id):
	body = request.get_json(force=True, silent=True) or {}
	if not _term_manager().delete_session(session_id, purge=_term_bool(body.get('purge'), False)):
		return jsonify({'error': 'Session not found'}), 404
	return jsonify({'deleted': session_id, 'purged': _term_bool(body.get('purge'), False)})

@terminals_bp.route('/api/agent-terminals/<session_id>/events', methods=['POST'])
def agent_terminal_event(session_id):
	# Structured harness events (e.g. Claude Code hooks curling in).
	body = request.get_json(force=True, silent=True) or {}
	try:
		rec = _term_manager().record_event(
			session_id, str(body.get('type') or 'event'),
			label=str(body.get('label') or ''), data=body.get('data') if isinstance(body.get('data'), dict) else {},
		)
		return jsonify({'ok': True, 'state': rec.get('state')})
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/settings', methods=['POST'])
def agent_terminal_settings(session_id):
	body = request.get_json(force=True, silent=True) or {}
	try:
		rec = _term_manager().update_settings(
			session_id,
			auto_continue=_term_bool(body.get('auto_continue')),
			auto_continue_text=body.get('auto_continue_text'),
			auto_resume_goal=_term_bool(body.get('auto_resume_goal')),
			idle_seconds=body.get('idle_seconds'),
			auto_resume_dead=_term_bool(body.get('auto_resume_dead')),
			stalled_seconds=body.get('stalled_seconds'),
			max_auto_per_hour=body.get('max_auto_per_hour'),
			supervisor_enabled=_term_bool(body.get('supervisor_enabled')),
			supervisor_threshold=body.get('supervisor_threshold'),
			supervisor_dry_run=_term_bool(body.get('supervisor_dry_run')),
			supervisor_model=body.get('supervisor_model'),
			supervisor_proactive=_term_bool(body.get('supervisor_proactive')),
			plan_first=_term_bool(body.get('plan_first')),
			plan_max_rounds=body.get('plan_max_rounds'),
			plan_ready_threshold=body.get('plan_ready_threshold'),
			spec_first=_term_bool(body.get('spec_first')),
			spec_max_rounds=body.get('spec_max_rounds'),
			spec_ready_threshold=body.get('spec_ready_threshold'),
			competitive_research_level=body.get('competitive_research_level'),
			domain_research_level=body.get('domain_research_level'),
		)
		return jsonify(rec)
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/log', methods=['GET'])
def agent_terminal_log(session_id):
	try:
		text = _term_manager().log_text(session_id)
	except Exception as exc:
		return _term_error(exc)
	return Response(text, mimetype='text/plain; charset=utf-8',
	                headers={'Content-Disposition': f'attachment; filename="{session_id}.log"'})

@terminals_bp.route('/api/agent-terminals/<session_id>/meta', methods=['POST'])
def agent_terminal_meta(session_id):
	body = request.get_json(force=True, silent=True) or {}
	try:
		return jsonify(_term_manager().update_session_meta(
			session_id, label=body.get('label'), project_id=body.get('project_id'),
			pinned=_term_bool(body.get('pinned')), archived=_term_bool(body.get('archived'))))
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/git-status', methods=['GET'])
def agent_terminal_git_status(session_id):
	try:
		return jsonify(_term_manager().git_status(session_id))
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/cleanup-worktree', methods=['POST'])
def agent_terminal_cleanup_worktree(session_id):
	body = request.get_json(force=True, silent=True) or {}
	try:
		return jsonify(_term_manager().cleanup_worktree(session_id, force=_term_bool(body.get('force'), False)))
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/export.zip', methods=['GET'])
def agent_terminal_export(session_id):
	try:
		blob = _term_manager().export_bundle(session_id)
	except Exception as exc:
		return _term_error(exc)
	return Response(blob, mimetype='application/zip',
	                headers={'Content-Disposition': f'attachment; filename="{session_id}-bundle.zip"'})

@terminals_bp.route('/api/agent-terminals/<session_id>/summary', methods=['GET'])
def agent_terminal_summary(session_id):
	try:
		text = _term_manager().share_summary(session_id)
	except Exception as exc:
		return _term_error(exc)
	return Response(text, mimetype='text/markdown; charset=utf-8')

@terminals_bp.route('/api/agent-terminals/<session_id>/attach-project', methods=['POST'])
def agent_terminal_attach_project(session_id):
	from core.chat_store import get_chat_store
	body = request.get_json(force=True, silent=True) or {}
	project_id = str(body.get('project_id') or '')
	if not project_id:
		return jsonify({'error': 'project_id is required'}), 400
	try:
		text = _term_manager().share_summary(session_id)
		rec = _term_manager().get_session(session_id) or {}
		art = get_chat_store().add_artifact(
			project_id, 'terminal-session', f"Agent session {rec.get('label') or session_id}",
			text, metadata={'session_id': session_id, 'kind': rec.get('kind')})
	except Exception as exc:
		return _term_error(exc)
	if art is None:
		return jsonify({'error': 'Project not found'}), 404
	return jsonify(art), 201

@terminals_bp.route('/api/agent-terminals/supervisor-log', methods=['GET'])
def agent_supervisor_log_all():
	try:
		entries = _term_manager().list_supervisor_log(
			request.args.get('session_id') or None,
			limit=int(request.args.get('limit') or 100))
		return jsonify({'entries': entries})
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/supervisor-log', methods=['GET'])
def agent_terminal_supervisor_log(session_id):
	try:
		entries = _term_manager().list_supervisor_log(
			session_id, limit=int(request.args.get('limit') or 100))
		return jsonify({'session_id': session_id, 'entries': entries})
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/intent', methods=['GET', 'POST'])
def agent_terminal_intent(session_id):
	mgr = _term_manager()
	if request.method == 'POST':
		body = request.get_json(force=True, silent=True) or {}
		try:
			return jsonify(mgr.save_intent(session_id, body)), 201
		except Exception as exc:
			return _term_error(exc)
	return jsonify({'intent': mgr.get_intent(session_id)})

@terminals_bp.route('/api/agent-terminals/<session_id>/intent/delete', methods=['POST'])
def agent_terminal_intent_delete(session_id):
	if not _term_manager().delete_intent(session_id):
		return jsonify({'error': 'No intent for this session'}), 404
	return jsonify({'deleted': session_id})

@terminals_bp.route('/api/agent-terminals/<session_id>/intent/interview/start', methods=['POST'])
def agent_intent_interview_start(session_id):
	try:
		return jsonify(_term_manager().start_interview(session_id)), 201
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/intent/interview/answer', methods=['POST'])
def agent_intent_interview_answer(session_id):
	body = request.get_json(force=True, silent=True) or {}
	try:
		return jsonify(_term_manager().interview_answer(session_id, str(body.get('answer') or '')))
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/plan', methods=['GET'])
def agent_terminal_plan_get(session_id):
	try:
		return jsonify({'plan': _term_manager().get_plan(session_id)})
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/plan/request', methods=['POST'])
def agent_terminal_plan_request(session_id):
	try:
		return jsonify(_term_manager().request_plan(session_id, source='manual')), 201
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/plan/approve', methods=['POST'])
def agent_terminal_plan_approve(session_id):
	try:
		return jsonify(_term_manager().approve_plan(session_id, source='manual'))
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/plan/revise', methods=['POST'])
def agent_terminal_plan_revise(session_id):
	body = request.get_json(force=True, silent=True) or {}
	try:
		return jsonify(_term_manager().revise_plan(session_id, issues=body.get('issues')))
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/plan/abandon', methods=['POST'])
def agent_terminal_plan_abandon(session_id):
	try:
		return jsonify(_term_manager().abandon_plan(session_id))
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/spec', methods=['GET'])
def agent_terminal_spec_get(session_id):
	try:
		return jsonify({'spec': _term_manager().get_spec(session_id)})
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/spec/request', methods=['POST'])
def agent_terminal_spec_request(session_id):
	try:
		return jsonify(_term_manager().request_spec(session_id, source='manual')), 201
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/spec/approve', methods=['POST'])
def agent_terminal_spec_approve(session_id):
	try:
		return jsonify(_term_manager().approve_spec(session_id, source='manual'))
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/spec/revise', methods=['POST'])
def agent_terminal_spec_revise(session_id):
	body = request.get_json(force=True, silent=True) or {}
	try:
		return jsonify(_term_manager().revise_spec(session_id, issues=body.get('issues')))
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/spec/abandon', methods=['POST'])
def agent_terminal_spec_abandon(session_id):
	try:
		return jsonify(_term_manager().abandon_spec(session_id))
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/spec/research', methods=['GET', 'POST'])
def agent_terminal_competitive_research(session_id):
	mgr = _term_manager()
	if request.method == 'POST':
		body = request.get_json(force=True, silent=True) or {}
		try:
			rec = mgr.get_session(session_id)
			if rec is None:
				return jsonify({'error': f'unknown agent session {session_id!r}'}), 400
			cached = mgr.get_competitive_research(session_id)
			if cached and not _term_bool(body.get('force'), False):
				return jsonify({**cached, 'cached': True})
			if mgr.competitive_research_fn is not None:
				return jsonify(mgr.run_competitive_research(
					session_id, level=str(body.get('level') or '') or None,
					force=_term_bool(body.get('force'), False)))
			started = mgr._start_competitive_research(rec)
			return jsonify({'started': started == 'started', 'cached': started == 'cached',
			                'research': mgr.get_competitive_research(session_id)}), 202
		except Exception as exc:
			return _term_error(exc)
	return jsonify({'research': mgr.get_competitive_research(session_id)})

@terminals_bp.route('/api/agent-terminals/<session_id>/spec/domain-research', methods=['GET', 'POST'])
def agent_terminal_domain_research(session_id):
	mgr = _term_manager()
	if request.method == 'POST':
		body = request.get_json(force=True, silent=True) or {}
		try:
			rec = mgr.get_session(session_id)
			if rec is None:
				return jsonify({'error': f'unknown agent session {session_id!r}'}), 400
			cached = mgr.get_domain_research(session_id)
			if cached and not _term_bool(body.get('force'), False):
				return jsonify({**cached, 'cached': True})
			if mgr.domain_research_fn is not None:
				return jsonify(mgr.run_domain_research(
					session_id, level=str(body.get('level') or '') or None,
					force=_term_bool(body.get('force'), False)))
			started = mgr._start_competitive_research(rec)
			return jsonify({'started': started == 'started', 'cached': started == 'cached',
			                'research': mgr.get_domain_research(session_id)}), 202
		except Exception as exc:
			return _term_error(exc)
	return jsonify({'research': mgr.get_domain_research(session_id)})

@terminals_bp.route('/api/agent-terminals/<session_id>/attachments', methods=['POST'])
def agent_terminal_attachment(session_id):
	upload = request.files.get('file')
	if upload is None or not upload.filename:
		return jsonify({'error': 'No file provided'}), 400
	blob = upload.read()
	if len(blob) > 25 * 1024 * 1024:
		return jsonify({'error': 'Attachment exceeds the 25 MB limit'}), 413
	try:
		return jsonify(_term_manager().save_attachment(session_id, upload.filename, blob)), 201
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/<session_id>/followups', methods=['GET', 'POST'])
def agent_terminal_followups(session_id):
	mgr = _term_manager()
	if request.method == 'POST':
		body = request.get_json(force=True, silent=True) or {}
		try:
			rec = mgr.create_followup(
				session_id, trigger=str(body.get('trigger') or 'after_seconds'),
				text=str(body.get('text') or ''), pattern=str(body.get('pattern') or ''),
				delay_seconds=int(body.get('delay_seconds') if body.get('delay_seconds') is not None else 2),
				action_kind=str(body.get('action_kind') or 'prompt'),
				template_id=str(body.get('template_id') or ''))
			return jsonify(rec), 201
		except Exception as exc:
			return _term_error(exc)
	return jsonify({'followups': mgr.list_followups(session_id)})

@terminals_bp.route('/api/agent-terminals/followups/<followup_id>/delete', methods=['POST'])
def agent_followup_delete(followup_id):
	if not _term_manager().delete_followup(followup_id):
		return jsonify({'error': 'Follow-up not found'}), 404
	return jsonify({'deleted': followup_id})

@terminals_bp.route('/api/agent-terminals/templates', methods=['GET', 'POST'])
def agent_templates():
	mgr = _term_manager()
	if request.method == 'POST':
		body = request.get_json(force=True, silent=True) or {}
		try:
			rec = mgr.create_template(str(body.get('name') or 'Template'),
			                          body.get('payload') if isinstance(body.get('payload'), dict) else {},
			                          project_id=str(body.get('project_id') or ''),
			                          is_default=_term_bool(body.get('is_default'), False))
			return jsonify(rec), 201
		except Exception as exc:
			return _term_error(exc)
	return jsonify({'templates': mgr.list_templates(request.args.get('project_id') or None)})

@terminals_bp.route('/api/agent-terminals/templates/<template_id>/delete', methods=['POST'])
def agent_template_delete(template_id):
	if not _term_manager().delete_template(template_id):
		return jsonify({'error': 'Template not found'}), 404
	return jsonify({'deleted': template_id})

@terminals_bp.route('/api/agent-terminals/templates/<template_id>/default', methods=['POST'])
def agent_template_default(template_id):
	rec = _term_manager().set_default_template(template_id)
	if rec is None:
		return jsonify({'error': 'Template not found'}), 404
	return jsonify(rec)

@terminals_bp.route('/api/agent-terminals/rules', methods=['GET', 'POST'])
def agent_rules():
	mgr = _term_manager()
	if request.method == 'POST':
		body = request.get_json(force=True, silent=True) or {}
		try:
			rec = mgr.create_rule(str(body.get('pattern') or ''), action=str(body.get('action') or 'notify'),
			                      action_text=str(body.get('action_text') or ''),
			                      name=str(body.get('name') or ''),
			                      scope_session_id=str(body.get('scope_session_id') or ''),
			                      enabled=_term_bool(body.get('enabled'), True),
			                      cooldown_seconds=int(body.get('cooldown_seconds') if body.get('cooldown_seconds') is not None else 60))
			return jsonify(rec), 201
		except Exception as exc:
			return _term_error(exc)
	return jsonify({'rules': mgr.list_rules(request.args.get('session_id') or None)})

@terminals_bp.route('/api/agent-terminals/rules/<rule_id>/delete', methods=['POST'])
def agent_rule_delete(rule_id):
	if not _term_manager().delete_rule(rule_id):
		return jsonify({'error': 'Rule not found'}), 404
	return jsonify({'deleted': rule_id})

@terminals_bp.route('/api/agent-terminals/rules/<rule_id>/toggle', methods=['POST'])
def agent_rule_toggle(rule_id):
	body = request.get_json(force=True, silent=True) or {}
	if not _term_manager().set_rule_enabled(rule_id, _term_bool(body.get('enabled'), True)):
		return jsonify({'error': 'Rule not found'}), 404
	return jsonify({'id': rule_id, 'enabled': _term_bool(body.get('enabled'), True)})

@terminals_bp.route('/api/agent-terminals/autopilot-pause', methods=['GET', 'POST'])
def agent_autopilot_pause():
	mgr = _term_manager()
	if request.method == 'POST':
		body = request.get_json(force=True, silent=True) or {}
		return jsonify({'autopilot_paused': mgr.set_autopilot_paused(_term_bool(body.get('paused'), True))})
	return jsonify({'autopilot_paused': mgr.get_autopilot_paused()})

@terminals_bp.route('/api/agent-terminals/doctor', methods=['GET'])
def agent_doctor():
	try:
		return jsonify(_term_manager().doctor())
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/reconcile', methods=['POST'])
def agent_reconcile():
	try:
		return jsonify(_term_manager().reconcile())
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/tmux/discover', methods=['GET'])
def agent_tmux_discover():
	try:
		return jsonify({'sessions': _term_manager().discover_tmux_sessions()})
	except Exception as exc:
		return _term_error(exc)

@terminals_bp.route('/api/agent-terminals/tmux/adopt', methods=['POST'])
def agent_tmux_adopt():
	body = request.get_json(force=True, silent=True) or {}
	try:
		rec = _term_manager().adopt_tmux_session(
			str(body.get('tmux_name') or ''), label=str(body.get('label') or ''),
			project_id=str(body.get('project_id') or ''))
		return jsonify(rec), 201
	except Exception as exc:
		return _term_error(exc)

# ── Capability run history (restore + export all) ─────────────────────


def register_terminals_blueprints(app) -> None:
	app.register_blueprint(terminals_bp)
