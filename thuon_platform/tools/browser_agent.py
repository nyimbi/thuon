import base64
from typing import Any
from urllib.parse import urlparse

from core.capability_support import clamp
from core.settings_manager import get_settings

_ALLOWED_ACTIONS = {
	'click': ('selector',),
	'fill': ('selector', 'value'),
	'wait': (),
	'scroll': (),
	'press': ('key',),
}


def _validate_url(url: str) -> str:
	url = str(url or '').strip()
	parsed = urlparse(url)
	if parsed.scheme not in ('http', 'https') or not parsed.netloc:
		raise ValueError('url must be an absolute http(s) URL')
	return url


def _validate_actions(actions) -> list[dict]:
	"""Reject an invalid script before a browser is launched."""
	if not isinstance(actions, list):
		raise ValueError('actions must be a list')
	if len(actions) > 20:
		raise ValueError('at most 20 actions per navigation')
	out: list[dict] = []
	for i, action in enumerate(actions):
		if not isinstance(action, dict):
			raise ValueError(f'action {i} must be an object')
		atype = str(action.get('type') or '')
		if atype not in _ALLOWED_ACTIONS:
			raise ValueError(
				f'action {i}: unknown type {atype!r} (allowed: {sorted(_ALLOWED_ACTIONS)})'
			)
		for key in _ALLOWED_ACTIONS[atype]:
			if not str(action.get(key) or '').strip():
				raise ValueError(f'action {i} ({atype}) requires {key!r}')
		out.append(dict(action))
	return out


class BrowserAgent:

	def navigate(self, url: str, actions: list = [], screenshot: bool = False, timeout: int = 30) -> dict[str, Any]:
		try:
			url = _validate_url(url)
			validated_actions = _validate_actions(actions)
			timeout = int(clamp(timeout, 1, 120, default=30))
		except ValueError as exc:
			return {'status': 'error', 'error': str(exc)}

		try:
			try:
				from playwright.sync_api import sync_playwright
			except ImportError:
				return {'status': 'error', 'error': 'playwright not installed. Run: uv add playwright && playwright install chromium'}

			settings = get_settings()
			headless = settings.get_setting('tools.browser.headless', True)

			with sync_playwright() as pw:
				browser = pw.chromium.launch(headless=headless)
				page = browser.new_page()
				page.goto(url, timeout=timeout * 1000)

				for action in validated_actions:
					atype = action.get('type')
					if atype == 'click':
						page.click(action['selector'])
					elif atype == 'fill':
						page.fill(action['selector'], action['value'])
					elif atype == 'wait':
						page.wait_for_timeout(action.get('ms', 1000))
					elif atype == 'scroll':
						page.mouse.wheel(0, action.get('delta', 500))
					elif atype == 'press':
						page.press(action.get('selector', 'body'), action['key'])

				title = page.title()
				text = page.inner_text('body')[:5000]

				b64 = None
				if screenshot:
					b64 = base64.b64encode(page.screenshot(type='png')).decode()

				final_url = page.url
				browser.close()

			return {
				'status': 'success',
				'url': final_url,
				'title': title,
				'text': text,
				'screenshot_base64': b64,
				'actions_performed': len(validated_actions),
			}

		except Exception as e:
			return {'status': 'error', 'error': str(e)}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'browser_agent': {'description': 'Headless Chromium browser agent — navigate to a URL, perform actions (click, '
	                'fill, scroll, press, wait), extract page title and body text, optionally capture '
	                'a base64-encoded PNG screenshot.',
	 'method': 'navigate',
	 'params': [{'name': 'url', 'type': 'str', 'required': True, 'description': 'URL to navigate to'},
	            {'name': 'actions',
	             'type': 'list',
	             'required': False,
	             'default': [],
	             'description': 'Ordered list of action dicts; each has "type" '
	                            '(click/fill/wait/scroll/press) plus type-specific keys'},
	            {'name': 'screenshot',
	             'type': 'bool',
	             'required': False,
	             'default': False,
	             'description': 'If True, capture a PNG screenshot and return it as base64'},
	            {'name': 'timeout',
	             'type': 'int',
	             'required': False,
	             'default': 30,
	             'description': 'Page load timeout in seconds'}],
	 'deps': [],
	 'module': 'tools.browser_agent',
	 'class': 'BrowserAgent',
	 'category': 'dev',
	 'builder': False,
	 'effects': 'irreversible'},
}
