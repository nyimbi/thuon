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


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'voice': {'description': 'Unified voice: speak text with the pluggable TTS engines (core.tts auto-detect) '
	                'and transcribe audio files locally-first (Cohere Nano via core.transcribe, '
	                'openai-whisper fallback).',
	 'method': 'speak',
	 'params': [{'name': 'text',
	             'type': 'str',
	             'required': True,
	             'default': '',
	             'description': 'Text to speak (max 2000 chars)'},
	            {'name': 'engine',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'TTS engine: edge-tts|gtts|pyttsx3|say|espeak-ng|espeak '
	                            '(auto-detects)'},
	            {'name': 'voice',
	             'type': 'str',
	             'required': False,
	             'default': '',
	             'description': 'TTS voice name (engine-dependent)'},
	            {'name': 'rate',
	             'type': 'int',
	             'required': False,
	             'default': 0,
	             'description': 'Speech rate offset (engine-dependent)'}],
	 'deps': [],
	 'module': 'capabilities.voice',
	 'class': 'VoiceCap',
	 'category': 'data',
	 'builder': True,
	 'effects': 'write'},
}
