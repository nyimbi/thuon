# core/notification_bus.py
"""
Thread-safe notification bus for Thuon events.
SSE consumers call `stream()` to receive a Server-Sent Events generator.
"""

from __future__ import annotations
import json
import queue
import threading
import time
from collections import deque
from typing import Generator

from core.settings_manager import get_settings


class Notification:
	__slots__ = ('event', 'title', 'body', 'url', 'ts', 'read', 'data')

	def __init__(self, event: str, title: str, body: str = '', url: str = '',
				 data: dict | None = None):
		self.event = event
		self.title = title
		self.body  = body
		self.url   = url
		self.ts    = time.time()
		self.read  = False
		self.data  = dict(data or {})

	def to_dict(self) -> dict:
		return {
			'event': self.event,
			'title': self.title,
			'body':  self.body,
			'url':   self.url,
			'ts':    self.ts,
			'read':  self.read,
			'data':  self.data,
		}

	def to_sse(self) -> str:
		return f"event: {self.event}\ndata: {json.dumps(self.to_dict())}\n\n"


URGENT_EVENTS = {'approval_requested', 'terminal_waiting', 'watch_alert'}


def parse_quiet_windows(raw) -> list[tuple[int, int]]:
	"""Parse settings quiet windows into (start_min, end_min) pairs.

	Accepts "HH:MM-HH:MM" strings, {"start", "end"} dicts, a JSON-encoded
	list of either form, or a single window. Malformed entries skipped."""
	import json as _json

	if isinstance(raw, str) and raw.strip().startswith(('[', '{')):
		try:
			raw = _json.loads(raw)
		except ValueError:
			raw = []
	out: list[tuple[int, int]] = []
	items = raw if isinstance(raw, (list, tuple)) else ([raw] if raw else [])
	for item in items:
		try:
			if isinstance(item, dict):
				start_s, end_s = str(item.get('start') or ''), str(item.get('end') or '')
			else:
				start_s, _, end_s = str(item).partition('-')
			sh, sm = (int(x) for x in start_s.strip().split(':'))
			eh, em = (int(x) for x in end_s.strip().split(':'))
			if 0 <= sh < 24 and 0 <= eh < 24 and 0 <= sm < 60 and 0 <= em < 60:
				out.append((sh * 60 + sm, eh * 60 + em))
		except (ValueError, AttributeError):
			continue
	return out


def in_quiet_window(windows: list[tuple[int, int]], now_min: int) -> bool:
	for start, end in windows:
		if start <= end and start <= now_min < end:
			return True
		if start > end and (now_min >= start or now_min < end):  # wraps midnight
			return True
	return False


class NotificationBus:
	def __init__(self, quiet_windows=None):
		settings = get_settings()
		retention = settings.get_setting('notifications.retention_count', 50)
		self._history: deque[Notification] = deque(maxlen=retention)
		self._subscribers: list[queue.Queue] = []
		self._handlers: list = []
		self._lock = threading.Lock()
		self._quiet_windows = (parse_quiet_windows(quiet_windows) if quiet_windows is not None
							   else parse_quiet_windows(
								   settings.get_setting('notifications.quiet_windows', [])))
		self._quiet_from_settings = quiet_windows is None

	def _current_quiet_windows(self) -> list[tuple[int, int]]:
		# Settings-sourced windows re-read per publish so config edits
		# take effect without restart (the singleton never rebuilds).
		if self._quiet_from_settings:
			try:
				return parse_quiet_windows(
					get_settings().get_setting('notifications.quiet_windows', []))
			except Exception:
				return self._quiet_windows
		return self._quiet_windows

	def subscribe_handler(self, fn) -> None:
		"""Register a delivery handler called (off-thread) per publish.
		Channels like Telegram subscribe here instead of being called
		directly by event producers (principle 5)."""
		with self._lock:
			if fn not in self._handlers:
				self._handlers.append(fn)

	def _dispatch_handlers(self, n: Notification) -> None:
		with self._lock:
			handlers = list(self._handlers)
		for fn in handlers:
			try:
				fn(n)
			except Exception:
				pass  # handlers are best-effort; history/SSE already recorded

	def publish(self, event: str, title: str, body: str = '', url: str = '',
				data: dict | None = None) -> None:
		n = Notification(event, title, body, url, data=data)
		now = time.monotonic()
		with self._lock:
			self._history.appendleft(n)
			dead = []
			for q in self._subscribers:
				try:
					q.put_nowait(n)
				except queue.Full:
					dead.append(q)
				else:
					# Evict stale subscribers whose GeneratorExit was swallowed (e.g. Gunicorn sync)
					if now - getattr(q, '_subscribed_at', now) > 600:
						dead.append(q)
			for q in dead:
				self._subscribers.remove(q)
		# Interrupt policy: during quiet windows, non-urgent events are
		# recorded (history/SSE) but handlers (e.g. Telegram) stay silent.
		from datetime import datetime as _dt

		_now = _dt.now()
		_quiet = in_quiet_window(self._current_quiet_windows(), _now.hour * 60 + _now.minute)
		if self._handlers and not (_quiet and event not in URGENT_EVENTS):
			threading.Thread(target=self._dispatch_handlers, args=(n,),
								daemon=True, name='notification-handlers').start()

	def history(self, limit: int = 20) -> list[dict]:
		return [n.to_dict() for n in list(self._history)[:limit]]

	def unread_count(self) -> int:
		return sum(1 for n in self._history if not n.read)

	def mark_all_read(self) -> None:
		for n in self._history:
			n.read = True

	def stream(self) -> Generator[str, None, None]:
		"""SSE generator — subscribe, yield events, clean up on disconnect."""
		q: queue.Queue = queue.Queue(maxsize=100)
		q._subscribed_at = time.monotonic()  # type: ignore[attr-defined]
		with self._lock:
			self._subscribers.append(q)
		try:
			# Backfill last 5 unread events on connect
			for n in reversed(list(self._history)[:5]):
				yield n.to_sse()
			yield "data: {\"type\": \"connected\"}\n\n"
			while True:
				try:
					n = q.get(timeout=25)
					yield n.to_sse()
				except queue.Empty:
					yield ": keepalive\n\n"
		finally:
			with self._lock:
				try:
					self._subscribers.remove(q)
				except ValueError:
					pass


# Module-level singleton
_bus: NotificationBus | None = None
_bus_lock = threading.Lock()


def get_notification_bus() -> NotificationBus:
	global _bus
	if _bus is None:
		with _bus_lock:
			if _bus is None:
				_bus = NotificationBus()
	return _bus
