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


def _api(method: str, payload: dict, timeout: float = 30) -> dict:
    token = bot_token()
    if not token:
        return {'status': 'error', 'error': 'Telegram not configured (set THUON_TELEGRAM_BOT_TOKEN)'}
    try:
        resp = requests.post(f'https://api.telegram.org/bot{token}/{method}', json=payload, timeout=timeout)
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


def _d(value) -> dict:
    return value if isinstance(value, dict) else {}


def decide_callback(cq: dict) -> tuple[int, dict]:
    """Shared Approve/Reject decision logic for webhook and polling.

    Enforces the env allow-lists (chat, user, approver label), decides
    the approval, answers/edits the Telegram message. Returns
    (http_status, payload) so the webhook route can forward verbatim.
    Origin authentication differs by transport: webhook = shared
    secret header (enforced by the route); polling = updates arrive
    over Telegram's TLS to our bot token.
    """
    from core.approvals import get_approval_store

    cq = _d(cq)
    if not cq.get('data'):
        return 200, {'ok': True, 'ignored': True}
    parts = str(cq.get('data') or '').split(':')
    if len(parts) != 3 or parts[0] != 'appr' or parts[2] not in ('approve', 'reject'):
        return 200, {'ok': True, 'ignored': True}
    message = _d(cq.get('message'))
    chat_id = str(_d(message.get('chat')).get('id') or '')
    user_id = str(_d(cq.get('from')).get('id') or '')
    allowed_chat = str(os.environ.get('THUON_TELEGRAM_CHAT_ID') or '').strip()
    if allowed_chat and chat_id != allowed_chat:
        return 403, {'ok': False, 'error': 'chat not allow-listed'}
    allowed_user = str(os.environ.get('THUON_TELEGRAM_USER_ID') or '').strip()
    if allowed_user and user_id != allowed_user:
        return 403, {'ok': False, 'error': 'user not allow-listed'}
    store = get_approval_store()
    row = store.get(parts[1])
    if row is None:
        return 200, {'ok': True, 'ignored': True, 'error': 'unknown approval'}
    expected_approver = str(os.environ.get('THUON_TELEGRAM_APPROVER') or '').strip()
    if expected_approver and row.get('approver') and str(row.get('approver')) != expected_approver:
        return 403, {'ok': False, 'error': 'not the intended approver'}
    approve = parts[2] == 'approve'
    decided = store.decide(parts[1], approve)
    answer_callback(str(cq.get('id') or ''), 'Approved ✓' if approve else 'Rejected')
    if decided and message.get('message_id'):
        orig = str(message.get('text') or '')
        edit_message(chat_id or allowed_chat, message.get('message_id'),
                     orig + ('\n\n✅ Approved' if approve else '\n\n❌ Rejected'))
    return 200, {'ok': True, 'decided': decided, 'approval_id': parts[1]}


def get_updates(offset: int = 0, timeout_s: int = 30) -> dict:
    return _api('getUpdates',
                {'offset': int(offset or 0), 'timeout': int(timeout_s or 30),
                 'allowed_updates': ['callback_query']},
                timeout=float(timeout_s or 30) + 15)


def poll_once(offset: int = 0, timeout_s: int = 30) -> tuple[int, list[dict]]:
    """One getUpdates long-poll batch; decides any approval callbacks.
    Returns (new_offset, per-update results)."""
    resp = get_updates(offset=offset, timeout_s=timeout_s)
    if resp.get('status') != 'success':
        return int(offset or 0), [resp]
    results: list[dict] = []
    new_offset = int(offset or 0)
    for update in resp.get('result') or []:
        if not isinstance(update, dict):
            continue
        uid = update.get('update_id')
        if isinstance(uid, int):
            new_offset = uid + 1
        cq = update.get('callback_query')
        if isinstance(cq, dict):
            _status, payload = decide_callback(cq)
            results.append(payload)
    return new_offset, results


_polling_started = False


def polling_wanted() -> bool:
    """Polling is opt-in (THUON_TELEGRAM_POLLING=1) and requires a bot
    token plus at least one allow-list, so an exposed bot username can
    never become an open approval oracle."""
    if str(os.environ.get('THUON_TELEGRAM_POLLING') or '').strip() not in ('1', 'true', 'yes'):
        return False
    if not configured():
        return False
    return bool(default_chat_id() or str(os.environ.get('THUON_TELEGRAM_USER_ID') or '').strip())


def start_polling() -> bool:
    """Start the daemon getUpdates loop once (idempotent)."""
    global _polling_started
    if _polling_started or not polling_wanted():
        return False
    _polling_started = True

    def _loop() -> None:
        import threading as _threading
        import time as _time

        offset = 0
        while True:
            try:
                offset, results = poll_once(offset=offset, timeout_s=30)
                if results and results[0].get('status') == 'error':
                    _time.sleep(5)
            except Exception:
                _time.sleep(5)
            _threading.Event().wait(0.1)

    import threading

    threading.Thread(target=_loop, daemon=True, name='telegram-polling').start()
    return True


def handle_notification(notification) -> None:
    """Notification-bus subscriber: approval requests become Telegram
    messages with Approve/Reject buttons (principle 5: system-originated
    notifications reach channels via the bus, not direct calls)."""
    if getattr(notification, 'event', '') != 'approval_requested':
        return
    data = getattr(notification, 'data', {}) or {}
    approval_id = str(data.get('approval_id') or '')
    if not approval_id or not configured() or not default_chat_id():
        return
    try:
        result = send_message(
            f"Approval needed: {notification.title}\n{approval_id}",
            reply_markup=approval_keyboard(approval_id))
        if result.get('status') != 'success':
            import logging

            logging.getLogger('thuon.telegram').warning(
                'Telegram approval notify failed for %s: %s', approval_id, result.get('error'))
    except Exception as exc:
        import logging

        logging.getLogger('thuon.telegram').warning('Telegram approval notify raised: %s', exc)
