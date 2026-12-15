import os
import re
from typing import Any

_MODEL_SIZES = ('tiny', 'base', 'small', 'medium', 'large', 'large-v2', 'large-v3', 'turbo')
_LANGUAGE = re.compile(r'^[a-z]{2,3}(-[A-Za-z]{2,4})?$')


def _normalise_segments(raw) -> list[dict]:
	segments: list[dict] = []
	for seg in raw if isinstance(raw, list) else []:
		if not isinstance(seg, dict):
			continue
		try:
			start = max(0.0, float(seg.get('start', 0)))
			end = max(start, float(seg.get('end', start)))
		except (TypeError, ValueError):
			continue
		text = str(seg.get('text') or '').strip()
		if not text:
			continue
		segments.append({'start': start, 'end': end, 'text': text})
	return sorted(segments, key=lambda s: s['start'])


class WhisperTranscriber:

	def transcribe(self, file_path: str, language: str = '', model_size: str = 'base') -> dict[str, Any]:
		file_path = str(file_path or '').strip()
		if not file_path:
			return {'status': 'error', 'error': 'file_path is required'}
		if not os.path.isfile(file_path):
			return {'status': 'error', 'error': f'File not found: {file_path}'}

		language = str(language or '').strip()
		if language and not _LANGUAGE.match(language):
			return {
				'status': 'error',
				'error': f'invalid language code {language!r} (expected e.g. "en" or "en-US")',
			}
		model_size = str(model_size or 'base').strip().lower()
		if model_size not in _MODEL_SIZES:
			return {
				'status': 'error',
				'error': f'unknown model_size {model_size!r}; expected one of {list(_MODEL_SIZES)}',
			}

		# Local-first: prefer the Cohere Nano core engine (runs locally,
		# per product mandate); fall back to openai-whisper when the
		# local stack cannot run.
		try:
			from core.transcribe import transcribe_file

			out = transcribe_file(file_path, language=language or 'auto')
			return {
				'status': 'success',
				'file_path': file_path,
				'text': str(out.get('text') or '').strip(),
				'language': language or 'auto',
				'segments': [],
				'duration_seconds': 0.0,
				'model_size': model_size,
				'engine': 'cohere-local',
				'model': out.get('model'),
				'elapsed_ms': out.get('elapsed_ms'),
			}
		except Exception:
			pass  # fall through to whisper

		try:
			try:
				import whisper
			except ImportError:
				return {'status': 'error', 'error': 'local Cohere transcription unavailable and openai-whisper not installed. Run: uv add openai-whisper'}

			model = whisper.load_model(model_size)
			options: dict[str, Any] = {'language': language} if language else {}
			result: dict[str, Any] = model.transcribe(file_path, **options)

			segments = _normalise_segments(result.get('segments'))

			return {
				'status': 'success',
				'file_path': file_path,
				'text': str(result.get('text') or '').strip(),
				'language': str(result.get('language') or language or '').lower(),
				'segments': segments,
				'duration_seconds': max((s['end'] for s in segments), default=0.0),
				'model_size': model_size,
				'engine': 'openai-whisper',
			}
		except Exception as e:
			return {'status': 'error', 'error': str(e)}


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'whisper_transcriber': {'description': 'Transcribe audio/video files to text using OpenAI Whisper, returning full '
	                'transcript, detected language, timestamped segments, and duration.',
	 'method': 'transcribe',
	 'params': [{'name': 'file_path',
	             'type': 'str',
	             'required': True,
	             'description': 'Path to the audio or video file to transcribe'},
	            {'name': 'language',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'BCP-47 language code to force (e.g. "en", "fr"). Empty string lets '
	                            'Whisper auto-detect.'},
	            {'name': 'model_size',
	             'type': 'str',
	             'required': False,
	             'default': 'base',
	             'description': 'Whisper model size: tiny, base, small, medium, large'}],
	 'deps': [],
	 'module': 'tools.whisper_transcribe',
	 'class': 'WhisperTranscriber',
	 'category': 'data',
	 'builder': False,
	 'effects': 'write'},
}
