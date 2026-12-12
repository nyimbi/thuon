# core/tts.py
"""Local text-to-speech output.

Voice *input* already exists (Whisper transcription → skill routing); this
module closes the loop by rendering a result back to audio. macOS ships
`say`, which is local, offline, and needs no model download. Other platforms
get a structured error instead of an exception.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile

_MAX_CHARS = 2000


def synthesize(text: str, voice: str = '', rate: int = 0) -> dict:
	"""
	Render text to an AIFF file using the local TTS engine.

	Args:
		text:  Text to speak (capped at 2000 characters).
		voice: Optional engine voice name.
		rate:  Optional words-per-minute rate (0 keeps the engine default).

	Returns:
		{'status': 'success', 'path': str} or {'status': 'error', 'error': str}.
		The caller owns the file and must delete it.
	"""
	assert text is not None, 'text must not be None'
	text = str(text).strip()[:_MAX_CHARS]
	if not text:
		return {'status': 'error', 'error': 'text is empty'}

	if not shutil.which('say'):
		return {
			'status': 'error',
			'error': 'No local TTS engine available (macOS `say` not found)',
		}

	fd, path = tempfile.mkstemp(suffix='.aiff', prefix='thuon_tts_')
	os.close(fd)

	cmd = ['say', '-o', path]
	if voice:
		cmd += ['-v', voice]
	if rate:
		cmd += ['-r', str(int(rate))]
	# Text is one argv element, never a shell string: no injection surface.
	cmd.append(text)

	try:
		proc = subprocess.run(
			cmd, capture_output=True, text=True, timeout=60, check=False,
		)
	except subprocess.TimeoutExpired:
		os.unlink(path)
		return {'status': 'error', 'error': 'TTS timed out after 60s'}
	except OSError as exc:
		os.unlink(path)
		return {'status': 'error', 'error': str(exc)}

	if proc.returncode != 0 or not os.path.exists(path) or os.path.getsize(path) == 0:
		os.unlink(path)
		detail = (proc.stderr or proc.stdout or '').strip()
		return {
			'status': 'error',
			'error': f'TTS failed (exit {proc.returncode}): {detail[:300]}',
		}

	return {'status': 'success', 'path': path}
