# tests/ci/test_capability_tranche6_upgrade.py
"""Tranche-6 upgrades: tool wrappers and the skills listing."""

from datetime import datetime, timezone

from tools.slack_tool import SlackTool
from tools.web_fetch import WebFetcher
from tools.news_search import _normalise_articles
from tools.browser_agent import BrowserAgent
from tools.email_sender import EmailSender
from capabilities.skill_hub import SkillHub
from core.skill_registry import SkillRegistry


class _Settings:
	def __init__(self, values: dict):
		self.values = values

	def get_setting(self, key: str, default=None):
		return self.values.get(key, default)


# ── slack_tool ────────────────────────────────────────────────────────────

class TestSlackTool:
	def test_posts_to_webhook(self, httpserver):
		httpserver.expect_request('/hook', method='POST').respond_with_data('ok')
		out = SlackTool().send_message(
			'#general', 'hello', webhook_url=httpserver.url_for('/hook'),
		)
		assert out['status'] == 'success'
		assert out['webhook_used'] is True

	def test_api_failure_is_reported(self, httpserver):
		httpserver.expect_request('/hook', method='POST').respond_with_data(
			'invalid_payload', status=400,
		)
		out = SlackTool().send_message('#general', 'hello', webhook_url=httpserver.url_for('/hook'))
		assert out['status'] == 'error'
		assert '400' in out['error']

	def test_channel_format_warned(self, httpserver):
		httpserver.expect_request('/hook', method='POST').respond_with_data('ok')
		out = SlackTool().send_message('general', 'hello', webhook_url=httpserver.url_for('/hook'))
		assert any('does not start with' in w for w in out['warnings'])


# ── web_fetcher ──────────────────────────────────────────────────────────

class TestWebFetcher:
	def test_non_http_scheme_rejected(self):
		out = WebFetcher().fetch('file:///etc/passwd')
		assert out['status'] == 'error'
		assert 'http(s)' in out['error']

	def test_private_host_blocked_by_default(self, monkeypatch):
		import tools.web_fetch as wf
		monkeypatch.setattr(wf, 'get_settings', lambda: _Settings({}))
		out = WebFetcher().fetch('http://127.0.0.1:9/')
		assert out['status'] == 'error'
		assert 'private address' in out['error']

	def test_fetches_page_and_absolutises_links(self, httpserver, monkeypatch):
		import tools.web_fetch as wf
		monkeypatch.setattr(
			wf, 'get_settings', lambda: _Settings({'tools.web_fetch.allow_private_hosts': True}),
		)
		httpserver.expect_request('/page').respond_with_data(
			'<html><head><title>Demo</title></head><body>'
			'<p>Hello world</p><a href="/next">N</a><a href="/next">dup</a>'
			'</body></html>',
			content_type='text/html',
		)
		out = WebFetcher().fetch(httpserver.url_for('/page'))
		assert out['status'] == 'success', out
		assert out['title'] == 'Demo'
		assert 'Hello world' in out['text']
		assert out['links'] == [httpserver.url_for('/next')]

	def test_unmatched_selector_warns(self, httpserver, monkeypatch):
		import tools.web_fetch as wf
		monkeypatch.setattr(
			wf, 'get_settings', lambda: _Settings({'tools.web_fetch.allow_private_hosts': True}),
		)
		httpserver.expect_request('/page').respond_with_data('<html><body><p>x</p></body></html>')
		out = WebFetcher().fetch(httpserver.url_for('/page'), selector='.missing')
		assert out['status'] == 'success'
		assert any('matched no elements' in w for w in out['warnings'])


# ── news_searcher ───────────────────────────────────────────────────────

class TestNewsSearcher:
	def test_articles_filtered_deduped_and_sorted(self):
		cutoff = datetime(2026, 12, 1, tzinfo=timezone.utc)
		raw = [
			{'url': 'https://a', 'title': 'A', 'date': '2026-12-11T00:00:00Z', 'body': 'x'},
			{'url': 'https://a', 'title': 'A dup', 'date': '2026-12-11'},
			{'url': 'https://old', 'title': 'Old', 'date': '2020-01-01'},
			{'url': 'https://nodate', 'title': 'No date'},
			{'url': '', 'title': 'No url'},
			{'url': 'https://notitle', 'title': ''},
			'garbage',
		]
		articles = _normalise_articles(raw, cutoff)
		assert [a['title'] for a in articles] == ['A', 'No date']
		assert articles[0]['published_at'].startswith('2026-12-11')
		assert articles[1]['published_at'] == ''

	def test_empty_query_rejected(self):
		import pytest
		from core.capability_support import CapabilityInputError
		from tools.news_search import NewsSearcher
		with pytest.raises(CapabilityInputError):
			NewsSearcher().search('   ')


# ── browser_agent ───────────────────────────────────────────────────────

class TestBrowserAgent:
	def test_bad_url_rejected_before_launch(self):
		out = BrowserAgent().navigate('ftp://example.com')
		assert out['status'] == 'error'
		assert 'http(s)' in out['error']

	def test_invalid_action_rejected_before_launch(self):
		out = BrowserAgent().navigate('https://example.com', [{'type': 'click'}])
		assert out['status'] == 'error'
		assert "requires 'selector'" in out['error']

	def test_unknown_action_rejected(self):
		out = BrowserAgent().navigate('https://example.com', [{'type': 'teleport'}])
		assert out['status'] == 'error'
		assert 'unknown type' in out['error']


# ── skills_list ─────────────────────────────────────────────────────────

class TestSkillsList:
	def test_sorted_filtered_and_tiered(self, monkeypatch, tmp_path):
		# skills_list now enumerates the SKILL.md corpus on disk.
		for name, cat, tier in (('zeta', 'research', 'frontier'), ('alpha', 'content', 'standard')):
			skill_dir = tmp_path / name
			skill_dir.mkdir()
			(skill_dir / 'SKILL.md').write_text(
				f'---\nname: {name}\ndescription: {name} desc\ncategory: {cat}\nmodel_tier: {tier}\n---\n\nBody for {name}\n',
				encoding='utf-8',
			)
		monkeypatch.setattr('capabilities.skill_hub._SKILL_DIRS', [tmp_path])
		all_skills = SkillHub().list_skills()['skills']
		assert [s['name'] for s in all_skills] == ['alpha', 'zeta']
		assert all_skills[1]['model_tier'] == 'frontier'
		assert [s['name'] for s in SkillHub().list_skills(category='research')['skills']] == ['zeta']


# ── email_sender ───────────────────────────────────────────────────────

class TestEmailSender:
	def test_header_injection_rejected(self):
		out = EmailSender().send('a@example.com', 'Hi\r\nBcc: evil@example.com', 'body')
		assert out['status'] == 'error'
		assert 'header injection' in out['error']

	def test_invalid_recipient_rejected(self):
		out = EmailSender().send('not-an-email', 'Hi', 'body')
		assert out['status'] == 'error'
		assert 'invalid recipient' in out['error']

	def test_missing_attachment_rejected(self):
		out = EmailSender().send('a@example.com', 'Hi', 'body', attachments=['/definitely/missing.txt'])
		assert out['status'] == 'error'
		assert 'attachment not found' in out['error']
