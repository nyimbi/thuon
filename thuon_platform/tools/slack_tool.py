import re
from typing import Any

import requests

from core.capability_support import require_text
from core.settings_manager import get_settings


class SlackTool:

	def send_message(
		self,
		channel: str,
		message: str,
		webhook_url: str = '',
		username: str = 'Thuon',
		icon_emoji: str = ':robot_face:',
	) -> dict[str, Any]:
		require_text(channel=channel, message=message)
		warnings: list[str] = []
		if not channel.startswith(('#', '@')):
			warnings.append(f'channel {channel!r} does not start with # or @')

		try:
			settings = get_settings()
			webhook = webhook_url or settings.get_setting('tools.slack.webhook_url', '')
			if not webhook:
				return {
					'status': 'error',
					'error': 'Slack webhook not configured. Set tools.slack.webhook_url in config.yaml or pass webhook_url param',
				}
			if not re.match(r'^https?://', webhook):
				return {'status': 'error', 'error': 'webhook_url must be an http(s) URL'}

			payload: dict[str, Any] = {
				'channel': channel,
				'username': username,
				'text': message,
				'icon_emoji': icon_emoji,
			}
			r = requests.post(webhook, json=payload, timeout=10)

			if r.status_code == 200 and r.text.strip() == 'ok':
				return {
					'status': 'success',
					'channel': channel,
					'message': message[:200],
					'webhook_used': True,
					'warnings': warnings,
				}

			return {
				'status': 'error',
				'error': f'Slack API returned {r.status_code}: {r.text[:300]}',
			}
		except Exception as e:
			return {'status': 'error', 'error': str(e)}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'slack_tool': {'description': 'Send a message to a Slack channel via an incoming webhook URL.',
	 'method': 'send_message',
	 'params': [{'name': 'channel',
	             'type': 'str',
	             'required': True,
	             'description': 'Slack channel to post to (e.g. #general)'},
	            {'name': 'message',
	             'type': 'str',
	             'required': True,
	             'description': 'Message text to send'},
	            {'name': 'webhook_url',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Incoming webhook URL; overrides tools.slack.webhook_url from config'},
	            {'name': 'username',
	             'type': 'str',
	             'required': False,
	             'default': 'Thuon',
	             'description': 'Display name for the bot message'},
	            {'name': 'icon_emoji',
	             'type': 'str',
	             'required': False,
	             'default': ':robot_face:',
	             'description': 'Emoji icon for the bot message'}],
	 'deps': [],
	 'module': 'tools.slack_tool',
	 'class': 'SlackTool',
	 'category': 'data',
	 'builder': False,
	 'effects': 'irreversible'},
}
