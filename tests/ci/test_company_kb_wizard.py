# tests/ci/test_company_kb_wizard.py
"""Company KB guidance, website extraction, and the chat wizard."""

import json
import os
import sys
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))

from core.company_kb_guide import KB_GUIDES, extract_company_fields, fetch_company_pages, file_status


class TestGuides:
	def test_every_generated_file_has_guidance(self):
		from capabilities.company_profile_generator import _FILE_SPECS
		for filename, _title, _instr in _FILE_SPECS:
			assert filename in KB_GUIDES, filename
			guide = KB_GUIDES[filename]
			assert guide['purpose']
			assert guide['includes']
			assert guide['example'].strip()

	def test_file_status_classification(self):
		assert file_status('') == 'empty'
		assert file_status('x\n') == 'empty'
		assert file_status('short stub') == 'stub'
		assert file_status('word ' * 100) == 'filled'


class _FakeFetcher:
	pages = {
		'https://acme.example/': {
			'status': 'success', 'text': 'Acme Federal Solutions. Reliable IT delivery for civilian agencies.',
			'links': ['https://acme.example/about', 'https://other.example/x'],
		},
		'https://acme.example/about': {
			'status': 'success', 'text': 'Founded 2016 in Nairobi. 45 staff. ISO 9001 certified.',
			'links': [],
		},
	}

	def fetch(self, url, extract_text=True, selector=''):
		return self.pages.get(url, {'status': 'error', 'error': 'nf'})


class TestWebsiteExtraction:
	def test_fetch_follows_about_links_same_host_only(self, monkeypatch):
		monkeypatch.setattr('tools.web_fetch.WebFetcher', _FakeFetcher)
		with patch('core.settings_manager.get_settings') as gs:
			gs.return_value.get_setting.return_value = True  # allow_private (test hosts)
			text, pages, warnings = fetch_company_pages('https://acme.example/')
		assert pages == ['https://acme.example/', 'https://acme.example/about']
		assert 'Acme Federal Solutions' in text

	def test_fallbacks_when_primary_fetch_blocked(self, monkeypatch):
		class _BlockedFetcher:
			def fetch(self, url, extract_text=True, selector=''):
				return {'status': 'error', 'error': '403 Client Error: Forbidden'}
		monkeypatch.setattr('tools.web_fetch.WebFetcher', _BlockedFetcher)

		class _Resp:
			status_code = 200
			text = 'Datacraft builds verified software. ' * 12

			def raise_for_status(self):
				return None

		def fake_get(url, **kw):
			if url.startswith('https://r.jina.ai/'):
				return _Resp()
			raise ConnectionError('blocked')

		with patch('core.settings_manager.get_settings') as gs, \
		     patch('core.company_kb_guide.requests.get', side_effect=fake_get):
			gs.return_value.get_setting.return_value = True
			text, pages, warnings = fetch_company_pages('https://datacraft.example/')
		assert pages and pages[0] == 'https://datacraft.example/'
		assert 'Datacraft builds verified software' in text
		assert any('fallbacks' in w for w in warnings)

	def test_extract_fields_filters_empty(self):
		class _AI:
			def generate_text(self, prompt, generation_parameters=None):
				return json.dumps({'company_name': 'Acme Federal Solutions', 'mission': '', 'team_size': '45 staff'})
		fields, _warnings, _status = extract_company_fields('Acme text 45 staff', _AI())
		assert fields == {'company_name': 'Acme Federal Solutions', 'team_size': '45 staff'}


def _create_test_app(fake_ai=None):
	with patch('interfaces.web_app.OllamaModel', return_value=fake_ai or MagicMock(generate_text=lambda *a, **k: '{}')), \
	     patch('interfaces.web_app.DuckDuckGoSearch', return_value=MagicMock(search=lambda *a, **k: [])), \
	     patch('interfaces.web_app.DatabaseHandler'), \
	     patch('interfaces.web_app.KnowledgeGraphManager'), \
	     patch('interfaces.web_app.RAGEngine'), \
	     patch('interfaces.web_app.TemplateManager'):
		from interfaces.web_app import create_app
		app = create_app()
		app.config['TESTING'] = True
		return app


class _ExtractAI:
	def generate_text(self, prompt, generation_parameters=None):
		return json.dumps({'company_name': 'Acme Federal Solutions', 'team_size': '45 staff', 'mission': ''})


class TestKBUIAndEndpoint:
	def test_settings_page_shows_guidance_and_example(self, tmp_path, monkeypatch):
		# Hermetic company dir: the session chat-isolation fixture points
		# the data dir at tmp; seed the KB files this page expects.
		from core.company_profile import reset_company_profile

		company = tmp_path / 'company'
		company.mkdir(parents=True)
		(company / 'profile.md').write_text('# Acme\nFederation grade IT.\n', encoding='utf-8')
		(company / 'capabilities.md').write_text('# Capabilities\nStuff.\n', encoding='utf-8')
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		reset_company_profile()
		try:
			html = _create_test_app().test_client().get('/settings/company?file=profile.md').get_data(as_text=True)
		finally:
			reset_company_profile()
		assert 'What goes in profile.md' in html
		assert 'Insert example as a starting point' in html
		assert 'Open the setup wizard' in html

	def test_wizard_is_a_chat_interview(self):
		html = _create_test_app().test_client().get('/settings/company/wizard').get_data(as_text=True)
		assert 'id="wizThread"' in html
		assert 'id="wizInput"' in html
		assert 'id="wizSkip"' in html
		assert 'skip' in html.lower()
		# Mistakes are correctable: click a bubble to re-answer, answers persist.
		assert 'editQuestion' in html
		assert "thuon_wiz_answers" in html
		assert 'id="wizResetBtn"' in html
		assert 'Click to edit this answer' in html
		# Long-running fetch/generate phases show the animated dot wave.
		assert 'activityDots' in html
		assert 'activity-bar' in html

	def test_extract_endpoint(self, monkeypatch):
		monkeypatch.setattr('tools.web_fetch.WebFetcher', _FakeFetcher)
		# Hold the OllamaModel patch across the REQUEST, not just app
		# creation: the endpoint builds ai_engine lazily via
		# _get_services() at request time. Exiting the patch after
		# create_app (as _create_test_app does) reaches the real LLM —
		# quota-dependent flake this test previously survived by luck.
		with patch('interfaces.web_app.OllamaModel', return_value=_ExtractAI()), \
		     patch('interfaces.web_app.DuckDuckGoSearch', return_value=MagicMock(search=lambda *a, **k: [])), \
		     patch('interfaces.web_app.DatabaseHandler'), \
		     patch('interfaces.web_app.KnowledgeGraphManager'), \
		     patch('interfaces.web_app.RAGEngine'), \
		     patch('interfaces.web_app.TemplateManager'), \
		     patch('core.settings_manager.get_settings') as gs:
			gs.return_value.get_setting.return_value = True
			from interfaces.web_app import create_app

			app = create_app()
			app.config['TESTING'] = True
			resp = app.test_client().post(
				'/api/settings/company/extract', json={'url': 'https://acme.example/'},
			)
		assert resp.status_code == 200, resp.get_data(as_text=True)
		body = resp.get_json()
		assert body['fields']['company_name'] == 'Acme Federal Solutions'
		assert 'mission' not in body['fields']
		assert body['pages_fetched']
