#!/usr/bin/env python3
"""Hotkey quick-capture into Thuon (clip endpoint).

Modes:
  --once            Read text from stdin (one capture), POST it, print result JSON.
  --listen          Global hotkey (default Cmd+Shift+K, THUON_HOTKEY to change
                    pynput syntax, e.g. '<cmd>+<shift>+k'). On press, an
                    osascript dialog asks for text (macOS), then POSTs.
                    Requires `uv add pynput` for listen mode.

Env: THUON_BASE_URL (default http://127.0.0.1:5111), THUON_CLIP_TOKEN
(scoped clip-only token, preferred) or THUON_AUTH_TOKEN — sent as
X-API-Token when set. Prefer the clip token: it cannot call anything
except POST /api/clip.
"""

import argparse
import json
import os
import subprocess
import sys
import threading
import urllib.error
import urllib.request


def post_clip(text: str, title: str = 'Quick capture', url: str = '') -> dict:
    base = str(os.environ.get('THUON_BASE_URL') or 'http://127.0.0.1:5111').rstrip('/')
    headers = {'Content-Type': 'application/json'}
    token = str(os.environ.get('THUON_CLIP_TOKEN') or os.environ.get('THUON_AUTH_TOKEN') or '')
    if token:
        headers['X-API-Token'] = token
    req = urllib.request.Request(
        base + '/api/clip',
        data=json.dumps({'url': url, 'title': title, 'text': text}).encode(),
        headers=headers, method='POST')
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode('utf-8', 'replace') or '{}')


def parse_dialog_output(out: str) -> str:
    """osascript prints 'text returned:<text>' and may append further
    AppleScript result lines; keep every following line (multiline text)
    instead of truncating at the first newline."""
    lines = (out or '').splitlines()
    for idx, line in enumerate(lines):
        if line.startswith('text returned:'):
            parts = [line.split(':', 1)[1].strip()] + lines[idx + 1:]
            return '\n'.join(parts).strip()
    return ''


def _prompt_macos() -> str:
    script = 'display dialog "Quick capture:" default answer ""'
    proc = subprocess.run(['osascript', '-e', script], capture_output=True, text=True, timeout=300)
    return parse_dialog_output(proc.stdout or '')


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
        except urllib.error.HTTPError as exc:
            body = exc.read().decode('utf-8', 'replace') if hasattr(exc, 'read') else ''
            print(json.dumps({'status': 'error', 'error': f'clip POST failed ({exc.code}): {body[:300]}'}))
            return 1
        except Exception as exc:
            print(json.dumps({'status': 'error', 'error': f'clip POST failed: {exc}'}))
            return 1
        print(json.dumps(result))
        return 0 if result.get('status') == 'success' or 'chunks_added' in result else 1

    if args.listen:
        try:
            from pynput import keyboard  # pyrefly: ignore[missing-source-for-stubs]
        except ImportError:
            print('pynput not installed — run: uv add pynput', file=sys.stderr)
            return 1
        combo = str(os.environ.get('THUON_HOTKEY') or '<cmd>+<shift>+k')
        print(f'listening for {combo} — Ctrl-C to stop', flush=True)

        def _capture_worker():
            try:
                text = _prompt_macos()
                if text:
                    print(post_clip(text), flush=True)
            except Exception as exc:  # keep the listener alive on capture errors
                print(f'capture failed: {exc}', flush=True)

        def _on_activate():
            # Runs on the pynput listener thread: the dialog can take
            # minutes, so capture on a worker thread or key events stall
            # and repeat presses queue behind it.
            threading.Thread(target=_capture_worker, daemon=True).start()

        # pynput's documented hotkey API is GlobalHotKeys with a combo
        # string (HotKey.from_string does not exist).
        with keyboard.GlobalHotKeys({combo: _on_activate}) as hotkeys:
            hotkeys.join()
        return 0

    parser.print_help()
    return 2


if __name__ == '__main__':
    sys.exit(main())
