# capabilities/demo_capture.py
"""Demo capture, built natively in Thuon (Codex-Capture-class workflow).

No external capture binary is required or installed: recording uses
Playwright (web) or ffmpeg (desktop), editing uses the native Screenplay
engine in core.demo_capture_engine (source/story dual time domains,
two-pass deterministic redaction, captions/cover, webm/mp4/gif), and
Sidekick-Hero-class guide features (import_capture_folder with dry-run
detection, guide building, redo-flow re-capture) live here too. If a
Cirro binary happens to be on PATH it is used for native editing as an
optional accelerator — never required.
"""

from __future__ import annotations

import threading
import json
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from core.capability_support import require_text, string_list


def _captures_dir() -> Path:
	from core.bundle import writable_data_dir

	out = writable_data_dir() / 'captures'
	out.mkdir(parents=True, exist_ok=True)
	return out


def _run_dir() -> Path:
	return _captures_dir() / time.strftime('%Y%m%d-%H%M%S')


def _parse_actions(actions: str = '') -> list[dict]:
	"""Parse a JSON action script: [{type: click|fill|press|wait|scroll, selector?, text?, key?, ms?}]."""
	if not str(actions or '').strip():
		return []
	try:
		data = json.loads(actions)
	except Exception as exc:
		raise ValueError(f'actions is not valid JSON: {exc}') from exc
	if not isinstance(data, list):
		raise ValueError('actions must be a JSON list')
	out: list[dict] = []
	for i, item in enumerate(data[:30]):
		if not isinstance(item, dict):
			raise ValueError(f'actions[{i}] must be an object')
		atype = str(item.get('type') or '').strip().lower()
		if atype not in ('click', 'fill', 'press', 'wait', 'scroll'):
			raise ValueError(f'actions[{i}] unsupported type {atype!r} (click|fill|press|wait|scroll)')
		if atype in ('click', 'fill') and not str(item.get('selector') or '').strip():
			raise ValueError(f'actions[{i}] {atype} needs a selector')
		if atype == 'fill' and 'text' not in item:
			raise ValueError(f'actions[{i}] fill needs text')
		if atype == 'press' and not str(item.get('key') or '').strip():
			raise ValueError(f'actions[{i}] press needs a key')
		out.append(item)
	return out


_JOURNAL = threading.local()

def _run_actions(page, actions: list[dict], t0: float | None = None) -> list[str]:
	"""Execute a validated action script; failures are recorded, never fatal.

	Stashes two journals on the function for caption/cursor timing:
	- last_times: [{index, type, selector, at_ms}] per action
	- last_events: Screenplay recording.events — move (approach path),
	  click, fill (typing), press (shortcut), scroll — in source pixels
	  relative to the video clock starting at t0.
	"""
	notes: list[str] = []
	times: list[dict] = []
	events: list[dict] = []
	_t0 = t0 if t0 is not None else time.time()
	prev_pos: tuple[float, float] | None = None

	def _now_ms() -> int:
		return int((time.time() - _t0) * 1000)

	def _center(selector: str) -> tuple[float, float] | None:
		try:
			box = page.locator(selector).first.bounding_box(timeout=3000)
		except Exception:
			return None
		if not box:
			return None
		return (float(box['x']) + float(box['width']) / 2.0,
		        float(box['y']) + float(box['height']) / 2.0)

	def _approach(target: tuple[float, float]) -> None:
		nonlocal prev_pos
		if prev_pos is None:
			events.append({'type': 'move', 'source_ms': _now_ms(),
			               'position': {'x': target[0], 'y': target[1]}})
		else:
			for step in (0.35, 0.7, 1.0):
				x = prev_pos[0] + (target[0] - prev_pos[0]) * step
				y = prev_pos[1] + (target[1] - prev_pos[1]) * step
				events.append({'type': 'move', 'source_ms': _now_ms(),
				               'position': {'x': x, 'y': y}})
				time.sleep(0.05)
		prev_pos = target

	for i, act in enumerate(actions):
		atype = act['type']
		times.append({'index': i, 'type': atype, 'selector': str(act.get('selector') or ''),
		              'at_ms': _now_ms()})
		try:
			if atype in ('click', 'fill'):
				center = _center(str(act['selector']))
				if center is not None:
					_approach(center)
			if atype == 'click':
				click_ev: dict = {'type': 'click', 'source_ms': _now_ms()}
				if prev_pos is not None:
					click_ev['position'] = {'x': prev_pos[0], 'y': prev_pos[1]}
				events.append(click_ev)
				page.click(act['selector'], timeout=8000)
			elif atype == 'fill':
				events.append({'type': 'typing', 'source_ms': _now_ms(),
				               'text': str(act.get('text') or '')})
				page.fill(act['selector'], str(act.get('text') or ''), timeout=8000)
			elif atype == 'press':
				events.append({'type': 'shortcut', 'source_ms': _now_ms(), 'key': str(act['key'])})
				page.keyboard.press(str(act['key']))
			elif atype == 'scroll':
				dy = int(act.get('ms') or 600)
				events.append({'type': 'scroll', 'source_ms': _now_ms(), 'dy': dy})
				page.mouse.wheel(0, dy)
			else:  # wait
				page.wait_for_timeout(int(act.get('ms') or 500))
			page.wait_for_timeout(250)
		except Exception as exc:
			notes.append(f'action {i} ({atype}) failed: {exc}')
	_run_actions.last_times = times  # type: ignore[attr-defined]
	_run_actions.last_events = events  # type: ignore[attr-defined]
	_JOURNAL.last_times = times
	_JOURNAL.last_events = events
	return notes


def _goto_lenient(page, url: str) -> None:
	"""Navigate waiting for `load` up to 30s; on timeout proceed with the
	partially-loaded page instead of discarding the whole recording.
	Subsequent actions auto-wait for their elements, so a page whose
	load event fires late still gets its clicks/fills once the DOM is
	usable. Non-timeout navigation errors propagate."""
	try:
		return page.goto(url, wait_until='load', timeout=30000)
	except Exception as exc:
		if type(exc).__name__ == 'TimeoutError' or 'timeout' in str(exc).lower():
			return None
		raise


_ERROR_MARKERS = ('this site can’t be reached', "this site can't be reached",
                  'err_connection', 'err_name_not_resolved', 'aw, snap')


def _classify_render(sample: dict, status: int | None) -> dict:
	"""Decide whether a captured page actually rendered. Conservative by
	design: only clear failures (HTTP >= 400, browser error pages, blank
	non-media pages) fail — minimal-but-real pages pass."""
	text = str((sample or {}).get('text') or '')
	low = text.lower()
	title_low = str((sample or {}).get('title') or '').lower()
	if status is not None and status >= 400:
		return {'ok': False, 'reason': f'http {status}'}
	if any(m in low or m in title_low for m in _ERROR_MARKERS):
		return {'ok': False, 'reason': 'browser error page'}
	if not text.strip() and not (sample or {}).get('media'):
		return {'ok': False, 'reason': 'blank page (no text or media rendered)'}
	return {'ok': True, 'reason': ''}


def _render_health(page, status: int | None = None) -> dict:
	try:
		sample = page.evaluate("""() => ({
			title: document.title || '',
			text: (document.body ? (document.body.innerText || '') : '').slice(0, 4000),
			media: document.querySelectorAll('img,canvas,svg,video').length,
			readyState: document.readyState})""")
	except Exception as exc:
		return {'ok': False, 'reason': f'render probe failed: {exc}', 'status': status}
	if not isinstance(sample, dict):
		sample = {}
	health = _classify_render(sample, status)
	health['status'] = status
	health['title'] = sample.get('title', '')
	health['ready_state'] = sample.get('readyState', '')
	return health


def _validate_url(url: str) -> str:
	url = str(url or '').strip()
	parsed = urlparse(url)
	if parsed.scheme not in ('http', 'https') or not parsed.netloc:
		raise ValueError('target must be an absolute http(s) URL')
	return url


def cirro_status() -> dict:
	path = shutil.which('cirro')
	return {'available': bool(path), 'path': path or '',
	        'hint': '' if path else 'Optional: Cirro CLI accelerates screenplay edits; the native engine covers everything below without it.'}


def backends_status() -> dict:
	return {'cirro': cirro_status(), 'native_engine': True,
	        'playwright': True, 'ffmpeg': bool(shutil.which('ffmpeg'))}


class DemoCapture:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	# ── plan ──
	def plan(self, goal: str, target: str = '', mode: str = 'video',
	         audience: str = 'PR reviewer', mask: str = '') -> dict:
		require_text(goal=goal)
		mode = str(mode or 'video').strip().lower()
		if mode not in ('video', 'screenshot', 'before_after'):
			mode = 'video'
		steps = [
			f'Open {target or "the running app"} to the relevant route/state.',
			'Confirm fixture data and initial state match what the audience expects.',
		]
		if mode == 'before_after':
			steps += [
				'Capture the BEFORE state (same viewport/data).',
				'Apply/show the change.',
				'Capture the AFTER state at the identical viewport/data.',
			]
		elif mode == 'screenshot':
			steps += ['Settle on the fixed state, then take the annotated screenshot.']
		else:
			steps += [
				'Move to each control before clicking; pause on each result.',
				'Keep pointer motion deliberate; end on the outcome frame.',
			]
		if mask:
			steps.append(f'Mask deterministically before sharing: {mask}.')
		steps.append('Review the full take for missing states, overlays and sensitive material.')
		return {
			'status': 'success', 'goal': goal, 'target': target, 'mode': mode,
			'audience': audience, 'steps': steps,
			'plan_markdown': '\n'.join(f'{i + 1}. {s}' for i, s in enumerate(steps)),
			'backends': backends_status(),
		}

	# ── screenshot ──
	def screenshot(self, target: str, output_name: str = 'capture.png',
	               before_target: str = '', viewport: str = '1280x800',
	               mask_texts: str = '', caption: str = '', actions: str = '') -> dict:
		require_text(target=target)
		url = _validate_url(target)
		parsed_actions = _parse_actions(actions)
		out_dir = _run_dir()
		out_dir.mkdir(parents=True, exist_ok=True)
		files = self._playwright_shots(
			[('after', url)] + ([('before', _validate_url(before_target))] if before_target else []),
			out_dir, viewport, mask_texts=mask_texts, actions=parsed_actions)
		if caption:
			from core.demo_capture_engine import annotate_png

			annotated = []
			for f in files:
				out = out_dir / f'{f.stem}-annotated.png'
				annotate_png(f, {'caption': caption}, out)
				annotated.append(out)
			files = annotated
		manifest = {'target': url, 'before_target': before_target or '',
		            'backend': 'playwright', 'files': [f.name for f in files],
		            'masks_applied': string_list(mask_texts)}
		(out_dir / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
		return {'status': 'success', 'dir': str(out_dir), 'manifest': manifest,
		        'files': [str(f) for f in files]}

	# ── record ──
	def record(self, target: str, duration_s: float = 8, output_name: str = 'demo.webm',
	       actions: str = '') -> dict:
		require_text(target=target)
		parsed_actions = _parse_actions(actions)
		out_dir = _run_dir()
		out_dir.mkdir(parents=True, exist_ok=True)
		if str(target).startswith(('http://', 'https://')):
			url = _validate_url(target)
			video = self._playwright_video(url, out_dir, duration_s, actions=parsed_actions)
			if video is None:
				return {'status': 'error', 'error': 'Playwright recording failed (is chromium installed?)'}
			manifest = {'target': url, 'backend': 'playwright', 'files': [video.name],
			            'render': getattr(self, '_last_render', None)}
			(out_dir / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
			return {'status': 'success', 'dir': str(out_dir), 'file': str(video), 'manifest': manifest,
			        'render': manifest['render']}
		# Native desktop/window recording via ffmpeg avfoundation (macOS).
		return self._record_desktop(str(target), out_dir, duration_s, output_name)

	def _record_desktop(self, target: str, out_dir: Path, duration_s: float, output_name: str) -> dict:
		ffmpeg = shutil.which('ffmpeg')
		if not ffmpeg:
			return {'status': 'error', 'error': 'ffmpeg not found — cannot record desktop captures'}
		out_path = out_dir / output_name
		# avfoundation device index: caller may pass a numeric index or a
		# device name fragment; default to screen 1 (main display).
		device = target if str(target).strip().isdigit() else '1'
		cmd = [ffmpeg, '-y', '-v', 'error', '-f', 'avfoundation', '-framerate', '30',
		       '-i', f'{device}:none', '-t', str(max(1, min(float(duration_s), 120))),
		       '-c:v', 'libvpx-vp9', '-b:v', '0', '-pix_fmt', 'yuv420p', str(out_path)]
		try:
			proc = subprocess.run(cmd, capture_output=True, timeout=300)
		except (OSError, subprocess.TimeoutExpired) as exc:
			return {'status': 'error', 'error': f'desktop recording failed: {exc} (Screen Recording permission required)'}
		if proc.returncode != 0 or not out_path.exists():
			return {'status': 'error',
			        'error': f'desktop recording failed: {proc.stderr.decode(errors="replace").strip()[:300]} '
			                 '(check Screen Recording permission for this terminal app)'}
		manifest = {'target': target, 'backend': 'ffmpeg-avfoundation', 'files': [out_path.name]}
		(out_dir / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
		return {'status': 'success', 'dir': str(out_dir), 'file': str(out_path), 'manifest': manifest}

	# ── edit (native Screenplay engine) ──
	def edit(self, recording: str, screenplay: str = '', captions: str = '',
	         redactions: str = '', fmt: str = 'webm') -> dict:
		require_text(recording=recording)
		from core.demo_capture_engine import CaptureError, probe_video, render_screenplay

		rec_path = Path(recording).expanduser()
		if not rec_path.is_file():
			return {'status': 'error', 'error': f'recording not found: {recording}'}
		out_dir = _run_dir()
		out_dir.mkdir(parents=True, exist_ok=True)
		if screenplay:
			try:
				data = json.loads(screenplay)
			except Exception as exc:
				return {'status': 'error', 'error': f'screenplay is not valid JSON: {exc}'}
			if isinstance(data, dict) and isinstance(data.get('recording'), dict):
				data['recording']['path'] = str(rec_path)
		else:
			try:
				probe = probe_video(rec_path)
				dur = int(probe['duration_ms'])
				width = int(probe['width'] or 1280)
			except CaptureError as exc:
				return {'status': 'error', 'error': str(exc)}
			caps = [{'start_ms': 100, 'end_ms': max(200, min(dur - 50, 2900)), 'text': c}
			        for c in string_list(captions)] or [
				{'start_ms': 100, 'end_ms': max(200, dur - 50), 'text': 'Demo'}]
			reds = []
			for spec in string_list(redactions):
				# format: x,y,w,h@start-end (ms, story clock)
				try:
					coords, _, span = spec.partition('@')
					x, y, w, h = (int(v) for v in coords.split(','))
					s_txt, _, e_txt = span.partition('-')
					reds.append({'start_ms': int(s_txt or 0), 'end_ms': int(e_txt or dur),
					             'rect': {'x': x, 'y': y, 'width': w, 'height': h}})
				except Exception:
					continue
			data = {
				'version': 1,
				'recording': {'path': str(rec_path)},
				'edit': {
					'clips': [{'start_ms': 0, 'end_ms': dur, 'speed': 1.0}],
					'cover': {'at_ms': 0},
					'captions': caps,
					'redactions': reds,
				},
				'render': {'width': width, 'fps': 30, 'format': fmt if fmt in ('webm', 'mp4', 'gif') else 'webm'},
			}
		sp_path = out_dir / 'screenplay.json'
		sp_path.write_text(json.dumps(data, indent=2), encoding='utf-8')
		try:
			result = render_screenplay(data, out_dir)
		except CaptureError as exc:
			return {'status': 'error', 'error': str(exc)}
		manifest = {'recording': str(rec_path), 'backend': 'native', 'result': result}
		(out_dir / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
		return {'status': 'success', 'dir': str(out_dir), 'file': result['file'],
		        'screenplay': str(sp_path), 'report': result}

	# ── stitch before/after ──
	def stitch(self, before: str, after: str, output_name: str = 'before-after.png') -> dict:
		require_text(before=before, after=after)
		from core.demo_capture_engine import CaptureError, stitch as _stitch

		out_dir = _run_dir()
		out_dir.mkdir(parents=True, exist_ok=True)
		try:
			result = _stitch(before, after, out_dir / output_name)
		except CaptureError as exc:
			return {'status': 'error', 'error': str(exc)}
		return {'status': 'success', **result}

	# ── Sidekick-class: import a capture folder (dry-run by default) ──
	def import_folder(self, folder: str, dry_run: bool = True, title: str = '',
	                  project_id: str = '') -> dict:
		require_text(folder=folder)
		root = Path(folder).expanduser()
		if not root.is_dir():
			return {'status': 'error', 'error': f'folder not found: {folder}'}
		evidence: list[str] = []
		steps: list[dict] = []
		manifest = root / 'manifest.json'
		screenplay_file = root / 'screenplay.json'
		if manifest.is_file():
			evidence.append('manifest.json present')
			try:
				data = json.loads(manifest.read_text(encoding='utf-8'))
				for name in data.get('files') or []:
					steps.append({'file': str(name), 'caption': '', 'source': 'manifest'})
			except Exception:
				evidence.append('manifest.json unreadable')
		if screenplay_file.is_file():
			evidence.append('screenplay.json present')
			try:
				sp = json.loads(screenplay_file.read_text(encoding='utf-8'))
				for ci, cap in enumerate((sp.get('edit') or {}).get('captions') or []):
					steps.append({'file': '', 'caption': str(cap.get('text') or ''), 'at_ms': cap.get('start_ms'), 'source': 'screenplay'})
			except Exception:
				evidence.append('screenplay.json unreadable')
		videos = sorted(p for p in root.iterdir() if p.suffix.lower() in ('.webm', '.mp4', '.mov'))
		shots = sorted(p for p in root.iterdir() if p.suffix.lower() in ('.png', '.jpg', '.jpeg'))
		if videos:
			evidence.append(f'{len(videos)} video file(s)')
		if shots:
			evidence.append(f'{len(shots)} screenshot(s)')
		if not steps:
			for v in videos:
				steps.append({'file': v.name, 'caption': v.stem.replace('-', ' ').replace('_', ' '), 'source': 'filename'})
			for s in shots:
				steps.append({'file': s.name, 'caption': s.stem.replace('-', ' ').replace('_', ' '), 'source': 'filename'})
		looks_like_capture = bool(evidence) and (manifest.is_file() or screenplay_file.is_file() or bool(videos))
		result = {'status': 'success', 'folder': str(root), 'dry_run': bool(dry_run),
		          'looks_like_capture': looks_like_capture, 'evidence': evidence,
		          'steps': steps}
		if dry_run:
			result['note'] = 'Dry run — nothing imported. Re-run with dry_run=false to build the guide.'
			return result
		guide = self.build_guide(title or f'Guide: {root.name}',
		                         json.dumps([{'caption': s['caption'], 'file': s['file']} for s in steps]),
		                         project_id=project_id)
		result['guide'] = guide
		return result

	# ── Sidekick-class: build a step-by-step guide artifact ──
	def build_guide(self, title: str, steps_json: str, project_id: str = '') -> dict:
		require_text(title=title)
		try:
			steps = json.loads(steps_json or '[]')
		except Exception as exc:
			return {'status': 'error', 'error': f'steps is not valid JSON: {exc}'}
		if not isinstance(steps, list):
			return {'status': 'error', 'error': 'steps must be a JSON list'}
		lines = [f'# {title}', '', f'Auto-built guide · {time.strftime("%Y-%m-%d")}', '']
		for i, step in enumerate(steps, 1):
			if not isinstance(step, dict):
				continue
			lines.append(f'## Step {i}: {step.get("caption") or f"Step {i}"}')
			lines.append('')
			if step.get('file'):
				lines.append(f'![{step.get("caption") or "step"}]({step["file"]})')
				lines.append('')
			if step.get('text'):
				lines.append(str(step['text']))
				lines.append('')
		markdown = '\n'.join(lines)
		artifact_id = ''
		if project_id:
			try:
				from core.chat_store import get_chat_store

				art = get_chat_store().add_artifact(
					project_id, 'guide', title, markdown, metadata={'builder': 'demo_capture'})
				artifact_id = art['id'] if art else ''
			except Exception as exc:
				return {'status': 'error', 'error': f'could not save guide artifact: {exc}'}
		return {'status': 'success', 'title': title, 'markdown': markdown,
		        'artifact_id': artifact_id, 'steps': len(steps)}

	# ── one-shot flow: repo server -> drive UI -> edited demo ──
	def flow(self, goal: str, url: str, actions: str = '', start_command: str = '', cwd: str = '',
	         duration_s: float = 10, project_id: str = '', ready_timeout_s: float = 45) -> dict:
		"""The 'just say so' path: optionally start the app, record the goal
		with scripted actions, edit with captions, and package the result.

		actions is a JSON list: [{type: click|fill|press|wait|scroll,
		selector?, text?, key?, ms?}]. start_command is run (argv-split, no
		shell) in cwd and terminated when the capture finishes.
		"""
		require_text(goal=goal, url=url)
		url = _validate_url(url)
		parsed = _parse_actions(actions)
		proc = None
		try:
			if str(start_command or '').strip():
				import shlex as _shlex

				argv = _shlex.split(str(start_command))
				if not argv:
					return {'status': 'error', 'error': 'start_command is empty'}
				try:
					proc = subprocess.Popen(argv, cwd=str(cwd) or None,
					                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
					                        start_new_session=True)
				except OSError as exc:
					return {'status': 'error', 'error': f'could not start dev server: {exc}'}
				deadline = time.time() + max(5, min(float(ready_timeout_s or 45), 300))
				ready = False
				import urllib.request as _ureq

				while time.time() < deadline:
					if proc.poll() is not None:
						return {'status': 'error',
						        'error': f'dev server exited early (rc={proc.returncode}) — check the start command'}
					try:
						with _ureq.urlopen(url, timeout=3) as resp:
							if resp.status < 500:
								ready = True
								break
					except Exception:
						time.sleep(0.7)
				if not ready:
					return {'status': 'error', 'error': f'app did not become ready at {url} within {int(ready_timeout_s)}s'}
			recorded = self.record(url, duration_s=duration_s, actions=json.dumps(parsed) if parsed else '')
			if recorded.get('status') != 'success':
				return {'status': 'error', 'error': recorded.get('error') or 'recording failed',
				        'record': recorded}
			from core.demo_capture_engine import probe_video as _probe

			raw_file = recorded.get('file') or ''
			try:
				_dur = int(_probe(raw_file)['duration_ms'])
			except Exception:
				_dur = 0
			times = list((getattr(_JOURNAL, 'last_times', None) or getattr(_run_actions, 'last_times', []) or []) or [])
			caps: list[dict] = []
			if _dur > 0:
				_goal_end = max(300, min(_dur, 2000))
				if times:
					_goal_end = max(300, min(_goal_end, int(times[0]['at_ms'])))
				caps.append({'start_ms': 0, 'end_ms': _goal_end, 'text': goal})
				for j, tm in enumerate(times):
					if tm.get('type') == 'wait':
						continue  # goal caption already covers the opening hold
					end_ms = times[j + 1]['at_ms'] if j + 1 < len(times) else _dur - 100
					label = tm.get('selector') or tm.get('type') or 'step'
					caps.append({'start_ms': int(tm['at_ms']),
					             'end_ms': int(max(tm['at_ms'] + 300, min(end_ms, _dur))),
					             'text': f"{tm.get('type', 'step')}: {label}"})
				_events = list((getattr(_JOURNAL, 'last_events', None) or getattr(_run_actions, 'last_events', []) or []) or [])
				screenplay_json = json.dumps({
					'version': 1,
					'recording': {'path': raw_file, 'events': _events},
					'edit': {'clips': [{'start_ms': 0, 'end_ms': _dur, 'speed': 1.0}],
					         'cover': {'at_ms': 0}, 'captions': caps},
					'render': {'width': 1280, 'fps': 30, 'format': 'webm'},
				})
				edited = self.edit(raw_file, screenplay=screenplay_json)
			else:
				edited = self.edit(raw_file, captions=goal)
			if edited.get('status') != 'success':
				return {'status': 'error', 'error': edited.get('error') or 'edit failed',
				        'raw_recording': recorded}
			shared = self.share(edited['dir'], project_id=project_id) if project_id else {}
			return {'status': 'success', 'goal': goal, 'url': url,
			        'recording': recorded, 'edited': edited,
			        'artifact_id': shared.get('artifact_id', ''),
			        'dir': edited.get('dir', '')}
		finally:
			if proc is not None:
				try:
					import signal as _signal

					proc.send_signal(_signal.SIGTERM)
					try:
						proc.wait(timeout=5)
					except subprocess.TimeoutExpired:
						proc.kill()
				except Exception:
					try:
						proc.kill()
					except Exception:
						pass

	# ── share ──
	def share(self, capture_dir: str, project_id: str = '', pr_text: str = '') -> dict:
		require_text(capture_dir=capture_dir)
		src = Path(capture_dir).expanduser()
		if not src.is_dir():
			return {'status': 'error', 'error': f'capture dir not found: {capture_dir}'}
		manifest_path = src / 'manifest.json'
		manifest = {}
		if manifest_path.is_file():
			try:
				manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
			except Exception:
				manifest = {}
		artifact_id = ''
		if project_id:
			try:
				from core.chat_store import get_chat_store

				art = get_chat_store().add_artifact(
					project_id, 'capture', f'Demo capture {src.name}',
					json.dumps({'dir': str(src), 'manifest': manifest, 'pr_text': pr_text}, default=str),
					metadata={'capture_dir': str(src)})
				artifact_id = art['id'] if art else ''
			except Exception as exc:
				return {'status': 'error', 'error': f'could not save artifact: {exc}'}
		default_pr = ('Demo capture attached.\n\n'
		              f'Files: {", ".join(manifest.get("files") or []) or src.name}\n'
		              'Review the recording/before-after pair above.')
		return {'status': 'success', 'dir': str(src), 'artifact_id': artifact_id,
		        'pr_text': pr_text or default_pr, 'manifest': manifest}

	# ── Sidekick-class: redo-flow (re-capture a guide's screens) ──
	def redo_flow(self, target_url: str, guide_title: str = '', project_id: str = '') -> dict:
		require_text(target_url=target_url)
		url = _validate_url(target_url)
		out_dir = _run_dir()
		out_dir.mkdir(parents=True, exist_ok=True)
		files = self._playwright_shots([('redo', url)], out_dir, '1280x800')
		new_title = guide_title or f'Updated guide: {urlparse(url).path or url}'
		steps = [{'caption': f'Updated screen {urlparse(url).path or url}', 'file': str(files[0]) if files else ''}]
		guide = self.build_guide(new_title, json.dumps(steps), project_id=project_id)
		guide['dir'] = str(out_dir)
		guide['note'] = 'Re-captured screens appended as a fresh guide version; diff against the previous artifact to review changes.'
		return {'status': 'success', **guide}

	# ── backends ──
	def _playwright_shots(self, shots: list[tuple[str, str]], out_dir: Path, viewport: str,
	                      mask_texts: str = '', actions: list[dict] | None = None) -> list[Path]:
		try:
			from playwright.sync_api import sync_playwright
		except ImportError as exc:
			raise RuntimeError('playwright not installed — run `uv add playwright && playwright install chromium`') from exc
		try:
			w_str, h_str = str(viewport or '1280x800').lower().split('x', 1)
			width, height = int(w_str), int(h_str)
		except Exception:
			width, height = 1280, 800
		masks = [m for m in string_list(mask_texts) if m]
		files: list[Path] = []
		with sync_playwright() as pw:
			browser = pw.chromium.launch()
			try:
				page = browser.new_page(viewport={'width': width, 'height': height})
				for label, url in shots:
					_resp = _goto_lenient(page, url)
					page.wait_for_timeout(400)
					_health = _render_health(page, _resp.status if _resp is not None else None)
					if not _health.get('ok'):
						raise RuntimeError(f'render failed for {url}: {_health.get("reason")}')
					if actions:
						_run_actions(page, actions)
					if masks:
						# Deterministic masking at capture time (Sidekick-style):
						# replace matching text nodes before any pixels are taken.
						page.evaluate("""(texts) => {
						  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
						  const hits = [];
						  let n;
						  while (n = walker.nextNode()) {
						    if (texts.some(t => n.nodeValue && n.nodeValue.includes(t))) hits.push(n);
						  }
						  hits.forEach(n => { n.nodeValue = '█'.repeat(Math.min(40, (n.nodeValue || '').length)); });
						}""", masks)
					out = out_dir / f'{label}.png'
					page.screenshot(path=str(out), full_page=True)
					files.append(out)
			finally:
				browser.close()
		return files

	def _playwright_video(self, url: str, out_dir: Path, duration_s: float,
	                       actions: list[dict] | None = None) -> Path | None:
		try:
			from playwright.sync_api import sync_playwright
		except ImportError:
			return None
		try:
			with sync_playwright() as pw:
				browser = pw.chromium.launch()
				try:
					ctx = browser.new_context(record_video_dir=str(out_dir), record_video_size={'width': 1280, 'height': 800})
					page = ctx.new_page()
					_vid_t0 = time.time()
					_resp = _goto_lenient(page, url)
					page.wait_for_timeout(400)
					started = time.time()
					if actions:
						_run_actions(page, actions, t0=_vid_t0)
					remaining_ms = int(max(0, (max(1, min(float(duration_s), 30)) - (time.time() - started))) * 1000)
					if remaining_ms > 100:
						page.wait_for_timeout(remaining_ms)
					self._last_render = _render_health(page, _resp.status if _resp is not None else None)
					ctx.close()
				finally:
					browser.close()
		except Exception:
			return None
		videos = sorted(out_dir.glob('*.webm'))
		if not videos:
			return None
		video = videos[-1]
		renamed = out_dir / 'demo.webm'
		if video != renamed:
			video.replace(renamed)
			video = renamed
		return video


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'demo_capture': {'description': 'Record/edit/share demo captures of a running web app or window: shot-list plan, '
	                'Playwright screenshots (incl. before/after pairs), Cirro/Playwright video '
	                'recording, screenplay edit (validate/render/frame), and share-to-project/PR text. '
	                'Codex-Capture-class workflow without the proprietary binary.',
	 'method': 'record',
	 'params': [{'name': 'target',
	             'type': 'str',
	             'required': True,
	             'description': 'http(s) URL to capture, or native window/app when Cirro is installed'},
	            {'name': 'duration_s',
	             'type': 'int',
	             'required': False,
	             'default': 8,
	             'description': 'Recording length in seconds (web fallback)'},
	            {'name': 'output_name', 'type': 'str', 'required': False, 'default': 'demo.webm'},
	            {'name': 'actions',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'JSON action script: [{type: click|fill|press|wait|scroll, selector?, '
	                            'text?, key?, ms?}] executed while recording. For a one-shot repo demo '
	                            'use the flow method: goal + url + actions (+ optional '
	                            'start_command/cwd to boot the dev server).'}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.demo_capture',
	 'class': 'DemoCapture',
	 'category': 'dev',
	 'builder': False,
	 'effects': 'irreversible'},
}
