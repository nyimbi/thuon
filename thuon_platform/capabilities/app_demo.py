# capabilities/app_demo.py
"""Autonomous full-app demo à la Sidekick: explore -> moat -> plan -> record
-> narrate -> guide. Built on the native demo-capture engine; no external
capture tool is installed or required at runtime.
"""

from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path
from typing import Any

from core.capability_support import require_text
from core.tts import available_engines as _available_tts
from core.tts import synthesize as _synthesize


def _repo_root() -> Path:
	from core.bundle import app_root

	return app_root().parent


# ── exploration ──

def _first_docline(path: Path) -> str:
	try:
		text = path.read_text(encoding='utf-8', errors='replace')
	except OSError:
		return ''
	m = re.search(r'"""(.+?)"""', text, re.S)
	if m:
		return ' '.join(m.group(1).split())[:160]
	m = re.search(r'^#\s*(.+)$', text, re.M)
	return m.group(1).strip()[:160] if m else ''


def explore(root: str = '') -> dict:
	base = Path(root).expanduser() if str(root or '').strip() else _repo_root()
	caps: list[dict] = []
	cap_dir = base / 'thuon_platform' / 'capabilities'
	if cap_dir.is_dir():
		for f in sorted(cap_dir.glob('*.py')):
			if f.name.startswith('_') or f.name == '__init__.py':
				continue
			caps.append({'module': f.stem, 'summary': _first_docline(f)})
	skills: list[dict] = []
	sel = base / 'thuon_platform' / 'skills'
	if sel.is_dir():
		for md in sorted(sel.rglob('SKILL.md')):
			text = md.read_text(errors='replace')
			name_m = re.search(r'^name:\s*(.+)$', text, re.M)
			desc_m = re.search(r'^description:\s*\|?\s*\n?\s*(.+)$', text, re.M)
			tier_m = re.search(r'model_tier:\s*(\w+)', text)
			skills.append({'name': (name_m.group(1).strip() if name_m else md.parent.name),
			               'description': (desc_m.group(1).strip()[:120] if desc_m else ''),
			               'model_tier': tier_m.group(1) if tier_m else 'standard'})
	templates: list[str] = []
	tpl_dir = base / 'thuon_platform' / 'interfaces' / 'templates'
	if tpl_dir.is_dir():
		templates = sorted(p.stem for p in tpl_dir.glob('*.html'))
	connectors: list[dict] = []
	conn_path = base / 'thuon_platform' / 'data' / 'connectors.json'
	if conn_path.is_file():
		try:
			connectors = json.loads(conn_path.read_text(encoding='utf-8'))
		except Exception:
			connectors = []
	pipelines: list[dict] = []
	pipe_dir = base / 'thuon_platform' / 'data' / 'pipelines'
	if pipe_dir.is_dir():
		for f in sorted(pipe_dir.glob('*.y*ml')):
			pipelines.append({'name': f.stem})
	research_topics = 0
	res_dir = base / 'docs' / 'research'
	if res_dir.is_dir():
		research_topics = len([p for p in res_dir.iterdir() if p.is_dir() and (p / 'README.md').is_file()])
	# Generic fallback for non-Thuon repos: top-level inventory + README title.
	generic_files: list[str] = []
	readme_title = ''
	if not caps and not templates:
		try:
			generic_files = sorted(x.name for x in base.iterdir())[:60]
		except OSError:
			generic_files = []
		for cand in ('README.md', 'readme.md', 'README.rst'):
			readme = base / cand
			if readme.is_file():
				for line in readme.read_text(encoding='utf-8', errors='replace').splitlines():
					if line.strip():
						readme_title = line.strip().lstrip('#').strip()[:120]
						break
				break
	return {
		'status': 'success', 'root': str(base),
		'capabilities': caps, 'capability_count': len(caps),
		'skills': skills, 'skill_count': len(skills),
		'pages': templates,
		'connectors': [{'id': c.get('id'), 'name': c.get('name'), 'status': c.get('thuon_status')}
		               for c in connectors if isinstance(c, dict)],
		'connector_count': len(connectors),
		'pipelines': pipelines,
		'research_topics': research_topics,
		'generic_files': generic_files,
		'readme_title': readme_title,
	}


_MOAT_SIGNALS = [
	('Workflow embedding: work products land in the repo (docs/specs, docs/plans) and compound',
	 ('spec', 'plan', 'supervisor', 'terminal', 'intent'), 3),
	('Local-first data gravity: chats, runs, artifacts and KB live on the operator machine',
	 ('chat', 'artifact', 'memory', 'kb', 'local'), 2),
	('Autonomous supervision loops (AI supervisor + spec/plan gates) that keep agents working',
	 ('supervisor', 'autopilot', 'agent_terminal', 'watcher'), 3),
	('Deep-research protocol (PFCT) with archived, hash-verified evidence trails',
	 ('research', 'deep', 'pfct', 'provenance'), 2),
	('Two-way app connectors with one-click OAuth (Gmail/Calendar/Graph/Slack)',
	 ('connector', 'gmail', 'graph', 'slack', 'oauth'), 2),
	('Local voice loop (Transcribe-2 dictation in, TTS out) on-device',
	 ('transcribe', 'voice', 'tts', 'whisper'), 1),
]


def identify_moat(inventory: dict) -> dict:
	if not inventory.get('capabilities'):
		title = inventory.get('readme_title') or 'this app'
		files = ' '.join(inventory.get('generic_files') or []).lower()
		stack = ('web app' if any(k in files for k in ('package.json', 'index.html', 'app.py', 'main.py'))
		         else 'software project')
		return {
			'status': 'success',
			'moat': [{'moat': f'{title}: a working {stack} demoed end-to-end from its own codebase',
			          'signal_hits': 0, 'score': 0}],
			'headline': f'{title} — a working {stack}, shown end to end.',
			'capability_count': 0,
			'research_topics': inventory.get('research_topics', 0),
		}
	names = ' '.join(c.get('module', '') + ' ' + c.get('summary', '')
	                 for c in inventory.get('capabilities') or []).lower()
	scored = []
	for label, keywords, weight in _MOAT_SIGNALS:
		hits = sum(names.count(k) for k in keywords)
		scored.append({'moat': label, 'signal_hits': hits, 'score': hits * weight})
	scored.sort(key=lambda s: -s['score'])
	top = scored[:5]
	return {
		'status': 'success',
		'moat': top,
		'headline': top[0]['moat'] if top else 'A local-first platform that turns chat into finished work.',
		'capability_count': inventory.get('capability_count', 0),
		'research_topics': inventory.get('research_topics', 0),
	}


_PAGE_FOR_CAPABILITY = {
	'default': '/capabilities',
}


def _scene_actions(kind: str) -> list[dict]:
	base = [{'type': 'wait', 'ms': 700}, {'type': 'scroll', 'ms': 900},
	        {'type': 'wait', 'ms': 900}, {'type': 'scroll', 'ms': 900},
	        {'type': 'wait', 'ms': 700}]
	if kind == 'home':
		return [{'type': 'wait', 'ms': 800},
		        {'type': 'click', 'selector': 'a[href="/capabilities"]'},
		        {'type': 'wait', 'ms': 1400},
		        {'type': 'scroll', 'ms': 500}] + base
	if kind == 'capability':
		return [{'type': 'wait', 'ms': 800}, {'type': 'scroll', 'ms': 900},
		        {'type': 'wait', 'ms': 900}, {'type': 'scroll', 'ms': -900},
		        {'type': 'wait', 'ms': 600}]
	return base


def plan_demo(inventory: dict, moat: dict, goal: str = '', base_url: str = 'http://127.0.0.1:5111',
              max_scenes: int = 6) -> dict:
	require_text(base_url=base_url)
	base_url = str(base_url).rstrip('/')
	goal = str(goal or 'Show what makes this platform different in one sitting.').strip()
	max_scenes = max(2, min(int(max_scenes or 6), 10))
	headline = moat.get('headline') or 'A local-first platform that turns chat into finished work.'
	caps = {c['module']: c for c in inventory.get('capabilities') or []}
	# Goal-aware ranking: keyword-tuned candidates first, then the fixed
	# showcase list, then any remaining capabilities by summary relevance.
	_goal_low = goal.lower()
	_goal_boost = {
		'agent_terminal': ('agent', 'terminal', 'code', 'supervis', 'autopilot'),
		'deep_researcher': ('research', 'market', 'intel', 'evidence'),
		'demo_capture': ('demo', 'video', 'record', 'capture'),
		'google_workspace': ('mail', 'gmail', 'calendar', 'meet', 'google'),
		'lead_discovery': ('lead', 'sales', 'prospect', 'outreach'),
	}
	def _rank(mod: str) -> int:
		boost = sum(1 for k in _goal_boost.get(mod, ()) if k in _goal_low)
		summary = (caps.get(mod, {}).get('summary') or '').lower()
		boost += sum(1 for w in _goal_low.split() if len(w) > 3 and w in summary)
		return -boost

	_candidates = [c for c in ('agent_terminal', 'deep_researcher', 'demo_capture', 'google_workspace', 'lead_discovery') if c in caps]
	_candidates.sort(key=_rank)
	picks: list[tuple[str, str, str]] = [(cand, f'/capability/{cand}', cand.replace('_', ' ')) for cand in _candidates]
	scenes: list[dict] = [{
		'title': 'Opening: the workspace',
		'url': f'{base_url}/',
		'actions': _scene_actions('home'),
		'caption': 'One chat surface over every capability',
		'voiceover': ('This is not another chatbot wrapper. ' + headline +
		             ' Everything runs locally, on your machine, with your data.'),
		'capability': 'chat',
	}]
	for mod, route, noun in picks[:max_scenes - 2]:
		scenes.append({
			'title': f'Capability highlight: {noun}',
			'url': f'{base_url}{route}',
			'actions': _scene_actions('capability'),
			'caption': f'Highlight: {noun}',
			'voiceover': (f'Here is {noun}. ' + (caps[mod].get('summary') or 'It does the work end to end.') +
			              ' No copy-pasting between tools — the result lands as a durable artifact.'),
			'capability': mod,
		})
	scenes.append({
		'title': 'Closing: connectors and proof',
		'url': f'{base_url}/connectors',
		'actions': _scene_actions('connectors'),
		'caption': 'Connected to the apps you already use',
		'voiceover': ('And it connects to the apps your team already lives in — Gmail, Calendar, '
		              'Microsoft 365 and Slack — with one-click sign-in. Local first. Proven by artifacts, not promises.'),
		'capability': 'connectors',
	})
	return {'status': 'success', 'goal': goal, 'base_url': base_url,
	        'moat': moat, 'scenes': scenes[:max_scenes],
	        'scene_count': len(scenes[:max_scenes])}


class AppDemo:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def explore(self, root: str = '') -> dict:
		return explore(root)

	def identify_moat(self, inventory_json: str = '') -> dict:
		if inventory_json:
			try:
				inv = json.loads(inventory_json)
			except Exception as exc:
				return {'status': 'error', 'error': f'inventory is not valid JSON: {exc}'}
		else:
			inv = explore()
		return identify_moat(inv)

	def plan(self, goal: str = '', base_url: str = 'http://127.0.0.1:5111', max_scenes: int = 6) -> dict:
		inv = explore()
		moat = identify_moat(inv)
		return plan_demo(inv, moat, goal=goal, base_url=base_url, max_scenes=max_scenes)

	def execute(self, goal: str = '', base_url: str = 'http://127.0.0.1:5111',
	            max_scenes: int = 5, project_id: str = '', voice: str = '',
	            duration_s: float = 7, tts_engine: str = '', scenes_json: str = '') -> dict:
		"""Full autonomous run: explore -> moat -> plan -> record scenes ->
		narrate each -> stitch with audio -> guide artifact. Returns the
		final captioned+narrated mp4 path and per-scene evidence."""
		from capabilities.demo_capture import DemoCapture
		from core.demo_capture_engine import CaptureError, concat_videos, mux_narration

		inv = explore()
		moat = identify_moat(inv)
		planned = plan_demo(inv, moat, goal=goal, base_url=base_url, max_scenes=max_scenes)
		if str(scenes_json or '').strip():
			# Round-trip an edited dry-run plan: [{url, actions, caption, voiceover, title?}]
			try:
				_custom = json.loads(scenes_json)
			except Exception as exc:
				return {'status': 'error', 'error': f'scenes_json is not valid JSON: {exc}'}
			if not isinstance(_custom, list) or not _custom:
				return {'status': 'error', 'error': 'scenes_json must be a non-empty list of scene objects'}
			planned = {**planned, 'scenes': _custom[:10], 'scene_count': min(len(_custom), 10)}
		capture = DemoCapture(self.ai_engine, self.search_engine)
		from core.bundle import writable_data_dir

		run_dir = writable_data_dir() / 'captures' / ('appdemo-' + time.strftime('%Y%m%d-%H%M%S'))
		run_dir.mkdir(parents=True, exist_ok=True)
		scene_results: list[dict] = []
		narrated: list[str] = []
		_tts_engine_used = ''
		_failed: list[str] = []
		for i, scene in enumerate(planned['scenes']):
			_vo = str(scene.get('voiceover') or '')
			_est = int(len(_vo.split()) / 2.5) + 1 if _vo else 0
			_scene_duration = max(float(duration_s or 7), min(_est, 30)) if _vo else float(duration_s or 7)
			rec = capture.record(scene['url'], duration_s=_scene_duration,
			                     actions=json.dumps(scene.get('actions') or []))
			if rec.get('status') != 'success':
				_failed.append(str(scene.get('title') or scene.get('url') or f'scene {i}'))
				scene_results.append({**scene, 'record_error': rec.get('error'), 'notes': rec.get('notes') or []})
				continue
			edited = capture.edit(rec['file'], captions=scene.get('caption') or scene['title'])
			video = edited.get('file') if edited.get('status') == 'success' else rec['file']
			tts = _synthesize(str(scene.get('voiceover') or ''), voice=str(voice or ''), engine=str(tts_engine or ''))
			if tts.get('engine'):
				_tts_engine_used = str(tts['engine'])
			final_scene = video
			if tts.get('status') == 'success':
				muxed = run_dir / f'scene{i}.mp4'
				try:
					mux_narration(video, tts['path'], muxed)
					final_scene = str(muxed)
				except CaptureError:
					final_scene = video
				finally:
					try:
						Path(tts['path']).unlink(missing_ok=True)
					except Exception:
						pass
			narrated.append(final_scene)
			scene_results.append({**scene, 'file': final_scene,
			                      'voiceover_ok': tts.get('status') == 'success'})
		if not narrated:
			return {'status': 'error', 'error': 'no scenes recorded successfully', 'scenes': scene_results,
			        'failed_scenes': _failed}
		final_path = run_dir / 'app-demo.mp4'
		try:
			joined = concat_videos(narrated, final_path)
		except CaptureError as exc:
			return {'status': 'error', 'error': str(exc), 'scenes': scene_results}
		# Guide file always written next to the video; project artifact optional.
		guide_path = run_dir / 'guide.md'
		_guide_lines = [f'# {(goal or "Platform demo")}', '',
		                f'- Video: `{final_path.name}`',
		                f'- Scenes recorded: {len(narrated)} of {len(planned["scenes"])} planned',
		                f'- Moat headline: {moat.get("headline", "")}', '']
		if _failed:
			_guide_lines += ['## Failed scenes', ''] + [f'- {x}' for x in _failed] + ['']
		_guide_lines += ['## Shot list', '']
		for _s in scene_results:
			_guide_lines.append(f"### {_s.get('title') or _s.get('url')}")
			_guide_lines.append(f"- Caption: {_s.get('caption') or ''}")
			_guide_lines.append(f"- Voiceover: {_s.get('voiceover') or ''}")
			_guide_lines.append(f"- File: {_s.get('file') or _s.get('record_error') or ''}")
			_guide_lines.append('')
		guide_path.write_text('\n'.join(_guide_lines), encoding='utf-8')
		guide = {}
		if project_id:
			guide = capture.build_guide(
				goal or 'Platform demo',
				json.dumps([{'caption': s.get('caption') or s.get('title'),
				             'text': s.get('voiceover') or '', 'file': s.get('file', '')}
				            for s in scene_results]),
				project_id=project_id)
		return {'status': 'success', 'file': str(final_path), 'dir': str(run_dir),
		        'scenes': scene_results, 'scene_count': len(scene_results),
		        'planned_scenes': len(planned['scenes']), 'failed_scenes': _failed,
		        'partial': bool(_failed), 'guide_file': str(guide_path),
		        'narrated_scenes': sum(1 for s in scene_results if s.get('voiceover_ok')), 'joined': joined,
		        'moat': moat, 'guide_artifact_id': guide.get('artifact_id', ''),
		        'backends': {'recorder': 'playwright/ffmpeg',
		                     'tts': _tts_engine_used or 'unavailable',
		                     'tts_available': [e['engine'] for e in _available_tts() if e['available']]}}
