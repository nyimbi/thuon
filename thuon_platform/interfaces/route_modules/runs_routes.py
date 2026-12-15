# interfaces/route_modules/runs_routes.py
"""Capability-runs + system-search + simple page routes (extracted from web_app.py)."""

import json

from flask import Blueprint, Response, jsonify, render_template, request

runs_bp = Blueprint('runs', __name__)


@runs_bp.route('/api/capability-runs', methods=['GET'])
def capability_runs_list():
	from core.chat_store import get_chat_store
	limit = int(request.args.get('limit') or 50)
	q = (request.args.get('q') or '').strip().lower()
	runs = get_chat_store().list_capability_runs(
		request.args.get('capability') or None,
		limit=min(limit * 4, 500) if q else limit,
	)
	if q:
		import json as _json

		def _hay(run) -> str:
			return (
				str(run.get('capability') or '') + ' '
				+ _json.dumps(run.get('params') or {}, default=str) + ' '
				+ _json.dumps(run.get('result') or '', default=str)[:20000]
			).lower()

		runs = [r for r in runs if q in _hay(r)][:limit]
	return jsonify({'runs': runs})

@runs_bp.route('/api/capability-runs/<run_id>', methods=['GET'])
def capability_run_detail(run_id):
	from core.chat_store import get_chat_store
	run = get_chat_store().get_capability_run(run_id)
	if run is None:
		return jsonify({'error': 'Run not found'}), 404
	return jsonify(run)

@runs_bp.route('/api/capability-runs/<run_id>/delete', methods=['POST'])
def capability_run_delete(run_id):
	from core.chat_store import get_chat_store
	if not get_chat_store().delete_capability_run(run_id):
		return jsonify({'error': 'Run not found'}), 404
	return jsonify({'deleted': run_id})

@runs_bp.route('/api/capability-runs/<run_id>/download', methods=['GET'])
def capability_run_download(run_id):
	from core.chat_store import get_chat_store
	run = get_chat_store().get_capability_run(run_id)
	if run is None:
		return jsonify({'error': 'Run not found'}), 404
	payload = json.dumps(run.get('result'), indent=2, default=str)
	return Response(payload, mimetype='application/json',
	                headers={'Content-Disposition': f'attachment; filename="{run["capability"]}-{run_id}.json"'})

@runs_bp.route('/api/system-search', methods=['GET'])
def system_search_endpoint():
	from core.rag_index import search_system
	q = (request.args.get('q') or '')
	try:
		top_k = max(1, min(20, int(request.args.get('limit') or 8)))
	except Exception:
		top_k = 8
	return jsonify({'query': q, 'results': search_system(q, top_k=top_k)})

@runs_bp.route('/interactions')
def interactions_page():
	return render_template('interactions.html')

@runs_bp.route('/projects')
def projects_page():
	return render_template('projects.html')
