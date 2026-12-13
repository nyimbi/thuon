# tests/ci/test_workflow_builder.py
"""Visual workflow IDE backend + pinned capabilities + capabilities cards."""

import os
import shutil
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))

PIPELINES_DIR = Path(__file__).resolve().parents[2] / 'thuon_platform' / 'data' / 'pipelines'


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
	"""Fires after_step hooks in spec order, like the real runner."""
	def __init__(self, platform, hooks=None, checkpoint_store=None):
		self._hooks = hooks
		self.seen_order = []

	def run(self, spec, inputs):
		from core.pipeline_hooks import StepEvent
		for step in spec.get('steps', []):
			self.seen_order.append(step['name'])
			if self._hooks:
				self._hooks.fire_after(StepEvent(
					pipeline_name=spec.get('name', ''), step_name=step['name'],
					cap_name=step['capability'], params=step.get('params') or {},
					result={'result': step['name']}, elapsed=0.01,
				))
		return {'result': 'done'}


class TestWorkflowRun:
	def test_topological_order_and_hooks(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		body = {
			'name': 'chain_test',
			'steps': [
				{'id': 'c', 'label': 'Step C', 'capability': 'calculator', 'params': {'expression': '3'}},
				{'id': 'a', 'label': 'Step A', 'capability': 'calculator', 'params': {'expression': '1'}},
				{'id': 'b', 'label': 'Step B', 'capability': 'calculator', 'params': {'expression': '2'}},
			],
			'edges': [{'from': 'a', 'to': 'b'}, {'from': 'b', 'to': 'c'}],
		}
		with patch('core.pipeline_runner.PipelineRunner', _FakeRunner):
			resp = client.post('/api/workflow/run', json=body)
		assert resp.status_code == 200, resp.get_data(as_text=True)
		steps = resp.get_json()['steps']
		assert list(steps.keys()) == ['step_a', 'step_b', 'step_c']

	def test_cycle_rejected(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		resp = client.post('/api/workflow/run', json={
			'steps': [
				{'id': 'a', 'label': 'A', 'capability': 'calculator', 'params': {}},
				{'id': 'b', 'label': 'B', 'capability': 'calculator', 'params': {}},
			],
			'edges': [{'from': 'a', 'to': 'b'}, {'from': 'b', 'to': 'a'}],
		})
		assert resp.status_code == 400
		assert 'cycle' in resp.get_json()['error'].lower()

	def test_unknown_capability_rejected(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		resp = client.post('/api/workflow/run', json={
			'steps': [{'id': 'x', 'label': 'X', 'capability': 'no_such_cap', 'params': {}}],
			'edges': [],
		})
		assert resp.status_code == 400

	def test_dry_run_validates_without_executing(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		body = {
			'name': 'dry_chain', 'dry_run': True,
			'steps': [
				{'id': 'a', 'label': 'First Calc', 'capability': 'calculator', 'params': {'expression': '20 + 22'}},
				{'id': 'b', 'label': 'Second Calc', 'capability': 'calculator', 'params': {'expression': '{steps.first_calc.result} * 2'}},
				{'id': 'c', 'label': 'Leads', 'capability': 'lead_discovery', 'params': {}},
			],
			'edges': [{'from': 'a', 'to': 'b'}],
		}
		with patch('core.pipeline_runner.PipelineRunner', side_effect=AssertionError('dry run must not execute')):
			resp = client.post('/api/workflow/run', json=body)
		assert resp.status_code == 200, resp.get_data(as_text=True)
		d = resp.get_json()
		assert d['dry_run'] is True
		assert d['elapsed'] == 0
		names = [s['name'] for s in d['steps']]
		assert names.index('first_calc') < names.index('second_calc')  # edge order respected
		assert set(names) == {'first_calc', 'second_calc', 'leads'}
		assert d['valid'] is False  # lead_discovery is missing required params
		leads = next(s for s in d['steps'] if s['name'] == 'leads')
		assert 'offer_description' in leads['missing_required']
		assert 'first_calc.result' in next(s for s in d['steps'] if s['name'] == 'second_calc')['references']


class TestScaffoldScript:
	def test_scaffold_generates_capability_and_snippets(self, tmp_path):
		import subprocess
		script = Path(__file__).resolve().parents[2] / 'thuon_platform' / 'scripts' / 'scaffold_capability.py'
		out_dir = tmp_path / 'capabilities'
		proc = subprocess.run(
			[sys.executable, str(script), 'lead_scorer', 'Score inbound leads', '--method', 'score', '--out-dir', str(out_dir)],
			capture_output=True, text=True, timeout=60,
		)
		assert proc.returncode == 0, proc.stderr
		text = (out_dir / 'lead_scorer.py').read_text()
		assert 'class LeadScorer' in text
		assert 'def score(self, topic: str)' in text
		assert '\t' in text  # tabs, per house style
		assert 'CAPABILITY_REGISTRY' in proc.stdout
		assert "'lead_scorer': {" in proc.stdout


class TestWorkflowSaveLoad:
	def test_save_load_roundtrip(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		yaml_path = PIPELINES_DIR / 'visual-test-wf.yaml'
		layout_path = PIPELINES_DIR / 'visual-test-wf.builder.json'
		try:
			resp = client.post('/api/workflow/save', json={
				'name': 'Visual Test WF',
				'steps': [{'id': 'n1', 'label': 'Calc Step', 'capability': 'calculator', 'params': {'expression': '1+1'}}],
				'edges': [],
				'layout': {'nodes': [{'id': 'n1', 'label': 'Calc Step', 'x': 120, 'y': 80}], 'edges': []},
			})
			assert resp.status_code == 201, resp.get_data(as_text=True)
			assert yaml_path.exists() and layout_path.exists()
			loaded = client.get('/api/workflow/visual-test-wf').get_json()
			assert loaded['steps'][0]['capability'] == 'calculator'
			assert loaded['steps'][0]['name'] == 'calc_step'
			assert loaded['layout']['nodes'][0]['x'] == 120
			assert 'visual-test-wf' in client.get('/api/workflows').get_json()['workflows']
		finally:
			yaml_path.unlink(missing_ok=True)
			layout_path.unlink(missing_ok=True)
			shutil.rmtree(yaml_path.parent / '.versions' / yaml_path.stem, ignore_errors=True)


class TestWorkflowConnectorMethods:
	"""Connectors composite in the builder via named methods (reads in,
	writes out) — validation follows the method's signature, and the
	method survives save -> YAML -> load."""

	def test_dry_run_validates_against_named_method(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		body = {
			'name': 'meet_chain', 'dry_run': True,
			'steps': [
				{'id': 'a', 'label': 'Inbox', 'capability': 'google_workspace', 'method': 'gmail_list', 'params': {'query': 'inbox'}},
				{'id': 'b', 'label': 'Book', 'capability': 'google_workspace', 'method': 'calendar_create_meeting',
				 'params': {'summary': 'Sprint review'}},
			],
			'edges': [{'from': 'a', 'to': 'b'}],
		}
		resp = client.post('/api/workflow/run', json=body)
		assert resp.status_code == 200, resp.get_data(as_text=True)
		d = resp.get_json()
		plan = {s['label']: s for s in d['steps']}
		# gmail_list's required set is empty; calendar_create_meeting needs start+end.
		assert plan['Inbox']['missing_required'] == []
		assert plan['Book']['missing_required'] == ['start', 'end']
		assert d['valid'] is False

	def test_unknown_or_unselectable_method_rejected(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		for step in (
			{'id': 'a', 'label': 'X', 'capability': 'google_workspace', 'method': 'nope_method', 'params': {}},
			{'id': 'a', 'label': 'X', 'capability': 'calculator', 'method': 'gmail_send', 'params': {}},
		):
			resp = client.post('/api/workflow/run', json={'name': 'bad', 'dry_run': True, 'steps': [step], 'edges': []})
			assert resp.status_code == 400, (step, resp.get_data(as_text=True))

	def test_save_load_preserves_method(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		yaml_path = PIPELINES_DIR / 'visual-meet-wf.yaml'
		layout_path = PIPELINES_DIR / 'visual-meet-wf.builder.json'
		try:
			resp = client.post('/api/workflow/save', json={
				'name': 'Visual Meet WF',
				'steps': [
					{'id': 'n1', 'label': 'Book', 'capability': 'zoom_meetings', 'method': 'create_meeting',
					 'params': {'topic': 'Demo', 'duration_min': 30}},
				],
				'edges': [],
			})
			assert resp.status_code == 201, resp.get_data(as_text=True)
			text = yaml_path.read_text()
			assert 'method: create_meeting' in text
			loaded = client.get('/api/workflow/visual-meet-wf').get_json()
			assert loaded['steps'][0]['method'] == 'create_meeting'
			assert loaded['steps'][0]['params']['topic'] == 'Demo'
		finally:
			yaml_path.unlink(missing_ok=True)
			layout_path.unlink(missing_ok=True)
			shutil.rmtree(yaml_path.parent / '.versions' / yaml_path.stem, ignore_errors=True)

	def test_workflow_page_exposes_method_picker(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		html = client.get('/workflow').get_data(as_text=True)
		for marker in ('_METHODS', 'nodeMethod', 'calendar_create_meeting', 'gmail_send', 'create_meeting', 'online_meeting_create', 'edgeDelay', 'delay_before_s', '_incomingDelay', 'nodeWhen', 'nodeOnFalse', 'Run only when', 'nodeWindow', 'wfActiveWindow', 'active_window', 'wfEnvironment', 'chat_trigger', 'form_trigger', 'ai_agent', 'nodeRetryAttempts', 'nodeForEach', 'wfOnError', 'continue_on_error'):
			assert marker in html, marker


class TestWorkflowTransitionDelays:
	"""Connection timings: edge delay_s becomes the target step's
	delay_before_s in dry-run plans and saved YAML."""

	def _client(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		return _create_test_app().test_client()

	def test_edge_delay_flows_into_dry_run_plan(self, tmp_path, monkeypatch):
		client = self._client(tmp_path, monkeypatch)
		body = {
			'name': 'timed_chain', 'dry_run': True,
			'steps': [
				{'id': 'a', 'label': 'Step A', 'capability': 'calculator', 'params': {'expression': '1'}},
				{'id': 'b', 'label': 'Step B', 'capability': 'calculator', 'params': {'expression': '2'}},
				{'id': 'c', 'label': 'Step C', 'capability': 'calculator', 'params': {'expression': '3'}},
			],
			'edges': [{'from': 'a', 'to': 'b', 'delay_s': 45}, {'from': 'b', 'to': 'c', 'delay_s': 'oops'}],
		}
		resp = client.post('/api/workflow/run', json=body)
		assert resp.status_code == 200, resp.get_data(as_text=True)
		plan = {s['label']: s for s in resp.get_json()['steps']}
		assert plan['Step A']['delay_before_s'] == 0
		assert plan['Step B']['delay_before_s'] == 45
		assert plan['Step C']['delay_before_s'] == 0  # garbage clamps to 0, never errors

	def test_saved_yaml_carries_delay_before_s(self, tmp_path, monkeypatch):
		client = self._client(tmp_path, monkeypatch)
		yaml_path = PIPELINES_DIR / 'visual-timed-wf.yaml'
		layout_path = PIPELINES_DIR / 'visual-timed-wf.builder.json'
		try:
			resp = client.post('/api/workflow/save', json={
				'name': 'Visual Timed WF',
				'steps': [
					{'id': 'n1', 'label': 'First', 'capability': 'calculator', 'params': {'expression': '1'}},
					{'id': 'n2', 'label': 'Second', 'capability': 'calculator', 'params': {'expression': '2'}},
				],
				'edges': [{'from': 'n1', 'to': 'n2', 'delay_s': 30}],
			})
			assert resp.status_code == 201, resp.get_data(as_text=True)
			assert 'delay_before_s' in yaml_path.read_text()
			loaded = client.get('/api/workflow/visual-timed-wf').get_json()
			by_name = {s['name']: s for s in loaded['steps']}
			assert by_name['second']['delay_before_s'] == 30
		finally:
			yaml_path.unlink(missing_ok=True)
			layout_path.unlink(missing_ok=True)
			shutil.rmtree(yaml_path.parent / '.versions' / yaml_path.stem, ignore_errors=True)


class TestWorkflowConditions:
	"""when/on_false: dry-run plans carry them, saved YAML preserves them."""

	def _client(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		return _create_test_app().test_client()

	def test_dry_run_plan_carries_when_and_on_false(self, tmp_path, monkeypatch):
		client = self._client(tmp_path, monkeypatch)
		body = {'name': 'choice', 'dry_run': True, 'steps': [
			{'id': 'a', 'label': 'Check', 'capability': 'calculator', 'params': {'expression': '1'}},
			{'id': 'b', 'label': 'Gate', 'capability': 'calculator', 'when': '{steps.check.result} > 0',
			 'on_false': 'stop', 'params': {'expression': '2'}},
		], 'edges': [{'from': 'a', 'to': 'b'}]}
		resp = client.post('/api/workflow/run', json=body)
		assert resp.status_code == 200, resp.get_data(as_text=True)
		plan = {s['label']: s for s in resp.get_json()['steps']}
		assert plan['Gate']['when'] == '{steps.check.result} > 0'
		assert plan['Gate']['on_false'] == 'stop'

	def test_invalid_on_false_rejected(self, tmp_path, monkeypatch):
		client = self._client(tmp_path, monkeypatch)
		body = {'name': 'bad', 'dry_run': True, 'steps': [
			{'id': 'a', 'label': 'X', 'capability': 'calculator', 'when': 'True', 'on_false': 'explode', 'params': {'expression': '1'}},
		], 'edges': []}
		resp = client.post('/api/workflow/run', json=body)
		assert resp.status_code == 400

	def test_saved_yaml_preserves_when_stop(self, tmp_path, monkeypatch):
		client = self._client(tmp_path, monkeypatch)
		yaml_path = PIPELINES_DIR / 'visual-gated-wf.yaml'
		layout_path = PIPELINES_DIR / 'visual-gated-wf.builder.json'
		try:
			resp = client.post('/api/workflow/save', json={
				'name': 'Visual Gated WF',
				'steps': [
					{'id': 'n1', 'label': 'Gate', 'capability': 'calculator', 'when': '{input.go} == true',
					 'on_false': 'stop', 'params': {'expression': '1'}},
				],
				'edges': [],
			})
			assert resp.status_code == 201, resp.get_data(as_text=True)
			text = yaml_path.read_text()
			assert 'when:' in text and 'on_false: stop' in text
			loaded = client.get('/api/workflow/visual-gated-wf').get_json()
			assert loaded['steps'][0]['when'] == '{input.go} == true'
			assert loaded['steps'][0]['on_false'] == 'stop'
		finally:
			yaml_path.unlink(missing_ok=True)
			layout_path.unlink(missing_ok=True)
			shutil.rmtree(yaml_path.parent / '.versions' / yaml_path.stem, ignore_errors=True)


class TestWorkflowActiveWindows:
	def _client(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		return _create_test_app().test_client()

	def test_invalid_windows_rejected(self, tmp_path, monkeypatch):
		client = self._client(tmp_path, monkeypatch)
		base = {'name': 'bad', 'dry_run': True, 'steps': [
			{'id': 'a', 'label': 'X', 'capability': 'calculator', 'params': {'expression': '1'}},
		], 'edges': []}
		assert client.post('/api/workflow/run', json={**base, 'active_window': 'soon'}).status_code == 400
		bad_step = {'name': 'bad', 'dry_run': True, 'steps': [
			{'id': 'a', 'label': 'X', 'capability': 'calculator', 'active_window': '25:00-26:00', 'params': {'expression': '1'}},
		], 'edges': []}
		assert client.post('/api/workflow/run', json=bad_step).status_code == 400
		bad_env = {'name': 'bad', 'dry_run': True, 'environment': '!!!', 'steps': [
			{'id': 'a', 'label': 'X', 'capability': 'calculator', 'params': {'expression': '1'}},
		], 'edges': []}
		assert client.post('/api/workflow/run', json=bad_env).status_code == 400

	def test_dry_run_and_save_carry_windows(self, tmp_path, monkeypatch):
		client = self._client(tmp_path, monkeypatch)
		body = {'name': 'windowed', 'dry_run': True, 'active_window': '08:00-11:00', 'steps': [
			{'id': 'a', 'label': 'Morning', 'capability': 'calculator', 'active_window': '08:00-11:00', 'params': {'expression': '1'}},
		], 'edges': []}
		resp = client.post('/api/workflow/run', json=body)
		assert resp.status_code == 200, resp.get_data(as_text=True)
		d = resp.get_json()
		assert d['active_window'] == '08:00-11:00'
		assert d['steps'][0]['active_window'] == '08:00-11:00'
		yaml_path = PIPELINES_DIR / 'visual-window-wf.yaml'
		layout_path = PIPELINES_DIR / 'visual-window-wf.builder.json'
		try:
			resp = client.post('/api/workflow/save', json={
				'name': 'Visual Window WF', 'active_window': '08:00-11:00',
				'steps': [{'id': 'n1', 'label': 'Morning', 'capability': 'calculator',
						   'active_window': '08:00-11:00', 'params': {'expression': '1'}}],
				'edges': []})
			assert resp.status_code == 201, resp.get_data(as_text=True)
			text = yaml_path.read_text()
			assert text.count('active_window') == 2  # flow-level + step-level
			loaded = client.get('/api/workflow/visual-window-wf').get_json()
			assert loaded['active_window'] == '08:00-11:00'
			assert loaded['steps'][0]['active_window'] == '08:00-11:00'
		finally:
			yaml_path.unlink(missing_ok=True)
			layout_path.unlink(missing_ok=True)
			shutil.rmtree(yaml_path.parent / '.versions' / yaml_path.stem, ignore_errors=True)


class TestWorkflowRetryAndLoop:
	def _client(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		return _create_test_app().test_client()

	def test_dry_run_carries_retry_foreach_continue(self, tmp_path, monkeypatch):
		client = self._client(tmp_path, monkeypatch)
		body = {'name': 'robust', 'dry_run': True, 'on_error_pipeline': 'err_handler', 'steps': [
			{'id': 'a', 'label': 'Flaky', 'capability': 'calculator',
			 'retry': {'max_attempts': 3, 'delay_s': 5, 'backoff': 'exponential'},
			 'continue_on_error': True, 'for_each': '{steps.src.items}',
			 'params': {'expression': '1'}},
		], 'edges': []}
		resp = client.post('/api/workflow/run', json=body)
		assert resp.status_code == 200, resp.get_data(as_text=True)
		d = resp.get_json()
		assert d['on_error_pipeline'] == 'err_handler'
		step = d['steps'][0]
		assert step['retry'] == {'max_attempts': 3, 'delay_s': 5.0, 'backoff': 'exponential'}
		assert step['continue_on_error'] is True
		assert step['for_each'] == '{steps.src.items}'

	def test_save_yaml_carries_retry_foreach_on_error(self, tmp_path, monkeypatch):
		client = self._client(tmp_path, monkeypatch)
		yaml_path = PIPELINES_DIR / 'visual-robust-wf.yaml'
		layout_path = PIPELINES_DIR / 'visual-robust-wf.builder.json'
		try:
			resp = client.post('/api/workflow/save', json={
				'name': 'Visual Robust WF', 'on_error_pipeline': 'err handler!',
				'steps': [{'id': 'n1', 'label': 'Flaky', 'capability': 'calculator',
						   'retry': {'max_attempts': 2, 'delay_s': 3, 'backoff': 'fixed'},
						   'continue_on_error': True, 'for_each': '{input.items}',
						   'params': {'expression': '1'}}],
				'edges': []})
			assert resp.status_code == 201, resp.get_data(as_text=True)
			text = yaml_path.read_text()
			assert 'retry:' in text and 'for_each:' in text and 'continue_on_error: true' in text
			assert 'on_error_pipeline: errhandler' in text  # sanitized to [A-Za-z0-9_.-]
			loaded = client.get('/api/workflow/visual-robust-wf').get_json()
			assert loaded['steps'][0]['retry']['max_attempts'] == 2
			assert loaded['steps'][0]['for_each'] == '{input.items}'
		finally:
			yaml_path.unlink(missing_ok=True)
			layout_path.unlink(missing_ok=True)
			shutil.rmtree(yaml_path.parent / '.versions' / yaml_path.stem, ignore_errors=True)


class TestWorkflowPageAndPins:
	def test_workflow_page_has_canvas_palette_inspector(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		html = client.get('/workflow').get_data(as_text=True)
		for marker in ('id="canvasWrap"', 'id="inspector"', 'id="edgeLayer"', 'id="wfRun"', 'id="wfDry"', 'lead_discovery'):
			assert marker in html, marker
		# No duplicated palette: capabilities come from the sidebar (draggable).
		assert 'id="paletteList"' not in html
		assert 'nodeParamsForm' in html  # inspector renders the real capability form
		# Temp connection curve must end exactly at the cursor (no port offset).
		assert ("tempTo.y + PORT_Y" not in html) and ("tempTo.y + ', ' + tempTo.x" in html)
		assert 'wf-edge-hit' in html  # fat invisible hit area so connections are clickable
		assert 'activityDots' in html  # run/dry-run progress indicator
		home = client.get('/').get_data(as_text=True)
		assert 'data-capability="lead_discovery"' in home
		assert 'draggable="true"' in home

	def test_capabilities_cards_pinned_and_use_when(self, tmp_path, monkeypatch):
		monkeypatch.setenv('THUON_CHAT_DATA_DIR', str(tmp_path))
		client = _create_test_app().test_client()
		page = client.get('/capabilities').get_data(as_text=True)
		assert 'Use when:' in page
		assert 'data-pin="lead_discovery"' in page
		assert 'id="pinnedSec"' in page
		home = client.get('/').get_data(as_text=True)
		assert 'id="sbPinnedSec"' in home
		assert 'ThuonPins' in home
		assert 'id="sbCapSearch"' in home
		assert 'Search capabilities…' in home
		assert "location.href = '/capabilities?q='" in home
		caps_q = client.get('/capabilities?q=lead').get_data(as_text=True)
		assert 'applyCapFilter' in caps_q
		cap = client.get('/capability/lead_discovery').get_data(as_text=True)
		assert 'id="pinCapBtn"' in cap
