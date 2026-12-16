# capabilities/browser_automation.py
"""Browser automation node (RPA-lite): drive a real Chromium page.

Executes a demo-capture-style action script (click/fill/press/scroll/
wait with selectors) against any URL and returns the final URL, title,
visible text, and the input journal. For recorded demos use the
demo_capture capability; this node is for acting on the web.
"""

import json
import os
import re

from core.capability_support import clamp, require_text

_PROFILE_RE = re.compile(r'^[a-z0-9][a-z0-9_-]{0,39}$')


def _profile_slug(profile: str) -> str | None:
	slug = str(profile or '').strip().lower()
	return slug if _PROFILE_RE.match(slug) else None


def _profiles_root():
	from core.bundle import writable_data_dir

	return writable_data_dir() / 'browser_profiles'


def _profile_dir(profile: str):
	slug = _profile_slug(profile)
	if slug is None:
		raise ValueError(
			'profile must match [a-z0-9][a-z0-9_-]{0,39}: ' + repr(profile))
	root = _profiles_root()
	target = root / slug
	target.mkdir(parents=True, exist_ok=True)
	try:
		os.chmod(target, 0o700)
	except OSError:
		pass
	return target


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

	def act(self, url: str = '', actions: str = '', headless=True,
			timeout_s: int = 60, profile: str = '') -> dict:
		"""Drive a page; with profile=NAME use a persistent Chromium
		profile (logins/cookies survive between calls — run once with
		headless=false and log in yourself, then hand back)."""
		require_text(url=url)
		acts = _coerce_actions(actions)
		timeout_ms = int(clamp(timeout_s, 5, 600, default=60)) * 1000
		profile_dir = None
		if str(profile or '').strip():
			try:
				profile_dir = _profile_dir(str(profile))
			except ValueError as exc:
				return {'status': 'error', 'error': str(exc)}
		try:
			from playwright.sync_api import sync_playwright
		except Exception as exc:
			return {'status': 'error', 'error': f'playwright unavailable: {exc}'}
		from capabilities.demo_capture import _run_actions

		notes: list[str] = []
		final_url = str(url)
		title = ''
		text = ''

		def _drive(page) -> None:
			nonlocal notes, final_url, title, text
			page.set_default_timeout(timeout_ms)
			page.goto(str(url), timeout=timeout_ms, wait_until='load')
			if acts:
				notes = _run_actions(page, acts)
			final_url = page.url
			title = page.title()
			text = page.inner_text('body')[:2000] if page.query_selector('body') else ''

		try:
			with sync_playwright() as pw:
				if profile_dir is not None:
					ctx = pw.chromium.launch_persistent_context(
						str(profile_dir), headless=_as_bool(headless),
						viewport={'width': 1280, 'height': 800})
					try:
						page = ctx.new_page()
						_drive(page)
					finally:
						ctx.close()
				else:
					browser = pw.chromium.launch(headless=_as_bool(headless))
					try:
						page = browser.new_page(viewport={'width': 1280, 'height': 800})
						_drive(page)
					finally:
						browser.close()
		except Exception as exc:
			return {'status': 'error', 'error': f'browser automation failed: {exc}'}
		return {
			'status': 'success', 'url': final_url, 'title': title,
			'text': text, 'actions_executed': len(acts), 'notes': notes,
			'profile': _profile_slug(profile) if profile_dir is not None else '',
			'journal': list(getattr(_run_actions, 'last_events', []) or []),
		}

	def list_profiles(self) -> dict:
		root = _profiles_root()
		if not root.is_dir():
			return {'status': 'success', 'count': 0, 'profiles': []}
		items = []
		for entry in sorted(root.iterdir()):
			if entry.is_dir():
				try:
					mtime = entry.stat().st_mtime
				except OSError:
					mtime = 0.0
				items.append({'name': entry.name, 'path': str(entry),
							  'modified_at': mtime})
		return {'status': 'success', 'count': len(items), 'profiles': items}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'browser_automation': {'description': 'Browser RPA-lite node: drive Chromium through click/fill/press/scroll/wait '
	                'actions on any URL (optionally in a persistent named profile so logins survive — '
	                'takeover: run headed, log in yourself, hand back); returns final URL, title, '
	                'visible text and the input journal.',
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
	             'description': 'Timeout seconds (5-600)'},
	            {'name': 'profile',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'Persistent profile name (takeover: logins survive between calls)'}],
	 'deps': [],
	 'module': 'capabilities.browser_automation',
	 'class': 'BrowserAutomationCap',
	 'category': 'dev',
	 'builder': True,
	 'effects': 'irreversible',
	 'method_effects': {'list_profiles': 'read'}},
}
