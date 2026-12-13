# capabilities/telegram_notify.py
"""Telegram notification capability (approval buttons + plain notify)."""

from core.capability_support import clamp, require_text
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
		text = str(message or f'Approval needed\n{approval_id}')
		return send_message(text, chat_id=str(chat_id or ''),
							reply_markup=approval_keyboard(str(approval_id)))

	def status(self) -> dict:
		from core.telegram import bot_token, configured, default_chat_id

		return {'status': 'success', 'configured': configured(),
				'chat_id_set': bool(default_chat_id()), 'has_bot_token': bool(bot_token())}
