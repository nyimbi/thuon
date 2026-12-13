# tests/ci/test_chat_artifacts_schedules.py
"""Project artifacts (documents/pipeline output) and user schedules."""

import json
import os
import sys
import time
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))

from core.chat_store import ChatStore
from core.job_scheduler import JobStore, compute_next_run


class TestComputeNextRun:
	def test_every_interval(self):
		base = 1_700_000_000.0
		assert compute_next_run('every:30m', base) == base + 1800
		assert compute_next_run('every:6h', base) == base + 6 * 3600
		assert compute_next_run('every:0m', base) is None
		assert compute_next_run('nonsense', base) is None

	def test_daily_and_weekly(self):
		from datetime import datetime
		base = datetime(2026, 12, 12, 10, 0).timestamp()  # a Saturday
		daily = datetime.fromtimestamp(compute_next_run('daily:08:00', base))
		assert (daily.day, daily.hour) == (13, 8)
		weekly = datetime.fromtimestamp(compute_next_run('weekly:monday:09:00', base))
		assert weekly.weekday() == 0 and weekly.hour == 9
		assert compute_next_run('weekly:funday:09:00', base) is None

	def test_cron(self):
		from datetime import datetime
		base = datetime(2026, 12, 12, 10, 30).timestamp()  # Saturday
		nxt = datetime.fromtimestamp(compute_next_run('cron:0 9 * * 1', base))  # Mondays 09:00
		assert nxt.weekday() == 0 and nxt.hour == 9 and nxt.minute == 0
		step = datetime.fromtimestamp(compute_next_run('cron:*/15 * * * *', base))
		assert step.minute == 45
		assert compute_next_run('cron:bad', base) is None


class TestOnceSpec:
	def test_once_future_and_past(self):
		base = 1_700_000_000.0  # 2023-11-14T22:13:20Z-ish (local naive parse)
		future = compute_next_run('once:2099-01-01T08:00', base)
		assert future is not None and future > base
		assert compute_next_run('once:2000-01-01T08:00', base) is None
		assert compute_next_run('once:not-a-date', base) is None

	def test_once_job_fires_once_then_disables(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		store = JobStore(tmp_path / 'jobs.db')
		job = store.create('', 'one-shot', 'pipeline', 'demo', {}, 'once:2099-01-01T08:00')
		assert job['enabled'] is True and job['next_run_at'] is not None
		after = store.record_run(job['id'], 'success', '', advance=True)
		assert after['next_run_at'] is None
		assert after['enabled'] is False


class TestJobStore:
	def test_crud_and_due(self, tmp_path):
		store = JobStore(tmp_path / 'jobs.db')
		job = store.create('p-1', 'Hourly calc', 'capability', 'calculator', {'expression': '1+1'}, 'every:1h')
		assert job is not None and job['enabled'] is True
		assert job['next_run_at'] > time.time()
		assert store.create('p-1', 'bad', 'capability', 'x', {}, 'bogus') is None
		updated = store.update(job['id'], enabled=False)
		assert updated['enabled'] is False
		assert store.due_jobs() == []
		store.update(job['id'], enabled=True)
		# Force due by rewinding next_run via a fresh every:1m job + record
		job2 = store.create('p-1', 'Fast', 'chat_query', 'hello?', {}, 'every:1m')
		with store._connect() as conn:
			conn.execute('UPDATE schedules SET next_run_at = ? WHERE id = ?', (time.time() - 5, job2['id']))
		assert [j['id'] for j in store.due_jobs()] == [job2['id']]
		recorded = store.record_run(job2['id'], 'success')
		assert recorded['last_status'] == 'success'
		assert recorded['next_run_at'] > time.time()
		assert store.delete(job2['id']) is True


class TestArtifactStore:
	def test_crud_and_project_cascade(self, tmp_path):
		store = ChatStore(tmp_path / 'chat.db', tmp_path / 'atts')
		project = store.create_project('Docs')
		art = store.add_artifact(project['id'], 'document', 'Plan', '# Plan\n\nBody text here.')
		assert art['kind'] == 'document'
		listed = store.list_artifacts(project['id'])
		assert listed[0]['content_length'] > 0
		assert 'content' not in listed[0]
		got = store.get_artifact(art['id'])
		assert got['content'].startswith('# Plan')
		assert store.delete_project(project['id']) is True
		assert store.get_artifact(art['id']) is None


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


class _FakeRunner:
	def __init__(self, *a, **k):
		pass

	def run(self, spec, body):
		return {'step_one': {'result': 42, 'summary': 'x' * 50}}


class TestArtifactEndpoints:
	def test_manual_artifact_and_downloads(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		project = client.post('/api/chat/projects', json={'name': 'P'}).get_json()
		art = client.post(f"/api/chat/projects/{project['id']}/artifacts", json={
			'kind': 'document', 'title': 'My Doc',
			'content': {'summary': 'A long enough summary for the markdown conversion path.', 'count': 3},
		}).get_json()
		assert art['kind'] == 'document'
		md = client.get(f"/api/chat/artifacts/{art['id']}/download?format=md").get_data(as_text=True)
		assert '# My Doc' in md and 'long enough summary' in md
		js = client.get(f"/api/chat/artifacts/{art['id']}/download?format=json").get_json()
		assert js['count'] == 3
		assert client.get('/api/chat/artifacts/art-nope').status_code == 404

	def test_pipeline_run_stores_artifact(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		project = client.post('/api/chat/projects', json={'name': 'P'}).get_json()
		with patch('core.pipeline_runner.PipelineRunner', _FakeRunner):
			resp = client.post('/api/pipeline/research_brief', json={'topic': 'x', '_project_id': project['id']})
		assert resp.status_code == 200, resp.get_data(as_text=True)
		assert resp.get_json().get('artifact_id')
		arts = client.get(f"/api/chat/projects/{project['id']}/artifacts").get_json()['artifacts']
		assert arts[0]['kind'] == 'pipeline_output'

	def test_schedule_run_now_capability(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		project = client.post('/api/chat/projects', json={'name': 'P'}).get_json()
		job = client.post('/api/chat/schedules', json={
			'project_id': project['id'], 'name': 'Calc', 'kind': 'capability',
			'target': 'calculator', 'params': {'expression': '2 + 3'}, 'schedule': 'every:1h',
		}).get_json()
		assert job['next_run_at']
		out = client.post(f"/api/chat/schedules/{job['id']}/run", json={}).get_json()
		assert out['outcome']['status'] == 'success'
		assert out['schedule']['last_status'] == 'success'
		arts = client.get(f"/api/chat/projects/{project['id']}/artifacts").get_json()['artifacts']
		assert arts[0]['kind'] == 'scheduled_run'

	def test_chat_tool_result_becomes_artifact(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		project = client.post('/api/chat/projects', json={'name': 'P'}).get_json()
		conv = client.post('/api/chat/conversations', json={'project_id': project['id']}).get_json()
		big_result = {'candidates': [{'organisation': 'Acme', 'summary': 'y' * 900}]}

		def fake_stream(*a, **k):
			yield {'type': 'tool_start', 'name': 'lead_discovery', 'arguments': {}}
			yield {'type': 'tool_end', 'name': 'lead_discovery', 'status': 'success', 'elapsed': 0.1, 'result': big_result}
			yield {'type': 'done', 'reply': 'Done.', 'calls': [
				{'name': 'lead_discovery', 'status': 'success', 'elapsed': 0.1, 'result': big_result},
			], 'model': 'fake'}

		with patch('core.chat_tools.stream_chat', fake_stream):
			resp = client.post('/api/chat', json={
				'conversation_id': conv['id'],
				'messages': [{'role': 'user', 'content': 'find leads'}],
			})
		assert resp.status_code == 200
		arts = client.get(f"/api/chat/projects/{project['id']}/artifacts").get_json()['artifacts']
		assert arts and arts[0]['kind'] == 'tool_result'
		assert json.loads(client.get(f"/api/chat/artifacts/{arts[0]['id']}").get_json()['content'])['candidates']
