# core/tts.py
"""Local/pluggable text-to-speech output.

Voice *input* already exists (Whisper transcription → skill routing); this
module closes the loop by rendering a result back to audio. Several
engines are supported and auto-detected, in this order unless
THUON_TTS_ENGINE (or the `engine` argument) names one explicitly:

  edge-tts   (pip package; neural voices, needs network)
  gtts       (pip package; Google Translate voices, needs network)
  pyttsx3    (pip package; offline OS voices)
  say        (macOS built-in, offline)
  espeak-ng / espeak (Linux, offline)

`available_engines()` reports what this machine can actually run, with
install hints for the missing ones. No engine installed at all yields a
structured error naming the options — never an exception.
"""
from __future__ import annotations

import asyncio
import importlib.util
import os
import shutil
import subprocess
import tempfile

_MAX_CHARS = 2000

_ENGINE_ORDER = ('edge-tts', 'gtts', 'pyttsx3', 'say', 'espeak-ng', 'espeak')
_INSTALL_HINTS = {
	'edge-tts': 'uv add edge-tts',
	'gtts': 'uv add gTTS',
	'pyttsx3': 'uv add pyttsx3 (Linux also needs espeak-ng)',
	'say': 'macOS only (built in)',
	'espeak-ng': 'brew install espeak-ng / apt install espeak-ng',
	'espeak': 'apt install espeak',
}


def available_engines() -> list[dict]:
	out: list[dict] = []
	for name in _ENGINE_ORDER:
		if name == 'edge-tts':
			ok = importlib.util.find_spec('edge_tts') is not None
		elif name == 'gtts':
			ok = importlib.util.find_spec('gtts') is not None
		elif name == 'pyttsx3':
			ok = importlib.util.find_spec('pyttsx3') is not None
		else:
			ok = shutil.which(name) is not None
		out.append({'engine': name, 'available': ok,
		            'install_hint': '' if ok else _INSTALL_HINTS[name]})
	return out


def _pick_engine(requested: str = '') -> str | None:
	want = str(requested or os.environ.get('THUON_TTS_ENGINE') or '').strip().lower()
	if want:
		return want if want in _ENGINE_ORDER else 'bogus:' + want
	for entry in available_engines():
		if entry['available']:
			return entry['engine']
	return None


def _tmp(suffix: str) -> str:
	fd, path = tempfile.mkstemp(suffix=suffix, prefix='thuon_tts_')
	os.close(fd)
	return path


def _cleanup(path: str) -> dict:
	try:
		os.unlink(path)
	except OSError:
		pass
	return {'status': 'error', 'error': 'TTS produced no audio'}


def _synth_edge_tts(text: str, voice: str, rate: int) -> dict:
	import edge_tts  # type: ignore[import]

	path = _tmp('.mp3')
	rate_str = f"+{max(-50, min(50, round((rate - 175) / 175 * 100)))}%" if rate else '+0%'
	try:
		asyncio.run(edge_tts.Communicate(text, voice or 'en-US-AriaNeural', rate=rate_str).save(path))
	except Exception as exc:
		os.unlink(path)
		return {'status': 'error', 'error': f'edge-tts failed: {exc}'}
	if not os.path.exists(path) or os.path.getsize(path) == 0:
		return _cleanup(path)
	return {'status': 'success', 'path': path, 'engine': 'edge-tts'}


def _synth_gtts(text: str, voice: str, rate: int) -> dict:
	from gtts import gTTS  # type: ignore[import]

	path = _tmp('.mp3')
	try:
		gTTS(text=text, lang='en').save(path)
	except Exception as exc:
		os.unlink(path)
		return {'status': 'error', 'error': f'gTTS failed: {exc}'}
	if not os.path.exists(path) or os.path.getsize(path) == 0:
		return _cleanup(path)
	return {'status': 'success', 'path': path, 'engine': 'gtts',
	        'note': 'gTTS ignores voice/rate selection'}


def _synth_pyttsx3(text: str, voice: str, rate: int) -> dict:
	import pyttsx3  # type: ignore[import]

	path = _tmp('.wav')
	try:
		engine = pyttsx3.init()
		if rate:
			engine.setProperty('rate', int(rate))
		if voice:
			for v in engine.getProperty('voices'):
				if voice.lower() in (v.id or '').lower() or voice.lower() in (v.name or '').lower():
					engine.setProperty('voice', v.id)
					break
		engine.save_to_file(text, path)
		engine.runAndWait()
		engine.stop()
	except Exception as exc:
		os.unlink(path)
		return {'status': 'error', 'error': f'pyttsx3 failed: {exc}'}
	if not os.path.exists(path) or os.path.getsize(path) == 0:
		return _cleanup(path)
	return {'status': 'success', 'path': path, 'engine': 'pyttsx3'}


def _synth_say(text: str, voice: str, rate: int) -> dict:
	if not shutil.which('say'):
		return {'status': 'error', 'error': 'macOS `say` not found'}
	path = _tmp('.aiff')
	cmd = ['say', '-o', path]
	if voice:
		cmd += ['-v', voice]
	if rate:
		cmd += ['-r', str(int(rate))]
	cmd.append(text)  # one argv element: no injection surface
	try:
		proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
	except subprocess.TimeoutExpired:
		os.unlink(path)
		return {'status': 'error', 'error': 'TTS timed out after 60s'}
	except OSError as exc:
		os.unlink(path)
		return {'status': 'error', 'error': str(exc)}
	if proc.returncode != 0 or not os.path.exists(path) or os.path.getsize(path) == 0:
		os.unlink(path)
		detail = (proc.stderr or proc.stdout or '').strip()
		return {'status': 'error', 'error': f'say failed (exit {proc.returncode}): {detail[:300]}'}
	return {'status': 'success', 'path': path, 'engine': 'say'}


def _synth_espeak(text: str, voice: str, rate: int, binary: str) -> dict:
	if not shutil.which(binary):
		return {'status': 'error', 'error': f'{binary} not found'}
	path = _tmp('.wav')
	cmd = [binary, '-w', path]
	if voice:
		cmd += ['-v', voice]
	if rate:
		cmd += ['-s', str(int(rate))]
	cmd.append(text)
	try:
		proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
	except Exception as exc:
		os.unlink(path)
		return {'status': 'error', 'error': f'{binary} failed: {exc}'}
	if proc.returncode != 0 or not os.path.exists(path) or os.path.getsize(path) == 0:
		return _cleanup(path)
	return {'status': 'success', 'path': path, 'engine': binary}


def synthesize(text: str, voice: str = '', rate: int = 0, engine: str = '') -> dict:
	"""
	Render text to speech with the best available engine.

	Engine selection: explicit `engine` arg, else THUON_TTS_ENGINE env,
	else auto-detect (edge-tts > gtts > pyttsx3 > say > espeak-ng > espeak).
	Returns {'status': 'success', 'path': str, 'engine': str} — the caller
	owns the file and must delete it. Text is capped at 2000 characters.
	"""
	assert text is not None, 'text must not be None'
	text = str(text).strip()[:_MAX_CHARS]
	if not text:
		return {'status': 'error', 'error': 'text is empty'}
	picked = _pick_engine(engine)
	if picked is None:
		hints = '; '.join(f"{e['engine']} ({e['install_hint']})" for e in available_engines())
		return {'status': 'error',
		        'error': f'No TTS engine available. Install one of: {hints}'}
	if picked.startswith('bogus:'):
		want = picked.split(':', 1)[1]
		return {'status': 'error',
		        'error': f'unknown TTS engine {want!r}; available: {[e["engine"] for e in available_engines()]}'}
	try:
		if picked == 'edge-tts':
			return _synth_edge_tts(text, voice, int(rate or 0))
		if picked == 'gtts':
			return _synth_gtts(text, voice, int(rate or 0))
		if picked == 'pyttsx3':
			return _synth_pyttsx3(text, voice, int(rate or 0))
		if picked == 'say':
			return _synth_say(text, voice, int(rate or 0))
		return _synth_espeak(text, voice, int(rate or 0), picked)
	except ImportError as exc:
		return {'status': 'error',
		        'error': f'{picked} is not installed ({exc}). Install: {_INSTALL_HINTS.get(picked, "?")}'}
