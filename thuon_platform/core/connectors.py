"""Two-way connectors: Google Workspace + Microsoft Graph + Slack.

Thin, honest vendor-API clients (requests under the hood, injectable
session for tests). Credentials come from the environment first, or
from the 0600 GUI-entered store under writable_data_dir() (see
set_stored_credentials; environment always wins):
  Google:  THUON_GOOGLE_CLIENT_ID/SECRET/REFRESH_TOKEN
  Microsoft: THUON_MS_CLIENT_ID/SECRET/TENANT_ID (+ optional refresh/access token flow via client credentials for app-only reads)
  Slack:   THUON_SLACK_BOT_TOKEN

Every method returns {'status': 'success'|'error', ...} and never raises
for config/quota failures — the capability layer surfaces them verbatim.
"""

from __future__ import annotations

import base64
import os
import time
from typing import Any
from urllib.parse import quote

import requests
from pathlib import Path


class ConnectorError(RuntimeError):
	pass


# ── Graphical configuration store ────────────────────────────────
# Credentials entered via the /connectors Configure dialog live in a
# 0600 JSON file under writable_data_dir() (gitignored), same posture
# as the OAuth refresh-token files. Environment variables ALWAYS win:
# a value set in the server environment shadows the stored one, so the
# UI can never silently override deployment configuration.
_CRED_NAME_RE = __import__('re').compile(r'^THUON_[A-Z0-9_]+$')
_stored_cache: dict = {}


def credentials_path():
	import os as _os
	import re as _re

	from core.bundle import writable_data_dir

	override = _os.environ.get('THUON_CONNECTOR_CREDENTIALS_FILE', '')
	if override:
		return Path(override)
	# Per-environment isolation: THUON_ENV=staging reads/writes
	# connector_credentials.staging.json instead of the default file.
	env_name = _re.sub(r'[^A-Za-z0-9_-]', '', str(_os.environ.get('THUON_ENV') or '').strip())
	fname = f'connector_credentials.{env_name}.json' if env_name and env_name != 'default' else 'connector_credentials.json'
	return writable_data_dir() / fname


def _stored_credentials() -> dict[str, str]:
	path = credentials_path()
	try:
		st = path.stat()
		key = (str(path), st.st_mtime_ns, st.st_size)
	except Exception:
		return {}
	if _stored_cache.get('key') == key:
		return dict(_stored_cache.get('values') or {})
	try:
		import json as _json

		data = _json.loads(path.read_text(encoding='utf-8'))
		values = {str(k): str(v) for k, v in data.items() if isinstance(v, str) and v} if isinstance(data, dict) else {}
	except Exception:
		values = {}
	_stored_cache['key'] = key
	_stored_cache['values'] = values
	return dict(values)


def credential_source(name: str) -> str:
	"""'env' | 'stored' | '' — where an effective credential value comes from."""
	if os.environ.get(name):
		return 'env'
	if _stored_credentials().get(name):
		return 'stored'
	return ''


def set_stored_credentials(values: dict) -> list[str]:
	"""Persist GUI-entered credentials (0600). Empty values remove the key."""
	import json as _json

	path = credentials_path()
	current = _stored_credentials()
	saved: list[str] = []
	for name, value in (values or {}).items():
		if not _CRED_NAME_RE.match(str(name)):
			raise ValueError(f'invalid credential name {name!r}')
		value = str(value or '').strip()
		if len(value) > 8192:
			raise ValueError(f'credential {name} is implausibly long')
		if value:
			current[str(name)] = value
			saved.append(str(name))
		else:
			current.pop(str(name), None)
	path.parent.mkdir(parents=True, exist_ok=True)
	tmp = path.with_suffix('.json.tmp')
	tmp.write_text(_json.dumps(current, indent=2), encoding='utf-8')
	try:
		tmp.chmod(0o600)
	except Exception:
		pass
	tmp.replace(path)
	try:
		path.chmod(0o600)
	except Exception:
		pass
	_stored_cache.clear()
	return saved


def clear_stored_credentials(names) -> None:
	set_stored_credentials({str(n): '' for n in (names or [])})


def _env(*names: str) -> str:
	stored: dict[str, str] | None = None
	for name in names:
		value = os.environ.get(name, '')
		if value:
			return value
		if stored is None:
			stored = _stored_credentials()
		value = stored.get(name, '')
		if value:
			return value
	return ''


def _session() -> requests.Session:
	sess = requests.Session()
	sess.headers.update({'Accept': 'application/json'})
	return sess


def google_token_path():
	from core.bundle import writable_data_dir

	return writable_data_dir() / 'google_refresh_token.txt'


def google_refresh_token() -> str:
	"""Env wins; else the token stored by the OAuth login flow (0600 file)."""
	env = _env('THUON_GOOGLE_REFRESH_TOKEN')
	if env:
		return env
	try:
		return google_token_path().read_text(encoding='utf-8').strip()
	except Exception:
		return ''


def google_client_configured() -> bool:
	return bool(_env('THUON_GOOGLE_CLIENT_ID') and _env('THUON_GOOGLE_CLIENT_SECRET'))


GOOGLE_SCOPES = (
	'https://www.googleapis.com/auth/gmail.modify '
	'https://www.googleapis.com/auth/calendar.events'
)


def google_authorization_url(redirect_uri: str, state: str) -> str:
	from urllib.parse import urlencode

	return 'https://accounts.google.com/o/oauth2/v2/auth?' + urlencode({
		'client_id': _env('THUON_GOOGLE_CLIENT_ID'),
		'redirect_uri': redirect_uri,
		'response_type': 'code',
		'scope': GOOGLE_SCOPES,
		'access_type': 'offline',
		'prompt': 'consent',
		'state': state,
	})


def google_exchange_code(code: str, redirect_uri: str, session=None) -> dict:
	"""Exchange an auth code; persist the refresh token (0600). Returns token payload."""
	sess = session or _session()
	resp = sess.post('https://oauth2.googleapis.com/token', data={
		'code': code,
		'client_id': _env('THUON_GOOGLE_CLIENT_ID'),
		'client_secret': _env('THUON_GOOGLE_CLIENT_SECRET'),
		'redirect_uri': redirect_uri,
		'grant_type': 'authorization_code',
	}, timeout=20)
	if resp.status_code != 200:
		raise ConnectorError(f'Google code exchange failed ({resp.status_code}): {resp.text[:200]}')
	data = resp.json()
	refresh = str(data.get('refresh_token') or '')
	if refresh:
		path = google_token_path()
		path.parent.mkdir(parents=True, exist_ok=True)
		tmp = path.with_suffix('.tmp')
		tmp.write_text(refresh, encoding='utf-8')
		tmp.chmod(0o600)
		tmp.replace(path)
		path.chmod(0o600)
	return data


class _GoogleAuth:
	_TOKEN_URL = 'https://oauth2.googleapis.com/token'

	def __init__(self, session: requests.Session | None = None):
		self.session = session or _session()
		self._token: str | None = None
		self._expires_at = 0.0

	def configured(self) -> bool:
		return bool(_env('THUON_GOOGLE_CLIENT_ID') and _env('THUON_GOOGLE_CLIENT_SECRET')
		            and google_refresh_token())

	def access_token(self) -> str:
		if self._token and time.time() < self._expires_at - 60:
			return self._token
		resp = self.session.post(self._TOKEN_URL, data={
			'client_id': _env('THUON_GOOGLE_CLIENT_ID'),
			'client_secret': _env('THUON_GOOGLE_CLIENT_SECRET'),
			'refresh_token': google_refresh_token(),
			'grant_type': 'refresh_token',
		}, timeout=20)
		if resp.status_code != 200:
			raise ConnectorError(f'Google token exchange failed ({resp.status_code}): {resp.text[:200]}')
		data = resp.json()
		self._token = str(data.get('access_token') or '')
		self._expires_at = time.time() + int(data.get('expires_in') or 3600)
		return self._token

	def headers(self) -> dict[str, str]:
		return {'Authorization': f'Bearer {self.access_token()}'}


class GoogleWorkspace:
	"""Gmail + Google Calendar two-way connector."""

	GMAIL_BASE = 'https://gmail.googleapis.com/gmail/v1'
	CAL_BASE = 'https://www.googleapis.com/calendar/v3'

	def __init__(self, session: requests.Session | None = None):
		self.session = session or _session()
		self.auth = _GoogleAuth(self.session)

	def status(self) -> dict:
		return {'configured': self.auth.configured(),
		        'oauth_connected': bool(google_refresh_token()),
		        'oauth_setup_ready': google_client_configured(),
		        'login_path': '/api/connectors/google/login',
		        'env': ['THUON_GOOGLE_CLIENT_ID', 'THUON_GOOGLE_CLIENT_SECRET', 'THUON_GOOGLE_REFRESH_TOKEN (or use Connect Google)']}

	def _guard(self) -> str | None:
		if not self.auth.configured():
			return ('Google not configured. Set THUON_GOOGLE_CLIENT_ID, '
			        'THUON_GOOGLE_CLIENT_SECRET and THUON_GOOGLE_REFRESH_TOKEN in the server environment.')
		return None

	def _request(self, method: str, url: str, **kw: Any) -> dict:
		guard = self._guard()
		if guard:
			return {'status': 'error', 'error': guard}
		try:
			resp = self.session.request(method, url, headers=self.auth.headers(), timeout=30, **kw)
		except Exception as exc:  # network/transport
			return {'status': 'error', 'error': f'request failed: {exc}'}
		if resp.status_code == 429:
			return {'status': 'error', 'error': f'quota exceeded (429): {resp.text[:200]}',
			        'retry_after': resp.headers.get('Retry-After', '')}
		if resp.status_code >= 400:
			return {'status': 'error', 'error': f'{method} {url} -> {resp.status_code}: {resp.text[:300]}'}
		try:
			body = resp.json()
		except Exception:
			body = {}
		return {'status': 'success', **(body if isinstance(body, dict) else {'result': body})}

	# ── Gmail (read + write) ──
	def gmail_list(self, query: str = '', max_results: int = 20,
	               include_spam_trash: bool = False) -> dict:
		params: dict[str, Any] = {'maxResults': max(1, min(int(max_results or 20), 100))}
		if query:
			params['q'] = query
		if include_spam_trash:
			params['includeSpamTrash'] = 'true'
		out = self._request('GET', f'{self.GMAIL_BASE}/users/me/messages', params=params)
		if out.get('status') != 'success':
			return out
		ids = [m.get('id') for m in (out.get('messages') or []) if isinstance(m, dict)]
		out['message_ids'] = ids
		out['result_count'] = out.pop('resultSizeEstimate', len(ids))
		return out

	def gmail_get(self, message_id: str, fmt: str = 'full') -> dict:
		if not str(message_id or '').strip():
			return {'status': 'error', 'error': 'message_id is required'}
		out = self._request('GET', f'{self.GMAIL_BASE}/users/me/messages/{quote(str(message_id), safe="")}',
		                    params={'format': fmt})
		if out.get('status') != 'success':
			return out
		return {'status': 'success', 'message': out}

	def gmail_send(self, to: str, subject: str, body: str = '', cc: str = '') -> dict:
		if not str(to or '').strip() or not str(subject or '').strip():
			return {'status': 'error', 'error': 'to and subject are required'}
		lines = [f'To: {to}']
		if cc:
			lines.append(f'Cc: {cc}')
		lines += [f'Subject: {subject}', '', body or '']
		raw = base64.urlsafe_b64encode('\r\n'.join(lines).encode('utf-8')).decode('ascii')
		return self._request('POST', f'{self.GMAIL_BASE}/users/me/messages/send', json={'raw': raw})

	def gmail_modify(self, message_id: str, add_labels: str = '', remove_labels: str = '') -> dict:
		if not str(message_id or '').strip():
			return {'status': 'error', 'error': 'message_id is required'}
		payload: dict[str, Any] = {}
		if add_labels:
			payload['addLabelIds'] = [x.strip() for x in str(add_labels).split(',') if x.strip()]
		if remove_labels:
			payload['removeLabelIds'] = [x.strip() for x in str(remove_labels).split(',') if x.strip()]
		if not payload:
			return {'status': 'error', 'error': 'add_labels or remove_labels required (comma-separated label ids)'}
		return self._request('POST', f'{self.GMAIL_BASE}/users/me/messages/{quote(str(message_id), safe="")}/modify',
		                     json=payload)

	def gmail_trash(self, message_id: str) -> dict:
		if not str(message_id or '').strip():
			return {'status': 'error', 'error': 'message_id is required'}
		return self._request('POST', f'{self.GMAIL_BASE}/users/me/messages/{quote(str(message_id), safe="")}/trash')

	# ── Google Calendar (read + write) ──
	def calendar_list_calendars(self) -> dict:
		return self._request('GET', f'{self.CAL_BASE}/users/me/calendarList')

	def calendar_list_events(self, calendar_id: str = 'primary', time_min: str = '',
	                         time_max: str = '', max_results: int = 50) -> dict:
		params: dict[str, Any] = {'maxResults': max(1, min(int(max_results or 50), 250)),
		                          'singleEvents': 'true', 'orderBy': 'startTime'}
		if time_min:
			params['timeMin'] = time_min
		if time_max:
			params['timeMax'] = time_max
		return self._request('GET', f'{self.CAL_BASE}/calendars/{quote(calendar_id or "primary", safe="")}/events', params=params)

	def calendar_create_event(self, summary: str, start: str, end: str,
	                          calendar_id: str = 'primary', description: str = '') -> dict:
		if not str(summary or '').strip() or not str(start or '').strip() or not str(end or '').strip():
			return {'status': 'error', 'error': 'summary, start and end (ISO datetimes) are required'}
		body: dict[str, Any] = {'summary': summary, 'start': {'dateTime': start}, 'end': {'dateTime': end}}
		if description:
			body['description'] = description
		return self._request('POST', f'{self.CAL_BASE}/calendars/{quote(calendar_id or "primary", safe="")}/events', json=body)

	def calendar_update_event(self, event_id: str, calendar_id: str = 'primary',
	                          summary: str = '', start: str = '', end: str = '', description: str = '') -> dict:
		if not str(event_id or '').strip():
			return {'status': 'error', 'error': 'event_id is required'}
		body: dict[str, Any] = {}
		if summary: body['summary'] = summary
		if start: body['start'] = {'dateTime': start}
		if end: body['end'] = {'dateTime': end}
		if description: body['description'] = description
		if not body:
			return {'status': 'error', 'error': 'nothing to update (summary/start/end/description)'}
		return self._request('PATCH', f'{self.CAL_BASE}/calendars/{quote(calendar_id or "primary", safe="")}/events/{quote(str(event_id), safe="")}', json=body)

	def calendar_create_meeting(self, summary: str, start: str, end: str,
	                            calendar_id: str = 'primary', description: str = '') -> dict:
		"""Create a Calendar event with a Google Meet conference attached."""
		if not str(summary or '').strip() or not str(start or '').strip() or not str(end or '').strip():
			return {'status': 'error', 'error': 'summary, start and end (ISO datetimes) are required'}
		import time as _time
		import uuid as _uuid

		body: dict[str, Any] = {
			'summary': summary,
			'start': {'dateTime': start},
			'end': {'dateTime': end},
			'conferenceData': {
				'createRequest': {
					'requestId': f'thuon-{int(_time.time())}-{_uuid.uuid4().hex[:8]}',
					'conferenceSolutionKey': {'type': 'hangoutMeet'},
				},
			},
		}
		if description:
			body['description'] = description
		out = self._request('POST', f'{self.CAL_BASE}/calendars/{quote(calendar_id or "primary", safe="")}/events',
		                    params={'conferenceDataVersion': '1'}, json=body)
		if out.get('status') == 'success':
			out['meet_link'] = (out.get('conferenceData') or {}).get('entryPoints', [{}])[0].get('uri', '') if (out.get('conferenceData') or {}).get('entryPoints') else out.get('hangoutLink', '')
		return out

	def calendar_list_meetings(self, time_min: str = '', time_max: str = '', max_results: int = 50) -> dict:
		"""List upcoming events that carry a Meet link (hangoutLink/conferenceData)."""
		out = self.calendar_list_events(time_min=time_min, time_max=time_max, max_results=max_results)
		if out.get('status') != 'success':
			return out
		meetings = []
		for ev in out.get('items') or []:
			link = ev.get('hangoutLink') or ''
			if not link and ev.get('conferenceData'):
				eps = (ev.get('conferenceData') or {}).get('entryPoints') or []
				link = eps[0].get('uri', '') if eps else ''
			if link:
				meetings.append({**ev, 'meet_link': link})
		return {'status': 'success', 'meetings': meetings, 'count': len(meetings)}

	def calendar_delete_event(self, event_id: str, calendar_id: str = 'primary') -> dict:
		if not str(event_id or '').strip():
			return {'status': 'error', 'error': 'event_id is required'}
		out = self._request('DELETE', f'{self.CAL_BASE}/calendars/{quote(calendar_id or "primary", safe="")}/events/{quote(str(event_id), safe="")}')
		if out.get('status') == 'success':
			return {'status': 'success', 'deleted': event_id}
		return out


def microsoft_token_path():
	from core.bundle import writable_data_dir

	return writable_data_dir() / 'microsoft_refresh_token.txt'


def microsoft_refresh_token() -> str:
	env = _env('THUON_MS_REFRESH_TOKEN')
	if env:
		return env
	try:
		return microsoft_token_path().read_text(encoding='utf-8').strip()
	except Exception:
		return ''


def microsoft_tenant() -> str:
	return _env('THUON_MS_TENANT_ID') or 'common'


def microsoft_client_configured() -> bool:
	return bool(_env('THUON_MS_CLIENT_ID') and _env('THUON_MS_CLIENT_SECRET'))


MS_SCOPES = (
	'offline_access User.Read Mail.ReadWrite Calendars.ReadWrite Team.ReadBasic.All OnlineMeetings.ReadWrite'
)


def microsoft_authorization_url(redirect_uri: str, state: str) -> str:
	from urllib.parse import urlencode

	tenant = microsoft_tenant()
	return f'https://login.microsoftonline.com/{tenant}/oauth2/v2.0/authorize?' + urlencode({
		'client_id': _env('THUON_MS_CLIENT_ID'),
		'redirect_uri': redirect_uri,
		'response_type': 'code',
		'scope': MS_SCOPES,
		'state': state,
	})


def microsoft_exchange_code(code: str, redirect_uri: str, session=None) -> dict:
	"""Exchange an auth code; persist the refresh token (0600). Returns token payload."""
	sess = session or _session()
	tenant = microsoft_tenant()
	resp = sess.post(f'https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token', data={
		'code': code,
		'client_id': _env('THUON_MS_CLIENT_ID'),
		'client_secret': _env('THUON_MS_CLIENT_SECRET'),
		'redirect_uri': redirect_uri,
		'grant_type': 'authorization_code',
		'scope': MS_SCOPES,
	}, timeout=20)
	if resp.status_code != 200:
		raise ConnectorError(f'Microsoft code exchange failed ({resp.status_code}): {resp.text[:200]}')
	data = resp.json()
	refresh = str(data.get('refresh_token') or '')
	if refresh:
		path = microsoft_token_path()
		path.parent.mkdir(parents=True, exist_ok=True)
		tmp = path.with_suffix('.tmp')
		tmp.write_text(refresh, encoding='utf-8')
		tmp.chmod(0o600)
		tmp.replace(path)
		path.chmod(0o600)
	return data


class MicrosoftGraph:
	"""Outlook mail/calendar + Teams directory via Microsoft Graph (2-way)."""

	BASE = 'https://graph.microsoft.com/v1.0'

	def __init__(self, session: requests.Session | None = None):
		self.session = session or _session()
		self._token: str | None = None
		self._expires_at = 0.0

	def configured(self) -> bool:
		if _env('THUON_MS_ACCESS_TOKEN'):
			return True
		return bool(_env('THUON_MS_CLIENT_ID') and _env('THUON_MS_CLIENT_SECRET')
		            and (_env('THUON_MS_TENANT_ID') or microsoft_refresh_token()))

	def status(self) -> dict:
		return {'configured': self.configured(),
		        'oauth_connected': bool(microsoft_refresh_token()),
		        'oauth_setup_ready': microsoft_client_configured(),
		        'login_path': '/api/connectors/microsoft/login',
		        'env': ['THUON_MS_CLIENT_ID', 'THUON_MS_CLIENT_SECRET', 'THUON_MS_TENANT_ID (or Connect Microsoft)']}

	def access_token(self) -> str:
		# A pre-minted user access token (THUON_MS_ACCESS_TOKEN) wins when set.
		preset = _env('THUON_MS_ACCESS_TOKEN')
		if preset:
			return preset
		if self._token and time.time() < self._expires_at - 60:
			return self._token
		tenant = microsoft_tenant()
		refresh = microsoft_refresh_token()
		if refresh:
			# Delegated user flow (Connect Microsoft): refresh -> user access token (/me works).
			resp = self.session.post(
				f'https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token',
				data={'client_id': _env('THUON_MS_CLIENT_ID'), 'client_secret': _env('THUON_MS_CLIENT_SECRET'),
				      'refresh_token': refresh, 'grant_type': 'refresh_token', 'scope': MS_SCOPES},
				timeout=20)
		else:
			# App-only fallback: directory reads work; /me/* will 403 honestly.
			resp = self.session.post(
				f'https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token',
				data={'client_id': _env('THUON_MS_CLIENT_ID'), 'client_secret': _env('THUON_MS_CLIENT_SECRET'),
				      'grant_type': 'client_credentials', 'scope': 'https://graph.microsoft.com/.default'},
				timeout=20)
		if resp.status_code != 200:
			raise ConnectorError(f'Microsoft token exchange failed ({resp.status_code}): {resp.text[:200]}')
		data = resp.json()
		self._token = str(data.get('access_token') or '')
		self._expires_at = time.time() + int(data.get('expires_in') or 3600)
		return self._token

	def _guard(self) -> str | None:
		if self.configured() or _env('THUON_MS_ACCESS_TOKEN'):
			return None
		return ('Microsoft Graph not configured. Set THUON_MS_CLIENT_ID, THUON_MS_CLIENT_SECRET '
		        'and THUON_MS_TENANT_ID (or THUON_MS_ACCESS_TOKEN) in the server environment.')

	def _request(self, method: str, path: str, params: dict | None = None, json_body: Any = None) -> dict:
		guard = self._guard()
		if guard:
			return {'status': 'error', 'error': guard}
		try:
			headers = {'Authorization': f'Bearer {self.access_token()}'}
			resp = self.session.request(method, f'{self.BASE}{path}', params=params, json=json_body,
			                            headers=headers, timeout=30)
		except ConnectorError as exc:
			return {'status': 'error', 'error': str(exc)}
		except Exception as exc:
			return {'status': 'error', 'error': f'request failed: {exc}'}
		if resp.status_code == 429:
			return {'status': 'error', 'error': f'throttled (429): {resp.text[:200]}',
			        'retry_after': resp.headers.get('Retry-After', '')}
		if resp.status_code >= 400:
			return {'status': 'error', 'error': f'{method} {path} -> {resp.status_code}: {resp.text[:300]}'}
		try:
			body = resp.json()
		except Exception:
			body = {}
		return {'status': 'success', **(body if isinstance(body, dict) else {'result': body})}

	# ── Mail (me/* works with user tokens; app-only needs ids — honest errors surface) ──
	def mail_list(self, folder: str = 'inbox', top: int = 20, query: str = '') -> dict:
		params: dict[str, Any] = {'$top': max(1, min(int(top or 20), 100)),
		                          '$select': 'id,subject,from,receivedDateTime,isRead,bodyPreview'}
		if query:
			params['$search'] = f'"{query}"'
		return self._request('GET', f'/me/mailFolders/{quote(folder or "inbox", safe="")}/messages', params=params)

	def mail_get(self, message_id: str) -> dict:
		if not str(message_id or '').strip():
			return {'status': 'error', 'error': 'message_id is required'}
		return self._request('GET', f'/me/messages/{quote(str(message_id), safe="")}',
		                     params={'$select': 'id,subject,from,toRecipients,body,receivedDateTime'})

	def mail_send(self, to: str, subject: str, body: str = '') -> dict:
		if not str(to or '').strip() or not str(subject or '').strip():
			return {'status': 'error', 'error': 'to and subject are required'}
		payload = {'message': {'subject': subject,
		                       'body': {'contentType': 'Text', 'content': body or ''},
		                       'toRecipients': [{'emailAddress': {'address': to}}]},
		           'saveToSentItems': True}
		return self._request('POST', '/me/sendMail', json_body=payload)

	def mail_mark_read(self, message_id: str, is_read: bool = True) -> dict:
		if not str(message_id or '').strip():
			return {'status': 'error', 'error': 'message_id is required'}
		return self._request('PATCH', f'/me/messages/{quote(str(message_id), safe="")}',
		                     json_body={'isRead': bool(is_read)})

	# ── Calendar ──
	def calendar_list_events(self, top: int = 50, start: str = '', end: str = '') -> dict:
		params: dict[str, Any] = {'$top': max(1, min(int(top or 50), 250)),
		                          '$select': 'id,subject,start,end,location,isOnlineMeeting'}
		if start and end:
			params['startDateTime'] = start
			params['endDateTime'] = end
			return self._request('GET', '/me/calendarview', params=params)
		return self._request('GET', '/me/events', params=params)

	def calendar_create_event(self, subject: str, start: str, end: str, body: str = '') -> dict:
		if not str(subject or '').strip() or not str(start or '').strip() or not str(end or '').strip():
			return {'status': 'error', 'error': 'subject, start and end (ISO datetimes) are required'}
		payload = {'subject': subject,
		           'start': {'dateTime': start, 'timeZone': 'UTC'},
		           'end': {'dateTime': end, 'timeZone': 'UTC'}}
		if body:
			payload['body'] = {'contentType': 'Text', 'content': body}
		return self._request('POST', '/me/events', json_body=payload)

	def calendar_delete_event(self, event_id: str) -> dict:
		if not str(event_id or '').strip():
			return {'status': 'error', 'error': 'event_id is required'}
		out = self._request('DELETE', f'/me/events/{quote(str(event_id), safe="")}')
		if out.get('status') == 'success':
			return {'status': 'success', 'deleted': event_id}
		return out

	# ── Teams meetings ──
	def online_meeting_create(self, subject: str, start: str, end: str, attendees: str = '') -> dict:
		if not str(subject or '').strip() or not str(start or '').strip() or not str(end or '').strip():
			return {'status': 'error', 'error': 'subject, start and end (ISO datetimes) are required'}
		payload: dict[str, Any] = {
			'subject': subject,
			'startDateTime': start,
			'endDateTime': end,
		}
		people = [a.strip() for a in str(attendees or '').split(',') if a.strip()]
		if people:
			payload['attendees'] = [{'emailAddress': {'address': a}} for a in people]
		return self._request('POST', '/me/onlineMeetings', json_body=payload)

	def online_meetings_list(self, top: int = 25) -> dict:
		return self._request('GET', '/me/onlineMeetings', params={'$top': max(1, min(int(top or 25), 100))})

	# ── Teams directory (read) ──
	def teams_list(self, top: int = 50) -> dict:
		return self._request('GET', '/teams', params={'$top': max(1, min(int(top or 50), 250))})


class SlackApi:
	"""Slack read connector (bot token). Outbound remains the webhook tool."""

	BASE = 'https://slack.com/api'

	def __init__(self, session: requests.Session | None = None):
		self.session = session or _session()

	def configured(self) -> bool:
		return bool(_env('THUON_SLACK_BOT_TOKEN'))

	def status(self) -> dict:
		return {'configured': self.configured(), 'env': ['THUON_SLACK_BOT_TOKEN']}

	def _call(self, method_name: str, params: dict | None = None) -> dict:
		if not self.configured():
			return {'status': 'error', 'error': 'Slack not configured. Set THUON_SLACK_BOT_TOKEN in the server environment.'}
		try:
			resp = self.session.get(f'{self.BASE}/{method_name}', params=params or {},
			                        headers={'Authorization': f"Bearer {_env('THUON_SLACK_BOT_TOKEN')}"}, timeout=30)
		except Exception as exc:
			return {'status': 'error', 'error': f'request failed: {exc}'}
		if resp.status_code == 429:
			return {'status': 'error', 'error': f'rate limited (429): {resp.text[:200]}',
			        'retry_after': resp.headers.get('Retry-After', '')}
		try:
			body = resp.json()
		except Exception:
			return {'status': 'error', 'error': f'{method_name} -> {resp.status_code}: non-JSON response'}
		if not body.get('ok'):
			return {'status': 'error', 'error': f"Slack {method_name}: {body.get('error') or resp.status_code}"}
		return {'status': 'success', 'result': body}

	def channels_list(self, types: str = 'public_channel,private_channel', limit: int = 100) -> dict:
		out = self._call('conversations.list', {'types': types, 'limit': max(1, min(int(limit or 100), 1000))})
		if out['status'] != 'success':
			return out
		return {'status': 'success', 'channels': [
			{'id': c.get('id'), 'name': c.get('name'), 'is_private': c.get('is_private'),
			 'num_members': c.get('num_members')} for c in (out['result'].get('channels') or [])]}

	def channel_history(self, channel_id: str, limit: int = 20) -> dict:
		if not str(channel_id or '').strip():
			return {'status': 'error', 'error': 'channel_id is required'}
		out = self._call('conversations.history', {'channel': channel_id, 'limit': max(1, min(int(limit or 20), 200))})
		if out['status'] != 'success':
			return out
		return {'status': 'success', 'messages': [
			{'user': m.get('user'), 'text': (m.get('text') or '')[:500], 'ts': m.get('ts')}
			for m in (out['result'].get('messages') or [])]}


class ZoomClient:
	"""Zoom meetings/recordings via server-to-server OAuth (account credentials).

	Env: THUON_ZOOM_ACCOUNT_ID, THUON_ZOOM_CLIENT_ID, THUON_ZOOM_CLIENT_SECRET
	(or a pre-minted THUON_ZOOM_ACCESS_TOKEN, which wins when set).
	"""

	BASE = 'https://api.zoom.us/v2'

	def __init__(self, session: requests.Session | None = None):
		self.session = session or _session()
		self._token: str | None = None
		self._expires_at = 0.0

	def configured(self) -> bool:
		return bool(_env('THUON_ZOOM_ACCESS_TOKEN')
		            or (_env('THUON_ZOOM_ACCOUNT_ID') and _env('THUON_ZOOM_CLIENT_ID')
		                and _env('THUON_ZOOM_CLIENT_SECRET')))

	def status(self) -> dict:
		return {'configured': self.configured(),
		        'env': ['THUON_ZOOM_ACCOUNT_ID', 'THUON_ZOOM_CLIENT_ID', 'THUON_ZOOM_CLIENT_SECRET',
		                'or THUON_ZOOM_ACCESS_TOKEN']}

	def access_token(self) -> str:
		preset = _env('THUON_ZOOM_ACCESS_TOKEN')
		if preset:
			return preset
		if self._token and time.time() < self._expires_at - 60:
			return self._token
		import base64 as _b64

		basic = _b64.b64encode(f"{_env('THUON_ZOOM_CLIENT_ID')}:{_env('THUON_ZOOM_CLIENT_SECRET')}".encode()).decode()
		resp = self.session.post(
			'https://zoom.us/oauth/token',
			data={'grant_type': 'account_credentials', 'account_id': _env('THUON_ZOOM_ACCOUNT_ID')},
			headers={'Authorization': f'Basic {basic}'}, timeout=20)
		if resp.status_code != 200:
			raise ConnectorError(f'Zoom token exchange failed ({resp.status_code}): {resp.text[:200]}')
		data = resp.json()
		self._token = str(data.get('access_token') or '')
		self._expires_at = time.time() + int(data.get('expires_in') or 3600)
		return self._token

	def _guard(self) -> str | None:
		if self.configured():
			return None
		return ('Zoom not configured. Set THUON_ZOOM_ACCOUNT_ID, THUON_ZOOM_CLIENT_ID and '
		        'THUON_ZOOM_CLIENT_SECRET (Zoom Marketplace server-to-server OAuth app), '
		        'or THUON_ZOOM_ACCESS_TOKEN.')

	def _request(self, method: str, path: str, params: dict | None = None, json_body: Any = None) -> dict:
		guard = self._guard()
		if guard:
			return {'status': 'error', 'error': guard}
		try:
			resp = self.session.request(method, f'{self.BASE}{path}', params=params, json=json_body,
			                            headers={'Authorization': f'Bearer {self.access_token()}'}, timeout=30)
		except ConnectorError as exc:
			return {'status': 'error', 'error': str(exc)}
		except Exception as exc:
			return {'status': 'error', 'error': f'request failed: {exc}'}
		if resp.status_code == 429:
			return {'status': 'error', 'error': f'rate limited (429): {resp.text[:200]}',
			        'retry_after': resp.headers.get('Retry-After', '')}
		if resp.status_code >= 400:
			return {'status': 'error', 'error': f'{method} {path} -> {resp.status_code}: {resp.text[:300]}'}
		try:
			body = resp.json()
		except Exception:
			body = {}
		if resp.status_code == 204:
			return {'status': 'success', 'deleted': True}
		return {'status': 'success', **(body if isinstance(body, dict) else {'result': body})}

	def list_meetings(self, user_id: str = 'me', type: str = 'scheduled', page_size: int = 30) -> dict:
		return self._request('GET', f'/users/{quote(user_id or "me", safe="")}/meetings',
		                     params={'type': type, 'page_size': max(1, min(int(page_size or 30), 300))})

	def create_meeting(self, topic: str, start_time: str = '', duration_min: int = 60,
	                   user_id: str = 'me', agenda: str = '') -> dict:
		if not str(topic or '').strip():
			return {'status': 'error', 'error': 'topic is required'}
		body: dict[str, Any] = {'topic': topic, 'type': 2 if start_time else 1,
		                        'duration': max(1, min(int(duration_min or 60), 1440))}
		if start_time:
			body['start_time'] = start_time
		if agenda:
			body['agenda'] = agenda
		return self._request('POST', f'/users/{quote(user_id or "me", safe="")}/meetings', json_body=body)

	def get_meeting(self, meeting_id: str) -> dict:
		if not str(meeting_id or '').strip():
			return {'status': 'error', 'error': 'meeting_id is required'}
		return self._request('GET', f'/meetings/{quote(str(meeting_id), safe="")}')

	def delete_meeting(self, meeting_id: str) -> dict:
		if not str(meeting_id or '').strip():
			return {'status': 'error', 'error': 'meeting_id is required'}
		out = self._request('DELETE', f'/meetings/{quote(str(meeting_id), safe="")}')
		if out.get('status') == 'success':
			return {'status': 'success', 'deleted': meeting_id}
		return out

	def list_recordings(self, from_date: str = '', to_date: str = '', user_id: str = 'me') -> dict:
		params: dict[str, Any] = {'page_size': 100}
		if from_date: params['from'] = from_date
		if to_date: params['to'] = to_date
		return self._request('GET', f'/users/{quote(user_id or "me", safe="")}/recordings', params=params)


# ── Catalog merge: capabilities are the executable truth; the JSON file is
# tap/substrate metadata only. Status always comes from live checks. ──

CAP_TO_CONNECTOR_IDS = {
	'google_workspace': ['gmail', 'google-calendar', 'google-meet'],
	'microsoft_graph': ['microsoft-graph-mail', 'microsoft-graph-calendar', 'microsoft-teams', 'microsoft-teams-meetings'],
	'slack_api': ['slack-api'],
	'zoom_meetings': ['zoom-meetings'],
	'singer_tap': ['singer-taps-runner'],
	'whatsapp': ['whatsapp'],
	'google_chat': ['google-chat'],
	'imessage': ['imessage'],
	'discord_bot': ['discord'],
	'telegram_notify': ['telegram'],
}


# Credential fields the /connectors Configure dialog edits per capability.
# (name, required, hint) — values are never sent back to the browser,
# only their source ('env' | 'stored' | '').
CAPABILITY_CONFIG_FIELDS: dict[str, list[tuple[str, bool, str]]] = {
	'google_workspace': [
		('THUON_GOOGLE_CLIENT_ID', True, 'OAuth client ID — Google Cloud Console → APIs & Services → Credentials (Web application)'),
		('THUON_GOOGLE_CLIENT_SECRET', True, 'OAuth client secret from the same console entry'),
		('THUON_GOOGLE_REFRESH_TOKEN', False, 'Optional preset refresh token — normally minted by the one-click Connect Google'),
	],
	'microsoft_graph': [
		('THUON_MS_CLIENT_ID', True, 'Application (client) ID — Azure portal → App registrations'),
		('THUON_MS_CLIENT_SECRET', True, 'Client secret value from Certificates & secrets'),
		('THUON_MS_TENANT_ID', False, 'Directory (tenant) ID, or "common" — defaults to common'),
		('THUON_MS_REFRESH_TOKEN', False, 'Optional preset refresh token — normally minted by Connect Microsoft'),
		('THUON_MS_ACCESS_TOKEN', False, 'Optional preset access token (wins over the OAuth flow when set)'),
	],
	'slack_api': [
		('THUON_SLACK_BOT_TOKEN', True, 'Bot user OAuth token (xoxb-…) — Slack app → OAuth & Permissions'),
	],
	'zoom_meetings': [
		('THUON_ZOOM_ACCOUNT_ID', False, 'Zoom Marketplace → server-to-server OAuth app → Account ID (needed with client id/secret)'),
		('THUON_ZOOM_CLIENT_ID', False, 'Client ID of the same app'),
		('THUON_ZOOM_CLIENT_SECRET', False, 'Client secret of the same app'),
		('THUON_ZOOM_ACCESS_TOKEN', False, 'Optional preset access token — alternative to the three app credentials'),
	],
	'singer_tap': [],
	'whatsapp': [
		('THUON_WHATSAPP_TOKEN', True, 'Permanent token from Meta app -> WhatsApp -> API Setup (system user token recommended)'),
		('THUON_WHATSAPP_PHONE_ID', True, 'Sender phone number ID from the same setup page'),
		('THUON_WHATSAPP_VERIFY_TOKEN', False, 'Any string you choose; echoed by Meta during webhook setup'),
		('THUON_WHATSAPP_APP_SECRET', False, 'Meta app secret — required to accept inbound webhook events (HMAC)'),
	],
	'google_chat': [
		('THUON_GOOGLE_CHAT_WEBHOOK_URL', True, 'Space settings -> Apps & integrations -> Webhooks -> Add webhook'),
	],
	'discord_bot': [
		('THUON_DISCORD_BOT_TOKEN', True, 'Bot token from the Discord developer portal (invite the bot to the server first)'),
	]
}

_ENV_TOKEN_RE = __import__('re').compile(r'THUON_[A-Z0-9_]+')


# Deep links that take the operator straight to the console page where
# each credential is minted — the "where do I get this?" friction is
# half of connector setup. (Redirect URIs are rendered by the UI from
# the live origin; OAuth scopes are pre-set in our authorization URLs.)
HELP_LINKS_BY_CAP: dict[str, list[tuple[str, str]]] = {
	'google_workspace': [
		('Create OAuth credentials (Google Cloud Console)', 'https://console.cloud.google.com/apis/credentials'),
		('Enable the Gmail API', 'https://console.cloud.google.com/apis/library/gmail.googleapis.com'),
		('Enable the Google Calendar API', 'https://console.cloud.google.com/apis/library/calendar-json.googleapis.com'),
		('Set up the OAuth consent screen', 'https://console.cloud.google.com/apis/credentials/consent'),
	],
	'microsoft_graph': [
		('Register an app (Azure portal)', 'https://portal.azure.com/#blade/Microsoft_AAD_RegisteredApps/RegisteredAppsList'),
		('Microsoft Graph permissions reference', 'https://learn.microsoft.com/en-us/graph/permissions-reference'),
	],
	'slack_api': [
		('Create a Slack app', 'https://api.slack.com/apps/new'),
		('Slack app console (OAuth & Permissions → bot token)', 'https://api.slack.com/apps'),
	],
	'zoom_meetings': [
		('Zoom Marketplace — build a server-to-server OAuth app', 'https://marketplace.zoom.us/'),
	],
	'singer_tap': [
		('Meltano Hub — browse Singer taps', 'https://hub.meltano.com/'),
	],
	'whatsapp': [('Meta WhatsApp Cloud API docs', 'https://developers.facebook.com/docs/whatsapp/cloud-api')],
	'google_chat': [('Google Chat webhooks', 'https://developers.google.com/workspace/chat/how-tos/webhooks')],
	'discord_bot': [('Discord bot API', 'https://discord.com/developers/docs/intro')],
	'telegram_notify': [('Telegram Bot API', 'https://core.telegram.org/bots/api')]
}

_TAP_NAME_RE = __import__('re').compile(r'tap-[a-z0-9][a-z0-9-]*')


def _install_hint_for(entry: dict) -> str:
	m = _TAP_NAME_RE.search(str(entry.get('tap') or ''))
	return f'pip install {m.group(0)}' if m else ''


def _help_links_for(entry: dict, cap: str | None) -> list[dict]:
	links: list[dict] = [{'label': label, 'url': url} for label, url in HELP_LINKS_BY_CAP.get(cap or '', [])]
	m = _TAP_NAME_RE.search(str(entry.get('tap') or ''))
	if cap is None and m:
		links.append({'label': f'{m.group(0)} on Meltano Hub',
		              'url': f'https://hub.meltano.com/extractors/{m.group(0)}'})
	return links


def _parsed_env_tokens(entry: dict) -> list[str]:
	seen: list[str] = []
	for raw in entry.get('auth_env') or []:
		for token in _ENV_TOKEN_RE.findall(str(raw)):
			if token not in seen:
				seen.append(token)
	return seen


def _config_fields_for(entry: dict, cap: str | None) -> list[dict]:
	if cap and cap in CAPABILITY_CONFIG_FIELDS:
		defs = CAPABILITY_CONFIG_FIELDS[cap]
	else:
		defs = [(name, True, '') for name in _parsed_env_tokens(entry)]
	return [{'name': name, 'required': bool(required), 'hint': hint,
	         'source': credential_source(name)} for name, required, hint in defs]


def build_connector_catalog(json_entries: list[dict], cap_statuses: dict[str, dict]) -> list[dict]:
	"""Merge catalog metadata with live capability status.

	cap_statuses: capability name -> {'configured': bool} (from each cap's status()).
	Capability-backed entries get status='available' + configured flag;
	tap-only entries keep their catalogued status. Singer runner pseudo-entry
	is appended when singer_tap is registered.
	"""
	by_cap: dict[str, str] = {}
	for cap, ids in CAP_TO_CONNECTOR_IDS.items():
		for cid in ids:
			by_cap[cid] = cap
	out: list[dict] = []
	for entry in json_entries:
		if not isinstance(entry, dict):
			continue
		merged = dict(entry)
		cap = by_cap.get(str(entry.get('id') or ''))
		merged['config_fields'] = _config_fields_for(entry, cap)
		merged['help_links'] = _help_links_for(entry, cap)
		merged['install_hint'] = _install_hint_for(entry)
		if cap:
			merged['capability'] = cap
			merged['thuon_status'] = 'available'
			merged['configured'] = bool((cap_statuses.get(cap) or {}).get('configured'))
		else:
			# Tap-only/catalog entries: configured means its credential
			# fields are all present (env or GUI-stored). The tap binary
			# itself must still be installed to run a sync.
			names = [f['name'] for f in merged['config_fields']]
			merged['configured'] = bool(names) and all(credential_source(n) for n in names)
		out.append(merged)
	if 'singer_tap' in cap_statuses and not any(e.get('id') == 'singer-taps-runner' for e in out):
		out.append({
			'id': 'singer-taps-runner', 'name': 'Singer taps (any installed tap)',
			'category': 'integration', 'substrate': 'singer-tap', 'tap': '(any tap-* executable)',
			'streams': ['per-tap catalog'], 'auth_env': ['per-tap config (env-assembled)'],
			'quota': 'Per-tap/vendor limits.', 'maturity': 'substrate', 'thuon_status': 'available',
			'capability': 'singer_tap', 'configured': True, 'config_fields': [],
			'help_links': [{'label': label, 'url': url} for label, url in HELP_LINKS_BY_CAP['singer_tap']],
			'install_hint': '',
			'notes': 'Runs any installed Singer tap via the singer_tap capability: discover catalogs, sync records+state to JSONL artifacts.',
		})
	return out
