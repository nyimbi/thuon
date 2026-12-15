# interfaces/route_modules/auth_tokens.py
"""Login-attempt persistence + auth token resolution (extracted from
web_app.py module level / create_app locals)."""

import os
import threading

from core.settings_manager import get_settings


def _login_attempts_path():
	from core.bundle import writable_data_dir

	return writable_data_dir() / 'login_attempts.json'


_login_attempts_lock = threading.Lock()


def _load_login_attempts() -> dict:
	"""Persisted per-IP login-failure timestamps (survives restarts)."""
	import json as _json

	try:
		data = _json.loads(_login_attempts_path().read_text(encoding='utf-8'))
		if not isinstance(data, dict):
			return {}
		# A corrupt/hand-edited file must not 500 the login page or poison
		# the arithmetic: keep only numeric timestamp lists.
		return {
			str(ip): [float(ts) for ts in stamps if isinstance(ts, (int, float))]
			for ip, stamps in data.items() if isinstance(stamps, list)
		}
	except Exception:
		return {}


def _save_login_attempts(attempts: dict) -> None:
	import json as _json

	try:
		path = _login_attempts_path()
		path.parent.mkdir(parents=True, exist_ok=True)
		tmp = path.with_name(f'{path.name}.{os.getpid()}.tmp')
		tmp.write_text(_json.dumps(attempts), encoding='utf-8')
		os.replace(tmp, path)  # atomic: a crash mid-write cannot reset the backoff
	except Exception:
		pass


def resolve_auth_token(settings_obj=None) -> str:
	settings = settings_obj if settings_obj is not None else get_settings()
	raw = (os.environ.get('THUON_AUTH_TOKEN')
		   or settings.get_setting('flask.auth_token', '')
		   or '')
	# A non-string config value (misconfig) must not become a truthy
	# token like True/"True" that locks every client out.
	return raw if isinstance(raw, str) else ''
