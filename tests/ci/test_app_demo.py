"""Autonomous app demo: explore/moat/plan determinism + scriptable surfaces."""
import json
import os
import subprocess
from pathlib import Path
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))

ROOT = os.path.join(os.path.dirname(__file__), '..', '..')


def _fixture_repo(tmp_path):
	(tmp_path / 'thuon_platform' / 'capabilities').mkdir(parents=True)
	(tmp_path / 'thuon_platform' / 'capabilities' / 'agent_terminal.py').write_text(
		'"""Manage coding-agent terminal sessions with supervisor autopilot."""\nclass X: pass\n')
	(tmp_path / 'thuon_platform' / 'capabilities' / 'deep_researcher.py').write_text(
		'"""Multi-level deep research engine with PFCT provenance."""\nclass Y: pass\n')
	skill = tmp_path / 'thuon_platform' / 'skills' / 'demo'
	skill.mkdir(parents=True)
	(skill / 'SKILL.md').write_text(
		'---\nname: demo\ndescription: |\n  Record demos.\nthuon:\n  model_tier: fast\n---\n')
	(tmp_path / 'thuon_platform' / 'interfaces' / 'templates').mkdir(parents=True)
	(tmp_path / 'thuon_platform' / 'interfaces' / 'templates' / 'index.html').write_text('<html></html>')
	(tmp_path / 'thuon_platform' / 'data' / 'pipelines').mkdir(parents=True)
	(tmp_path / 'thuon_platform' / 'data' / 'pipelines' / 'blog.yaml').write_text('name: blog\n')
	(tmp_path / 'thuon_platform' / 'data' / 'connectors.json').write_text(
		json.dumps([{'id': 'gmail', 'name': 'Gmail', 'thuon_status': 'available'}]))
	(tmp_path / 'docs' / 'research' / 'topic1').mkdir(parents=True)
	(tmp_path / 'docs' / 'research' / 'topic1' / 'README.md').write_text('# t')
	return tmp_path


class TestExploreAndMoat:
	def test_explore_fixture_repo(self, tmp_path):
		from capabilities.app_demo import explore

		inv = explore(str(_fixture_repo(tmp_path)))
		assert inv['capability_count'] == 2
		assert inv['skill_count'] == 1
		assert inv['connector_count'] == 1
		assert inv['research_topics'] == 1
		assert 'index' in inv['pages']

	def test_moat_ranking_prefers_supervisor_embedding(self, tmp_path):
		from capabilities.app_demo import explore, identify_moat

		moat = identify_moat(explore(str(_fixture_repo(tmp_path))))
		labels = [m['moat'] for m in moat['moat']]
		assert any('supervisor' in x.lower() or 'supervision' in x.lower() for x in labels)
		assert moat['headline']


class TestPlan:
	def test_plan_scenes_shape(self, tmp_path):
		from capabilities.app_demo import explore, identify_moat, plan_demo

		inv = explore(str(_fixture_repo(tmp_path)))
		plan = plan_demo(inv, identify_moat(inv), base_url='http://127.0.0.1:9999', max_scenes=4)
		assert plan['status'] == 'success'
		assert plan['scene_count'] == 4
		assert plan['scenes'][0]['url'] == 'http://127.0.0.1:9999/'
		assert plan['scenes'][-1]['url'].endswith('/connectors')
		for s in plan['scenes']:
			assert s['voiceover'] and s['caption'] and s['actions']


class TestScriptableSurfaces:
	def test_pipeline_yaml_parses_and_references_capability(self):
		import yaml

		spec = yaml.safe_load(open(os.path.join(ROOT, 'thuon_platform', 'data', 'pipelines', 'app_demo.yaml')))
		assert spec['name'] == 'app_demo'
		assert spec['steps'][0]['capability'] == 'app_demo'
		assert '{input.goal}' in spec['steps'][0]['params']['goal']

	def test_cli_plan_only(self):
		proc = subprocess.run(
			['uv', 'run', 'python', 'scripts/app_demo.py', '--plan-only', '--max-scenes', '2',
			 '--base-url', 'http://127.0.0.1:5111'],
			cwd=ROOT, capture_output=True, text=True, timeout=240)
		assert proc.returncode == 0, proc.stderr[-500:]
		out = json.loads(proc.stdout)
		assert out['status'] == 'success'
		assert out['scene_count'] == 2
		assert out['moat']['moat']


class TestExecuteFleshedOut:
	def _fakes(self, monkeypatch, tmp_path):
		from pathlib import Path as _P

		class _FakeCapture:
			def __init__(self, *a, **kw):
				self.recorded = []

			def record(self, url, duration_s=7, actions=''):
				self.recorded.append((url, duration_s))
				if 'bad' in str(url):
					return {'status': 'error', 'error': 'boom', 'notes': ['nav timeout']}
				return {'status': 'success', 'file': f'{url}.webm'}

			def edit(self, file, captions=''):
				return {'status': 'success', 'file': str(file) + '.edited'}

			def build_guide(self, goal, scenes_json, project_id=''):
				return {'artifact_id': 'art-1'}

		fake = _FakeCapture()
		monkeypatch.setattr('capabilities.demo_capture.DemoCapture', lambda *a, **kw: fake)

		def _tts(text, voice='', engine=''):
			return {'status': 'success', 'path': str(tmp_path / 'vo.mp3'), 'engine': 'say'} if text else {'status': 'error'}

		monkeypatch.setattr('capabilities.app_demo._synthesize', _tts)
		monkeypatch.setattr('core.demo_capture_engine.mux_narration',
							lambda src, audio, dest: _P(dest).write_bytes(b'x') or str(dest))
		monkeypatch.setattr('core.demo_capture_engine.concat_videos',
							lambda files, dest: _P(dest).write_bytes(b'y') or {'backend': 'native', 'file': str(dest)})
		return fake

	def test_execute_custom_scenes_partial_and_guide(self, tmp_path, monkeypatch):
		import json as _json

		fake = self._fakes(monkeypatch, tmp_path)
		from capabilities.app_demo import AppDemo

		scenes = [
			{'url': 'http://x/bad', 'title': 'Bad', 'caption': 'bad cap',
			 'voiceover': 'one two three four five six seven eight nine ten eleven twelve thirteen'},
			{'url': 'http://x/good', 'title': 'Good', 'caption': 'good cap', 'voiceover': 'short'},
		]
		out = AppDemo().execute(scenes_json=_json.dumps(scenes), duration_s=2)
		assert out['status'] == 'success'
		assert out['partial'] is True and out['failed_scenes'] == ['Bad']
		assert out['narrated_scenes'] == 1
		# narration-aware duration: 13 words -> int(13/2.5)+1 = 6s for the bad scene
		assert fake.recorded[0][1] >= 6
		guide = Path(out['guide_file'])
		assert guide.is_file() and 'Bad' in guide.read_text()

	def test_execute_invalid_scenes_json(self, tmp_path, monkeypatch):
		self._fakes(monkeypatch, tmp_path)
		from capabilities.app_demo import AppDemo

		out = AppDemo().execute(scenes_json='{oops')
		assert out['status'] == 'error' and 'scenes_json' in out['error']


class TestGenericRepoAndGoalPicks:
	def test_explore_generic_repo(self, tmp_path):
		(tmp_path / 'README.md').write_text('# My Tool\n\nDoes things.\n')
		(tmp_path / 'package.json').write_text('{}')
		from capabilities.app_demo import explore, identify_moat

		inv = explore(str(tmp_path))
		assert inv['capability_count'] == 0
		assert inv['readme_title'] == 'My Tool'
		moat = identify_moat(inv)
		assert 'My Tool' in moat['headline']

	def test_goal_ranks_demo_capture_first(self):
		from capabilities.app_demo import identify_moat, plan_demo

		inv = {'capabilities': [
			{'module': 'lead_discovery', 'summary': 'Find leads and prospects'},
			{'module': 'demo_capture', 'summary': 'Record product demos'},
			{'module': 'deep_researcher', 'summary': 'Deep research reports'},
		], 'capability_count': 3, 'research_topics': 0}
		plan = plan_demo(inv, identify_moat(inv), goal='record a video demo for leads', max_scenes=4)
		highlights = [s['capability'] for s in plan['scenes'][1:-1]]
		assert highlights[0] == 'demo_capture'


class TestSemanticScenesAndAiMoat:
	def test_capability_scene_fills_real_field(self):
		from capabilities.app_demo import identify_moat, plan_demo

		inv = {'capabilities': [{'module': 'deep_researcher', 'summary': 'Deep research reports'}],
			   'capability_count': 1, 'research_topics': 0}
		plan = plan_demo(inv, identify_moat(inv), goal='', max_scenes=3)
		highlight = plan['scenes'][1]
		fills = [a for a in highlight['actions'] if a['type'] == 'fill']
		assert fills and 'AI workflow automation market' in fills[0]['text']
		assert plan['scenes'][0]['actions'][1]['selector'] == 'a[href="/capabilities"]'

	def test_ai_moat_ranking_overrides_keywords(self):
		import json as _json

		class _Engine:
			def generate_text(self, prompt):
				assert 'Candidates' in prompt
				return _json.dumps({'ranking': [
					{'moat': 'Deep-research protocol (PFCT) with archived, hash-verified evidence trails', 'score': 91},
					{'moat': 'Local-first data gravity: chats, runs, artifacts and KB live on the operator machine', 'score': 40},
					{'moat': 'Workflow embedding: work products land in the repo (docs/specs, docs/plans) and compound', 'score': 10},
				], 'headline': 'AI-ranked headline'})

		from capabilities.app_demo import AppDemo

		inv = {'capabilities': [{'module': 'agent_terminal', 'summary': 'agent terminal supervisor autopilot'}],
			   'capability_count': 1, 'research_topics': 2}
		out = AppDemo(ai_engine=_Engine()).identify_moat(_json.dumps(inv))
		assert out['ranking'] == 'ai' and out['headline'] == 'AI-ranked headline'
		assert out['moat'][0]['score'] == 91

	def test_ai_moat_falls_back_on_garbage(self):
		class _Engine:
			def generate_text(self, prompt):
				return 'not json at all'

		from capabilities.app_demo import AppDemo

		inv = {'capabilities': [{'module': 'agent_terminal', 'summary': 'agent terminal supervisor autopilot'}],
			   'capability_count': 1, 'research_topics': 0}
		out = AppDemo(ai_engine=_Engine()).identify_moat(__import__('json').dumps(inv))
		assert out.get('ranking') is None and out['moat']


class TestParallelExecute:
	def test_scenes_record_concurrently(self, tmp_path, monkeypatch):
		import json as _json
		import threading
		from pathlib import Path as _P

		barrier = threading.Barrier(3)

		class _FakeCapture:
			def __init__(self, *a, **kw):
				pass

			def record(self, url, duration_s=7, actions=''):
				try:
					barrier.wait(timeout=15)
				except threading.BrokenBarrierError:
					return {'status': 'error', 'error': 'barrier broken (ran sequentially)'}
				return {'status': 'success', 'file': f'{url}.webm'}

			def edit(self, file, captions=''):
				return {'status': 'success', 'file': str(file) + '.edited'}

		monkeypatch.setattr('capabilities.demo_capture.DemoCapture', _FakeCapture)
		monkeypatch.setattr('capabilities.app_demo._synthesize',
							lambda text, voice='', engine='': {'status': 'success', 'path': str(tmp_path / 'vo.mp3'), 'engine': 'say'})
		monkeypatch.setattr('core.demo_capture_engine.mux_narration',
							lambda src, audio, dest: _P(dest).write_bytes(b'x') or str(dest))
		monkeypatch.setattr('core.demo_capture_engine.concat_videos',
							lambda files, dest: _P(dest).write_bytes(b'y') or {'backend': 'native'})
		from capabilities.app_demo import AppDemo

		scenes = [{'url': f'http://x/{i}', 'title': f'S{i}', 'caption': 'c', 'voiceover': 'hello'} for i in range(3)]
		out = AppDemo().execute(scenes_json=_json.dumps(scenes), duration_s=1)
		assert out['status'] == 'success' and out['partial'] is False
		assert out['scene_count'] == 3 and out['narrated_scenes'] == 3


class TestRenderFailExclusion:
	def test_render_failed_scene_excluded_from_demo(self, tmp_path, monkeypatch):
		import json as _json

		from tests.ci.test_app_demo import TestExecuteFleshedOut

		helper = TestExecuteFleshedOut()
		fake = helper._fakes(monkeypatch, tmp_path)
		orig_record = fake.record

		def record2(url, duration_s=7, actions=''):
			out = orig_record(url, duration_s=duration_s, actions=actions)
			if 'broken' in str(url):
				out = {**out, 'render': {'ok': False, 'reason': 'http 404'}}
			return out

		fake.record = record2
		from capabilities.app_demo import AppDemo

		scenes = [
			{'url': 'http://x/broken', 'title': 'Broken', 'caption': 'b', 'voiceover': 'voice'},
			{'url': 'http://x/good', 'title': 'Good', 'caption': 'g', 'voiceover': 'voice'},
		]
		out = AppDemo().execute(scenes_json=_json.dumps(scenes), duration_s=2)
		assert out['status'] == 'success' and out['partial'] is True
		assert out['failed_scenes'] == ['Broken']
		bad = [s for s in out['scenes'] if s.get('title') == 'Broken'][0]
		assert 'render failed: http 404' in bad['record_error']
		# final concat only received the good scene: narrated list has one entry
		assert out['narrated_scenes'] == 1


class TestSemanticScripts:
	def test_calculator_scene_clicks_run(self):
		from capabilities.app_demo import _scene_actions

		actions = _scene_actions('capability', 'calculator', 'http://127.0.0.1:5111')
		types = [(a['type'], a.get('selector', '')) for a in actions]
		assert ('fill', '#capForm [name="expression"]') in types
		assert ('click', '#runBtn') in types

	def test_demo_capture_scene_fills_target_url(self):
		from capabilities.app_demo import _scene_actions

		actions = _scene_actions('capability', 'demo_capture', 'http://127.0.0.1:5111')
		fills = [a for a in actions if a['type'] == 'fill']
		assert fills and fills[0]['text'] == 'http://127.0.0.1:5111'

	def test_google_workspace_scene_never_fills(self):
		from capabilities.app_demo import _scene_actions

		actions = _scene_actions('capability', 'google_workspace', 'http://127.0.0.1:5111')
		assert all(a['type'] != 'fill' for a in actions)
