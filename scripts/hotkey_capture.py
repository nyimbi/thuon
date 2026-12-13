#!/usr/bin/env python3
"""Hotkey quick-capture into Thuon (clip endpoint).

Modes:
  --once            Read text from stdin (one capture), POST it, print result JSON.
  --listen          Global hotkey (default Cmd+Shift+K, THUON_HOTKEY to change
                    pynput syntax, e.g. '<cmd>+<shift>+k'). On press, an
                    osascript dialog asks for text (macOS), then POSTs.
                    Requires `uv add pynput` for listen mode.

Env: THUON_BASE_URL (default http://127.0.0.1:5111), THUON_AUTH_TOKEN
(sent as X-API-Token when set).
"""

import argparse
import json
import os
import subprocess
import sys
import urllib.request


def post_clip(text: str, title: str = 'Quick capture', url: str = '') -> dict:
    base = str(os.environ.get('THUON_BASE_URL') or 'http://127.0.0.1:5111').rstrip('/')
    headers = {'Content-Type': 'application/json'}
    token = str(os.environ.get('THUON_AUTH_TOKEN') or '')
    if token:
        headers['X-API-Token'] = token
    req = urllib.request.Request(
        base + '/api/clip',
        data=json.dumps({'url': url, 'title': title, 'text': text}).encode(),
        headers=headers, method='POST')
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode('utf-8', 'replace') or '{}')


def _prompt_macos() -> str:
    script = 'display dialog "Quick capture:" default answer ""'
    proc = subprocess.run(['osascript', '-e', script], capture_output=True, text=True, timeout=300)
    out = proc.stdout or ''
    for line in out.splitlines():
        if line.startswith('text returned:'):
            return line.split(':', 1)[1].strip()
    return ''


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Thuon hotkey quick-capture')
    parser.add_argument('--once', action='store_true', help='read one capture from stdin and POST it')
    parser.add_argument('--listen', action='store_true', help='listen for the global hotkey (needs pynput)')
    parser.add_argument('--text', default='', help='capture text directly (with --once)')
    args = parser.parse_args(argv)

    if args.once:
        text = args.text or sys.stdin.read()
        text = text.strip()
        if not text:
            print(json.dumps({'status': 'error', 'error': 'empty capture text'}))
            return 1
        try:
            result = post_clip(text)
        except Exception as exc:
            print(json.dumps({'status': 'error', 'error': f'clip POST failed: {exc}'}))
            return 1
        print(json.dumps(result))
        return 0 if result.get('status') == 'success' or 'chunks_added' in result else 1

    if args.listen:
        try:
            from pynput import keyboard
        except ImportError:
            print('pynput not installed — run: uv add pynput', file=sys.stderr)
            return 1
        combo = str(os.environ.get('THUON_HOTKEY') or '<cmd>+<shift>+k')
        print(f'listening for {combo} — Ctrl-C to stop', flush=True)

        def _on_activate():
            try:
                text = _prompt_macos()
                if text:
                    print(post_clip(text), flush=True)
            except Exception as exc:  # keep the listener alive on capture errors
                print(f'capture failed: {exc}', flush=True)

        hotkey = keyboard.HotKey.from_string(combo, _on_activate)
        with keyboard.Listener(on_press=lambda k: hotkey.press(keyboard.KeyCode.from_char(k.char) if hasattr(k, 'char') and k.char else k),
                               on_release=lambda k: hotkey.release(keyboard.KeyCode.from_char(k.char) if hasattr(k, 'char') and k.char else k)) as listener:
            listener.join()
        return 0

    parser.print_help()
    return 2


if __name__ == '__main__':
    sys.exit(main())
