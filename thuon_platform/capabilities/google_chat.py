# capabilities/google_chat.py
"""Google Chat connector via incoming webhooks (official surface).

Env: THUON_GOOGLE_CHAT_WEBHOOK_URL — the space's incoming-webhook URL
(Google Chat space settings -> Apps & integrations -> Webhooks).
"""

import os
import urllib.parse

import requests

from core.capability_support import require_text


def _webhook_url() -> str:
	return str(os.environ.get('THUON_GOOGLE_CHAT_WEBHOOK_URL') or '').strip()


def send(message: str = '', thread_key: str = '') -> dict:
	require_text(message=message)
	url = _webhook_url()
	if not url:
		return {'status': 'error', 'error': 'Google Chat not configured (set THUON_GOOGLE_CHAT_WEBHOOK_URL)'}
	if thread_key:
		sep = '&' if '?' in url else '?'
		url = f'{url}{sep}threadKey={urllib.parse.quote(str(thread_key), safe="")}'
	try:
		resp = requests.post(url, json={'text': str(message)[:4000]}, timeout=30)
	except Exception as exc:
		return {'status': 'error', 'error': f'Google Chat webhook failed ({type(exc).__name__}): {str(exc)[:300]}'}
	if resp.status_code >= 400:
		return {'status': 'error', 'error': f'Google Chat webhook failed ({resp.status_code}): {resp.text[:300]}'}
	return {'status': 'success', 'http_status': resp.status_code}


class GoogleChatCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def send(self, message: str = '', thread_key: str = '') -> dict:
		return send(str(message or ''), str(thread_key or ''))

	def status(self) -> dict:
		return {'status': 'success', 'configured': bool(_webhook_url())}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'google_chat': {'description': 'Google Chat messaging via incoming webhooks: post text to a space '
	                '(THUON_GOOGLE_CHAT_WEBHOOK_URL), optionally threaded via thread_key.',
	 'method': 'send',
	 'params': [{'name': 'message',
	             'type': 'str',
	             'required': True,
	             'default': '',
	             'description': 'Message text'},
	            {'name': 'thread_key',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Optional thread key to post into an existing thread'}],
	 'deps': [],
	 'module': 'capabilities.google_chat',
	 'class': 'GoogleChatCap',
	 'connector': {'substrate': 'vendor-api', 'apps': ['google-chat']},
	 'category': 'data',
	 'builder': True,
	 'effects': 'irreversible'},
}
