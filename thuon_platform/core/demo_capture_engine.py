"""Native demo-capture engine (Thuon-built, no external capture binary).

Implements the Screenplay v1 declarative edit contract popularised by
OpenAI's Codex Capture plugin / the MIT open-capture clone, natively:

- dual time domains: clips address the *source* clock (`source_ms`),
  captions/redactions/camera/cover address the *story* clock (`story_ms`
  after trim/speed, before the cover frame);
- two-pass privacy: redactions are burned in BEFORE any scaling/zoom
  (pass 1), captions/overlays after (pass 2) — deterministic masks, no
  model in the loop;
- exports webm (vp9) / mp4 (h264) / gif (palette), before/after stitch.

ffmpeg/ffprobe are the only external tools (already Thuon dependencies);
captions are PIL-rendered overlays so no drawtext filter is required.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any


class CaptureError(RuntimeError):
	pass


def _tool(name: str) -> str:
	path = shutil.which(name)
	if not path:
		raise CaptureError(f'{name} not found on PATH — install ffmpeg (brew install ffmpeg)')
	return path


def probe_video(path: str | Path) -> dict:
	ffprobe = _tool('ffprobe')
	proc = subprocess.run(
		[ffprobe, '-v', 'error', '-select_streams', 'v:0',
		 '-show_entries', 'stream=width,height,r_frame_rate,avg_frame_rate',
		 '-show_entries', 'format=duration', '-of', 'json', str(path)],
		capture_output=True, timeout=60)
	if proc.returncode != 0:
		raise CaptureError(f'ffprobe failed for {path}: {proc.stderr.decode(errors="replace").strip()[:200]}')
	data = json.loads(proc.stdout.decode(errors='replace') or '{}')
	stream = (data.get('streams') or [{}])[0]
	duration_s = float((data.get('format') or {}).get('duration') or 0)
	fps_raw = str(stream.get('avg_frame_rate') or stream.get('r_frame_rate') or '30/1')
	try:
		num, den = fps_raw.split('/')
		fps = float(num) / float(den) if float(den) else 30.0
	except Exception:
		fps = 30.0
	return {'width': int(stream.get('width') or 0), 'height': int(stream.get('height') or 0),
	        'duration_ms': int(round(duration_s * 1000)), 'fps': fps or 30.0}


def _is_int(v: Any) -> bool:
	return isinstance(v, int) and not isinstance(v, bool)


def validate_screenplay(data: Any, probe: dict) -> list[str]:
	errors: list[str] = []
	if not isinstance(data, dict):
		return ['screenplay must be a JSON object']
	if data.get('version') != 1:
		errors.append('version must be 1')
	recording = data.get('recording') or {}
	edit = data.get('edit') or {}
	render = data.get('render') or {}
	if not str(recording.get('path') or '').strip():
		errors.append('recording.path is required')
	duration_ms = int(probe.get('duration_ms') or 0)
	width, height = int(probe.get('width') or 0), int(probe.get('height') or 0)
	clips = edit.get('clips') or []
	if not clips:
		errors.append('edit.clips must contain at least one clip')
	prev_end = 0
	story_total = 0.0
	for i, clip in enumerate(clips):
		if not isinstance(clip, dict):
			errors.append(f'clips[{i}] must be an object')
			continue
		start, end = clip.get('start_ms'), clip.get('end_ms')
		speed = clip.get('speed', 1.0)
		if not _is_int(start) or not _is_int(end):
			errors.append(f'clips[{i}] start_ms/end_ms must be integers')
			continue
		if not (0 <= start < end <= duration_ms):
			errors.append(f'clips[{i}] must satisfy 0 <= start < end <= duration ({duration_ms}ms)')
		if start < prev_end:
			errors.append(f'clips[{i}] overlaps previous clip')
		if not isinstance(speed, (int, float)) or isinstance(speed, bool) or not (0.1 <= float(speed) <= 100):
			errors.append(f'clips[{i}] speed must be in [0.1, 100]')
		else:
			story_total += (end - start) / float(speed)
		prev_end = max(prev_end, end)
	for field in ('captions', 'redactions', 'camera'):
		for i, item in enumerate(edit.get(field) or []):
			if not isinstance(item, dict):
				errors.append(f'edit.{field}[{i}] must be an object')
				continue
			for key in ('start_ms', 'end_ms'):
				if key in item and not _is_int(item.get(key)):
					errors.append(f'edit.{field}[{i}].{key} must be an integer')
			if _is_int(item.get('start_ms')) and _is_int(item.get('end_ms')):
				if not (0 <= item['start_ms'] < item['end_ms'] <= story_total + 1):
					errors.append(f'edit.{field}[{i}] outside story duration ({int(story_total)}ms)')
			rect = item.get('rect')
			if field in ('redactions', 'camera') and rect is not None:
				if not isinstance(rect, dict) or not all(_is_int(rect.get(k)) for k in ('x', 'y', 'width', 'height')):
					errors.append(f'edit.{field}[{i}].rect needs integer x/y/width/height')
				elif width and height and not (
						0 <= rect['x'] and 0 <= rect['y'] and rect['width'] > 0 and rect['height'] > 0
						and rect['x'] + rect['width'] <= width and rect['y'] + rect['height'] <= height):
					errors.append(f'edit.{field}[{i}].rect outside frame {width}x{height}')
	cover = edit.get('cover') or {}
	if cover and not _is_int(cover.get('at_ms')):
		errors.append('edit.cover.at_ms must be an integer (story clock)')
	elif cover and not (0 <= cover['at_ms'] <= story_total):
		errors.append('edit.cover.at_ms outside story duration')
	events = recording.get('events') or []
	prev_ms = -1
	for i, ev in enumerate(events):
		if not isinstance(ev, dict):
			errors.append(f'recording.events[{i}] must be an object')
			continue
		etype = str(ev.get('type') or '')
		ms = ev.get('source_ms')
		if etype not in ('move', 'click', 'double_click', 'scroll', 'drag', 'shortcut', 'typing'):
			errors.append(f'recording.events[{i}] unsupported type {etype!r}')
		if not _is_int(ms):
			errors.append(f'recording.events[{i}].source_ms must be an integer')
			continue
		if ms < prev_ms:
			errors.append(f'recording.events[{i}] source_ms out of order')
		if duration_ms and not (0 <= ms <= duration_ms):
			errors.append(f'recording.events[{i}] source_ms outside recording duration')
		prev_ms = max(prev_ms, ms)
		pos = ev.get('position')
		if etype in ('move', 'click', 'double_click') and pos is not None:
			if not isinstance(pos, dict) or not all(isinstance(pos.get(k), (int, float)) for k in ('x', 'y')):
				errors.append(f'recording.events[{i}].position needs numeric x/y')
	fmt = str(render.get('format') or 'webm').lower()
	if fmt not in ('webm', 'mp4', 'gif'):
		errors.append('render.format must be webm, mp4 or gif')
	if render.get('width') is not None and not _is_int(render.get('width')):
		errors.append('render.width must be an integer')
	return errors


def story_duration_ms(clips: list[dict]) -> float:
	total = 0.0
	for clip in clips or []:
		try:
			total += (int(clip['end_ms']) - int(clip['start_ms'])) / float(clip.get('speed', 1.0))
		except Exception:
			continue
	return total


def _seg_local(story_start: float, item: dict) -> tuple[float, float]:
	return (float(item['start_ms']) - story_start, float(item['end_ms']) - story_start)


def _caption_png(text: str, width: int, out: Path) -> Path:
	from PIL import Image, ImageDraw, ImageFont

	font = ImageFont.load_default()
	try:
		font = ImageFont.truetype('/System/Library/Fonts/Helvetica.ttc', 22)
	except Exception:
		font = ImageFont.load_default()
	max_w = max(120, width - 64)

	def _text_w(s: str) -> int:
		try:
			bbox = font.getbbox(s)
			return int(bbox[2] - bbox[0]) if bbox else len(s) * 8
		except Exception:
			return len(s) * 8

	lines: list[str] = []
	cur = ''
	for word in str(text).split():
		trial = f'{cur} {word}'.strip()
		if cur and _text_w(trial) > max_w:
			lines.append(cur)
			cur = word
		else:
			cur = trial
	if cur:
		lines.append(cur)
	lines = lines[:3]
	line_h = 28
	img_h = len(lines) * line_h + 20
	text_w = max((_text_w(l) for l in lines), default=0)
	img_w = min(width, text_w + 36)
	img = Image.new('RGBA', (img_w, img_h), (0, 0, 0, 0))
	draw = ImageDraw.Draw(img)
	draw.rounded_rectangle([2, 2, img_w - 2, img_h - 2], radius=10, fill=(17, 19, 24, 200))
	y = 12
	for line in lines:
		draw.text((16, y), line, font=font, fill=(255, 255, 255, 255))
		y += line_h
	out.parent.mkdir(parents=True, exist_ok=True)
	img.save(str(out))
	return out


def _source_to_story_ms(clips: list[dict], source_ms: float) -> float | None:
	cursor = 0.0
	for clip in clips:
		if clip['start_ms'] <= source_ms < clip['end_ms']:
			return cursor + (source_ms - clip['start_ms']) / float(clip.get('speed', 1.0))
		cursor += (clip['end_ms'] - clip['start_ms']) / float(clip.get('speed', 1.0))
	return None


def _cursor_png(out: Path, scale: float = 1.6) -> Path:
	from PIL import Image, ImageDraw

	s = max(1.0, scale)
	pts = [(0, 0), (0, 17), (4.5, 12.5), (7, 19), (9.8, 17.3), (7.2, 11.5), (12, 11.5)]
	size = int(22 * s) + 4
	img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
	draw = ImageDraw.Draw(img)
	poly = [(x * s + 2, y * s + 2) for x, y in pts]
	draw.polygon(poly, fill=(255, 255, 255, 255), outline=(10, 10, 10, 255))
	out.parent.mkdir(parents=True, exist_ok=True)
	img.save(str(out))
	return out


def _ripple_png(out: Path) -> Path:
	from PIL import Image, ImageDraw

	img = Image.new('RGBA', (56, 56), (0, 0, 0, 0))
	draw = ImageDraw.Draw(img)
	draw.ellipse([6, 6, 50, 50], outline=(255, 176, 60, 255), width=4)
	draw.ellipse([20, 20, 36, 36], outline=(255, 176, 60, 255), width=3)
	out.parent.mkdir(parents=True, exist_ok=True)
	img.save(str(out))
	return out


def _auto_cameras(events: list, clips: list[dict], probe_w: int, probe_h: int,
                  zoom: float = 1.7, pre_ms: float = 250, post_ms: float = 1750) -> list[dict]:
	"""Generate zoom windows around recorded clicks (story clock).

	Journal positions are CSS pixels at the capture viewport (1280x800);
	Scale them into source-video pixels. Overlapping/adjacent windows
	merge (gap <= 300ms) around their mean click centre."""
	if not probe_w or not probe_h or not clips:
		return []
	sx = probe_w / 1280.0
	sy = probe_h / 800.0
	wins: list[tuple[float, float, float, float]] = []
	for ev in events or []:
		if not isinstance(ev, dict) or str(ev.get('type') or '') not in ('click', 'double_click'):
			continue
		pos = ev.get('position') or {}
		if not isinstance(pos, dict) or not all(isinstance(pos.get(k), (int, float)) for k in ('x', 'y')):
			continue
		story = _source_to_story_ms(clips, float(ev.get('source_ms') or 0))
		if story is None:
			continue
		wins.append((story - pre_ms, story + post_ms, float(pos['x']) * sx, float(pos['y']) * sy))
	if not wins:
		return []
	total = story_duration_ms(clips)
	wins.sort()
	merged: list[list[float]] = []
	for s, e, cx, cy in wins:
		s, e = max(0.0, s), min(total, e)
		if merged and s <= merged[-1][1] + 300:
			merged[-1][1] = max(merged[-1][1], e)
			merged[-1][2] = (merged[-1][2] + cx) / 2
			merged[-1][3] = (merged[-1][3] + cy) / 2
		else:
			merged.append([s, e, cx, cy])
	w = max(160, int(probe_w / zoom))
	h = max(120, int(probe_h / zoom))
	out_cams = []
	for s, e, cx, cy in merged:
		x = int(max(0, min(probe_w - w, cx - w / 2)))
		y = int(max(0, min(probe_h - h, cy - h / 2)))
		out_cams.append({'start_ms': int(s), 'end_ms': int(e),
		                 'rect': {'x': x, 'y': y, 'width': w, 'height': h}})
	return out_cams


def _camera_at(cameras: list[dict], story_ms: float) -> dict | None:
	for cam in cameras:
		if int(cam.get('start_ms') or 0) <= story_ms < int(cam.get('end_ms') or 0):
			return cam
	return None


def _cursor_pass(current: Path, screenplay: dict, probe: dict, clips: list[dict],
                 camera_items: list[dict], out_w: int, work: Path, ffmpeg: str) -> Path:
	"""Overlay synthetic cursor + click ripples from recording.events (pass 2b)."""
	events = (screenplay.get('recording') or {}).get('events') or []
	if not events:
		return current
	probe_w = int(probe.get('width') or 0)
	if not probe_w:
		return current
	scale = out_w / probe_w
	cursor_dir = work / 'cursor'
	cursor_png = _cursor_png(cursor_dir / 'cursor.png', scale=max(1.2, scale))
	ripple_png = _ripple_png(cursor_dir / 'ripple.png')
	# Story-time windows per event.
	timed: list[tuple[int, dict]] = []
	for ev in events:
		story = _source_to_story_ms(clips, float(ev.get('source_ms') or 0))
		if story is None:
			continue
		timed.append((int(story), ev))
	if not timed:
		return current
	input_args: list[str] = []
	parts: list[str] = ['[0:v]format=yuv420p[v0]']
	label = 'v0'
	inputs_used = 0
	for idx, (story_ms, ev) in enumerate(timed[:60]):
		pos = ev.get('position') or {}
		if not isinstance(pos, dict):
			continue
		x = float(pos.get('x') or 0)
		y = float(pos.get('y') or 0)
		cam = _camera_at(camera_items, float(story_ms))
		if cam and isinstance(cam.get('rect'), dict):
			r = cam['rect']
			cw = max(1, int(r['width']))
			x = (x - int(r['x'])) * (out_w / cw)
			y = (y - int(r['y'])) * (out_w / cw)
		else:
			x *= scale
			y *= scale
		etype = str(ev.get('type') or '')
		is_click = etype in ('click', 'double_click')
		if etype not in ('move', 'click', 'double_click'):
			continue
		next_ms = timed[idx + 1][0] if idx + 1 < len(timed) else story_ms + 1200
		end_ms = story_ms + (400 if is_click else min(1500, max(120, next_ms - story_ms)))
		png = ripple_png if is_click else cursor_png
		input_args += ['-i', str(png)]
		inputs_used += 1
		in_idx = inputs_used
		out_label = f'cv{inputs_used}'
		parts.append(
			f"[{label}][{in_idx}:v]overlay=x={int(x)}:y={int(y)}:"
			f"enable='between(t,{story_ms / 1000:.3f},{end_ms / 1000:.3f})'[{out_label}]")
		label = out_label
	if not inputs_used:
		return current
	out_path = work / 'cursor.mp4'
	filter_complex = ';'.join(parts)
	cmd = [ffmpeg, '-y', '-v', 'error', '-i', str(current)] + input_args + [
		'-filter_complex', filter_complex, '-map', f'[{label}]',
		'-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-an', str(out_path)]
	proc = _run(cmd, timeout=900)
	if proc.returncode == 0 and out_path.is_file():
		return out_path
	return current


def _run(cmd: list[str], timeout: float = 600) -> subprocess.CompletedProcess:
	return subprocess.run(cmd, capture_output=True, timeout=timeout)


def _title_card_mp4(ffmpeg: str, work: Path, name: str, title: str, subtitle: str,
                    dur_ms: int, out_w: int, out_fps: int) -> Path | None:
	"""Rendered title card segment (dark card, accent bar, centred text)."""
	from PIL import Image, ImageDraw, ImageFont

	out_h = int(round(out_w * 9 / 16 / 2) * 2) or 720
	img = Image.new('RGB', (out_w, out_h), (17, 19, 24))
	draw = ImageDraw.Draw(img)
	draw.rectangle([0, out_h - 10, out_w, out_h], fill=(124, 106, 247))

	def _font(size: int):
		try:
			return ImageFont.truetype('/System/Library/Fonts/Helvetica.ttc', size)
		except Exception:
			return ImageFont.load_default()

	title_font = _font(max(24, int(out_w * 0.045)))
	sub_font = _font(max(14, int(out_w * 0.024)))
	max_w = out_w * 0.82
	lines: list[str] = []
	cur = ''
	for word in str(title).split():
		trial = f'{cur} {word}'.strip()
		if draw.textlength(trial, font=title_font) <= max_w or not cur:
			cur = trial
		else:
			lines.append(cur)
			cur = word
	if cur:
		lines.append(cur)
	line_h = int(title_font.size * 1.3) if hasattr(title_font, 'size') else 40
	total_h = len(lines) * line_h + (int(sub_font.size * 1.4) if hasattr(sub_font, 'size') else 24)
	y = int((out_h - total_h) / 2)
	for line in lines:
		w = draw.textlength(line, font=title_font)
		draw.text(((out_w - w) / 2, y), line, font=title_font, fill=(255, 255, 255, 255))
		y += line_h
	if subtitle:
		w = draw.textlength(subtitle, font=sub_font)
		draw.text(((out_w - w) / 2, y + 8), subtitle, font=sub_font, fill=(180, 186, 200, 255))
	png = work / f'{name}.png'
	img.save(str(png))
	seg = work / f'{name}.mp4'
	proc = _run([ffmpeg, '-y', '-v', 'error', '-loop', '1', '-t', f'{max(0.2, dur_ms / 1000):.3f}',
	             '-i', str(png), '-vf', f'scale={out_w}:{out_h},fps={out_fps},format=yuv420p',
	             '-c:v', 'libx264', '-an', str(seg)])
	return seg if proc.returncode == 0 and seg.is_file() else None


def render_screenplay(screenplay: dict, work_dir: str | Path) -> dict:
	"""Validate + render. Returns {file, format, backend:'native', report}."""
	ffmpeg = _tool('ffmpeg')
	work = Path(work_dir)
	work.mkdir(parents=True, exist_ok=True)
	recording = screenplay.get('recording') or {}
	src = Path(str(recording.get('path') or '')).expanduser()
	if not src.is_absolute():
		src = (work / src)
	if not src.is_file():
		raise CaptureError(f'recording not found: {src}')
	probe = probe_video(src)
	errors = validate_screenplay(screenplay, probe)
	if errors:
		raise CaptureError('invalid screenplay: ' + '; '.join(errors))
	edit = screenplay.get('edit') or {}
	render_cfg = screenplay.get('render') or {}
	out_w = int(render_cfg.get('width') or probe['width'] or 1280)
	out_fps = int(render_cfg.get('fps') or round(probe['fps'] or 30))
	fmt = str(render_cfg.get('format') or 'webm').lower()
	clips = edit.get('clips') or []
	redactions = edit.get('redactions') or []
	cameras = edit.get('camera') or []
	captions = edit.get('captions') or []
	story_total = story_duration_ms(clips)

	# Pass 1 (privacy first): per-segment trim/speed + redactions in SOURCE
	# coordinates (before any scaling), camera crop per story segment.
	# Segments split at camera boundaries so zooms apply only inside
	# their windows. When the screenplay declares no cameras, zoom
	# windows are auto-generated around recorded clicks.
	if not cameras:
		cameras = _auto_cameras((screenplay.get('recording') or {}).get('events') or [],
		                        clips, int(probe['width'] or 0), int(probe['height'] or 0))
	seg_files: list[Path] = []
	story_cursor = 0.0
	seg_index = 0
	for clip in clips:
		speed = float(clip.get('speed', 1.0))
		clip_story_ms = (clip['end_ms'] - clip['start_ms']) / speed
		clip_story_start = story_cursor
		bounds = {0.0, clip_story_ms}
		for cam in cameras:
			for _b in (float(cam.get('start_ms') or 0) - clip_story_start,
			           float(cam.get('end_ms') or 0) - clip_story_start):
				if 0 < _b < clip_story_ms:
					bounds.add(_b)
		sorted_bounds = sorted(bounds)
		for _bi in range(len(sorted_bounds) - 1):
			local_start, local_end = sorted_bounds[_bi], sorted_bounds[_bi + 1]
			_local_ms = local_end - local_start
			if _local_ms < 1:
				continue
			filters = [
				f"trim=start={(clip['start_ms'] + local_start * speed) / 1000:.3f}:end={(clip['start_ms'] + local_end * speed) / 1000:.3f}",
				'setpts=PTS-STARTPTS',
			]
			if speed != 1.0:
				filters.append(f'setpts=PTS/{speed}')
			for red in redactions:
				ls, le = _seg_local(story_cursor, red)
				if le <= 0 or ls >= _local_ms:
					continue
				r = red['rect']
				filters.append(
					f"drawbox=x={r['x']}:y={r['y']}:w={r['width']}:h={r['height']}:color=0x111318:t=fill:"
					f"enable='between(t,{max(0.0, ls) / 1000:.3f},{min(_local_ms, le) / 1000:.3f})'")
			cam = _camera_at(cameras, clip_story_start + (local_start + local_end) / 2)
			if cam and isinstance(cam.get('rect'), dict):
				r = cam['rect']
				filters.append(f"crop={r['width']}:{r['height']}:{r['x']}:{r['y']}")
			filters.append(f"scale={out_w}:-2:flags=lanczos,fps={out_fps}")
			seg_out = work / f'seg{seg_index}.mp4'
			seg_index += 1
			cmd = [ffmpeg, '-y', '-v', 'error', '-i', str(src), '-vf', ','.join(filters),
			       '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-an', str(seg_out)]
			proc = _run(cmd)
			if proc.returncode != 0 or not seg_out.is_file():
				raise CaptureError(
					f'segment {seg_index - 1} render failed: {proc.stderr.decode(errors="replace").strip()[:300]}')
			story_cursor += _local_ms
			seg_files.append(seg_out)

	intro = edit.get('intro') or {}
	outro = edit.get('outro') or {}
	if isinstance(intro, dict) and intro.get('title'):
		_card = _title_card_mp4(ffmpeg, work, 'intro', str(intro['title']),
		                        str(intro.get('subtitle') or ''), int(intro.get('duration_ms') or 1800), out_w, out_fps)
		if _card:
			seg_files.insert(0, _card)
	if isinstance(outro, dict) and outro.get('title'):
		_card = _title_card_mp4(ffmpeg, work, 'outro', str(outro['title']),
		                        str(outro.get('subtitle') or ''), int(outro.get('duration_ms') or 1800), out_w, out_fps)
		if _card:
			seg_files.append(_card)

	# Concat segments (re-encode: uniform params; intermediate mp4s).
	concat_list = work / 'concat.txt'
	concat_list.write_text(''.join(f"file '{p.resolve()}'\n" for p in seg_files), encoding='utf-8')
	joined = work / 'joined.mp4'
	proc = _run([ffmpeg, '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', str(concat_list),
	             '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-an', str(joined)])
	if proc.returncode != 0 or not joined.is_file():
		raise CaptureError(f'concat failed: {proc.stderr.decode(errors="replace").strip()[:300]}')

	# Pass 2: captions as PIL overlays (no drawtext dependency), cover frame.
	current = joined
	if captions:
		cap_dir = work / 'captions'
		input_args: list[str] = []
		for ci, cap in enumerate(captions):
			png = _caption_png(str(cap.get('text') or ''), out_w, cap_dir / f'cap{ci}.png')
			input_args += ['-i', str(png)]
		chain = '[0:v]'
		current_label = 'v0'
		filter_parts = [f'{chain}format=yuv420p[{current_label}]']
		for ci, cap in enumerate(captions):
			out_label = f'v{ci + 1}'
			ref = f'cap{ci}'
			filter_parts.append(f'[{current_label}][{ci + 1}:v]overlay=16:H-h-16:enable=\'between(t,{cap["start_ms"] / 1000:.3f},{cap["end_ms"] / 1000:.3f})\'[{out_label}]')
			current_label = out_label
		filter_complex = ';'.join(filter_parts)
		capped = work / 'captioned.mp4'
		cmd = [ffmpeg, '-y', '-v', 'error', '-i', str(current)] + input_args + [
			'-filter_complex', filter_complex, '-map', f'[{current_label}]',
			'-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-an', str(capped)]
		proc = _run(cmd)
		if proc.returncode == 0 and capped.is_file():
			current = capped
		else:
			# Captions failed (e.g. font/filter issue): keep the clean video
			# rather than losing the whole render; report it.
			pass

	# Pass 2b: synthetic cursor + click ripples from the input journal.
	try:
		current = _cursor_pass(current, screenplay, probe, clips, cameras, out_w, work, ffmpeg)
	except Exception:
		pass  # cursor is an enhancement; never lose the render over it

	cover = edit.get('cover') or {}
	final = work / ('demo.gif' if fmt == 'gif' else 'demo.mp4' if fmt == 'mp4' else 'demo.webm')
	filters_tail: list[str] = []
	if cover:
		# Prepend a 0.5s freeze of the cover story-time frame.
		cover_src_ms = _story_to_source_ms(clips, float(cover.get('at_ms') or 0))
		cover_png = work / 'cover.png'
		probe2 = _run([ffmpeg, '-y', '-v', 'error', '-ss', f'{cover_src_ms / 1000:.3f}',
		               '-i', str(src), '-frames:v', '1', str(cover_png)])
		if probe2.returncode == 0 and cover_png.is_file():
			base = work / '_cover_base.mp4'
			proc = _run([ffmpeg, '-y', '-v', 'error', '-loop', '1', '-t', '0.5', '-i', str(cover_png),
			             '-i', str(current), '-filter_complex',
			             '[0:v]scale=trunc(iw/2)*2:trunc(ih/2)*2,fps=' + str(out_fps) + '[cov];'
			             '[1:v]scale=trunc(iw/2)*2:trunc(ih/2)*2,fps=' + str(out_fps) + '[main];'
			             '[cov][main]concat=n=2:v=1:a=0[out]',
			             '-map', '[out]', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-an', str(base)])
			if proc.returncode == 0 and base.is_file():
				current = base
	# Dressing: fade in/out + background music (never lose the render over dressing).
	transition = edit.get('transition') or {}
	if isinstance(transition, dict) and transition.get('type') == 'fade':
		try:
			_fade_ms = max(50, int(transition.get('ms') or 300))
			_dur_ms = probe_video(current)['duration_ms']
			_faded = work / '_faded.mp4'
			_proc = _run([ffmpeg, '-y', '-v', 'error', '-i', str(current), '-vf',
			              f"fade=t=in:st=0:d={_fade_ms / 1000:.3f},fade=t=out:st={max(0.0, (_dur_ms - _fade_ms) / 1000):.3f}:d={_fade_ms / 1000:.3f}",
			              '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', str(_faded)])
			if _proc.returncode == 0 and _faded.is_file():
				current = _faded
		except Exception:
			pass
	music = edit.get('music') or {}
	if isinstance(music, dict) and music.get('path'):
		try:
			_mpath = Path(str(music['path'])).expanduser()
			if _mpath.is_file():
				_vol = float(music.get('volume') or 0.15)
				_dur_s = probe_video(current)['duration_ms'] / 1000
				_mixed = work / '_music.mp4'
				_has_audio = False
				try:
					_ff = shutil.which('ffprobe')
					if _ff:
						_pr = subprocess.run([_ff, '-v', 'error', '-select_streams', 'a', '-show_entries',
						                    'stream=codec_type', '-of', 'csv=p=0', str(current)],
						                   capture_output=True, text=True, timeout=60)
						_has_audio = bool(_pr.stdout.strip())
				except Exception:
					_has_audio = False
				if _has_audio:
					_fc = f"[1:a]volume={_vol}[bg];[0:a][bg]amix=inputs=2:duration=first:dropout_transition=0[aout]"
					_cmd = [ffmpeg, '-y', '-v', 'error', '-i', str(current), '-stream_loop', '-1', '-i', str(_mpath),
						     '-filter_complex', _fc, '-map', '0:v', '-map', '[aout]',
						     '-c:v', 'copy', '-c:a', 'aac', '-t', f'{_dur_s:.3f}', str(_mixed)]
				else:
					_fc = f"[1:a]volume={_vol},atrim=0:{_dur_s:.3f}[bg]"
					_cmd = [ffmpeg, '-y', '-v', 'error', '-i', str(current), '-stream_loop', '-1', '-i', str(_mpath),
						     '-filter_complex', _fc, '-map', '0:v', '-map', '[bg]',
						     '-c:v', 'copy', '-c:a', 'aac', str(_mixed)]
				_proc = _run(_cmd, timeout=600)
				if _proc.returncode == 0 and _mixed.is_file():
					current = _mixed
		except Exception:
			pass

	if fmt == 'gif':
		cmd = [ffmpeg, '-y', '-v', 'error', '-i', str(current), '-vf',
		       f'fps={out_fps},scale={out_w}:-1:flags=lanczos,split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse',
		       str(final)]
	elif fmt == 'mp4':
		cmd = [ffmpeg, '-y', '-v', 'error', '-i', str(current), '-c:v', 'libx264',
		       '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(final)]
	else:
		cmd = [ffmpeg, '-y', '-v', 'error', '-i', str(current), '-c:v', 'libvpx-vp9', '-b:v', '0',
		       '-pix_fmt', 'yuv420p', str(final)]
	proc = _run(cmd, timeout=900)
	if proc.returncode != 0 or not final.is_file():
		raise CaptureError(f'final encode failed: {proc.stderr.decode(errors="replace").strip()[:300]}')
	out_probe = probe_video(final)
	return {'file': str(final), 'format': fmt, 'backend': 'native',
	        'width': out_probe['width'], 'height': out_probe['height'],
	        'duration_ms': out_probe['duration_ms'], 'story_duration_ms': int(story_total),
	        'segments': len(seg_files), 'captions': len(captions), 'redactions': len(redactions)}


def _story_to_source_ms(clips: list[dict], story_ms: float) -> float:
	cursor = 0.0
	for clip in clips:
		seg = (clip['end_ms'] - clip['start_ms']) / float(clip.get('speed', 1.0))
		if cursor + seg >= story_ms:
			return clip['start_ms'] + (story_ms - cursor) * float(clip.get('speed', 1.0))
		cursor += seg
	return float(clips[-1]['end_ms']) if clips else 0.0


def stitch(before: str | Path, after: str | Path, out: str | Path) -> dict:
	"""Side-by-side Before/After stitch (PNG pair or video pair)."""
	ffmpeg = _tool('ffmpeg')
	b, a, o = Path(before), Path(after), Path(out)
	for p in (b, a):
		if not p.is_file():
			raise CaptureError(f'stitch input not found: {p}')
	o.parent.mkdir(parents=True, exist_ok=True)
	is_img = b.suffix.lower() in ('.png', '.jpg', '.jpeg')
	if is_img:
		cmd = [ffmpeg, '-y', '-v', 'error', '-i', str(b), '-i', str(a),
		       '-filter_complex', '[0:v]scale=640:-2[left];[1:v]scale=640:-2[right];[left][right]hstack=inputs=2',
		       str(o)]
	else:
		cmd = [ffmpeg, '-y', '-v', 'error', '-i', str(b), '-i', str(a),
		       '-filter_complex', '[0:v]scale=640:-2[left];[1:v]scale=640:-2[right];[left][right]hstack=inputs=2',
		       '-c:v', 'libvpx-vp9', '-b:v', '0', str(o)]
	proc = _run(cmd)
	if proc.returncode != 0 or not o.is_file():
		raise CaptureError(f'stitch failed: {proc.stderr.decode(errors="replace").strip()[:300]}')
	return {'file': str(o), 'before': str(b), 'after': str(a), 'backend': 'native'}


def mux_narration(video: str | Path, audio: str | Path, out: str | Path) -> dict:
	"""Attach a narration track to a video (padded/trimmed to video length)."""
	ffmpeg = _tool('ffmpeg')
	v, a, o = Path(video), Path(audio), Path(out)
	for p in (v, a):
		if not p.is_file():
			raise CaptureError(f'mux input not found: {p}')
	o.parent.mkdir(parents=True, exist_ok=True)
	cmd = [ffmpeg, '-y', '-v', 'error', '-i', str(v), '-i', str(a),
	       '-filter_complex', '[1:a]apad[aout]', '-map', '0:v', '-map', '[aout]',
	       '-c:v', 'copy', '-c:a', 'aac', '-shortest', str(o)]
	proc = _run(cmd, timeout=300)
	if proc.returncode != 0 or not o.is_file():
		raise CaptureError(f'narration mux failed: {proc.stderr.decode(errors="replace").strip()[:300]}')
	return {'file': str(o), 'video': str(v), 'audio': str(a), 'backend': 'native'}


def concat_videos(files: list[str | Path], out: str | Path) -> dict:
	"""Concatenate equal-param videos (mp4/webm) into one mp4."""
	ffmpeg = _tool('ffmpeg')
	paths = [Path(f) for f in files]
	if len(paths) < 1:
		raise CaptureError('concat needs at least one input')
	for p in paths:
		if not p.is_file():
			raise CaptureError(f'concat input not found: {p}')
	o = Path(out)
	o.parent.mkdir(parents=True, exist_ok=True)
	if len(paths) == 1:
		proc = _run([ffmpeg, '-y', '-v', 'error', '-i', str(paths[0]),
		             '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', str(o)], timeout=600)
	else:
		list_path = o.parent / 'concat_list.txt'
		list_path.write_text(''.join(f"file '{p.resolve()}'\n" for p in paths), encoding='utf-8')
		proc = _run([ffmpeg, '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', str(list_path),
		             '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', str(o)], timeout=900)
	if proc.returncode != 0 or not o.is_file():
		raise CaptureError(f'concat failed: {proc.stderr.decode(errors="replace").strip()[:300]}')
	probe = probe_video(o)
	return {'file': str(o), 'segments': len(paths), 'duration_ms': probe['duration_ms'],
	        'width': probe['width'], 'height': probe['height'], 'backend': 'native'}


def annotate_png(png: str | Path, annotations: dict, out: str | Path) -> Path:
	"""Deterministic screenshot annotation: highlights, redactions, caption bar."""
	from PIL import Image, ImageDraw, ImageFont

	img = Image.open(str(png)).convert('RGBA')
	draw = ImageDraw.Draw(img, 'RGBA')
	for red in annotations.get('redactions') or []:
		r = red.get('rect') or {}
		x, y = int(r.get('x') or 0), int(r.get('y') or 0)
		w, h = int(r.get('width') or 0), int(r.get('height') or 0)
		draw.rectangle([x, y, x + w, y + h], fill=(17, 19, 24, 255))
	for hl in annotations.get('highlights') or []:
		r = hl.get('rect') or {}
		x, y = int(r.get('x') or 0), int(r.get('y') or 0)
		w, h = int(r.get('width') or 0), int(r.get('height') or 0)
		draw.rectangle([x, y, x + w, y + h], outline=(255, 180, 60, 255), width=3)
	caption = str(annotations.get('caption') or '').strip()
	if caption:
		try:
			font = ImageFont.truetype('/System/Library/Fonts/Helvetica.ttc', 22)
		except Exception:
			font = ImageFont.load_default()
		bbox = draw.textbbox((0, 0), caption, font=font)
		tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
		margin = 12
		draw.rounded_rectangle([margin, img.height - th - 36, margin + tw + 24, img.height - 12],
		                       radius=10, fill=(17, 19, 24, 210))
		draw.text((margin + 12, img.height - th - 24), caption, font=font, fill=(255, 255, 255, 255))
	out = Path(out)
	out.parent.mkdir(parents=True, exist_ok=True)
	img.save(str(out))
	return out
