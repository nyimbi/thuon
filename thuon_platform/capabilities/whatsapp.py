# capabilities/whatsapp.py
"""WhatsApp connector (Meta Cloud API, official surface only).

Env: THUON_WHATSAPP_TOKEN (permanent/system-user token),
THUON_WHATSAPP_PHONE_ID (sender phone number id from the Meta app).
Inbound webhook: GET verify + POST events at /api/whatsapp/webhook,
HMAC-verified when THUON_WHATSAPP_APP_SECRET is set (fail-closed 503
when unset, like the Telegram webhook).
"""

import hashlib
import hmac
import os

import requests

from core.capability_support import require_text

_API = 'https://graph.facebook.com/v21.0'


def _token() -> str:
	return str(os.environ.get('THUON_WHATSAPP_TOKEN') or '').strip()


def _phone_id() -> str:
	return str(os.environ.get('THUON_WHATSAPP_PHONE_ID') or '').strip()


def configured() -> bool:
	return bool(_token() and _phone_id())


def verify_signature(raw_body: bytes, signature_header: str) -> bool:
	secret = str(os.environ.get('THUON_WHATSAPP_APP_SECRET') or '').strip()
	if not secret:
		return False
	expected = 'sha256=' + hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
	return hmac.compare_digest(str(signature_header or ''), expected)


def send_text(to: str = '', message: str = '') -> dict:
	require_text(to=to, message=message)
	token, phone_id = _token(), _phone_id()
	if not (token and phone_id):
		return {'status': 'error', 'error': 'WhatsApp not configured (set THUON_WHATSAPP_TOKEN + THUON_WHATSAPP_PHONE_ID)'}
	payload = {'messaging_product': 'whatsapp', 'to': str(to).lstrip('+'), 'type': 'text',
			   'text': {'body': str(message)[:4096]}}
	try:
		resp = requests.post(f'{_API}/{phone_id}/messages', json=payload, timeout=30,
							 headers={'Authorization': f'Bearer {token}'})
	except Exception as exc:
		return {'status': 'error', 'error': f'WhatsApp API call failed ({type(exc).__name__}): {str(exc).replace(token, "***")[:300]}'}
	try:
		data = resp.json()
	except Exception:
		data = {}
	if resp.status_code not in (200, 201):
		return {'status': 'error', 'error': f'WhatsApp API failed ({resp.status_code}): {str(data)[:300]}'}
	return {'status': 'success', 'result': data}


class WhatsAppCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def send_text(self, to: str = '', message: str = '') -> dict:
		return send_text(str(to or ''), str(message or ''))

	def status(self) -> dict:
		return {'status': 'success', 'configured': configured(),
				'has_token': bool(_token()), 'has_phone_id': bool(_phone_id())}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'whatsapp': {'description': 'WhatsApp messaging via the official Meta Cloud API: send text messages to phone '
	                'numbers (THUON_WHATSAPP_TOKEN, THUON_WHATSAPP_PHONE_ID). Inbound events arrive at '
	                '/api/whatsapp/webhook (HMAC-verified, fail-closed without '
	                'THUON_WHATSAPP_APP_SECRET).',
	 'method': 'send_text',
	 'params': [{'name': 'to',
	             'type': 'str',
	             'required': True,
	             'default': '',
	             'description': 'Recipient phone number (E.164, + optional)'},
	            {'name': 'message',
	             'type': 'str',
	             'required': True,
	             'default': '',
	             'description': 'Message text (max 4096 chars)'}],
	 'deps': [],
	 'module': 'capabilities.whatsapp',
	 'class': 'WhatsAppCap',
	 'connector': {'substrate': 'vendor-api', 'apps': ['whatsapp']},
	 'category': 'data',
	 'builder': True,
	 'effects': 'irreversible'},
}
