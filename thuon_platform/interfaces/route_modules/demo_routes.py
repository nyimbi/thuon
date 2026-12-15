# interfaces/route_modules/demo_routes.py
"""Demo-editor + demo-capture routes (extracted from web_app.py)."""

import json
import time

from flask import Blueprint, jsonify, render_template, request

demo_bp = Blueprint('demo', __name__)


@demo_bp.route('/demo-editor')
def demo_editor_page():
	return render_template('demo_editor.html', initial_dir=(request.args.get('dir') or ''))

@demo_bp.route('/api/demo-captures', methods=['GET'])
def demo_captures_list():
	from core.bundle import writable_data_dir as _wdd

	root = _wdd() / 'captures'
	items = []
	if root.is_dir():
		for d in sorted((p for p in root.iterdir() if p.is_dir()), reverse=True):
			has_sp = (d / 'screenplay.json').is_file()
			videos = sorted(d.glob('*.webm')) + sorted(d.glob('*.mp4'))
			if has_sp or videos:
				items.append({'dir': d.name, 'has_screenplay': has_sp,
				              'video': videos[0].name if videos else '',
				              'path': str(videos[0]) if videos else ''})
	return jsonify({'captures': items})

@demo_bp.route('/api/demo-captures/<dir_name>/screenplay', methods=['GET'])
def demo_capture_screenplay(dir_name: str):
	from pathlib import Path as _P

	from core.bundle import writable_data_dir as _wdd

	safe = _P(dir_name or '').name
	path = _wdd() / 'captures' / safe / 'screenplay.json'
	if not path.is_file():
		return jsonify({'error': f'no screenplay.json in capture {safe!r}'}), 404
	try:
		return jsonify(json.loads(path.read_text(encoding='utf-8')))
	except Exception as exc:
		return jsonify({'error': f'screenplay unreadable: {exc}'}), 400

@demo_bp.route('/api/demo-capture/render', methods=['POST'])
def demo_capture_render():
	"""Render an edited screenplay (editor save). Body: {screenplay: {...}}."""
	import urllib.parse as _uparse

	from core.bundle import writable_data_dir as _wdd
	from core.demo_capture_engine import CaptureError, render_screenplay

	body = request.get_json(silent=True) or {}
	screenplay = body.get('screenplay')
	if not isinstance(screenplay, dict):
		return jsonify({'error': 'expected {"screenplay": {...}}'}), 400
	out_dir = _wdd() / 'captures' / ('editor-' + time.strftime('%Y%m%d-%H%M%S'))
	out_dir.mkdir(parents=True, exist_ok=True)
	(out_dir / 'screenplay.json').write_text(json.dumps(screenplay, indent=2, default=str), encoding='utf-8')
	try:
		result = render_screenplay(screenplay, out_dir)
	except CaptureError as exc:
		return jsonify({'error': str(exc), 'dir': out_dir.name}), 400
	file_path = str(result.get('file') or '')
	return jsonify({**result, 'dir': out_dir.name,
	                'file_url': '/api/demo-capture/file?path=' + _uparse.quote(file_path)})

@demo_bp.route('/api/demo-capture/file', methods=['GET'])
def demo_capture_file():
	"""Serve a rendered capture file (path must live under data/captures)."""
	from flask import send_file as _send_file
	from pathlib import Path as _P

	from core.bundle import writable_data_dir as _wdd

	root = (_wdd() / 'captures').resolve()
	target = _P(request.args.get('path') or '').expanduser().resolve()
	if root not in target.parents and target != root:
		return jsonify({'error': 'path outside captures dir'}), 403
	if not target.is_file():
		return jsonify({'error': 'file not found'}), 404
	return _send_file(str(target))
