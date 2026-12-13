#!/usr/bin/env python3
"""SwiftBar menubar plugin for Thuon (macOS). Refreshes every 30s.

Shows pending-approval count in the menubar; dropdown links to the
dashboard, approvals, and inbox. Reads THUON_BASE_URL / THUON_AUTH_TOKEN
from the environment SwiftBar inherits.
"""

import json
import os
import urllib.request


def _get(path: str) -> dict:
    base = str(os.environ.get('THUON_BASE_URL') or 'http://127.0.0.1:5111').rstrip('/')
    headers = {}
    token = str(os.environ.get('THUON_AUTH_TOKEN') or '')
    if token:
        headers['X-API-Token'] = token
    req = urllib.request.Request(base + path, headers=headers)
    with urllib.request.urlopen(req, timeout=5) as resp:
        return json.loads(resp.read().decode('utf-8', 'replace') or '{}')


def main() -> None:
    base = str(os.environ.get('THUON_BASE_URL') or 'http://127.0.0.1:5111').rstrip('/')
    try:
        pending = len(_get('/api/approvals').get('pending') or [])
        title = f'Thuon ● {pending}' if pending else 'Thuon ●'
    except Exception:
        title = 'Thuon ○'
    print(title)
    print('---')
    print(f'Open Thuon | href={base}/')
    print(f'Approvals | href={base}/approvals')
    print(f'Inbox | href={base}/inbox')
    print('---')
    print('Refresh | refresh=true')


if __name__ == '__main__':
    main()
