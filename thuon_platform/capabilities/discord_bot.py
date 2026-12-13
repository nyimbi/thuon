# capabilities/discord_bot.py
"""Discord connector (bot API): post messages to channels.

Env: THUON_DISCORD_BOT_TOKEN.
"""

import os

import requests

from core.capability_support import require_text

_API = 'https://discord.com/api/v10'


def _token() -> str:
	return str(os.environ.get('THUON_DISCORD_BOT_TOKEN') or '').strip()


def send(channel_id: str = '', message: str = '') -> dict:
	require_text(channel_id=channel_id, message=message)
	token = _token()
	if not token:
		return {'status': 'error', 'error': 'Discord not configured (set THUON_DISCORD_BOT_TOKEN)'}
	try:
		resp = requests.post(f'{_API}/channels/{str(channel_id).strip()}/messages',
							 json={'content': str(message)[:2000]}, timeout=30,
							 headers={'Authorization': f'Bot {token}'})
	except Exception as exc:
		return {'status': 'error', 'error': f'Discord API call failed ({type(exc).__name__}): {str(exc).replace(token, "***")[:300]}'}
	try:
		data = resp.json()
	except Exception:
		data = {}
	if resp.status_code >= 400:
		return {'status': 'error', 'error': f'Discord API failed ({resp.status_code}): {str(data)[:300]}'}
	return {'status': 'success', 'result': data}


class DiscordBotCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def send(self, channel_id: str = '', message: str = '') -> dict:
		return send(str(channel_id or ''), str(message or ''))

	def status(self) -> dict:
		return {'status': 'success', 'configured': bool(_token())}
