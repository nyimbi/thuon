# tests/ci/test_capability_runs_history.py
"""Persisted capability runs: store, recording endpoints, restore/export UI."""

import os
import sys
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))

from core.chat_store import ChatStore


class TestRunStore:
	def test_record_list_get_delete(self, tmp_path):
		store = ChatStore(tmp_path / 'chat.db', tmp_path / 'atts')
		r1 = store.record_capability_run('calculator', {'expression': '1+1'}, {'result': 2}, elapsed=0.1, http_status=200)
		r2 = store.record_capability_run('calculator', {'expression': '2+2'}, {'result': 4}, elapsed=0.2, http_status=200)
		store.record_capability_run('daily_brief', {}, {'status': 'ok'})
		runs = store.list_capability_runs('calculator')
		assert [r['id'] for r in runs] == [r2['id'], r1['id']]  # newest first
		assert all('result' not in r for r in runs)  # previews only
		got = store.get_capability_run(r1['id'])
		assert got['result'] == {'result': 2}
		assert got['params'] == {'expression': '1+1'}
		assert store.delete_capability_run(r1['id']) is True
		assert store.get_capability_run(r1['id']) is None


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


class TestRunRecordingEndpoints:
	def test_runs_recorded_listed_downloaded(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		client.post('/api/calculator', json={'expression': '1 + 1'})
		client.post('/api/calculator', json={'expression': '2 + 2'})
		runs = client.get('/api/capability-runs?capability=calculator').get_json()['runs']
		assert len(runs) >= 2
		detail = client.get(f"/api/capability-runs/{runs[0]['id']}").get_json()
		assert detail['capability'] == 'calculator'
		assert detail['params']['expression'] == '2 + 2'
		downloaded = client.get(f"/api/capability-runs/{runs[0]['id']}/download").get_json()
		assert downloaded['result'] == 4
		assert client.post(f"/api/capability-runs/{runs[0]['id']}/delete", json={}).status_code == 200
		assert client.get(f"/api/capability-runs/{runs[0]['id']}").status_code == 404

	def test_interactions_page_and_restore_ui(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		page = client.get('/interactions').get_data(as_text=True)
		assert 'id="runsWrap"' in page
		assert 'id="convsWrap"' in page
		assert 'id="artsWrap"' in page
		cap = client.get('/capability/calculator').get_data(as_text=True)
		assert '/interactions' in cap  # sidebar link
		assert 'restoreRuns' in cap
		assert 'exportAllRuns' in cap
		assert '_exportPayload' in cap
		assert 'id="resultStack"' in cap

	def test_projects_page_and_sidebar_link(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		page = client.get('/projects').get_data(as_text=True)
		assert 'id="projectsGrid"' in page
		assert 'Open in chat' in page
		home = client.get('/').get_data(as_text=True)
		assert 'href="/projects"' in home
		# artifact counts ride along on the projects list payload
		project = client.post('/api/chat/projects', json={'name': 'Counted'}).get_json()
		client.post(f"/api/chat/projects/{project['id']}/artifacts", json={'title': 'D', 'content': 'body'})
		listed = client.get('/api/chat/projects').get_json()['projects']
		assert listed[0]['artifact_count'] == 1


class TestSidebarAudit:
	def test_health_json_and_html_page(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		js = client.get('/health', headers={'Accept': 'application/json'}).get_json()
		assert js['ollama'] in ('connected', 'unavailable')
		assert 'model' in js
		assert 'capabilities_registered' in js
		page = client.get('/health', headers={'Accept': 'text/html'}).get_data(as_text=True)
		assert 'System Health' in page
		assert 'Active model' in page

	def test_capabilities_index_and_collapsible_sidebar(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		page = client.get('/capabilities').get_data(as_text=True)
		assert 'lead_discovery' in page.lower() or 'Lead Discovery' in page
		assert 'href="/capability/lead_discovery"' in page
		home = client.get('/').get_data(as_text=True)
		for sec in ('sb-sec-workflows', 'sb-sec-capabilities', 'sb-sec-workspace'):
			assert f'id="{sec}"' in home
		assert 'sb-collapse' in home
		assert 'href="/capabilities"' in home  # All capabilities entry (groups render in full)
		# Health pill parses the string form of ollama status and shows the model.
		assert "d.ollama === 'connected'" in home
		assert 'id="modelPill"' in home
		assert 'href="/health"' in home
