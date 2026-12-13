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


class TestActionsAndFlow:
	def test_parse_actions_validates(self):
		from capabilities.demo_capture import _parse_actions

		assert _parse_actions('[{"type":"click","selector":"#a"}]')[0]['selector'] == '#a'
		with pytest.raises(ValueError):
			_parse_actions('[{"type":"explode"}]')
		with pytest.raises(ValueError):
			_parse_actions('not json')
		with pytest.raises(ValueError):
			_parse_actions('[{"type":"click"}]')  # missing selector

	def test_flow_bad_start_command_errors_and_cleans_up(self, monkeypatch):
		out = DemoCapture().flow(
			goal='demo', url='http://127.0.0.1:8799/',
			start_command='python3 -c "import sys; sys.exit(3)"',
			ready_timeout_s=5)
		assert out['status'] == 'error'
		assert 'exited early' in out['error']

	def test_flow_invalid_actions_rejected_before_start(self):
		with pytest.raises(ValueError):
			DemoCapture().flow(goal='demo', url='http://127.0.0.1:8799/', actions='[{"type":"nope"}]')


class TestCaptionRendering:
	def test_caption_png_wraps_and_fits(self, tmp_path):
		from core.demo_capture_engine import _caption_png

		out = _caption_png('One chat surface over every capability', 1280, tmp_path / 'c.png')
		from PIL import Image

		w, h = Image.open(out).size
		assert w <= 1280 and h <= 120  # one or two lines, not one word per line


class TestCursorJournal:
	def test_run_actions_records_events_with_positions(self):
		from capabilities.demo_capture import _run_actions

		class FakeBox:
			def bounding_box(self, timeout=None):
				return {'x': 100, 'y': 50, 'width': 80, 'height': 30}

		class FakeLocator:
			first = FakeBox()

			def bounding_box(self, timeout=None):
				return {'x': 100, 'y': 50, 'width': 80, 'height': 30}

		class FakePage:
			def __init__(self):
				self.clicked = []

			def locator(self, sel):
				return FakeLocator()

			def click(self, sel, timeout=None):
				self.clicked.append(sel)

			def wait_for_timeout(self, ms):
				pass

		page = FakePage()
		notes = _run_actions(page, [{'type': 'click', 'selector': '#go'}])
		assert notes == []
		assert page.clicked == ['#go']
		events = _run_actions.last_events
		moves = [e for e in events if e['type'] == 'move']
		clicks = [e for e in events if e['type'] == 'click']
		assert moves and moves[-1]['position'] == {'x': 140.0, 'y': 65.0}
		assert clicks and clicks[0]['position'] == {'x': 140.0, 'y': 65.0}

	def test_engine_renders_cursor_events(self, tmp_path):
		import shutil
		import subprocess

		if not shutil.which('ffmpeg'):
			pytest.skip('ffmpeg not available')
		from core.demo_capture_engine import render_screenplay

		src = tmp_path / 'src.webm'
		subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i',
						'testsrc=duration=2:size=640x360:rate=30', '-c:v', 'libvpx-vp9', str(src)],
					   check=True, timeout=120)
		sp = {
			'version': 1,
			'recording': {'path': str(src), 'events': [
				{'type': 'move', 'source_ms': 400, 'position': {'x': 200, 'y': 150}},
				{'type': 'click', 'source_ms': 900, 'position': {'x': 200, 'y': 150}},
			]},
			'edit': {'clips': [{'start_ms': 0, 'end_ms': 2000, 'speed': 1.0}],
					 'cover': {'at_ms': 0},
					 'captions': [{'start_ms': 100, 'end_ms': 1500, 'text': 'cursor test'}]},
			'render': {'width': 640, 'fps': 30, 'format': 'webm'},
		}
		out = render_screenplay(sp, tmp_path / 'out')
		assert out['backend'] == 'native'
		assert os.path.getsize(out['file']) > 1000


class TestRenderHealth:
	def test_classify_http_error_blank_and_ok(self):
		from capabilities.demo_capture import _classify_render

		assert _classify_render({'text': 'missing', 'title': '404', 'media': 0}, 404)['ok'] is False
		assert _classify_render({'text': 'missing', 'title': '404', 'media': 0}, 404)['reason'] == 'http 404'
		assert _classify_render({'text': '', 'title': '', 'media': 0}, 200)['ok'] is False
		assert _classify_render({'text': '', 'title': 'x', 'media': 3}, 200)['ok'] is True
		assert _classify_render({'text': 'This site can’t be reached', 'title': '', 'media': 0}, None)['ok'] is False
		assert _classify_render({'text': 'Hello dashboard', 'title': 'Home', 'media': 0}, 200)['ok'] is True
		assert _classify_render({'text': 'Redirected', 'title': 'x', 'media': 0}, 301)['ok'] is True

	def test_render_health_probe(self):
		from capabilities.demo_capture import _render_health

		class _Page:
			def evaluate(self, _js):
				return {'title': 'T', 'text': 'body text', 'media': 1, 'readyState': 'complete'}

		health = _render_health(_Page(), 200)
		assert health['ok'] is True and health['title'] == 'T' and health['status'] == 200


class TestAutoZoom:
	def test_auto_cameras_merge_and_clamp(self):
		from core.demo_capture_engine import _auto_cameras

		clips = [{'start_ms': 0, 'end_ms': 10000, 'speed': 1.0}]
		events = [
			{'type': 'click', 'source_ms': 1000, 'position': {'x': 640, 'y': 400}},
			{'type': 'click', 'source_ms': 1800, 'position': {'x': 700, 'y': 420}},
			{'type': 'click', 'source_ms': 8000, 'position': {'x': 60, 'y': 40}},
			{'type': 'move', 'source_ms': 9000, 'position': {'x': 300, 'y': 300}},
			{'type': 'click', 'source_ms': 9500},
		]
		cams = _auto_cameras(events, clips, 1280, 800)
		assert len(cams) == 2
		assert cams[0]['start_ms'] == 750 and cams[0]['end_ms'] == 3550
		assert cams[0]['rect'] == {'x': 294, 'y': 175, 'width': 752, 'height': 470}
		assert cams[1]['rect']['x'] == 0 and cams[1]['rect']['y'] == 0

	def test_auto_cameras_none_without_clicks_or_probe(self):
		from core.demo_capture_engine import _auto_cameras

		clips = [{'start_ms': 0, 'end_ms': 1000, 'speed': 1.0}]
		assert _auto_cameras([{'type': 'move', 'source_ms': 100, 'position': {'x': 1, 'y': 1}}], clips, 1280, 800) == []
		assert _auto_cameras([], clips, 0, 0) == []

	def test_render_auto_zooms_clicks_without_declared_cameras(self, tmp_path):
		import shutil
		import subprocess

		if not shutil.which('ffmpeg'):
			pytest.skip('ffmpeg not available')
		from core.demo_capture_engine import render_screenplay

		src = tmp_path / 'src.webm'
		subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i',
						'testsrc=duration=2:size=640x360:rate=30', '-c:v', 'libvpx-vp9', str(src)],
					   check=True, timeout=120)
		sp = {
			'version': 1,
			'recording': {'path': str(src), 'events': [
				{'type': 'move', 'source_ms': 400, 'position': {'x': 320, 'y': 180}},
				{'type': 'click', 'source_ms': 900, 'position': {'x': 320, 'y': 180}},
			]},
			'edit': {'clips': [{'start_ms': 0, 'end_ms': 2000, 'speed': 1.0}],
					 'cover': {'at_ms': 0}},
			'render': {'width': 640, 'fps': 30, 'format': 'mp4'},
		}
		out = render_screenplay(sp, tmp_path / 'out')
		assert out['backend'] == 'native'
		assert os.path.getsize(out['file']) > 1000


class TestDressing:
	def test_intro_outro_fade_music_render(self, tmp_path):
		import shutil
		import subprocess

		if not shutil.which('ffmpeg'):
			pytest.skip('ffmpeg not available')
		from core.demo_capture_engine import probe_video, render_screenplay

		src = tmp_path / 'src.webm'
		subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i',
						'testsrc=duration=2:size=640x360:rate=30', '-c:v', 'libvpx-vp9', str(src)],
					   check=True, timeout=120)
		music = tmp_path / 'music.wav'
		subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i',
						'sine=frequency=440:duration=10', '-c:a', 'pcm_s16le', str(music)],
					   check=True, timeout=120)
		sp = {
			'version': 1,
			'recording': {'path': str(src), 'events': [
				{'type': 'click', 'source_ms': 900, 'position': {'x': 320, 'y': 180}},
			]},
			'edit': {'clips': [{'start_ms': 0, 'end_ms': 2000, 'speed': 1.0}],
					 'intro': {'title': 'My Product', 'subtitle': 'It works', 'duration_ms': 800},
					 'outro': {'title': 'Try it', 'duration_ms': 600},
					 'transition': {'type': 'fade', 'ms': 250},
					 'music': {'path': str(music), 'volume': 0.12},
					 'cover': {'at_ms': 0}},
			'render': {'width': 640, 'fps': 30, 'format': 'mp4'},
		}
		out = render_screenplay(sp, tmp_path / 'out')
		assert out['backend'] == 'native'
		probed = probe_video(out['file'])
		# 800 intro + 2000 content + 600 outro + 500 cover freeze ≈ 3900ms
		assert probed['duration_ms'] >= 3400
		assert out['segments'] >= 3
