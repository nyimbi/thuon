# tests/ci/test_capability_chatbar.py
"""Daily brief defaults to today; capability page bottom chat + per-item Ask."""

import os
import sys
from datetime import date
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))


class _AI:
	def generate_text(self, prompt, generation_parameters=None):
		return ''


class TestDailyBriefDefaultDate:
	def test_generate_defaults_to_today(self):
		from capabilities.daily_brief import DailyBrief
		brief = DailyBrief(_AI())
		brief._fetch_fx = lambda: {'rates': {}}
		out = brief.generate(include_sections=['fx'])
		assert out['date'] == date.today().isoformat()

	def test_explicit_date_respected_and_validated(self):
		from capabilities.daily_brief import DailyBrief
		from core.capability_support import CapabilityInputError
		import pytest
		brief = DailyBrief(_AI())
		brief._fetch_fx = lambda: {'rates': {}}
		assert brief.generate(date_str='2026-01-15', include_sections=['fx'])['date'] == '2026-01-15'
		with pytest.raises(CapabilityInputError):
			brief.generate(date_str='not-a-date', include_sections=['fx'])


def _create_test_app():
	with patch('interfaces.web_app.OllamaModel', return_value=MagicMock(generate_text=lambda *a, **k: '{}')), \
	     patch('interfaces.web_app.DuckDuckGoSearch', return_value=MagicMock(search=lambda *a, **k: [])), \
	     patch('interfaces.web_app.DatabaseHandler'), \
	     patch('interfaces.web_app.KnowledgeGraphManager'), \
	     patch('interfaces.web_app.RAGEngine'), \
	     patch('interfaces.web_app.TemplateManager'):
		from interfaces.web_app import create_app
		app = create_app()
		app.config['TESTING'] = True
		return app


class TestCapabilityPageChat:
	def test_daily_brief_date_defaults_to_today_in_form(self):
		html = _create_test_app().test_client().get('/capability/daily_brief').get_data(as_text=True)
		assert 'type="date"' in html
		assert f'value="{date.today().isoformat()}"' in html
		assert 'Defaults to today' in html

	def test_registry_param_is_date_type(self):
		from interfaces.web_app import CAPABILITY_REGISTRY
		param = next(p for p in CAPABILITY_REGISTRY['daily_brief']['params'] if p['name'] == 'date_str')
		assert param['type'] == 'date'
		assert param['required'] is False

	def test_bottom_chat_bar_present(self):
		html = _create_test_app().test_client().get('/capability/lead_discovery').get_data(as_text=True)
		assert 'id="capChatInput"' in html
		assert 'id="capChatThread"' in html
		assert '/api/chat/stream' in html
		# Per-item Ask wiring: renderer buttons + focus listener.
		assert 'thuon:ask-item' in html
		assert '_capItem' in html

	def test_runs_stack_instead_of_replace(self):
		html = _create_test_app().test_client().get('/capability/lead_discovery').get_data(as_text=True)
		assert 'id="resultStack"' in html
		assert 'appendRun' in html
		assert 'Chat about this run' in html
		assert 'id="resultDoc"' not in html

	def test_floating_scroll_navigation_present(self):
		html = _create_test_app().test_client().get('/capability/daily_brief').get_data(as_text=True)
		assert 'id="scrollTopBtn"' in html
		assert 'id="scrollBottomBtn"' in html
		assert 'id="scrollLatestPill"' in html
		assert 'Scroll to latest' in html
		home = _create_test_app().test_client().get('/').get_data(as_text=True)
		assert 'id="scrollLatestPill"' in home
		assert 'thuon:ask-item' in home


class TestFieldTypes:
	"""Each param type renders its appropriate input (checkbox, number, select…)."""

	def _page(self, cap):
		return _create_test_app().test_client().get(f'/capability/{cap}').get_data(as_text=True)

	def test_bool_and_checkbox_params_render_checkboxes(self):
		html = self._page('blog_section_writer')
		assert 'type="checkbox"' in html and 'name="is_full_post"' in html
		builder = self._page('capability_builder')
		assert 'name="write_files"' in builder and 'type="checkbox"' in builder

	def test_float_renders_number_with_any_step(self):
		html = self._page('proposal_win_probability')
		assert 'name="bid_score"' in html and 'step="any"' in html

	def test_select_param_renders_dropdown_with_choices(self):
		html = self._page('deep_researcher')
		assert '<select' in html and 'name="level"' in html
		assert '<option value="phd"' in html

	def test_dict_param_renders_json_textarea(self):
		html = self._page('proposal_compositor')
		assert 'name="context_data"' in html and 'data-ptype="json"' in html

	def test_textarea_param_submits_as_string_not_list(self):
		html = self._page('capability_builder')
		assert 'data-ptype="str"' in html  # description textarea keeps its string value
		assert "el.dataset.ptype === 'str'" in html
