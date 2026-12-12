# interfaces/mobile_app.py
"""
Phone-sized Thuon shell.

Serves the same Flask UI as the desktop app in a narrow pywebview window, so
the responsive layout can be used and demoed without a phone. This is not a
native mobile app: it is the desktop shell sized like one, on its own port so
it can run alongside the menu-bar app.

Usage:
  uv run python main.py mobile
"""

from __future__ import annotations

import sys
import threading
import time
import urllib.request

_PORT = 5098
_URL = f'http://localhost:{_PORT}'
_WIN_W = 390
_WIN_H = 844


def _wait_for_server(timeout: float = 20.0) -> bool:
	deadline = time.monotonic() + timeout
	while time.monotonic() < deadline:
		try:
			urllib.request.urlopen(f'{_URL}/health', timeout=1)
			return True
		except Exception:
			time.sleep(0.25)
	return False


def _start_flask() -> None:
	from interfaces.web_app import run_app
	run_app(port=_PORT, debug=False)


def mobile_window_config() -> dict:
	"""pywebview window kwargs for the phone-sized shell (pure and testable)."""
	return {
		'title':            'Thuon Mobile',
		'url':              _URL,
		'width':            _WIN_W,
		'height':           _WIN_H,
		'min_size':         (320, 480),
		'resizable':        True,
		'background_color': '#0d0d0d',  # match the dark theme; avoids a white flash
	}


def run_mobile_app() -> None:
	try:
		import webview
	except ImportError:
		print('pywebview not installed.  Run: uv add pywebview')
		raise SystemExit(1)

	threading.Thread(target=_start_flask, daemon=True, name='thuon-flask').start()

	print('Waiting for Thuon server…', flush=True)
	if not _wait_for_server():
		print(f'ERROR: Thuon server did not respond on port {_PORT}')
		raise SystemExit(1)
	print(f'Mobile UI ready at {_URL}', flush=True)

	cfg = mobile_window_config()
	webview.create_window(cfg.pop('title'), cfg.pop('url'), **cfg)
	webview.start(debug=False)


if __name__ == '__main__':
	run_mobile_app()
