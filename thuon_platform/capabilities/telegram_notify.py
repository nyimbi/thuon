# capabilities/telegram_notify.py
"""Telegram notification capability (approval buttons + plain notify)."""

from core.capability_support import require_text
from core.telegram import approval_keyboard, send_message


class TelegramNotifyCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def notify(self, message: str = '', chat_id: str = '') -> dict:
		require_text(message=message)
		return send_message(str(message), chat_id=str(chat_id or ''))

	def approval(self, approval_id: str = '', message: str = '', chat_id: str = '') -> dict:
		require_text(approval_id=approval_id)
		# Separation of duties: only render buttons for a real, still-
		# pending approval, and only to the configured chat (a caller-
		# chosen chat_id outside the allow-list is refused).
		from core.approvals import get_approval_store
		from core.telegram import default_chat_id

		row = get_approval_store().get(str(approval_id))
		if not row or row.get('status') != 'pending':
			return {'status': 'error', 'error': f'approval not pending: {approval_id}'}
		allowed = default_chat_id()
		target = str(chat_id or allowed or '')
		if allowed and target != allowed:
			return {'status': 'error', 'error': 'chat_id is not the configured Telegram chat'}
		try:
			keyboard = approval_keyboard(str(approval_id))
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}
		text = str(message or f'Approval needed\n{approval_id}')
		return send_message(text, chat_id=target, reply_markup=keyboard)

	def status(self) -> dict:
		from core.telegram import bot_token, configured, default_chat_id

		return {'status': 'success', 'configured': configured(),
				'chat_id_set': bool(default_chat_id()), 'has_bot_token': bool(bot_token())}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'telegram_notify': {'description': 'Telegram bot notifications: send messages and approval requests with '
	                'Approve/Reject inline buttons (decisions land via /api/telegram/webhook). Env: '
	                'THUON_TELEGRAM_BOT_TOKEN, THUON_TELEGRAM_CHAT_ID.',
	 'method': 'notify',
	 'params': [{'name': 'message',
	             'type': 'str',
	             'required': True,
	             'default': '',
	             'description': 'Message text'},
	            {'name': 'chat_id',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Target chat id (defaults to THUON_TELEGRAM_CHAT_ID)'}],
	 'deps': [],
	 'module': 'capabilities.telegram_notify',
	 'class': 'TelegramNotifyCap',
	 'category': 'data',
	 'builder': True,
	 'effects': 'irreversible'},
}
