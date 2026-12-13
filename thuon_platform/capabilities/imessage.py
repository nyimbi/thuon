# capabilities/imessage.py
"""iMessage connector (macOS only, native surfaces).

Send via the Messages app (AppleScript); read recent messages from the
local chat.db (read-only; needs Full Disk Access for the host process).
Off macOS every method returns a structured unsupported error — there is
no supported iMessage surface on Windows/Linux and none is faked here.
"""

import platform
import sqlite3
import subprocess
from pathlib import Path

from core.capability_support import clamp, require_text


def _supported() -> bool:
	return platform.system() == 'Darwin'


def _unsupported() -> dict:
	return {'status': 'error',
			'error': f'iMessage integration requires macOS (this host is {platform.system()})'}


def _osa_str(value: str) -> str:
	return '"' + str(value).replace('\\', '\\\\').replace('"', '\\"') + '"'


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


def recent(limit: int = 10) -> dict:
	if not _supported():
		return _unsupported()
	db = Path.home() / 'Library' / 'Messages' / 'chat.db'
	if not db.exists():
		return {'status': 'error', 'error': f'Messages database not found: {db}'}
	try:
		conn = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
		try:
			rows = conn.execute(
				'SELECT m.text, m.date, m.is_from_me, h.id FROM message m '
				'LEFT JOIN handle h ON m.handle_id = h.rowid '
				'WHERE m.text IS NOT NULL ORDER BY m.date DESC LIMIT ?',
				(int(clamp(limit, 1, 100, default=10)),)).fetchall()
		finally:
			conn.close()
	except sqlite3.Error as exc:
		return {'status': 'error',
				'error': f'Cannot read Messages database (grant Full Disk Access): {str(exc)[:200]}'}
	messages = [{'text': r[0], 'date_ns': r[1], 'from_me': bool(r[2]), 'handle': r[3]} for r in rows]
	return {'status': 'success', 'messages': messages, 'count': len(messages)}


class IMessageCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def send(self, to: str = '', message: str = '') -> dict:
		return send(str(to or ''), str(message or ''))

	def recent(self, limit: int = 10) -> dict:
		return recent(limit)

	def status(self) -> dict:
		return {'status': 'success', 'supported': _supported(), 'configured': _supported(),
				'platform': platform.system()}
