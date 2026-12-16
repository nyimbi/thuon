# core/notebook_podcast.py
"""Notebook podcast/video pipeline + citation verification, extracted
from capabilities/notebook.py (800-line cap rule).

Functions take the cap instance as `eng` and call back into its
retained helpers (_llm, _retrieve, _context, _save_note, _profile,
citation delegates) so behaviour is unchanged; the cap keeps thin
delegating methods. Static helpers (_vtt_to_text) take no receiver.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import numpy as np

from core.capability_support import require_text

def _loads_json(text: str):
	raw = str(text or '').strip()
	try:
		return json.loads(raw)
	except Exception:
		pass
	for pattern in (r'\[.*\]', r'\{.*\}'):
		m = re.search(pattern, raw, re.S)
		if m:
			try:
				return json.loads(m.group(0))
			except Exception:
				continue
	return None


def _normalize_speaker(raw: object, idx: int) -> str:
	# Normalize free-form speaker labels ("Host 1", "HOST B", "Narrator")
	# to A/B by whole-token markers only ("BOB" is not host B, a label
	# merely ending in B is not either); else alternate by position.
	tokens = re.findall(r'[A-Z0-9]+', str(raw or '').upper())
	if 'B' in tokens or '2' in tokens or 'SECOND' in tokens:
		return 'B'
	if 'A' in tokens or '1' in tokens or 'FIRST' in tokens:
		return 'A'
	return 'AB'[idx % 2]


_AUDIO_FORMATS = {
	'deep_dive': 'a lively two-host deep-dive conversation unpacking and connecting the key topics',
	'brief': 'a concise single-narrator overview of the key takeaways (under two minutes spoken)',
	'critique': 'a two-host constructive critique: strengths, weaknesses, and evidence for each',
	'debate': 'a formal back-and-forth debate presenting multiple perspectives fairly',
}
_VOICES = {'A': 'en-US-AriaNeural', 'B': 'en-US-GuyNeural'}
_VOICES_ALT = {'A': 'en-US-JennyNeural', 'B': 'en-GB-RyanNeural'}

def _parse_script_file(eng, path: str) -> tuple[list[dict] | None, str]:
	"""Parse an edited podcast-script artifact back into dialogue
	lines: `**SPEAKER:** text` entries under ## Intro/Body/Outro
	headers (the format audio_overview writes). Unknown lines are
	skipped; per-line runtime estimates are stripped."""
	p = Path(str(path)).expanduser()
	if not p.is_file():
		return None, f'script_path not found: {path}'
	if p.suffix.lower() not in ('.md', '.txt'):
		return None, 'script_path must be a .md or .txt script artifact'
	lines: list[dict] = []
	segment = 'body'
	for raw in p.read_text(encoding='utf-8', errors='replace').splitlines():
		line = raw.strip()
		m_head = re.match(r'#{2,3}\s+(Intro|Body|Outro)\b', line, re.I)
		if m_head:
			segment = m_head.group(1).lower()
			continue
		m = re.match(r'\*\*(.+?)\*\*:?\s*(.*)$', line)
		if not m:
			continue
		text = re.sub(r'\s+_\(~[\d.]+s\)_\s*$', '', m.group(2) or '').strip()
		if text:
			lines.append({'segment': segment, 'speaker': _normalize_speaker(m.group(1), len(lines)), 'text': text})
	if not lines:
		return None, f'no dialogue lines parsed from {path} (expected **A:**/**B:** entries)'
	return lines, ''

def _synthesize_script(eng, fmt: str, script: list[dict]):
	"""Per-line TTS with speaker fallback chain -> joined,
	peak-normalized audio. Returns (audio, sample_rate,
	voices_used, error) — audio is None on failure."""
	from core.tts import synthesize

	import soundfile as sf

	segments: list = []
	sr = None
	voices_used: list[str] = []
	for line in script:
		voice = '' if fmt == 'brief' else _VOICES.get(line['speaker'], '')
		# Fallback chain: speaker voice -> alternate distinct voice ->
		# engine default. Never silently collapse both hosts to the
		# default voice without recording it (that reads as one voice).
		alt = _VOICES_ALT.get(line['speaker'], '') if fmt != 'brief' else ''
		out = None
		used_voice = ''
		# Dedupe attempts (brief format: voice == alt == '' must not
		# retry the identical empty voice three times per line).
		for attempt_voice in dict.fromkeys((voice, alt, '')):
			out = synthesize(line['text'], voice=attempt_voice)
			if out.get('status') == 'success':
				used_voice = attempt_voice or '(engine default)'
				break
		voices_used.append(used_voice)
		if not out or out.get('status') != 'success':
			return None, sr, voices_used, f"TTS failed for line: {out.get('error') if out else 'unknown'}"
		data, this_sr = sf.read(out['path'], dtype='float32')
		if data.ndim > 1:
			data = data[:, 0]
		if sr is None:
			sr = int(this_sr)
		elif int(this_sr) != sr:
			from core.narration_edit import resample

			data = resample(data.astype('float32'), int(this_sr), sr)
		segments.append(data.astype('float32'))
		segments.append(np.zeros(int(0.25 * sr), dtype='float32'))
		Path(out['path']).unlink(missing_ok=True)
	assert sr is not None  # set from the first synthesized line above
	audio = np.concatenate(segments) if segments else np.zeros(0, dtype=np.float32)
	peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
	if peak > 0:
		audio = audio * np.float32(10 ** (-3.5 / 20) / peak)
	return audio, sr, voices_used, ''

def audio_overview(eng, topic: str = '', format: str = 'deep_dive', collection: str = '',
				   sources: str = '', length: str = 'default', target_minutes: str = '',
				   research: str = 'false', script_path: str = '') -> dict:
	"""Podcast from a topic search, a collection, or an explicit document
	selection (sources = comma-separated source-path substrings, e.g. a
	kb_query searched set). Topic may be empty when sources are given.

	length: short|default|long word-budget scaling, or target_minutes
	(explicit minutes, ~150 spoken words/min) to size the episode.
	research=true first gathers fresh web sources on the topic (SOTA
	context beyond the KB) and folds them into the script context.
	script_path: re-render an edited podcast-script artifact instead
	of generating one (the human join-in/edit path) — lines are
	parsed from `**A:** text` entries under ## Intro/Body/Outro.
	"""
	if not str(topic or '').strip() and not str(sources or '').strip() and not str(script_path or '').strip():
		require_text(topic=topic)
	fmt = str(format or 'deep_dive').strip().lower().replace(' ', '_').replace('-', '_')
	if fmt not in _AUDIO_FORMATS:
		fmt = 'deep_dive'
	web_sources: list[str] = []
	research_error = ''
	script: list[dict] | None = None
	if str(script_path or '').strip():
		script, parse_error = eng._parse_script_file(str(script_path))
		if parse_error or not script:
			return {'status': 'error', 'error': parse_error or 'no dialogue lines found in script_path'}
		budget = sum(len(l['text'].split()) for l in script)
		topic = str(topic or Path(str(script_path)).stem)
	else:
		budget = eng._length_budget(fmt, length, target_minutes)
		results = eng._retrieve(str(topic), str(collection or ''), limit=10, sources=str(sources or ''))
		if str(research or 'false').strip().lower() in ('true', '1', 'yes') and str(topic or '').strip():
			web_results, web_sources, research_error = eng._web_research(str(topic), limit=3)
			results = results + web_results
		if not results:
			return {'status': 'error', 'error': 'no matching sources found for this podcast topic/selection',
					'research_error': research_error or None}
		script = eng._script(fmt, results, str(topic), word_budget=budget)
	if not script:
		return {'status': 'error', 'error': 'could not build an overview script from the sources'}
	# Script-first artifact: persist the structured script BEFORE any
	# synthesis, so it exists (and can be edited/re-rendered) even if
	# TTS fails partway. Runtime estimated at ~150 spoken words/min.
	from core.bundle import writable_data_dir

	script_stamp = time.strftime('%Y%m%d-%H%M%S')
	script_dir = writable_data_dir() / 'exports' / 'notebook'
	script_dir.mkdir(parents=True, exist_ok=True)
	script_out_path = script_dir / f'podcast-script-{script_stamp}.md'
	script_lines_md: list[str] = [
		f'# Podcast script — {topic or sources or "selection"}', '',
		f'Format: {fmt} · Estimated runtime: {round(sum(len(l["text"].split()) for l in script) / 2.5)}s · Lines: {len(script)}', '']
	current_segment = None
	for entry in script:
		if entry.get('segment') != current_segment:
			current_segment = entry.get('segment') or 'body'
			script_lines_md += [f"## {current_segment.title()}", '']
		est = round(len(str(entry['text']).split()) / 2.5, 1)
		script_lines_md.append(f"**{entry['speaker']}:** {entry['text']}  _(~{est}s)_")
		script_lines_md.append('')
	script_out_path.write_text('\n'.join(script_lines_md), encoding='utf-8')
	estimated_runtime = round(sum(len(l['text'].split()) for l in script) / 2.5)
	# Split over-long lines at sentence boundaries (TTS engines cap
	# input length; a truncated line would silently lose its ending).
	expanded: list[dict] = []
	for entry in script:
		text = str(entry.get('text') or '')
		if len(text) <= 800:
			expanded.append(entry)
			continue
		buf = ''
		for sent in re.split(r'(?<=[.!?])\s+', text):
			if buf and len(buf) + len(sent) + 1 > 800:
				expanded.append({'segment': entry.get('segment', 'body'), 'speaker': entry['speaker'], 'text': buf})
				buf = sent
			else:
				buf = (buf + ' ' + sent).strip()
		if buf:
			expanded.append({'segment': entry.get('segment', 'body'), 'speaker': entry['speaker'], 'text': buf})
	script = expanded
	audio, sr, voices_used, tts_error = eng._synthesize_script(fmt, script)
	if tts_error or audio is None:
		return {'status': 'error', 'error': tts_error or 'TTS failed'}
	assert sr is not None  # set from the first synthesized line above
	from core.bundle import writable_data_dir
	from core.narration_edit import write_mp3, write_wav

	out_dir = writable_data_dir() / 'exports' / 'notebook'
	out_dir.mkdir(parents=True, exist_ok=True)
	stamp = time.strftime('%Y%m%d-%H%M%S')
	wav_path = out_dir / f'audio-overview-{stamp}.wav'
	mp3_path = out_dir / f'audio-overview-{stamp}.mp3'
	write_wav(wav_path, audio, sr)
	write_mp3(mp3_path, audio, sr)
	script_md = '\n\n'.join(f"**{l['speaker']}:** {l['text']}" for l in script)
	saved = eng._save_note('audio-overview', f"Audio overview: {topic or sources or 'selection'}", script_md)
	return {'status': 'success', 'format': fmt, 'audio_mp3': str(mp3_path),
			'audio_wav': str(wav_path), 'duration_s': round(len(audio) / sr, 1) if sr else 0,
			'lines': len(script), 'script_preview': [l['text'][:120] for l in script[:4]],
			'voices_used': voices_used, 'distinct_voices': len(set(voices_used)),
			'length': str(length or 'default'), 'word_budget': budget, 'web_sources': web_sources,
			'research_error': research_error,
			'script_path': str(script_out_path), 'estimated_runtime_s': estimated_runtime,
			're_rendered_from': str(script_path) if str(script_path or '').strip() else None,
			'segments': list(dict.fromkeys(str(l.get('segment') or 'body') for l in script)),
			'saved_note': saved}

def _vtt_to_text(vtt: str) -> str:
	seen: list[str] = []
	for line in str(vtt or '').splitlines():
		line = line.strip()
		if not line or line == 'WEBVTT' or '-->' in line or line.startswith(('Kind:', 'Language:')) or line.isdigit():
			continue
		line = re.sub(r'<[^>]+>', '', line).strip()
		line = re.sub(r'^\d{2}:\d{2}:\d{2}\.\d{3}\s*', '', line)
		if line and (not seen or seen[-1] != line):
			seen.append(line)
	return ' '.join(seen).strip()

def video_overview(eng, topic: str = '', format: str = 'deep_dive', collection: str = '',
				   sources: str = '', length: str = 'default', script_path: str = '') -> dict:
	"""Video overview: the podcast script rendered as narrated slides
	(one PIL slide per dialogue line + the two-host TTS audio muxed
	to MP4 via ffmpeg). The script artifact is saved BEFORE
	synthesis, same contract as audio_overview; script_path
	re-renders an edited script (join-in path)."""
	import shutil
	import subprocess

	fmt = str(format or 'deep_dive').strip().lower().replace(' ', '_').replace('-', '_')
	if fmt not in _AUDIO_FORMATS:
		fmt = 'deep_dive'
	script: list[dict] | None = None
	if str(script_path or '').strip():
		script, parse_error = eng._parse_script_file(str(script_path))
		if parse_error or not script:
			return {'status': 'error', 'error': parse_error or 'no dialogue lines found in script_path'}
		topic = str(topic or Path(str(script_path)).stem)
	else:
		if not str(topic or '').strip() and not str(sources or '').strip():
			require_text(topic=topic)
		results = eng._retrieve(str(topic), str(collection or ''), limit=10, sources=str(sources or ''))
		if not results:
			return {'status': 'error', 'error': 'no matching sources found for this video topic/selection'}
		script = eng._script(fmt, results, str(topic),
							  word_budget=eng._length_budget(fmt, length, ''))
	if not script:
		return {'status': 'error', 'error': 'could not build an overview script from the sources'}
	from core.bundle import writable_data_dir

	out_dir = writable_data_dir() / 'exports' / 'notebook'
	out_dir.mkdir(parents=True, exist_ok=True)
	stamp = time.strftime('%Y%m%d-%H%M%S')
	script_out = out_dir / f'podcast-script-{stamp}.md'
	md_lines = [f'# Video overview script — {topic}', '',
				f'Format: {fmt} · Lines: {len(script)}', '']
	current = None
	for entry in script:
		if entry.get('segment') != current:
			current = entry.get('segment') or 'body'
			md_lines += [f'## {current.title()}', '']
		md_lines.append(f"**{entry['speaker']}:** {entry['text']}")
		md_lines.append('')
	script_out.write_text('\n'.join(md_lines), encoding='utf-8')
	ffmpeg = shutil.which('ffmpeg')
	if not ffmpeg:
		return {'status': 'error', 'error': 'ffmpeg not found on PATH; script saved but video not rendered',
				'script_path': str(script_out)}
	audio, sr, voices_used, tts_error = eng._synthesize_script(fmt, script)
	if tts_error or audio is None or not sr:
		return {'status': 'error', 'error': tts_error or 'TTS failed', 'script_path': str(script_out)}
	work = out_dir / f'video-frames-{stamp}'
	work.mkdir(parents=True, exist_ok=True)
	try:
		from core.narration_edit import write_wav
		from PIL import Image, ImageDraw, ImageFont

		def _font(size: int):
			for cand in ('/System/Library/Fonts/Helvetica.ttc',
						 '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
						 '/opt/homebrew/share/fonts/DejaVuSans.ttf'):
				try:
					return ImageFont.truetype(cand, size)
				except Exception:
					continue
			return ImageFont.load_default()

		title_font, body_font, small_font = _font(44), _font(34), _font(22)
		total_words = max(1, sum(len(str(l['text']).split()) for l in script))
		total_s = len(audio) / float(sr)
		list_lines: list[str] = []
		for i, entry in enumerate(script):
			img = Image.new('RGB', (1280, 720), (18, 20, 28))
			draw = ImageDraw.Draw(img)
			draw.text((60, 48), str(topic)[:70], fill=(148, 163, 184), font=small_font)
			speaker = str(entry.get('speaker') or 'A')
			color = (125, 211, 252) if speaker == 'A' else (253, 186, 116)
			draw.text((60, 96), f'Host {speaker}', fill=color, font=title_font)
			words = str(entry['text']).split()
			wrapped, line = [], ''
			for w in words:
				if len(line) + len(w) + 1 > 52:
					wrapped.append(line)
					line = w
				else:
					line = (line + ' ' + w).strip()
			if line:
				wrapped.append(line)
			y = 190
			for wl in wrapped[:9]:
				draw.text((60, y), wl, fill=(226, 232, 240), font=body_font)
				y += 52
			frame = work / f'frame-{i:04d}.png'
			img.save(frame)
			dur = max(1.5, total_s * len(str(entry['text']).split()) / total_words)
			list_lines.append(f"file '{frame}'\nduration {dur:.3f}")
		if list_lines:
			list_lines.append(list_lines[-1].split('\n')[0])  # concat demuxer repeats last frame
		list_path = work / 'frames.txt'
		list_path.write_text('\n'.join(list_lines), encoding='utf-8')
		wav_path = work / 'narration.wav'
		write_wav(wav_path, audio, sr)
		mp4_path = out_dir / f'video-overview-{stamp}.mp4'
		proc = subprocess.run(
			[ffmpeg, '-y', '-f', 'concat', '-safe', '0', '-i', str(list_path),
			 '-i', str(wav_path), '-map', '0:v', '-map', '1:a',
			 '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest', str(mp4_path)],
			capture_output=True, text=True, timeout=900)
		if proc.returncode != 0 or not mp4_path.is_file():
			return {'status': 'error',
					'error': f'ffmpeg failed ({proc.returncode}): {(proc.stderr or "")[-400:]}',
					'script_path': str(script_out)}
	finally:
		import shutil as _sh

		_sh.rmtree(work, ignore_errors=True)
	return {'status': 'success', 'format': fmt, 'video_mp4': str(mp4_path),
			'duration_s': round(total_s, 1), 'lines': len(script),
			'voices_used': voices_used, 'distinct_voices': len(set(voices_used)),
			'script_path': str(script_out),
			're_rendered_from': str(script_path) if str(script_path or '').strip() else None}

# Length presets in spoken words (~150 wpm): long deep-dive/critique/
# debate episodes target ~30 minutes; brief stays brief by definition.
_LENGTH_PRESETS = {
	'deep_dive': {'short': 600, 'default': 1200, 'long': 4500},
	'critique': {'short': 600, 'default': 1200, 'long': 4500},
	'debate': {'short': 600, 'default': 1200, 'long': 4500},
	'brief': {'short': 150, 'default': 260, 'long': 450},
}

def _length_budget(eng, fmt: str, length: str = '', target_minutes: str = '') -> int:
	"""Word budget for an episode: explicit minutes win (~150 wpm,
	clamped 150..6000 words), else the per-format length preset
	(short/default/long; long = ~30 min for full formats)."""
	if str(target_minutes or '').strip():
		try:
			return max(150, min(6000, int(float(target_minutes) * 150)))
		except (TypeError, ValueError):
			pass
	presets = _LENGTH_PRESETS.get(fmt, _LENGTH_PRESETS['deep_dive'])
	key = str(length or 'default').strip().lower()
	return presets.get(key, presets['default'])

def _web_research(eng, topic: str, limit: int = 3) -> tuple[list[dict], list[str], str]:
	"""Fresh web sources on the topic (SOTA context beyond the KB):
	search, fetch top pages, return pseudo-chunks labelled web:<domain>.
	Third element is a visible error string when research yields nothing
	(rate limits are common) — callers surface it, never swallow it."""
	engine = eng.search_engine
	if engine is None:
		try:
			from core.search_engine import DuckDuckGoSearch

			engine = DuckDuckGoSearch()
		except Exception as exc:
			return [], [], f'no web search engine available: {exc}'
	raw = None
	last_error = ''
	for _attempt in range(2):
		try:
			raw = engine.search(str(topic), num_results=max(1, int(limit or 3)))
			break
		except Exception as exc:
			last_error = f'{type(exc).__name__}: {str(exc)[:200]}'
			time.sleep(2)
	if raw is None:
		return [], [], f'web search failed: {last_error}'
	from core.knowledge_ingestion import _extract_url

	out: list[dict] = []
	domains: list[str] = []
	for hit in (raw or [])[: int(limit or 3)]:
		if not isinstance(hit, dict):
			continue
		url = str(hit.get('href') or hit.get('url') or '')
		if not url.startswith(('http://', 'https://')):
			continue
		try:
			text = _extract_url(url)
		except Exception:
			continue
		text = str(text or '').strip()
		if len(text) < 200:
			continue
		domain = url.split('/')[2] if '//' in url else url
		label = f'web:{domain}'
		out.append({'text': text[:3500], 'source': label, 'score': 0.0, 'sources': ['web']})
		domains.append(label)
	if not out:
		return [], [], 'web search returned no usable sources (rate limit or thin pages)'
	return out, domains, ''

def _outline(eng, fmt: str, results: list[dict], topic: str, beats: int = 4) -> list[dict]:
	prompt = (
		f'Outline a {fmt} audio overview about "{topic}" as ONLY a JSON array '
		'[{"segment":"intro|body|outro","goal":"..."}]. Segments: intro (hook and roadmap), '
		f'{int(beats or 4)} body beats in a logical order, outro (recap and close).\n\n'
		+ eng._context(results, per_chunk=400))
	parsed = _loads_json(eng._llm(prompt) or '')
	if isinstance(parsed, list) and parsed:
		segs = []
		for item in parsed:
			if isinstance(item, dict):
				seg = str(item.get('segment') or 'body').strip().lower()
				segs.append({'segment': seg if seg in ('intro', 'body', 'outro') else 'body',
							 'goal': str(item.get('goal') or '')[:160]})
		if segs:
			return segs
	# fallback outline: intro -> one beat per source -> outro
	segs = [{'segment': 'intro', 'goal': f'Introduce {topic}'}]
	seen: list[str] = []
	for r in results:
		src = str(r.get('source') or '')
		if src and src not in seen:
			seen.append(src)
			segs.append({'segment': 'body', 'goal': src})
	segs.append({'segment': 'outro', 'goal': 'Recap and close'})
	return segs[:7]

def _intro_lines(eng, fmt: str, topic: str) -> list[dict]:
	if fmt == 'brief':
		return [{'segment': 'intro', 'speaker': 'A',
				 'text': f"Here's {topic} in brief — the key takeaways from your sources."}]
	return [
		{'segment': 'intro', 'speaker': 'A',
		 'text': f"Welcome in. Today we're unpacking {topic} — what the sources actually say, where they agree, and what matters most."},
		{'segment': 'intro', 'speaker': 'B',
		 'text': "And we'll keep it grounded in the material iteng. Let's start at the beginning."},
	]

def _outro_lines(eng, fmt: str) -> list[dict]:
	if fmt == 'brief':
		return [{'segment': 'outro', 'speaker': 'A',
				 'text': "And that's the brief. The details are in your notes whenever you need them."}]
	return [
		{'segment': 'outro', 'speaker': 'A',
		 'text': "That's the core of it. The full sources are linked in the transcript note if you want to go deeper."},
		{'segment': 'outro', 'speaker': 'B',
		 'text': 'Thanks for listening — see you next time.'},
	]

_WORD_BUDGETS = {'deep_dive': 1100, 'brief': 260, 'critique': 900, 'debate': 900}

def _script(eng, fmt: str, results: list[dict], topic: str, word_budget: int | None = None) -> list[dict]:
	budget = int(word_budget) if word_budget else _LENGTH_PRESETS.get(fmt, _LENGTH_PRESETS['deep_dive'])['default']
	beats = 2 if budget < 400 else 3 if budget < 800 else 5 if budget < 1400 else 7 if budget < 2500 else 10
	outline = eng._outline(fmt, results, topic, beats=beats)
	outline_text = '\n'.join(f"- {s['segment']}: {s['goal']}" for s in outline)
	prompt = (
		f'Write a {fmt} audio overview script about "{topic}" following this outline:\n{outline_text}\n'
		'Reply ONLY a JSON array [{"segment":"intro|body|outro","speaker":"A","text":"..."}]. '
		'Two distinct hosts A and B (single narrator "A" only for brief format). '
		'Listenability rules: each line 15-45 words; natural contractions; signpost transitions '
		'("first", "now", "and here is the thing"); ask and answer questions between hosts; '
	'callback to earlier points; no lists, headings, markdown, URLs, or bracket citations; '
	'conversational, factual, and grounded only in the sources below.\n\n'
		+ eng._context(results, per_chunk=600))
	lines: list[dict] = []
	parsed = _loads_json(eng._llm(prompt) or '')
	if isinstance(parsed, list):
		for i, l in enumerate(parsed):
			if not (isinstance(l, dict) and str(l.get('text') or '').strip()):
				continue
			seg = str(l.get('segment') or 'body').strip().lower()
			text = re.sub(r'[*#`_|]+', ' ', str(l.get('text') or ''))
			text = re.sub(r'https?://\S+', '', text)
			text = re.sub(r'\s+', ' ', text).strip()
			if text:
				lines.append({'segment': seg if seg in ('intro', 'body', 'outro') else 'body',
							  'speaker': _normalize_speaker(l.get('speaker'), i), 'text': text})
		if fmt == 'brief':
			for entry in lines:
				entry['speaker'] = 'A'
	if not lines:
		# extractive fallback: intro template -> body sentences -> outro template
		sents = eng._sentences(results)[:10]
		lines = [{'segment': 'body', 'speaker': 'AB'[i % 2] if fmt != 'brief' else 'A', 'text': s}
				 for i, s in enumerate(sents)]
	# Length fulfilment: one-shot scripts underfill long budgets, so keep
	# requesting additional body beats until ~85% of the word budget.
	_round = 0
	_round_limit = 14 if budget >= 2500 else 4
	_more_lines = 14 if budget >= 2500 else 8
	while lines and sum(len(l['text'].split()) for l in lines) < 0.85 * budget and _round < _round_limit:
		_round += 1
		last_texts = ' | '.join(l['text'][:80] for l in lines[-2:])
		cont_prompt = (
			f'Continue the {fmt} audio overview script about "{topic}" following this outline:\n{outline_text}\n'
			f'Reply ONLY a JSON array [{{"segment":"body","speaker":"A","text":"..."}}] with {_more_lines} MORE body lines '
			'(15-45 words each) covering material not yet covered. '
			f'The script so far ends with: {last_texts}\n'
			'Same listenability rules: contractions, signpost transitions, questions between hosts, '
			'no lists, headings, markdown, URLs, or bracket citations.\n\n'
			+ eng._context(results, per_chunk=600))
		more = _loads_json(eng._llm(cont_prompt) or '')
		added = 0
		if isinstance(more, list):
			for i, l in enumerate(more):
				if not (isinstance(l, dict) and str(l.get('text') or '').strip()):
					continue
				text = re.sub(r'[*#`_|]+', ' ', str(l.get('text') or ''))
				text = re.sub(r'https?://\S+', '', text)
				text = re.sub(r'\s+', ' ', text).strip()
				if text:
					lines.append({'segment': 'body',
								  'speaker': _normalize_speaker(l.get('speaker'), len(lines) + i),
								  'text': text})
					added += 1
		if not added:
			break
	# enforce structure: exactly one intro block at the head, outro at the tail
	body = [l for l in lines if l.get('segment') == 'body'] or lines
	lines = eng._intro_lines(fmt, topic) + body + eng._outro_lines(fmt)
	if fmt == 'brief':
		for entry in lines:
			entry['speaker'] = 'A'
	# word budget for the episode length: trim middle body lines first (keep head/tail shape)
	while sum(len(l['text'].split()) for l in lines) > budget:
		body_idx = [i for i, l in enumerate(lines) if l.get('segment') == 'body']
		if len(body_idx) <= 1:
			break
		del lines[body_idx[len(body_idx) // 2]]
	return lines[:max(40, budget // 20)]

# -- discovery ---------------------------------------------------------

def _content_tokens(eng, text: str) -> set[str]:
	return {t for t in re.findall(r'[a-z0-9]+', str(text or '').lower())
			if len(t) > 2 and t not in eng._SUPPORT_STOP}

def _citation_support(eng, answer: str, results: list[dict], valid_refs: set[int]) -> list[dict]:
	"""Entailment-lite per cited ref: content-token coverage of the
	sentence(s) carrying [n] against the cited chunk's tokens.
	Supported at >=50% coverage. Presence of a bracket ref alone
	never counts as support."""
	sentences = re.split(r'(?<=[.!?])\s+', str(answer or ''))
	checks: list[dict] = []
	for n in sorted(valid_refs):
		chunk_tokens = eng._content_tokens(str((results[n - 1] or {}).get('text') or ''))
		claims = [s for s in sentences if f'[{n}]' in s]
		coverages: list[float] = []
		for claim in claims:
			claim_tokens = eng._content_tokens(re.sub(r'\[\d+\]', ' ', claim))
			if not claim_tokens:
				continue
			coverages.append(len(claim_tokens & chunk_tokens) / len(claim_tokens))
		coverage = round(max(coverages), 3) if coverages else 0.0
		checks.append({'n': n, 'claims': len(claims), 'coverage': coverage,
					   'supported': coverage >= 0.5})
	return checks

def _citation_drift(eng, citations: list[dict]) -> list[dict]:
	"""Revision-tied check: each cited chunk_id/text_sha is compared
	against the CURRENT KB. Missing or changed content = stale —
	citations must detach when their source revision moves on."""
	if not citations:
		return []
	from core.knowledge_ingestion import _chunk_sha

	try:
		current = {str(c.get('id')): (str(c.get('text_sha') or '') or _chunk_sha(c.get('text') or ''))
				   for c in eng._profile().all_chunks()}
	except Exception:
		return []
	stale: list[dict] = []
	for c in citations:
		cid = str(c.get('chunk_id') or '')
		if not cid:
			continue
		if cid not in current:
			stale.append({'n': c.get('n'), 'chunk_id': cid, 'reason': 'missing'})
		elif c.get('text_sha') and str(c['text_sha']) != current[cid]:
			stale.append({'n': c.get('n'), 'chunk_id': cid, 'reason': 'changed'})
	return stale

def _verify_quotes(eng, answer: str, results: list[dict]) -> list[dict]:
	"""Presence-check quoted spans in the answer against retrieved chunks
	(Bowerbird-style): normalized substring match per chunk; ellipsis
	quotes verify when each substantial piece is present nearby in the
	same chunk. Presence only — not entailment."""
	def norm(s: str) -> str:
		return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9 ]', ' ', str(s or '').lower())).strip()

	chunks = [(str(r.get('source') or ''), norm(r.get('text') or '')) for r in results]
	quotes: list[str] = []
	for m in re.finditer(r'"([^"]{12,})"|“([^”]{12,})”', str(answer or '')):
		quotes.append(m.group(1) or m.group(2) or '')
	checks: list[dict] = []
	for quote in quotes:
		pieces = [p.strip() for p in re.split(r'…|\.\.\.', quote) if len(norm(p)) >= 15]
		if not pieces:
			pieces = [quote]
		verified, found_in = False, ''
		for source, haystack in chunks:
			positions = []
			for piece in pieces:
				needle = norm(piece)
				pos = haystack.find(needle) if needle else -1
				if pos < 0:
					break
				positions.append(pos)
			else:
				if positions and max(positions) - min(positions) <= 600:
					verified, found_in = True, source
					break
		checks.append({'quote': quote[:120], 'verified': verified, 'found_in': found_in})
	return checks

def _sentences(eng, results: list[dict]) -> list[str]:
	out: list[str] = []
	for r in results:
		for sent in re.split(r'(?<=[.!?])\s+', str(r.get('text') or '')):
			sent = sent.strip()
			if len(sent) >= 40:
				out.append(sent)
	return out



def import_audio(eng, audio_paths: str = '', label: str = 'audio') -> dict:
	"""Import audio files into the KB: transcribe locally (Cohere
	Transcribe via core.transcribe), ingest under
	imports/<label>/audio-*.md. Per-file failures enumerated."""
	raw_paths = [u.strip() for u in re.split(r'[,\n]+', str(audio_paths or '')) if u.strip()]
	if not raw_paths:
		require_text(audio_paths=audio_paths)
	label_slug = re.sub(r'[^A-Za-z0-9_-]+', '-', str(label or 'audio').lower()).strip('-') or 'audio'
	imported: list[dict] = []
	failures: list[dict] = []
	for raw in raw_paths:
		p = Path(raw).expanduser()
		if not p.is_file():
			failures.append({'path': raw, 'error': 'audio file not found'})
			continue
		if p.suffix.lower() not in ('.mp3', '.wav', '.m4a', '.ogg',
									'.opus', '.webm', '.flac', '.aac'):
			failures.append({'path': raw,
							 'error': f'unsupported audio extension {p.suffix!r}'})
			continue
		try:
			if eng._transcriber is not None:
				text = str(eng._transcriber(str(p)) or '')
			else:
				from core.transcribe import transcribe_file

				out = transcribe_file(str(p))
				text = str(out.get('text') or '') if isinstance(out, dict) \
					else str(out or '')
		except Exception as exc:
			failures.append({'path': raw,
							 'error': f'transcription failed: {type(exc).__name__}: {str(exc)[:200]}'})
			continue
		if not text.strip():
			failures.append({'path': raw, 'error': 'transcription empty'})
			continue
		slug = re.sub(r'[^A-Za-z0-9_-]+', '-', p.stem.lower()).strip('-')[:48] or 'audio'
		content = f'# {p.stem}\n\nSource: {p}\n\nTranscript:\n\n{text.strip()}\n'
		try:
			res = eng._profile().ingest_document(
				f'{label_slug}/audio-{slug}.md', content)
		except Exception as exc:
			failures.append({'path': raw,
							 'error': f'ingest failed: {type(exc).__name__}: {str(exc)[:200]}'})
			continue
		imported.append({'path': raw, 'title': p.stem,
						 'source': res.get('clip_file') if isinstance(res, dict) else None,
						 'chunks_added': res.get('chunks_added', 0) if isinstance(res, dict) else 0})
	return {'status': 'success', 'imported': imported, 'count': len(imported),
			'failed': len(failures), 'failures_sample': failures[:10]}


def flashcards_to_sr(eng, topic: str = '', count: int = 10,
					 difficulty: str = 'medium', collection: str = '') -> dict:
	"""Generate flashcards from a topic and import them into the
	spaced-repetition scheduler in one call (the progress-tracking
	loop the notebooklm plan left open)."""
	require_text(topic=topic)
	generated = eng.flashcards(topic=topic, count=count,
							   difficulty=difficulty, collection=collection)
	if not isinstance(generated, dict) or generated.get('status') != 'success':
		return generated if isinstance(generated, dict) else {
			'status': 'error', 'error': 'flashcard generation failed'}
	cards = generated.get('cards') or []
	if not cards:
		return {'status': 'error', 'error': 'no flashcards generated'}
	imported = eng._sr_cap().import_cards(
		cards_json=json.dumps(cards))
	if not isinstance(imported, dict) or imported.get('status') != 'success':
		return {'status': 'error',
				'error': f"spaced-repetition import failed: {imported}"}
	return {'status': 'success', 'generated': len(cards),
			'csv_path': generated.get('csv_path'),
			'saved_note': generated.get('saved_note'),
			'imported': imported}


def slides(eng, topic: str = '', count: int = 8, difficulty: str = 'medium',
		   collection: str = '') -> dict:
	"""Slide deck artifact from grounded sources: LLM JSON slides with
	extractive fallback, rendered as a self-contained HTML deck and
	saved as a KB note (mirrors the flashcards/report artifact pattern)."""
	require_text(topic=topic)
	from core.capability_support import clamp as _clamp

	results = eng._retrieve(str(topic), str(collection or ''), limit=12)
	if not results:
		return {'status': 'error',
				'error': 'no matching sources found for this topic'}
	n = int(_clamp(count, 1, 30, default=8))
	prompt = (f'Create {n} presentation slides ({difficulty} level) as ONLY a JSON array '
			  '[{"title":"...","bullets":["..."],"speaker_note":"..."}] '
			  f'from these sources:\n\n' + eng._context(results))
	parsed = _loads_json(eng._llm(prompt) or '')
	deck: list[dict] = []
	if isinstance(parsed, list):
		for s in parsed:
			if not isinstance(s, dict) or not str(s.get('title') or '').strip():
				continue
			bullets = [str(b) for b in (s.get('bullets') or [])
					   if str(b).strip()][:6]
			deck.append({'title': str(s['title'])[:200],
						 'bullets': bullets,
						 'speaker_note': str(s.get('speaker_note') or '')[:1000]})
	if not deck:  # extractive fallback: one slide per top source chunk
		for i, r in enumerate(results[:n], 1):
			text = str(r.get('text') or '')
			head = next((ln.lstrip('# ').strip() for ln in text.splitlines()
						 if ln.strip()), f'Source {i}')
			deck.append({'title': head[:120] or f'Source {i}',
						 'bullets': eng._sentences([r])[:3],
						 'speaker_note': ''})
	deck = deck[:n]
	import html as _html

	sections_html = []
	for s in deck:
		items = ''.join(f'<li>{_html.escape(b)}</li>' for b in s['bullets'])
		note = (f'<aside class="notes">{_html.escape(s["speaker_note"])}</aside>'
				if s['speaker_note'] else '')
		sections_html.append(
			f'<section class="slide"><h2>{_html.escape(s["title"])}</h2>'
			f'<ul>{items}</ul>{note}</section>')
	doc = ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
			f'<title>{_html.escape(str(topic))}</title><style>'
			'body{font-family:system-ui,sans-serif;margin:0;background:#111;color:#eee}'
			'.slide{min-height:90vh;padding:8vh 10vw;box-sizing:border-box;'
			'border-bottom:2px solid #333}h2{font-size:2.2rem}.notes{color:#999;'
			'font-size:.85rem;margin-top:2rem}</style></head><body>'
			+ '\n'.join(sections_html) + '</body></html>\n')
	body_md = '\n\n'.join(
		f"## {s['title']}\n\n" + '\n'.join(f'- {b}' for b in s['bullets'])
		for s in deck)
	saved = eng._save_note('slides', f'Slides: {topic}', body_md)
	from core.bundle import writable_data_dir

	out_dir = writable_data_dir() / 'exports' / 'notebook'
	out_dir.mkdir(parents=True, exist_ok=True)
	html_path = out_dir / f'slides-{time.strftime("%Y%m%d-%H%M%S")}.html'
	html_path.write_text(doc, encoding='utf-8')
	return {'status': 'success', 'slides': deck, 'count': len(deck),
			'html_path': str(html_path), 'saved_note': saved}


_NUM_RE = re.compile(r'\$?\d[\d,]*(?:\.\d+)?\s*(?:%|million|billion|thousand|bn|m|k)?',
					 re.I)


def infographic(eng, topic: str = '', collection: str = '') -> dict:
	"""Infographic artifact from grounded sources: key stats/facts as
	stat cards in a self-contained HTML page (LLM extraction with a
	numeric-sentence extractive fallback), plus a KB note."""
	require_text(topic=topic)
	results = eng._retrieve(str(topic), str(collection or ''), limit=12)
	if not results:
		return {'status': 'error',
				'error': 'no matching sources found for this topic'}
	prompt = ('Extract up to 6 key statistics or facts as ONLY a JSON array '
			  '[{"label":"<short label>","value":"<the number/stat>",'
			  '"detail":"<one-line context>"}] from these sources:\n\n'
			  + eng._context(results))
	parsed = _loads_json(eng._llm(prompt) or '')
	stats: list[dict] = []
	if isinstance(parsed, list):
		for s in parsed:
			if not isinstance(s, dict):
				continue
			value = str(s.get('value') or '').strip()
			label = str(s.get('label') or '').strip()
			if not (value or label):
				continue
			stats.append({'label': label[:80], 'value': value[:60],
						  'detail': str(s.get('detail') or '')[:300]})
	if not stats:  # fallback: sentences carrying numbers, in source order
		for sent in eng._sentences(results):
			m = _NUM_RE.search(sent)
			if not m:
				continue
			before = sent[:m.start()].strip(' :—-')
			label = ' '.join(before.split()[-5:])[:80] or 'Key figure'
			stats.append({'label': label,
						  'value': ' '.join(m.group(0).split()),
						  'detail': sent[:300]})
			if len(stats) >= 6:
				break
	if not stats:
		return {'status': 'error',
				'error': 'no statistics found in matching sources'}
	import html as _html

	cards = []
	for s in stats:
		cards.append(
			'<div class="card"><div class="value">'
			f'{_html.escape(s["value"])}</div><div class="label">'
			f'{_html.escape(s["label"])}</div><p>'
			f'{_html.escape(s["detail"])}</p></div>')
	doc = ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
			f'<title>{_html.escape(str(topic))} — infographic</title><style>'
			'body{font-family:system-ui,sans-serif;margin:2rem;background:#0f1420;'
			'color:#e8ecf3}h1{font-size:1.6rem}.grid{display:grid;'
			'grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:1rem}'
			'.card{background:#1a2233;border-radius:12px;padding:1.2rem}'
			'.value{font-size:2rem;font-weight:700;color:#7dd3fc}'
			'.label{text-transform:uppercase;letter-spacing:.05em;'
			'font-size:.8rem;color:#9fb3c8}p{color:#c3cedd}</style></head><body>'
			f'<h1>{_html.escape(str(topic))}</h1><div class="grid">'
			+ ''.join(cards) + '</div></body></html>\n')
	body_md = '\n\n'.join(
		f"## {s['label']}: {s['value']}\n\n{s['detail']}" for s in stats)
	saved = eng._save_note('infographic', f'Infographic: {topic}', body_md)
	from core.bundle import writable_data_dir

	out_dir = writable_data_dir() / 'exports' / 'notebook'
	out_dir.mkdir(parents=True, exist_ok=True)
	html_path = out_dir / f'infographic-{time.strftime("%Y%m%d-%H%M%S")}.html'
	html_path.write_text(doc, encoding='utf-8')
	return {'status': 'success', 'stats': stats, 'count': len(stats),
			'html_path': str(html_path), 'saved_note': saved}


def site(eng, collection: str = '', topic: str = '') -> dict:
	"""Static site artifact for a collection (or the sources a topic
	retrieves): an index page linking one page per source with its
	chunks, written under exports/notebook/site-<ts>/ plus a KB note
	indexing the site contents."""
	collection = str(collection or '').strip()
	topic = str(topic or '').strip()
	if not collection and not topic:
		return {'status': 'error',
				'error': 'collection or topic is required'}
	chunks = eng._profile().active_chunks()
	if collection:
		needle = collection.lower()
		selected = [c for c in chunks
					if needle in str(c.get('source') or '').lower()]
	else:
		hits = eng._retrieve(topic, '', limit=12)
		if not hits:
			return {'status': 'error',
					'error': 'no matching sources found for this topic'}
		sources = {str(h.get('source') or '') for h in hits}
		selected = [c for c in chunks
					if str(c.get('source') or '') in sources]
	if not selected:
		return {'status': 'error',
				'error': f'no sources found for collection {collection!r}'}
	groups: dict[str, list[dict]] = {}
	for c in selected:
		groups.setdefault(str(c.get('source') or 'unknown'), []).append(c)
	import html as _html

	from core.bundle import writable_data_dir

	site_dir = (writable_data_dir() / 'exports' / 'notebook'
				/ f'site-{time.strftime("%Y%m%d-%H%M%S")}')
	site_dir.mkdir(parents=True, exist_ok=True)
	built = []
	for i, source in enumerate(sorted(groups), 1):
		page = f'source-{i}.html'
		body = ''.join(f"<p>{_html.escape(str(c.get('text') or ''))}</p>"
					   for c in groups[source])
		doc = ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
			   f'<title>{_html.escape(source)}</title><style>'
			   'body{font-family:system-ui,sans-serif;margin:2rem auto;'
			   'max-width:44rem;line-height:1.6}a{color:#38bdf8}</style>'
			   f'</head><body><p><a href="index.html">&larr; index</a></p>'
			   f'<h1>{_html.escape(source)}</h1>{body}</body></html>\n')
		(site_dir / page).write_text(doc, encoding='utf-8')
		built.append({'source': source, 'chunks': len(groups[source]),
					  'page': page})
	items = ''.join(
		f'<li><a href="{_html.escape(b["page"])}">'
		f'{_html.escape(b["source"])}</a> ({b["chunks"]} chunks)</li>'
		for b in built)
	title = collection or f'topic: {topic}'
	index_doc = ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
				 f'<title>{_html.escape(title)} — Thuon notebook site</title>'
				 '<style>body{font-family:system-ui,sans-serif;margin:2rem auto;'
				 'max-width:44rem;line-height:1.6}a{color:#38bdf8}</style>'
				 f'</head><body><h1>{_html.escape(title)}</h1><ul>{items}</ul>'
				 '</body></html>\n')
	index_path = site_dir / 'index.html'
	index_path.write_text(index_doc, encoding='utf-8')
	note_body = '\n'.join(
		f"- [{b['source']}] ({b['chunks']} chunks) — {b['page']}" for b in built)
	saved = eng._save_note('site', f'Site: {title}',
						   f'Static site at `{site_dir}`:\n\n{note_body}\n')
	return {'status': 'success', 'site_dir': str(site_dir),
			'index_path': str(index_path), 'sources': built,
			'source_count': len(built), 'chunk_count': len(selected),
			'saved_note': saved}


def comics(eng, topic: str = '', panels: int = 6,
		   collection: str = '') -> dict:
	"""Comic artifact from grounded sources: panel script (captions,
	dialogue, visual direction) rendered as an HTML comic page —
	CSS panel frames carrying the visual descriptions, since Thuon
	has no image-generation dependency for this artifact — plus a
	KB note with the full panel script."""
	require_text(topic=topic)
	from core.capability_support import clamp as _clamp

	results = eng._retrieve(str(topic), str(collection or ''), limit=12)
	if not results:
		return {'status': 'error',
				'error': 'no matching sources found for this topic'}
	n = int(_clamp(panels, 2, 16, default=6))
	prompt = (f'Write a {n}-panel comic script as ONLY a JSON array '
			  '[{"caption":"...","dialogue":[{"speaker":"...",'
			  '"text":"..."}],"visual":"<scene description>"}] '
			  f'from these sources:\n\n' + eng._context(results))
	parsed = _loads_json(eng._llm(prompt) or '')
	built: list[dict] = []
	if isinstance(parsed, list):
		for p in parsed:
			if not isinstance(p, dict):
				continue
			dialogue = []
			for d in p.get('dialogue') or []:
				if isinstance(d, dict) and str(d.get('text') or '').strip():
					dialogue.append({
						'speaker': str(d.get('speaker') or 'Narrator')[:60],
						'text': str(d['text'])[:300]})
			caption = str(p.get('caption') or '').strip()
			visual = str(p.get('visual') or '').strip()
			if not (caption or dialogue or visual):
				continue
			built.append({'caption': caption[:500], 'dialogue': dialogue[:4],
						  'visual': visual[:300]})
	if not built:  # extractive fallback: source sentences as captions
		for sent in eng._sentences(results)[:n]:
			built.append({'caption': sent[:500], 'dialogue': [],
						  'visual': 'Scene from the sources'})
	import html as _html

	cells = []
	for i, p in enumerate(built, 1):
		bubbles = ''.join(
			f'<div class="bubble"><b>{_html.escape(d["speaker"])}:</b> '
			f'{_html.escape(d["text"])}</div>' for d in p['dialogue'])
		caption = (f'<div class="caption">{_html.escape(p["caption"])}</div>'
					if p['caption'] else '')
		cells.append(
			f'<section class="panel"><div class="visual">'
			f'<span class="pnum">{i}</span>{_html.escape(p["visual"])}</div>'
			f'{caption}{bubbles}</section>')
	doc = ('<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
			f'<title>{_html.escape(str(topic))} — comic</title><style>'
			'body{font-family:system-ui,sans-serif;margin:2rem;background:#181818;'
			'color:#eee}.grid{display:grid;'
			'grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:1rem}'
			'.panel{border:3px solid #eee;background:#222;padding:.6rem}'
			'.visual{min-height:9rem;background:repeating-linear-gradient('
			'45deg,#2c2c2c,#2c2c2c 12px,#333 12px,#333 24px);padding:.8rem;'
			'position:relative;font-style:italic;color:#bbb}'
			'.pnum{position:absolute;top:.3rem;left:.5rem;font-weight:700;'
			'font-style:normal;color:#fbbf24}.caption{background:#f5f0dc;'
			'color:#222;padding:.4rem .6rem;margin-top:.5rem;font-size:.9rem}'
			'.bubble{background:#fff;color:#111;border-radius:10px;'
			'padding:.4rem .6rem;margin-top:.4rem;font-size:.9rem}</style>'
			f'</head><body><h1>{_html.escape(str(topic))}</h1>'
			f'<div class="grid">' + ''.join(cells)
			+ '</div></body></html>\n')
	note_lines = []
	for i, p in enumerate(built, 1):
		lines = [f'**Panel {i}** — {p["visual"]}']
		if p['caption']:
			lines.append(f'Caption: {p["caption"]}')
		for d in p['dialogue']:
			lines.append(f'{d["speaker"]}: “{d["text"]}”')
		note_lines.append('\n'.join(lines))
	saved = eng._save_note('comics', f'Comic: {topic}',
						   '\n\n'.join(note_lines) + '\n')
	from core.bundle import writable_data_dir

	out_dir = writable_data_dir() / 'exports' / 'notebook'
	out_dir.mkdir(parents=True, exist_ok=True)
	html_path = out_dir / f'comic-{time.strftime("%Y%m%d-%H%M%S")}.html'
	html_path.write_text(doc, encoding='utf-8')
	return {'status': 'success', 'panels': built, 'count': len(built),
			'html_path': str(html_path), 'saved_note': saved}
