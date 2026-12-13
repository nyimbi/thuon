# capabilities/voice.py
"""Unified voice capability: TTS via core.tts (pluggable engines),
STT via the local-first transcription path (Cohere Nano locally,
openai-whisper fallback) shared with the chat recorder and the
whisper_transcriber capability.
"""

from core.capability_support import require_text


class VoiceCap:
	def __init__(self, ai_engine=None, search_engine=None):
		self.ai_engine = ai_engine
		self.search_engine = search_engine

	def speak(self, text: str = '', engine: str = '', voice: str = '', rate: int = 0) -> dict:
		require_text(text=text)
		from core.tts import synthesize

		out = synthesize(str(text), voice=str(voice or ''), rate=int(rate or 0), engine=str(engine or ''))
		if out.get('status') == 'success':
			out = {**out, 'note': 'caller owns the audio file and should delete it when done'}
		return out

	def transcribe(self, file_path: str = '', language: str = 'auto') -> dict:
		require_text(file_path=file_path)
		from tools.whisper_transcribe import WhisperTranscriber

		return WhisperTranscriber().transcribe(str(file_path), language=str(language or 'auto'))

	def engines(self) -> dict:
		from core.transcribe import status as transcribe_status
		from core.tts import available_engines

		return {'status': 'success', 'tts': available_engines(), 'transcribe': transcribe_status()}

	def status(self) -> dict:
		from core.transcribe import status as transcribe_status
		from core.tts import available_engines

		available = [e['name'] for e in available_engines() if e.get('available')]
		point = transcribe_status()
		return {'status': 'success', 'configured': bool(available) or bool(point.get('model')),
				'tts_engines': available, 'transcribe': point}
