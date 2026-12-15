# capabilities/imessage.py
"""iMessage connector (macOS only, native surfaces).

Send via the Messages app (AppleScript); query the local chat.db
read-only (needs Full Disk Access for the host process): text search,
handle/from-me/date filters, date/handle ordering with pagination,
per-contact conversation summaries, and store stats.
Off macOS every method returns a structured unsupported error — there is
no supported iMessage surface on Windows/Linux and none is faked here.
"""

import platform
import sqlite3
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from core.capability_support import clamp, require_text

_APPLE_EPOCH = datetime(2001, 1, 1, tzinfo=timezone.utc)

_ORDERS = {
	'date_desc': 'm.date DESC',
	'date_asc': 'm.date ASC',
	'handle': 'h.id ASC, m.date DESC',
	'handle_desc': 'h.id DESC, m.date DESC',
}


def _supported() -> bool:
	return platform.system() == 'Darwin'


def _db_path() -> Path:
	return Path.home() / 'Library' / 'Messages' / 'chat.db'


def _unsupported() -> dict:
	return {'status': 'error',
			'error': f'iMessage integration requires macOS (this host is {platform.system()})'}


def _osa_str(value: str) -> str:
	return '"' + str(value).replace('\\', '\\\\').replace('"', '\\"') + '"'


def _iso_from_apple(value) -> str:
	"""chat.db dates are nanoseconds since 2001-01-01 (older stores used
	seconds). Heuristic threshold separates the two epochs."""
	try:
		v = float(value or 0)
	except (TypeError, ValueError):
		return ''
	if v <= 0:
		return ''
	seconds = v / 1e9 if v > 1e12 else v
	try:
		return (_APPLE_EPOCH + timedelta(seconds=seconds)).isoformat()
	except (OverflowError, OSError, ValueError):
		return ''


def _apple_ns_from_iso(text: str) -> int | None:
	raw = str(text or '').strip()
	if not raw:
		return None
	try:
		dt = datetime.fromisoformat(raw.replace('Z', '+00:00'))
	except ValueError:
		return None
	if dt.tzinfo is None:
		dt = dt.replace(tzinfo=timezone.utc)
	return int((dt - _APPLE_EPOCH).total_seconds() * 1e9)


def send(to: str = '', message: str = '') -> dict:
	require_text(to=to, message=message)
	if not _supported():
		return _unsupported()
	script = ('tell application "Messages"\n'
			  f'    send {_osa_str(message)} to participant {_osa_str(to)}\n'
			  'end tell')
	try:
		proc = subprocess.run(['osascript', '-e', script], capture_output=True, text=True, timeout=60)
	except Exception as exc:
		return {'status': 'error', 'error': f'Messages send failed ({type(exc).__name__}): {str(exc)[:300]}'}
	if proc.returncode != 0:
		return {'status': 'error', 'error': f'Messages send failed: {(proc.stderr or proc.stdout or "")[:300]}'}
	return {'status': 'success', 'to': str(to)}


def _connect():
	db = _db_path()
	if not db.exists():
		return None, {'status': 'error', 'error': f'Messages database not found: {db}'}
	try:
		return sqlite3.connect(f'file:{db}?mode=ro', uri=True), None
	except sqlite3.Error as exc:
		return None, {'status': 'error',
					  'error': f'Cannot read Messages database (grant Full Disk Access): {str(exc)[:200]}'}


def query(query: str = '', handle: str = '', from_me: str = '', since: str = '',
		  order: str = 'date_desc', limit: int = 50, offset: int = 0) -> dict:
	"""Search/filter/sort/paginate messages.

	query: substring match on text (case-insensitive).
	handle: substring match on the other party's handle id.
	from_me: 'me' (sent by me), 'them' (received), '' (either).
	since: ISO date/datetime lower bound (naive treated as UTC).
	order: date_desc | date_asc | handle | handle_desc.
	"""
	if not _supported():
		return _unsupported()
	conn, err = _connect()
	if err:
		return err
	assert conn is not None  # _connect returns (conn, None) or (None, err)
	where: list[str] = ['m.text IS NOT NULL']
	params: list = []
	if str(query or '').strip():
		where.append('m.text LIKE ?')
		params.append(f'%{str(query).strip()}%')
	if str(handle or '').strip():
		where.append('h.id LIKE ?')
		params.append(f'%{str(handle).strip()}%')
	fm = str(from_me or '').strip().lower()
	if fm in ('me', 'mine', 'sent'):
		where.append('m.is_from_me = 1')
	elif fm in ('them', 'received', 'incoming'):
		where.append('m.is_from_me = 0')
	since_ns = _apple_ns_from_iso(str(since or ''))
	if since_ns is not None:
		where.append('m.date >= ?')
		params.append(since_ns)
	order_sql = _ORDERS.get(str(order or 'date_desc').strip().lower(), _ORDERS['date_desc'])
	lim = int(clamp(limit, 1, 500, default=50))
	off = max(0, int(offset or 0))
	sql = ('SELECT m.text, m.date, m.is_from_me, h.id FROM message m '
		   'LEFT JOIN handle h ON m.handle_id = h.rowid '
		   f"WHERE {' AND '.join(where)} ORDER BY {order_sql} LIMIT ? OFFSET ?")
	try:
		with conn:
			rows = conn.execute(sql, (*params, lim, off)).fetchall()
			total = conn.execute(
				'SELECT COUNT(*) FROM message m LEFT JOIN handle h ON m.handle_id = h.rowid '
				f"WHERE {' AND '.join(where)}", params).fetchone()[0]
	except sqlite3.Error as exc:
		return {'status': 'error',
				'error': f'Cannot read Messages database (grant Full Disk Access): {str(exc)[:200]}'}
	finally:
		conn.close()
	messages = [{'text': r[0], 'date': _iso_from_apple(r[1]), 'date_ns': r[1],
				 'from_me': bool(r[2]), 'handle': r[3]} for r in rows]
	return {'status': 'success', 'messages': messages, 'count': len(messages),
			'total': int(total), 'limit': lim, 'offset': off, 'order': order_sql}


def recent(limit: int = 10) -> dict:
	return query(limit=int(clamp(limit, 1, 500, default=10)), order='date_desc')


def conversations(limit: int = 20, offset: int = 0) -> dict:
	"""Arrange by contact: latest activity per handle, newest first."""
	if not _supported():
		return _unsupported()
	conn, err = _connect()
	if err:
		return err
	assert conn is not None  # _connect returns (conn, None) or (None, err)
	lim = int(clamp(limit, 1, 200, default=20))
	off = max(0, int(offset or 0))
	try:
		with conn:
			rows = conn.execute(
				'SELECT h.id, COUNT(m.rowid), MAX(m.date) FROM message m '
				'LEFT JOIN handle h ON m.handle_id = h.rowid '
				'WHERE m.text IS NOT NULL GROUP BY h.id ORDER BY MAX(m.date) DESC LIMIT ? OFFSET ?',
				(lim, off)).fetchall()
			out = []
			for handle, count, last_date in rows:
				last = conn.execute(
					'SELECT m.text, m.is_from_me FROM message m '
					'LEFT JOIN handle h ON m.handle_id = h.rowid '
					'WHERE m.text IS NOT NULL AND IFNULL(h.id, \'\') = IFNULL(?, \'\') '
					'ORDER BY m.date DESC LIMIT 1', (handle,)).fetchone()
				out.append({'handle': handle, 'message_count': int(count),
							'last_date': _iso_from_apple(last_date),
							'last_text': (last[0] if last else '')[:200],
							'last_from_me': bool(last[1]) if last else False})
	except sqlite3.Error as exc:
		return {'status': 'error',
				'error': f'Cannot read Messages database (grant Full Disk Access): {str(exc)[:200]}'}
	finally:
		conn.close()
	return {'status': 'success', 'conversations': out, 'count': len(out), 'limit': lim, 'offset': off}


def stats() -> dict:
	if not _supported():
		return _unsupported()
	conn, err = _connect()
	if err:
		return err
	assert conn is not None  # _connect returns (conn, None) or (None, err)
	try:
		with conn:
			total, from_me = conn.execute(
				'SELECT COUNT(*), COALESCE(SUM(m.is_from_me), 0) FROM message m WHERE m.text IS NOT NULL').fetchone()
			handles = conn.execute('SELECT COUNT(DISTINCT handle_id) FROM message WHERE text IS NOT NULL').fetchone()[0]
			lo, hi = conn.execute('SELECT MIN(date), MAX(date) FROM message WHERE text IS NOT NULL').fetchone()
	except sqlite3.Error as exc:
		return {'status': 'error',
				'error': f'Cannot read Messages database (grant Full Disk Access): {str(exc)[:200]}'}
	finally:
		conn.close()
	return {'status': 'success', 'total_messages': int(total), 'from_me': int(from_me or 0),
			'received': int(total) - int(from_me or 0), 'distinct_handles': int(handles or 0),
			'earliest': _iso_from_apple(lo), 'latest': _iso_from_apple(hi)}


class IMessageCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def send(self, to: str = '', message: str = '') -> dict:
		return send(str(to or ''), str(message or ''))

	def query(self, query: str = '', handle: str = '', from_me: str = '', since: str = '',
			  order: str = 'date_desc', limit: int = 50, offset: int = 0) -> dict:
		# NOTE: the parameter shadows the module-level query() here, hence globals().
		return globals()['query'](query=str(query or ''), handle=str(handle or ''), from_me=str(from_me or ''),
					 since=str(since or ''), order=str(order or 'date_desc'),
					 limit=int(limit or 50), offset=int(offset or 0))

	def recent(self, limit: int = 10) -> dict:
		return recent(limit)

	def conversations(self, limit: int = 20, offset: int = 0) -> dict:
		return conversations(limit=int(limit or 20), offset=int(offset or 0))

	def stats(self) -> dict:
		return stats()

	def status(self) -> dict:
		return {'status': 'success', 'supported': _supported(), 'configured': _supported(),
				'platform': platform.system()}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'imessage': {'description': 'iMessage on macOS only: send via the Messages app and read recent messages from '
	                'the local chat.db (read-only, Full Disk Access). Structured unsupported error on '
	                'other platforms.',
	 'method': 'send',
	 'params': [{'name': 'to',
	             'type': 'str',
	             'required': True,
	             'default': '',
	             'description': 'Recipient handle (phone number or email)'},
	            {'name': 'message',
	             'type': 'str',
	             'required': True,
	             'default': '',
	             'description': 'Message text'}],
	 'deps': [],
	 'module': 'capabilities.imessage',
	 'class': 'IMessageCap',
	 'connector': {'substrate': 'builtin', 'apps': ['imessage']},
	 'category': 'data',
	 'builder': True,
	 'effects': 'read'},
}
