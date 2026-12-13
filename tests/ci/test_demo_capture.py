"""DemoCapture capability + connectors catalog data (Codex-Capture-class)."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))

from capabilities.demo_capture import DemoCapture


class TestPlan:
	def test_plan_builds_shot_list(self):
		out = DemoCapture().plan('Show the new filter', 'http://localhost:8000/invoices', mode='before_after')
		assert out['status'] == 'success'
		assert 'BEFORE' in out['plan_markdown'] and 'AFTER' in out['plan_markdown']
		assert out['backends']['native_engine'] is True

	def test_plan_requires_goal(self):
		with pytest.raises(Exception):
			DemoCapture().plan('')

	def test_plan_bad_mode_falls_back_to_video(self):
		out = DemoCapture().plan('x', mode='bogus')
		assert out['mode'] == 'video'


class TestValidationAndShare:
	def test_screenshot_requires_http_url(self):
		with pytest.raises(ValueError):
			DemoCapture().screenshot('not-a-url')

	def test_record_native_without_ffmpeg_is_honest_error(self, monkeypatch):
		monkeypatch.setattr('capabilities.demo_capture.shutil.which', lambda name: None)
		out = DemoCapture().record('/Applications/SomeApp.app')
		assert out['status'] == 'error'
		assert 'ffmpeg' in out['error'].lower()

	def test_share_saves_artifact(self, tmp_path, monkeypatch):
		from core.chat_store import ChatStore

		store = ChatStore(tmp_path / 'chat.db', tmp_path / 'atts')
		project = store.create_project('P', '')
		cap_dir = tmp_path / 'cap1'
		cap_dir.mkdir()
		(cap_dir / 'manifest.json').write_text(json.dumps({'files': ['demo.webm']}), encoding='utf-8')
		monkeypatch.setattr('core.chat_store.get_chat_store', lambda: store)
		out = DemoCapture().share(str(cap_dir), project_id=project['id'])
		assert out['status'] == 'success'
		assert out['artifact_id']
		assert 'Demo capture attached' in out['pr_text']

	def test_share_missing_dir_errors(self):
		out = DemoCapture().share('/no/such/dir')
		assert out['status'] == 'error'


class TestConnectorsCatalog:
	def test_catalog_loads_and_covers_required_apps(self):
		path = os.path.join(os.path.dirname(__file__), '..', '..',
		                    'thuon_platform', 'data', 'connectors.json')
		data = json.loads(open(path, encoding='utf-8').read())
		ids = {c['id'] for c in data}
		for needed in ('imap-email', 'gmail', 'google-calendar', 'microsoft-graph-mail',
		               'microsoft-graph-calendar', 'microsoft-teams', 'slack-api',
		               'netsuite', 'odoo', 'sap-odata', 'dynamics365', 'salesforce'):
			assert needed in ids, needed
		for c in data:
			assert c['substrate'] in ('builtin', 'singer-tap', 'vendor-api'), c['id']
			assert c['name'] and c['category'] and c['thuon_status']
			if c['substrate'] == 'singer-tap':
				assert c['tap'], c['id']
