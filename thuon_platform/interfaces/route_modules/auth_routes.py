# interfaces/route_modules/auth_routes.py
"""Route group extracted from web_app.py (architecture principle 2)."""

import hmac
import json
import logging
import os
import time

from flask import (Blueprint, current_app, jsonify, redirect,
                       render_template, request, session, url_for)

from core.settings_manager import get_settings

from .auth_tokens import (_load_login_attempts, _login_attempts_lock,
						  _save_login_attempts, resolve_auth_token)

logger = logging.getLogger('thuon.web')
settings = get_settings()
def _current_auth_token() -> str:
	# Resolved per call: tests/deployments rotate THUON_AUTH_TOKEN
	# without restarting the process. Goes through ctx.get_settings
	# (web_app's getter, looked up dynamically) when registered.
	from .context import ctx

	captured = getattr(ctx, 'settings_obj', None)
	if captured is not None:
		return resolve_auth_token(captured)
	getter = getattr(ctx, 'get_settings', None)
	return resolve_auth_token(getter() if getter else None)


auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
	with _login_attempts_lock:
		import time as _time

		error = ''
		expired = request.args.get('expired') == '1'
		attempts = _load_login_attempts()
		_trust_proxy = settings.get_setting('flask.trust_proxy', False)
		ip = (request.headers.get('X-Forwarded-For', '').split(',')[0].strip()
		      if _trust_proxy else '') or request.remote_addr or 'local'
		now = _time.time()
		recent = [ts for ts in attempts.get(ip, []) if now - ts < 60]
		attempts[ip] = recent
		_save_login_attempts(attempts)
		if request.method == 'POST':
			if len(recent) >= 5:
				wait = int(60 - (now - min(recent))) + 1
				return render_template('login.html', error=f'Too many attempts — try again in {wait}s'), 429
			supplied = request.form.get('token', '')
			if hmac.compare_digest(supplied, _current_auth_token()):
				attempts.pop(ip, None)
				_save_login_attempts(attempts)
				session['thuon_token'] = _current_auth_token()
				if request.form.get('remember'):
					session.permanent = True
				nxt = request.args.get('next') or '/'
				# Only ever redirect within this app.
				return redirect(nxt if nxt.startswith('/') and not nxt.startswith('//') else '/')
			recent.append(now)
			attempts[ip] = recent
			_save_login_attempts(attempts)
			error = 'Invalid token'
		return render_template(
			'login.html', error=error, expired=expired,
			sso_url=os.environ.get('THUON_SSO_URL') or settings.get_setting('flask.sso_url', ''),
			sso_enabled=_sso_enabled(),
			passkey_enabled=_passkey_enabled(),
			passkey_options_url=os.environ.get('THUON_PASSKEY_OPTIONS_URL') or settings.get_setting('flask.passkey_options_url', ''),
		)

# ── Passkey (WebAuthn) + OIDC SSO ─────────────────────────────────────
def _passkey_enabled() -> bool:
	return (os.environ.get('THUON_PASSKEY_ENABLED', '').lower() in ('1', 'true', 'yes')
	        or settings.get_setting('flask.passkey_enabled', False))

def _sso_config() -> dict:
	return {
		'issuer': (os.environ.get('THUON_SSO_ISSUER') or settings.get_setting('flask.sso_issuer', '')).rstrip('/'),
		'client_id': os.environ.get('THUON_SSO_CLIENT_ID') or settings.get_setting('flask.sso_client_id', ''),
		'client_secret': os.environ.get('THUON_SSO_CLIENT_SECRET') or settings.get_setting('flask.sso_client_secret', ''),
	}

def _sso_enabled() -> bool:
	cfg = _sso_config()
	return bool(cfg['issuer'] and cfg['client_id'] and cfg['client_secret'])

def _rp_id() -> str:
	return os.environ.get('THUON_PASSKEY_RP_ID') or (request.host or 'localhost').split(':')[0]

def _origin() -> str:
	return os.environ.get('THUON_PASSKEY_ORIGIN') or f'{request.scheme}://{request.host}'

def _passkey_authed() -> bool:
	if not _current_auth_token():
		return True
	header = request.headers.get('Authorization', '')
	supplied = (request.headers.get('X-API-Token')
	            or (header[7:] if header.startswith('Bearer ') else '')
	            or str(session.get('thuon_token') or ''))
	return bool(supplied and hmac.compare_digest(supplied, _current_auth_token()))

@auth_bp.route('/api/auth/passkey/register/options', methods=['POST'])
def passkey_register_options():
	import secrets as _secrets

	from webauthn.helpers import bytes_to_base64url as _b64

	from core import passkey_auth

	if not _passkey_enabled():
		return jsonify({'error': 'passkeys are not enabled (set THUON_PASSKEY_ENABLED=1)'}), 403
	if not _passkey_authed():
		return jsonify({'error': 'unauthorized'}), 401
	body = request.get_json(force=True, silent=True) or {}
	user_handle = session.get('pk_user_handle')
	if not user_handle:
		user_handle = _b64(_secrets.token_bytes(32))
		session['pk_user_handle'] = user_handle
	existing = [c['credential_id'] for c in passkey_auth.list_credentials(user_handle)]
	try:
		opts = passkey_auth.gen_registration_options(
			_rp_id(), 'Thuon', _b64decode(user_handle), 'thuon-user', existing)
	except Exception as exc:
		return jsonify({'error': f'could not create options: {exc}'}), 500
	parsed = json.loads(opts) if isinstance(opts, str) else opts
	if isinstance(parsed, dict) and parsed.get('challenge'):
		session['pk_reg_challenge'] = str(parsed['challenge'])
	session['pk_pending_name'] = str(body.get('name') or 'Passkey')[:80]
	return jsonify(parsed)

@auth_bp.route('/api/auth/passkey/register/verify', methods=['POST'])
def passkey_register_verify():
	from webauthn.helpers import bytes_to_base64url as _b64

	from core import passkey_auth

	if not _passkey_enabled():
		return jsonify({'error': 'passkeys are not enabled'}), 403
	if not _passkey_authed():
		return jsonify({'error': 'unauthorized'}), 401
	# Single-use: consume the challenge on ANY attempt so a failed
	# verification cannot be retried/replayed with the same assertion.
	challenge = session.pop('pk_reg_challenge', None) or session.pop('pk_challenge', None) or ''
	user_handle = session.get('pk_user_handle') or ''
	if not challenge or not user_handle:
		return jsonify({'error': 'no registration in progress — request options first'}), 400
	body = request.get_json(force=True, silent=True) or {}
	credential = body.get('credential') or {}
	try:
		verified = passkey_auth.verify_registration(credential, challenge, _rp_id(), _origin())
	except Exception as exc:
		return jsonify({'error': f'verification failed: {exc}'}), 400
	session.pop('pk_challenge', None)
	rec = passkey_auth.add_credential(
		_b64(verified.credential_id), user_handle, _b64(verified.credential_public_key),
		sign_count=int(getattr(verified, 'sign_count', 0) or 0),
		name=session.pop('pk_pending_name', 'Passkey'))
	return jsonify({'ok': True, 'credential': rec}), 201

@auth_bp.route('/api/auth/passkey/credentials', methods=['GET'])
def passkey_list_credentials():
	from core import passkey_auth

	if not _passkey_authed():
		return jsonify({'error': 'unauthorized'}), 401
	creds = passkey_auth.list_credentials()
	for c in creds:
		c.pop('public_key', None)
	return jsonify({'credentials': creds, 'enabled': _passkey_enabled()})

@auth_bp.route('/api/auth/passkey/credentials/<credential_id>', methods=['DELETE'])
def passkey_delete_credential(credential_id):
	from core import passkey_auth

	if not _passkey_authed():
		return jsonify({'error': 'unauthorized'}), 401
	if not passkey_auth.delete_credential(credential_id):
		return jsonify({'error': 'unknown credential'}), 404
	return jsonify({'deleted': credential_id})

@auth_bp.route('/api/auth/passkey/login/options', methods=['POST'])
def passkey_login_options():
	from core import passkey_auth

	if not _passkey_enabled():
		return jsonify({'error': 'passkeys are not enabled'}), 403
	allow = [c['credential_id'] for c in passkey_auth.list_credentials()]
	try:
		opts = passkey_auth.gen_authentication_options(_rp_id(), allow)
	except Exception as exc:
		return jsonify({'error': f'could not create options: {exc}'}), 500
	parsed = json.loads(opts) if isinstance(opts, str) else opts
	if isinstance(parsed, dict) and parsed.get('challenge'):
		session['pk_login_challenge'] = str(parsed['challenge'])
	return jsonify(parsed)

@auth_bp.route('/api/auth/passkey/login/verify', methods=['POST'])
def passkey_login_verify():

	from core import passkey_auth

	if not _passkey_enabled():
		return jsonify({'error': 'passkeys are not enabled'}), 403
	challenge = session.pop('pk_login_challenge', None) or session.pop('pk_challenge', None) or ''
	if not challenge:
		return jsonify({'error': 'no login in progress — request options first'}), 400
	body = request.get_json(force=True, silent=True) or {}
	credential = body.get('credential') or {}
	cred_id_b64 = str((credential.get('id') if isinstance(credential, dict) else '') or '')
	stored = passkey_auth.get_credential(cred_id_b64) if cred_id_b64 else None
	if stored is None:
		return jsonify({'error': 'unknown credential'}), 404
	try:
		verified = passkey_auth.verify_authentication(
			credential, challenge, _rp_id(), _origin(),
			stored['public_key'], int(stored.get('sign_count') or 0))
	except Exception as exc:
		return jsonify({'error': f'verification failed: {exc}'}), 400
	session.pop('pk_challenge', None)
	passkey_auth.update_sign_count(cred_id_b64, int(getattr(verified, 'new_sign_count', 0) or 0))
	session['thuon_token'] = _current_auth_token()
	session['thuon_passkey_user'] = stored.get('user_handle') or ''
	if body.get('remember'):
		session.permanent = True
	return jsonify({'ok': True})

@auth_bp.route('/login/sso')
def sso_login():
	import secrets as _secrets
	import urllib.parse as _up

	cfg = _sso_config()
	if not _sso_enabled():
		return jsonify({'error': 'SSO is not configured (set THUON_SSO_ISSUER, THUON_SSO_CLIENT_ID, THUON_SSO_CLIENT_SECRET)'}), 503
	try:
		doc = _sso_discovery(cfg['issuer'])
	except Exception as exc:
		return jsonify({'error': f'SSO discovery failed: {exc}'}), 502
	state = _secrets.token_urlsafe(24)
	session['sso_state'] = state
	nxt = request.args.get('next') or '/'
	session['sso_next'] = nxt if nxt.startswith('/') and not nxt.startswith('//') else '/'
	redirect_uri = os.environ.get('THUON_SSO_REDIRECT_URI') or _up.urljoin(request.url_root, 'login/sso/callback')
	q = _up.urlencode({
		'response_type': 'code', 'client_id': cfg['client_id'], 'redirect_uri': redirect_uri,
		'scope': 'openid profile email', 'state': state,
	})
	return redirect(doc['authorization_endpoint'] + '?' + q)

@auth_bp.route('/login/sso/callback')
def sso_callback():
	import urllib.parse as _up

	cfg = _sso_config()
	if not _sso_enabled():
		return jsonify({'error': 'SSO is not configured'}), 503
	if not request.args.get('code') or request.args.get('state') != session.get('sso_state'):
		return jsonify({'error': 'invalid SSO callback (state mismatch)'}), 400
	session.pop('sso_state', None)
	try:
		doc = _sso_discovery(cfg['issuer'])
		redirect_uri = os.environ.get('THUON_SSO_REDIRECT_URI') or _up.urljoin(request.url_root, 'login/sso/callback')
		token_resp = _sso_post(doc['token_endpoint'], {
			'grant_type': 'authorization_code', 'code': request.args['code'],
			'redirect_uri': redirect_uri, 'client_id': cfg['client_id'],
			'client_secret': cfg['client_secret'],
		})
		access_token = token_resp.get('access_token') or ''
		if not access_token:
			return jsonify({'error': 'SSO token response had no access_token'}), 502
		userinfo = _sso_get(doc['userinfo_endpoint'], access_token)
	except Exception as exc:
		return jsonify({'error': f'SSO exchange failed: {exc}'}), 502
	identity = userinfo.get('email') or userinfo.get('sub') or ''
	if not identity:
		return jsonify({'error': 'SSO userinfo had no identity'}), 502
	session['thuon_token'] = _current_auth_token()
	session['thuon_sso_user'] = str(identity)
	session.permanent = True
	return redirect(session.pop('sso_next', '/') or '/')

def _sso_discovery(issuer: str) -> dict:
	cache = current_app.config.setdefault('sso_discovery_cache', {})
	now = time.time()
	if cache.get('issuer') == issuer and now - float(cache.get('ts') or 0) < 600:
		return cache['doc']
	import requests as _rq

	resp = _rq.get(issuer.rstrip('/') + '/.well-known/openid-configuration', timeout=10)
	resp.raise_for_status()
	doc = resp.json()
	cache.update({'issuer': issuer, 'ts': now, 'doc': doc})
	return doc

def _sso_post(url: str, data: dict) -> dict:
	import requests as _rq

	resp = _rq.post(url, data=data, timeout=15)
	resp.raise_for_status()
	return resp.json()

def _sso_get(url: str, access_token: str) -> dict:
	import requests as _rq

	resp = _rq.get(url, headers={'Authorization': f'Bearer {access_token}'}, timeout=15)
	resp.raise_for_status()
	return resp.json()

def _b64decode(s: str) -> bytes:
	from webauthn import base64url_to_bytes

	return base64url_to_bytes(s)


@auth_bp.route('/api/auth-state', methods=['GET'])
def auth_state():
	return jsonify({'auth_enabled': bool(_current_auth_token())})

@auth_bp.route('/logout', methods=['GET', 'POST'])
def logout():
	session.pop('thuon_token', None)
	return redirect(url_for('auth.login', next='/') if _current_auth_token() else '/')


def register_auth_blueprints(app) -> None:
	app.register_blueprint(auth_bp)
