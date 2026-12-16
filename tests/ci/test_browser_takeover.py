# tests/ci/test_browser_takeover.py
"""Browser takeover substrate: persistent profiles (no credential handling)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _cap(tmp_path, monkeypatch):
	import core.bundle as bundle_mod
	from capabilities.browser_automation import BrowserAutomationCap

	monkeypatch.setattr(bundle_mod, 'writable_data_dir', lambda: tmp_path)
	return BrowserAutomationCap()


class TestBrowserTakeover:
	def test_profile_slug_validation(self):
		from capabilities.browser_automation import _profile_slug

		assert _profile_slug('Work-1') == 'work-1'
		assert _profile_slug('../escape') is None
		assert _profile_slug('has space') is None
		assert _profile_slug('') is None
		assert _profile_slug('a' * 50) is None

	def test_list_profiles_empty_then_created(self, tmp_path, monkeypatch):
		cap = _cap(tmp_path, monkeypatch)
		assert cap.list_profiles()['count'] == 0
		from capabilities.browser_automation import _profile_dir

		d = _profile_dir('Work')
		assert d.is_dir() and d.name == 'work'
		out = cap.list_profiles()
		assert out['count'] == 1 and out['profiles'][0]['name'] == 'work'

	def test_act_rejects_bad_profile_before_playwright(self, tmp_path, monkeypatch):
		cap = _cap(tmp_path, monkeypatch)
		out = cap.act(url='https://example.com', profile='../escape')
		assert out['status'] == 'error' and 'profile' in out['error']

	def test_act_valid_profile_creates_dir(self, tmp_path, monkeypatch):
		cap = _cap(tmp_path, monkeypatch)
		# Playwright/browsers may be absent here: either way the profile
		# dir must exist afterwards (created before launch attempt).
		out = cap.act(url='https://example.com', profile='takeover-test')
		assert (tmp_path / 'browser_profiles' / 'takeover-test').is_dir()
		if out['status'] == 'success':
			assert out['profile'] == 'takeover-test'
