# core/telegram.py
"""Telegram bot client (P2 channel adopted from PersonalOS concepts).

Env: THUON_TELEGRAM_BOT_TOKEN (required), THUON_TELEGRAM_CHAT_ID
(default destination + callback allow-list), THUON_TELEGRAM_WEBHOOK_SECRET
(required for the webhook route: the endpoint fails closed with 503 when
unset), THUON_TELEGRAM_USER_ID (optional per-user callback allow-list),
THUON_TELEGRAM_APPROVER (optional expected approver label).
Unconfigured calls return structured errors, never raise. The bot token
is redacted from every error string (exceptions embed the request URL).
"""

import os

import requests


def bot_token() -> str:
    return str(os.environ.get('THUON_TELEGRAM_BOT_TOKEN') or '').strip()


def default_chat_id() -> str:
    return str(os.environ.get('THUON_TELEGRAM_CHAT_ID') or '').strip()


def configured() -> bool:
    return bool(bot_token())


def _api(method: str, payload: dict) -> dict:
    token = bot_token()
    if not token:
        return {'status': 'error', 'error': 'Telegram not configured (set THUON_TELEGRAM_BOT_TOKEN)'}
    try:
        resp = requests.post(f'https://api.telegram.org/bot{token}/{method}', json=payload, timeout=30)
    except Exception as exc:
        redacted = str(exc).replace(token, '***')
        return {'status': 'error', 'error': f'Telegram API call failed ({type(exc).__name__}): {redacted[:300]}'}
    try:
        data = resp.json()
    except Exception:
        data = {}
    if resp.status_code != 200 or not data.get('ok'):
        return {'status': 'error', 'error': f'Telegram API {method} failed ({resp.status_code}): {str(data)[:300]}'}
    return {'status': 'success', 'result': data.get('result')}


def send_message(text: str, chat_id: str = '', reply_markup: dict | None = None) -> dict:
    target = str(chat_id or default_chat_id() or '').strip()
    if not str(text or '').strip():
        return {'status': 'error', 'error': 'message text is required'}
    if not target:
        return {'status': 'error', 'error': 'no Telegram chat_id (pass chat_id or set THUON_TELEGRAM_CHAT_ID)'}
    payload: dict = {'chat_id': target, 'text': str(text)[:4096]}
    if reply_markup:
        payload['reply_markup'] = reply_markup
    return _api('sendMessage', payload)


def answer_callback(callback_query_id: str, text: str = '') -> dict:
    return _api('answerCallbackQuery', {'callback_query_id': str(callback_query_id), 'text': str(text or '')[:200]})


def edit_message(chat_id: str, message_id, text: str) -> dict:
    return _api('editMessageText', {'chat_id': str(chat_id), 'message_id': message_id, 'text': str(text)[:4096]})


def approval_keyboard(approval_id: str) -> dict:
    aid = str(approval_id or '')
    # callback_data is capped at 64 bytes by Telegram and our webhook
    # parses exactly 'appr:<id>:approve|reject' — fail loudly at send
    # time instead of producing buttons that silently do nothing.
    if not aid or ':' in aid or len(f'appr:{aid}:approve'.encode()) > 64:
        raise ValueError(f'invalid approval_id for Telegram buttons: {aid!r}')
    return {'inline_keyboard': [[
        {'text': '✅ Approve', 'callback_data': f'appr:{approval_id}:approve'},
        {'text': '❌ Reject', 'callback_data': f'appr:{approval_id}:reject'},
    ]]}
