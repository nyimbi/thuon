# tests/ci/test_mobile_app.py
"""Phone-sized mobile shell (no GUI is started)."""

import sys

import pytest

from interfaces import desktop_app, mobile_app


def test_window_is_phone_sized():
	cfg = mobile_app.mobile_window_config()
	assert cfg['width'] == 390
	assert cfg['height'] == 844
	assert cfg['width'] < cfg['height']
	assert cfg['min_size'][0] < cfg['width']
	assert cfg['url'] == 'http://localhost:5098'


def test_mobile_port_does_not_collide_with_desktop():
	assert mobile_app._PORT != desktop_app._PORT


def test_missing_pywebview_exits_cleanly(monkeypatch, capsys):
	# A None entry in sys.modules makes `import webview` raise ImportError.
	monkeypatch.setitem(sys.modules, 'webview', None)
	with pytest.raises(SystemExit) as exc:
		mobile_app.run_mobile_app()
	assert exc.value.code == 1
	assert 'pywebview not installed' in capsys.readouterr().out


def test_server_not_reachable_exits(monkeypatch):
	import webview  # noqa: F401  (installed in this environment)
	monkeypatch.setattr(mobile_app, '_wait_for_server', lambda timeout=20.0: False)
	monkeypatch.setattr(mobile_app, '_start_flask', lambda: None)
	with pytest.raises(SystemExit) as exc:
		mobile_app.run_mobile_app()
	assert exc.value.code == 1
