#!/usr/bin/env python3
"""Thuon menubar/tray companion (macOS/Windows/Linux).

Modes:
  --check     Probe the local Thuon server (/health + pending approvals)
              and print a one-line status. No tray dependencies.
  (default)   System tray icon via pystray (optional dependency):
              Open Thuon, pending-approvals count, server health, Quit.
              Without pystray it prints an install hint and exits 1.

Env: THUON_BASE_URL (default http://127.0.0.1:5111), THUON_AUTH_TOKEN.
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request


def _base() -> str:
    return str(os.environ.get('THUON_BASE_URL') or 'http://127.0.0.1:5111').rstrip('/')


def _get(path: str, timeout: float = 5) -> dict:
    headers = {}
    token = str(os.environ.get('THUON_AUTH_TOKEN') or '')
    if token:
        headers['X-API-Token'] = token
    req = urllib.request.Request(_base() + path, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode('utf-8', 'replace') or '{}')


def check() -> dict:
    try:
        health = _get('/health')
    except Exception as exc:
        return {'server': 'unreachable', 'error': str(exc)[:200]}
    pending = None
    try:
        approvals = _get('/api/approvals')
        pending = len(approvals.get('pending') or [])
    except Exception:
        pending = None
    return {'server': 'up', 'capabilities': health.get('capabilities_registered'),
            'pending_approvals': pending}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Thuon tray companion')
    parser.add_argument('--check', action='store_true', help='probe the server once and print status')
    args = parser.parse_args(argv)

    if args.check:
        print(json.dumps(check()))
        return 0

    try:
        import pystray
        from PIL import Image, ImageDraw
    except ImportError:
        print('pystray/Pillow not installed — run: uv add pystray pillow', file=sys.stderr)
        print(json.dumps(check()))
        return 1

    import webbrowser

    def _label(_icon, _item):  # title refreshed on menu open by pystray
        state = check()
        pending = state.get('pending_approvals')
        return f"Thuon — {state.get('server')}" + (f" · {pending} approvals" if pending is not None else '')

    image = Image.new('RGB', (64, 64), color=(30, 30, 46))
    draw = ImageDraw.Draw(image)
    draw.ellipse((18, 18, 46, 46), fill=(126, 200, 227))

    menu = pystray.Menu(
        pystray.MenuItem('Open Thuon', lambda: webbrowser.open(_base() + '/')),
        pystray.MenuItem(lambda _i: _label(_i, None), None),
        pystray.MenuItem('Open approvals', lambda: webbrowser.open(_base() + '/approvals')),
        pystray.MenuItem('Quit', lambda icon, _item: icon.stop()),
    )
    pystray.Icon('thuon', image, 'Thuon', menu).run()
    return 0


if __name__ == '__main__':
    sys.exit(main())
