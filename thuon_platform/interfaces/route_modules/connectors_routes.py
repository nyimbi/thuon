# interfaces/route_modules/connectors_routes.py
"""Route group extracted from web_app.py (architecture principle 2)."""


from core.registry import CAPABILITY_REGISTRY
from flask import Blueprint, jsonify, redirect, render_template, request, session


connectors_bp = Blueprint('connectors', __name__)


def _merged_connectors():
	"""Catalog JSON + live registry status + GUI credential sources.

	The single merge used by both the /connectors page and the
	per-connector config API, so what the page shows is what the
	form edits.
	"""
	import json as _json
	from pathlib import Path as _P

	catalog_path = _P(__file__).resolve().parent.parent.parent / 'data' / 'connectors.json'
	try:
		connectors = _json.loads(catalog_path.read_text(encoding='utf-8'))
	except Exception:
		connectors = []
	try:
		from core.connectors import GoogleWorkspace, MicrosoftGraph, SlackApi, ZoomClient, build_connector_catalog

		_statuses = {
			'google_workspace': GoogleWorkspace().status(),
			'microsoft_graph': MicrosoftGraph().status(),
			'slack_api': SlackApi().status(),
			'zoom_meetings': ZoomClient().status(),
			'singer_tap': {'configured': True},
		}
		connectors = build_connector_catalog(
			connectors if isinstance(connectors, list) else [],
			{cap: {'configured': bool(s.get('configured'))} for cap, s in _statuses.items()
			 if cap in CAPABILITY_REGISTRY})
	except Exception:
		pass
	return connectors if isinstance(connectors, list) else []

@connectors_bp.route('/connectors')
def connectors_page():
	connectors = _merged_connectors()
	from core.connectors import google_client_configured, google_refresh_token
	from core.connectors import microsoft_client_configured, microsoft_refresh_token

	return render_template('connectors.html', connectors=connectors,
	                       google_oauth_ready=google_client_configured(),
	                       google_connected=bool(google_refresh_token()),
	                       microsoft_oauth_ready=microsoft_client_configured(),
	                       microsoft_connected=bool(microsoft_refresh_token()))

@connectors_bp.route('/api/connectors/google/login')
def google_oauth_login():
	import secrets as _secrets
	import urllib.parse as _up

	from core.connectors import google_authorization_url, google_client_configured

	if not google_client_configured():
		return jsonify({'error': 'Google OAuth client not configured. Set THUON_GOOGLE_CLIENT_ID and THUON_GOOGLE_CLIENT_SECRET (Google Cloud Console -> OAuth 2.0 client), then try Connect Google again.'}), 503
	state = _secrets.token_urlsafe(24)
	session['google_oauth_state'] = state
	next_url = request.args.get('next') or '/connectors'
	session['google_oauth_next'] = next_url if next_url.startswith('/') and not next_url.startswith('//') else '/connectors'
	redirect_uri = _up.urljoin(request.url_root, 'api/connectors/google/callback')
	return redirect(google_authorization_url(redirect_uri, state))

@connectors_bp.route('/api/connectors/google/callback')
def google_oauth_callback():
	import urllib.parse as _up

	from core.connectors import ConnectorError, google_exchange_code

	code = request.args.get('code') or ''
	if not code or request.args.get('state') != session.get('google_oauth_state'):
		return jsonify({'error': 'invalid Google OAuth callback (state mismatch or missing code)'}), 400
	session.pop('google_oauth_state', None)
	redirect_uri = _up.urljoin(request.url_root, 'api/connectors/google/callback')
	try:
		google_exchange_code(code, redirect_uri)
	except ConnectorError as exc:
		return jsonify({'error': str(exc)}), 502
	except Exception as exc:
		return jsonify({'error': f'Google token exchange failed: {exc}'}), 502
	nxt = session.pop('google_oauth_next', '/connectors') or '/connectors'
	return redirect(nxt)

@connectors_bp.route('/api/connectors/microsoft/login')
def microsoft_oauth_login():
	import secrets as _secrets
	import urllib.parse as _up

	from core.connectors import microsoft_authorization_url, microsoft_client_configured

	if not microsoft_client_configured():
		return jsonify({'error': 'Microsoft OAuth client not configured. Set THUON_MS_CLIENT_ID and THUON_MS_CLIENT_SECRET (Azure portal -> App registration), then try Connect Microsoft again.'}), 503
	state = _secrets.token_urlsafe(24)
	session['microsoft_oauth_state'] = state
	next_url = request.args.get('next') or '/connectors'
	session['microsoft_oauth_next'] = next_url if next_url.startswith('/') and not next_url.startswith('//') else '/connectors'
	redirect_uri = _up.urljoin(request.url_root, 'api/connectors/microsoft/callback')
	return redirect(microsoft_authorization_url(redirect_uri, state))

@connectors_bp.route('/api/connectors/microsoft/callback')
def microsoft_oauth_callback():
	import urllib.parse as _up

	from core.connectors import ConnectorError, microsoft_exchange_code

	code = request.args.get('code') or ''
	if not code or request.args.get('state') != session.get('microsoft_oauth_state'):
		return jsonify({'error': 'invalid Microsoft OAuth callback (state mismatch or missing code)'}), 400
	session.pop('microsoft_oauth_state', None)
	redirect_uri = _up.urljoin(request.url_root, 'api/connectors/microsoft/callback')
	try:
		microsoft_exchange_code(code, redirect_uri)
	except ConnectorError as exc:
		return jsonify({'error': str(exc)}), 502
	except Exception as exc:
		return jsonify({'error': f'Microsoft token exchange failed: {exc}'}), 502
	nxt = session.pop('microsoft_oauth_next', '/connectors') or '/connectors'
	return redirect(nxt)

@connectors_bp.route('/api/connectors/microsoft/disconnect', methods=['POST'])
def microsoft_oauth_disconnect():
	from core.connectors import microsoft_token_path

	try:
		microsoft_token_path().unlink(missing_ok=True)
	except Exception:
		pass
	return jsonify({'disconnected': True})

@connectors_bp.route('/api/connectors/google/disconnect', methods=['POST'])
def google_oauth_disconnect():
	from core.connectors import google_token_path

	try:
		google_token_path().unlink(missing_ok=True)
	except Exception:
		pass
	return jsonify({'disconnected': True})

def _connector_config_entry(connector_id: str):
	for entry in _merged_connectors():
		if entry.get('id') == connector_id:
			return entry
	return None

@connectors_bp.route('/api/connectors/<connector_id>/config', methods=['GET'])
def connector_config_get(connector_id: str):
	# Reports field SOURCES only ('env' | 'stored' | '') — secret
	# values are never sent back to the browser.
	entry = _connector_config_entry(connector_id)
	if entry is None:
		return jsonify({'error': f'unknown connector {connector_id!r}'}), 404
	cap = entry.get('capability', '')
	provider = {'google_workspace': 'google', 'microsoft_graph': 'microsoft'}.get(cap, '')
	return jsonify({
		'status': 'success', 'id': connector_id, 'name': entry.get('name', ''),
		'capability': cap,
		'configured': bool(entry.get('configured')),
		'fields': entry.get('config_fields') or [],
		'help_links': entry.get('help_links') or [],
		'install_hint': entry.get('install_hint') or '',
		'connect_url': f'/api/connectors/{provider}/login?next=/connectors' if provider else '',
		'redirect_path': f'/api/connectors/{provider}/callback' if provider else '',
	})

@connectors_bp.route('/api/connectors/<connector_id>/config', methods=['POST'])
def connector_config_post(connector_id: str):
	from core.connectors import set_stored_credentials

	entry = _connector_config_entry(connector_id)
	if entry is None:
		return jsonify({'error': f'unknown connector {connector_id!r}'}), 404
	body = request.get_json(silent=True) or {}
	values = body.get('values') if isinstance(body, dict) else None
	if not isinstance(values, dict):
		return jsonify({'error': 'expected JSON body {"values": {NAME: value}}'}), 400
	allowed = {f['name'] for f in (entry.get('config_fields') or [])}
	unknown = sorted(str(k) for k in values if str(k) not in allowed)
	if unknown:
		return jsonify({'error': f'unknown field(s) for {connector_id}: {", ".join(unknown)}'}), 400
	if any(not isinstance(v, str) for v in values.values()):
		return jsonify({'error': 'credential values must be strings'}), 400
	try:
		saved = set_stored_credentials({str(k): v for k, v in values.items()})
	except ValueError as exc:
		return jsonify({'error': str(exc)}), 400
	fresh = _connector_config_entry(connector_id) or entry
	return jsonify({
		'status': 'success', 'id': connector_id, 'saved': saved,
		'configured': bool(fresh.get('configured')),
		'fields': fresh.get('config_fields') or [],
	})

@connectors_bp.route('/api/connectors/<connector_id>/config', methods=['DELETE'])
def connector_config_delete(connector_id: str):
	from core.connectors import clear_stored_credentials

	entry = _connector_config_entry(connector_id)
	if entry is None:
		return jsonify({'error': f'unknown connector {connector_id!r}'}), 404
	names = [f['name'] for f in (entry.get('config_fields') or [])]
	clear_stored_credentials(names)
	fresh = _connector_config_entry(connector_id) or entry
	return jsonify({
		'status': 'success', 'id': connector_id, 'cleared': names,
		'configured': bool(fresh.get('configured')),
		'fields': fresh.get('config_fields') or [],
	})

@connectors_bp.route('/api/connectors/<connector_id>/verify', methods=['POST'])
def connector_verify(connector_id: str):
	"""Live-check a connector: configured? reachable with those credentials?

	For capability-backed connectors this makes the cheapest real read
	(one message / one channel / one meeting). Tap-only entries never
	call the vendor — they only report credential presence.
	"""
	entry = _connector_config_entry(connector_id)
	if entry is None:
		return jsonify({'error': f'unknown connector {connector_id!r}'}), 404
	cap = entry.get('capability', '')
	configured = bool(entry.get('configured'))
	base = {'id': connector_id, 'name': entry.get('name', ''), 'capability': cap, 'configured': configured}
	if not configured:
		return jsonify({**base, 'status': 'success', 'ok': False,
		                'detail': 'Not configured yet — add credentials with Configure.'})
	try:
		if cap == 'google_workspace':
			from capabilities.connectors import GoogleWorkspaceCap

			r = GoogleWorkspaceCap().gmail_list(max_results=1)
			if r.get('status') != 'success':
				return jsonify({**base, 'status': 'success', 'ok': False, 'detail': str(r.get('error') or r)[:300]})
			items = r.get('messages') or []
			return jsonify({**base, 'status': 'success', 'ok': True,
			                'detail': f'Gmail reachable ({len(items)} message(s) in sample).'})
		if cap == 'microsoft_graph':
			from capabilities.connectors import MicrosoftGraphCap

			r = MicrosoftGraphCap().mail_list(top=1)
			if r.get('status') != 'success':
				return jsonify({**base, 'status': 'success', 'ok': False, 'detail': str(r.get('error') or r)[:300]})
			items = r.get('value') or []
			return jsonify({**base, 'status': 'success', 'ok': True,
			                'detail': f'Microsoft Graph reachable ({len(items)} message(s) in sample).'})
		if cap == 'slack_api':
			from capabilities.connectors import SlackApiCap

			r = SlackApiCap().channels_list(limit=1)
			if r.get('status') != 'success':
				return jsonify({**base, 'status': 'success', 'ok': False, 'detail': str(r.get('error') or r)[:300]})
			items = r.get('channels') or []
			return jsonify({**base, 'status': 'success', 'ok': True,
			                'detail': f'Slack reachable ({len(items)} channel(s) in sample).'})
		if cap == 'zoom_meetings':
			from capabilities.connectors import ZoomCap

			r = ZoomCap().list_meetings(page_size=1)
			if r.get('status') != 'success':
				return jsonify({**base, 'status': 'success', 'ok': False, 'detail': str(r.get('error') or r)[:300]})
			items = r.get('meetings') or []
			return jsonify({**base, 'status': 'success', 'ok': True,
			                'detail': f'Zoom reachable ({len(items)} meeting(s) in sample).'})
	except Exception as exc:
		return jsonify({**base, 'status': 'success', 'ok': False, 'detail': f'verify failed: {exc}'[:300]})
	hint = entry.get('install_hint') or ''
	detail = 'Credentials present.' + (f' Install the tap first: {hint}.' if hint else ' Run a sync to confirm end-to-end.')
	return jsonify({**base, 'status': 'success', 'ok': True, 'detail': detail})


def register_connectors_blueprints(app) -> None:
	app.register_blueprint(connectors_bp)
