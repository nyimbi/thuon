# capabilities/browser_automation.py
"""Browser automation node (RPA-lite): drive a real Chromium page.

Executes a demo-capture-style action script (click/fill/press/scroll/
wait with selectors) against any URL and returns the final URL, title,
visible text, and the input journal. For recorded demos use the
demo_capture capability; this node is for acting on the web.
"""

import json

from core.capability_support import clamp, require_text


def _coerce_actions(value) -> list[dict]:
	if isinstance(value, list):
		return [a for a in value if isinstance(a, dict)]
	if isinstance(value, str) and value.strip():
		try:
			parsed = json.loads(value)
			return [a for a in parsed if isinstance(a, dict)] if isinstance(parsed, list) else []
		except Exception:
			return []
	return []


def _as_bool(value) -> bool:
	if isinstance(value, bool):
		return value
	return str(value or '').strip().lower() in ('true', '1', 'yes')


class BrowserAutomationCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def act(self, url: str = '', actions: str = '', headless=True, timeout_s: int = 60) -> dict:
		require_text(url=url)
		acts = _coerce_actions(actions)
		timeout_ms = int(clamp(timeout_s, 5, 600, default=60)) * 1000
		try:
			from playwright.sync_api import sync_playwright
		except Exception as exc:
			return {'status': 'error', 'error': f'playwright unavailable: {exc}'}
		from capabilities.demo_capture import _run_actions

		notes: list[str] = []
		final_url = str(url)
		title = ''
		text = ''
		try:
			with sync_playwright() as pw:
				browser = pw.chromium.launch(headless=_as_bool(headless))
				try:
					page = browser.new_page(viewport={'width': 1280, 'height': 800})
					page.set_default_timeout(timeout_ms)
					page.goto(str(url), timeout=timeout_ms, wait_until='load')
					if acts:
						notes = _run_actions(page, acts)
					final_url = page.url
					title = page.title()
					text = page.inner_text('body')[:2000] if page.query_selector('body') else ''
				finally:
					browser.close()
		except Exception as exc:
			return {'status': 'error', 'error': f'browser automation failed: {exc}'}
		return {
			'status': 'success', 'url': final_url, 'title': title,
			'text': text, 'actions_executed': len(acts), 'notes': notes,
			'journal': list(getattr(_run_actions, 'last_events', []) or []),
		}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'browser_automation': {'description': 'Browser RPA-lite node: drive Chromium through click/fill/press/scroll/wait '
	                'actions on any URL; returns final URL, title, visible text and the input journal.',
	 'method': 'act',
	 'params': [{'name': 'url',
	             'type': 'str',
	             'required': True,
	             'default': '',
	             'description': 'Target URL'},
	            {'name': 'actions',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'JSON list of actions [{type,selector,text,ms,key}]'},
	            {'name': 'headless',
	             'type': 'str',
	             'required': False,
	             'default': 'true',
	             'description': 'true|false'},
	            {'name': 'timeout_s',
	             'type': 'int',
	             'required': False,
	             'default': 60,
	             'description': 'Timeout seconds (5-600)'}],
	 'deps': [],
	 'module': 'capabilities.browser_automation',
	 'class': 'BrowserAutomationCap',
	 'category': 'dev',
	 'builder': True,
	 'effects': 'irreversible'},
}
