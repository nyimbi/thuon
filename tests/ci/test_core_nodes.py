# tests/ci/test_core_nodes.py
"""Core flow nodes: HTTP, Code, Loop, Merge, Wait, human approval,
webhook trigger endpoint (faked transports, real objects)."""

import os
import sys
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))

PIPELINES_DIR = Path(__file__).resolve().parents[2] / 'thuon_platform' / 'data' / 'pipelines'


@pytest.fixture(autouse=True)
def _isolated_stores(tmp_path, monkeypatch):
	"""Approvals/webhook-event stores are SQLite-backed now; keep each
	test on its own file so pending rows never leak between tests."""
	monkeypatch.setenv('THUON_APPROVALS_DB', str(tmp_path / 'approvals.db'))
	monkeypatch.setenv('THUON_WEBHOOK_EVENTS_DB', str(tmp_path / 'webhook_events.db'))
	monkeypatch.setenv('THUON_DATA_TABLES_DB', str(tmp_path / 'data_tables.db'))


class _Resp:
	def __init__(self, status_code=200, text='{"a": 1}', headers=None):
		self.status_code = status_code
		self.text = text
		self.headers = headers or {'Content-Type': 'application/json'}


class TestHttpNode:
	def test_request_parses_json(self, monkeypatch):
		seen = {}

		def fake_request(method, url, headers=None, data=None, timeout=None, **kw):
			seen.update(method=method, url=url, headers=headers, data=data)
			return _Resp(201, '{"id": 7}')

		monkeypatch.setattr('capabilities.core_nodes.requests.request', fake_request)
		from capabilities.core_nodes import HttpRequestCap

		out = HttpRequestCap().request('POST', 'https://example.test/x', headers='{"X-T": "1"}', body='hi')
		assert out['status'] == 'success' and out['status_code'] == 201 and out['ok'] is True
		assert out['json'] == {'id': 7}
		assert seen['method'] == 'POST' and seen['headers'] == {'X-T': '1'} and seen['data'] == 'hi'

	def test_bad_method_and_transport_error(self, monkeypatch):
		from capabilities.core_nodes import HttpRequestCap

		out = HttpRequestCap().request('TELEPORT', 'https://example.test')
		assert out['status'] == 'error' and 'unsupported HTTP method' in out['error']

		def boom(*a, **kw):
			raise RuntimeError('connection refused')

		monkeypatch.setattr('capabilities.core_nodes.requests.request', boom)
		out = HttpRequestCap().request('GET', 'https://example.test')
		assert out['status'] == 'error' and 'connection refused' in out['error']


class TestCodeNode:
	def test_output_and_stdout(self):
		from capabilities.core_nodes import CodeNodeCap

		out = CodeNodeCap().run(
			code='print("hi")\noutput = [x * 2 for x in input["items"]]',
			input='{"items": [1, 2, 3]}')
		assert out['status'] == 'success'
		assert out['output'] == [2, 4, 6]
		assert 'hi' in out['stdout']

	def test_error_and_unsupported_language(self):
		from capabilities.core_nodes import CodeNodeCap

		out = CodeNodeCap().run(code='output = 1 / 0')
		assert out['status'] == 'error' and 'ZeroDivisionError' in out['error']
		out = CodeNodeCap().run(code='output = 1', language='ruby')
		assert out['status'] == 'error' and 'unsupported code language' in out['error']


class TestLoopAndMerge:
	def test_batch_paging(self):
		from capabilities.core_nodes import LoopItemsCap

		cap = LoopItemsCap()
		first = cap.batch(items='[1,2,3,4,5]', batch_size=2)
		assert first['items'] == [1, 2] and first['batch_count'] == 3 and first['done'] is False
		last = cap.batch(items=[1, 2, 3, 4, 5], batch_size=2, from_index=4)
		assert last['items'] == [5] and last['done'] is True

	def test_merge_modes(self):
		from capabilities.core_nodes import MergeItemsCap

		cap = MergeItemsCap()
		assert cap.combine(a='[1,2]', b='[3]')['items'] == [1, 2, 3]
		combined = cap.combine(a='[{"a": 1}]', b='[{"b": 2}]', mode='combine')
		assert combined['items'] == [{'a': 1, 'b': 2}]
		deduped = cap.combine(a='[{"id": 1}]', b='[{"id": 1}, {"id": 2}]', mode='dedupe', key='id')
		assert deduped['items'] == [{'id': 1}, {'id': 2}]
		assert cap.combine(mode='bogus')['status'] == 'error'


class TestWaitNode:
	def test_pause_sleeps(self, monkeypatch):
		sleeps = []
		monkeypatch.setattr('capabilities.core_nodes.time.sleep', lambda s: sleeps.append(s))
		from capabilities.core_nodes import WaitNodeCap

		out = WaitNodeCap().pause(seconds=30)
		assert out == {'status': 'success', 'waited_s': 30.0}
		assert sleeps == [30.0]


class TestHumanApproval:
	def test_decide_from_another_thread(self):
		from capabilities.flow_control import HumanApprovalCap
		from core.approvals import get_approval_store

		result = {}

		def _run():
			result.update(HumanApprovalCap().request('Release the thing?', timeout_s=60))

		thread = threading.Thread(target=_run, daemon=True)
		thread.start()
		deadline = time.time() + 10
		pending = []
		while time.time() < deadline:
			pending = get_approval_store().pending()
			if pending:
				break
			time.sleep(0.05)
		assert pending and pending[0]['message'] == 'Release the thing?'
		assert get_approval_store().decide(pending[0]['id'], True) is True
		thread.join(timeout=10)
		assert result['approved'] is True and result['timed_out'] is False

	def test_timeout_follows_on_timeout(self):
		from capabilities.flow_control import HumanApprovalCap

		out = HumanApprovalCap().request('Anyone there?', timeout_s=1, on_timeout='approve')
		assert out['timed_out'] is True and out['approved'] is True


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


class TestWebhookEndpoint:
	def _write_pipeline(self, name, secret=''):
		path = PIPELINES_DIR / f'{name}.yaml'
		secret_line = f"      secret: '{secret}'\n" if secret else ''
		path.write_text(
			'name: ' + name + '\n'
			'description: webhook test\n'
			'steps:\n'
			'  - name: hook\n'
			'    capability: webhook_trigger\n'
			'    params:\n'
			+ secret_line +
			'  - name: calc\n'
			'    capability: calculator\n'
			'    params:\n'
			"      expression: '{input.x}'\n",
			encoding='utf-8')
		return path

	def test_webhook_runs_pipeline_with_payload(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		path = self._write_pipeline('visual-hook-test')
		try:
			resp = client.post('/api/webhooks/visual-hook-test', json={'x': '2+3'})
			assert resp.status_code == 200, resp.get_data(as_text=True)
			steps = resp.get_json()['steps']
			assert steps['hook']['trigger'] == 'webhook'
			assert steps['hook']['x'] == '2+3'
			assert steps['calc']['result'] == 5 or steps['calc'].get('value') == 5 or '5' in str(steps['calc'])
		finally:
			path.unlink(missing_ok=True)

	def test_webhook_secret_enforced(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		path = self._write_pipeline('visual-hook-secret', secret='s3cret')
		try:
			assert client.post('/api/webhooks/visual-hook-secret', json={'x': '1'}).status_code == 401
			ok = client.post('/api/webhooks/visual-hook-secret', json={'x': '1'},
							 headers={'X-Thuon-Webhook-Secret': 's3cret'})
			assert ok.status_code == 200
		finally:
			path.unlink(missing_ok=True)

	def test_webhook_unknown_pipeline_and_no_trigger(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		assert client.post('/api/webhooks/does-not-exist-xyz', json={}).status_code == 404
		path = PIPELINES_DIR / 'visual-hook-none.yaml'
		path.write_text('name: visual-hook-none\nsteps:\n  - name: c\n    capability: calculator\n    params: {expression: "1"}\n', encoding='utf-8')
		try:
			assert client.post('/api/webhooks/visual-hook-none', json={}).status_code == 400
		finally:
			path.unlink(missing_ok=True)

	def test_approvals_endpoints(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		from core.approvals import get_approval_store

		result = {}
		thread = threading.Thread(
			target=lambda: result.update(get_approval_store().request('Ship it?', timeout_s=60)), daemon=True)
		thread.start()
		deadline = time.time() + 10
		pending = []
		while time.time() < deadline:
			pending = client.get('/api/approvals').get_json()['pending']
			if pending:
				break
			time.sleep(0.05)
		assert pending
		pid = pending[0]['id']
		assert client.post(f'/api/approvals/{pid}/decision', json={}).status_code == 400
		resp = client.post(f'/api/approvals/{pid}/decision', json={'approve': True})
		assert resp.status_code == 200 and resp.get_json()['decided'] is True
		thread.join(timeout=10)
		assert result['approved'] is True
		assert client.post('/api/approvals/appr-nope/decision', json={'approve': True}).status_code == 404


class TestEnvironmentCredentials:
	def test_env_isolates_credentials_file(self, monkeypatch):
		from core.connectors import credentials_path

		monkeypatch.delenv('THUON_CONNECTOR_CREDENTIALS_FILE', raising=False)
		monkeypatch.delenv('THUON_ENV', raising=False)
		assert credentials_path().name == 'connector_credentials.json'
		monkeypatch.setenv('THUON_ENV', 'staging')
		assert credentials_path().name == 'connector_credentials.staging.json'
		monkeypatch.setenv('THUON_ENV', 'default')
		assert credentials_path().name == 'connector_credentials.json'
		monkeypatch.setenv('THUON_CONNECTOR_CREDENTIALS_FILE', '/tmp/somewhere/creds.json')
		assert credentials_path().name == 'creds.json'  # explicit override always wins


class TestJobWorker:
	def _load_worker(self):
		import importlib.util

		spec = importlib.util.spec_from_file_location(
			'job_worker', os.path.join(os.path.dirname(__file__), '..', '..', 'scripts', 'job_worker.py'))
		mod = importlib.util.module_from_spec(spec)
		spec.loader.exec_module(mod)
		return mod

	def test_executor_runs_capability_job(self):
		worker = self._load_worker()
		out = worker.execute_job({'kind': 'capability', 'target': 'calculator', 'params': {'expression': '6*7'}})
		assert out['capability'] == 'calculator' and out['result_status'] == 'success'

	def test_executor_rejects_chat_query(self):
		worker = self._load_worker()
		with pytest.raises(ValueError, match='needs the web server'):
			worker.execute_job({'kind': 'chat_query', 'target': 'hello', 'params': {}})

	def test_once_mode_with_empty_queue(self, tmp_path, monkeypatch):
		import json as _json
		import subprocess

		env = {**os.environ, 'THUON_CHAT_DATA_DIR': str(tmp_path)}
		proc = subprocess.run(
			[sys.executable, 'scripts/job_worker.py', '--once'],
			cwd=os.path.join(os.path.dirname(__file__), '..', '..'),
			capture_output=True, text=True, timeout=120, env=env)
		assert proc.returncode == 0, proc.stderr[-500:]
		summary = _json.loads(proc.stdout)
		assert summary['due'] == 0 and summary['results'] == []


class TestAiAgentNode:
	def _engine(self, replies):
		class _Fake:
			def __init__(self):
				self.replies = list(replies)
				self.prompts = []

			def generate_text(self, prompt):
				self.prompts.append(prompt)
				return self.replies.pop(0) if self.replies else '{"action":"finish","result":null}'

		return _Fake()

	def test_tool_then_finish(self):
		from capabilities.ai_agent import AiAgentCap

		engine = self._engine([
			'{"action":"tool","capability":"calculator","params":{"expression":"6*7"}}',
			'{"action":"finish","result":{"answer":42}}',
		])
		out = AiAgentCap(ai_engine=engine).run(task='compute 6*7', tools='calculator', max_steps=5)
		assert out['status'] == 'success' and out['finished'] is True
		assert out['result'] == {'answer': 42}
		assert 'calculator' in engine.prompts[0]

	def test_disallowed_tool_is_observed_not_executed(self):
		from capabilities.ai_agent import AiAgentCap

		engine = self._engine([
			'{"action":"tool","capability":"calculator","params":{"expression":"1+1"}}',
			'{"action":"finish","result":"gave-up"}',
		])
		out = AiAgentCap(ai_engine=engine).run(task='x', tools='data_table', max_steps=5)
		assert out['result'] == 'gave-up'
		assert 'not in the allowed list' in engine.prompts[1]

	def test_exhaustion_is_structured_error(self):
		from capabilities.ai_agent import AiAgentCap

		engine = self._engine(['{"action":"tool","capability":"calculator","params":{"expression":"1"}}'] * 5)
		out = AiAgentCap(ai_engine=engine).run(task='loop forever', tools='calculator', max_steps=2)
		assert out['status'] == 'error' and out['finished'] is False


class TestBrowserAutomation:
	def test_act_on_local_file_page(self, tmp_path):
		pytest.importorskip('playwright')
		from capabilities.browser_automation import BrowserAutomationCap

		page = tmp_path / 'page.html'
		page.write_text(
			'<html><head><title>Counter</title></head><body>'
			'<button id="go" onclick="document.getElementById(\'out\').textContent = \'clicked\'">Go</button>'
			'<div id="out">waiting</div></body></html>', encoding='utf-8')
		out = BrowserAutomationCap().act(
			url=page.as_uri(),
			actions='[{"type":"click","selector":"#go"},{"type":"wait","ms":300}]')
		assert out['status'] == 'success', out
		assert out['title'] == 'Counter'
		assert 'clicked' in out['text']


class TestEnvStorePaths:
	def test_thuon_env_suffixes_store_paths(self, monkeypatch):
		monkeypatch.delenv('THUON_APPROVALS_DB', raising=False)
		monkeypatch.delenv('THUON_WEBHOOK_EVENTS_DB', raising=False)
		monkeypatch.delenv('THUON_DATA_TABLES_DB', raising=False)
		monkeypatch.delenv('THUON_ENV', raising=False)
		from capabilities.data_table import _db_path as dt_path
		from core.approvals import _default_db_path as appr_path
		from core.webhook_events import _default_db_path as whk_path

		assert appr_path().name == 'approvals.db'
		monkeypatch.setenv('THUON_ENV', 'staging')
		assert appr_path().name == 'approvals.staging.db'
		assert whk_path().name == 'webhook_events.staging.db'
		assert dt_path().name == 'data_tables.staging.db'


class TestChatAndFormTriggers:
	def _write(self, name, trigger_cap):
		path = PIPELINES_DIR / f'{name}.yaml'
		path.write_text(
			'name: ' + name + '\n'
			'description: trigger test\n'
			'steps:\n'
			'  - name: hook\n'
			f'    capability: {trigger_cap}\n'
			'    params: {}\n'
			'  - name: calc\n'
			'    capability: calculator\n'
			'    params:\n'
			"      expression: '{input.x}'\n", encoding='utf-8')
		return path

	def test_chat_trigger_runs_pipeline(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		path = self._write('visual-chat-test', 'chat_trigger')
		try:
			resp = client.post('/api/chat-triggers/visual-chat-test', json={'message': 'hi', 'x': '2+3'})
			assert resp.status_code == 200, resp.get_data(as_text=True)
			steps = resp.get_json()['steps']
			assert steps['hook']['trigger'] == 'chat' and steps['hook']['message'] == 'hi'
			assert steps['calc']['result'] == 5
			assert client.post('/api/chat-triggers/visual-chat-test', json={'text': 'yo', 'x': '1'}).status_code == 200
		finally:
			path.unlink(missing_ok=True)

	def test_form_trigger_page_and_submit(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		path = self._write('visual-form-test', 'form_trigger')
		try:
			page = client.get('/api/forms/visual-form-test')
			assert page.status_code == 200
			assert b'name="x"' in page.data
			resp = client.post('/api/forms/visual-form-test', data={'x': '4*5'})
			assert resp.status_code == 200
			assert b'20' in resp.data
			as_json = client.post('/api/forms/visual-form-test', json={'x': '1+1'})
			assert as_json.status_code == 200
			assert as_json.get_json()['steps']['calc']['result'] == 2
		finally:
			path.unlink(missing_ok=True)


class TestSingleTokenAuth:
	"""Personal single-user auth: one shared token (or none on loopback).
	There is intentionally no multi-user RBAC in Thuon."""

	def test_token_required_when_configured(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		monkeypatch.setenv('THUON_AUTH_TOKEN', 'personal-token')
		client = _create_test_app().test_client()
		assert client.get('/api/capabilities').status_code == 401
		assert client.get('/api/capabilities', headers={'X-API-Token': 'wrong'}).status_code == 401
		assert client.get('/api/capabilities', headers={'X-API-Token': 'personal-token'}).status_code == 200
		resp = client.post('/api/workflow/run', json={'name': 'x', 'dry_run': True, 'steps': [], 'edges': []},
		                   headers={'X-API-Token': 'personal-token'})
		assert resp.status_code != 401

	def test_open_when_no_token_configured(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		monkeypatch.delenv('THUON_AUTH_TOKEN', raising=False)
		client = _create_test_app().test_client()
		assert client.get('/api/capabilities').status_code == 200


class TestCodeNodeJavaScript:
	def test_javascript_output_and_stdout(self):
		import shutil

		if shutil.which('node') is None:
			pytest.skip('node not available')
		from capabilities.core_nodes import CodeNodeCap

		out = CodeNodeCap().run(
			code='console.log("hi"); output = input.items.reduce((a, b) => a + b, 0)',
			input='{"items": [1, 2, 3]}', language='javascript')
		assert out['status'] == 'success' and out['output'] == 6 and 'hi' in out['stdout']

	def test_javascript_error_is_structured(self):
		import shutil

		if shutil.which('node') is None:
			pytest.skip('node not available')
		from capabilities.core_nodes import CodeNodeCap

		out = CodeNodeCap().run(code='throw new Error("boom")', language='javascript')
		assert out['status'] == 'error' and 'boom' in out['error']


class TestDesktopAutomation:
	def test_act_executes_cua_calls(self, monkeypatch):
		import subprocess

		calls = []

		class _Done:
			returncode = 0
			stdout = '{"apps": [{"name": "Calculator"}]}'
			stderr = ''

		def fake_run(argv, capture_output=None, text=None, timeout=None):
			calls.append(argv)
			return _Done()

		monkeypatch.setattr('capabilities.desktop_automation.subprocess.run', fake_run)
		from capabilities.desktop_automation import DesktopAutomationCap

		out = DesktopAutomationCap().act(actions='[{"tool": "list_apps", "args": {}}]')
		assert out['status'] == 'success' and out['executed'] == 1
		assert calls and calls[0][1] == 'call' and calls[0][2] == 'list_apps'

	def test_missing_binary_is_structured(self, monkeypatch):
		monkeypatch.setattr('capabilities.desktop_automation.shutil.which', lambda _: None)
		from capabilities.desktop_automation import DesktopAutomationCap

		out = DesktopAutomationCap().act(actions='[{"tool": "list_apps", "args": {}}]')
		assert out['status'] == 'error'


class TestCheckpointParams:
	def test_params_roundtrip_and_old_db_migration(self, tmp_path):
		import sqlite3

		from core.pipeline_checkpoint_store import PipelineCheckpointStore

		db = tmp_path / 'ck.db'
		store = PipelineCheckpointStore(db)
		run_id = store.start_run('pipe', {'x': 1}, spec={'name': 'pipe', 'steps': []})
		store.save_step(run_id, 's1', 'calculator', {'result': 2}, 0.5, params={'expression': '1+1'})
		rows = PipelineCheckpointStore(db).get_step_results(run_id)
		assert rows['s1']['params'] == {'expression': '1+1'}
		assert rows['s1']['result'] == {'result': 2}

		# pre-params schema (no params column) migrates on open
		old_db = tmp_path / 'old.db'
		with sqlite3.connect(str(old_db)) as conn:
			conn.executescript(
				'CREATE TABLE runs (id TEXT PRIMARY KEY, pipeline_name TEXT, inputs TEXT, status TEXT, current_step TEXT, started_at REAL, updated_at REAL, error TEXT);'
				'CREATE TABLE step_results (id TEXT PRIMARY KEY, run_id TEXT, step_name TEXT, cap_name TEXT, result TEXT, elapsed REAL, completed_at REAL, UNIQUE(run_id, step_name));'
			)
		migrated = PipelineCheckpointStore(old_db)
		cols = {r[1] for r in migrated._db.execute('PRAGMA table_info(step_results)')}
		assert 'params' in cols


class TestHardening:
	def test_python_dunder_traversal_rejected(self):
		from capabilities.core_nodes import CodeNodeCap

		out = CodeNodeCap().run(code="output = ''.__class__.__mro__[1].__subclasses__()")
		assert out['status'] == 'error' and 'rejected' in out['error']

	def test_python_import_rejected(self):
		from capabilities.core_nodes import CodeNodeCap

		out = CodeNodeCap().run(code='import os\noutput = os.getcwd()')
		assert out['status'] == 'error' and 'imports are not allowed' in out['error']

	def test_javascript_require_rejected(self):
		import shutil

		if shutil.which('node') is None:
			pytest.skip('node not available')
		from capabilities.core_nodes import CodeNodeCap

		out = CodeNodeCap().run(code="output = require('fs').readFileSync('/etc/hosts', 'utf8')", language='javascript')
		assert out['status'] == 'error' and 'forbid require' in out['error']

	def test_metadata_host_blocked_without_network(self, monkeypatch):
		def boom(*a, **kw):
			raise AssertionError('network must not be called for blocked hosts')

		monkeypatch.setattr('capabilities.core_nodes.requests.request', boom)
		from capabilities.core_nodes import HttpRequestCap, PollSourceCap

		out = HttpRequestCap().request('GET', 'http://169.254.169.254/latest/meta-data/')
		assert out['status'] == 'error' and 'blocked host' in out['error']
		out = PollSourceCap().poll(url='http://metadata.google.internal/')
		assert out['status'] == 'error' and 'blocked host' in out['error']

	def test_redirect_to_blocked_host_stopped(self, monkeypatch):
		calls = []

		class _R:
			status_code = 302
			headers = {'Location': 'http://169.254.169.254/latest/'}
			text = ''

		def fake(method, url, **kw):
			calls.append(url)
			return _R()

		monkeypatch.setattr('capabilities.core_nodes.requests.request', fake)
		from capabilities.core_nodes import HttpRequestCap

		out = HttpRequestCap().request('GET', 'http://example.com/start')
		assert out['status'] == 'error' and 'blocked host' in out['error']
		assert len(calls) == 1  # never followed the redirect

	def test_desktop_malformed_action_is_error(self):
		from capabilities.desktop_automation import DesktopAutomationCap

		out = DesktopAutomationCap().act(actions='[{"nope": 1}]')
		assert out['status'] == 'error' and 'invalid action' in out['error']


class TestDemoEditorEndpoints:
	def test_editor_page_and_lists(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		page = client.get('/demo-editor')
		assert page.status_code == 200
		body = page.get_data(as_text=True)
		assert 'deRender' in body and 'deCapture' in body and 'Auto-zoom from clicks' in body and 'deTimeline' in body and '_renderTimeline' in body and 'dePlayhead' in body
		listing = client.get('/api/demo-captures')
		assert listing.status_code == 200 and 'captures' in listing.get_json()
		assert client.get('/api/demo-captures/no-such-dir/screenplay').status_code == 404

	def test_render_endpoint_rejects_bad_screenplay(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		bad = client.post('/api/demo-capture/render', json={'screenplay': {'version': 1, 'recording': {'path': '/nonexistent/x.webm'}, 'edit': {'clips': []}}})
		assert bad.status_code in (400, 404, 500)
		assert client.post('/api/demo-capture/render', json={}).status_code == 400
