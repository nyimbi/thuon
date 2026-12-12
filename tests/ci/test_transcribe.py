"""Local Cohere Transcribe 2 Nano dictation: decode + endpoint wiring.

The model itself is exercised live outside CI; here the HF pipeline is
injected as a fake so decode paths and the HTTP endpoint are covered
without downloading weights.
"""
import io
import os
import sys
import wave
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'thuon_platform'))

from core import transcribe


class _FakeInputs(dict):
	def to(self, device, dtype=None):
		self._device = device
		return self


class _FakeProcessor:
	def __init__(self):
		self.calls = []

	def apply_transcription_request(self, audio, language=None):
		self.calls.append((audio, language))
		assert audio.dtype == np.float32
		return _FakeInputs(audio_chunk_index=[0])


class _FakeModel:
	device = 'cpu'
	dtype = 'float32'

	def __init__(self):
		self.generated = []

	def generate(self, **inputs):
		self.generated.append(inputs)
		return ['SEQ']


def _fake_pair():
	proc = _FakeProcessor()
	return proc, _FakeModel()


@pytest.fixture
def fake_pipe(monkeypatch):
	pair = _fake_pair()
	monkeypatch.setattr(transcribe, '_pipeline', pair)
	# _decode_one calls processor.decode(outputs, ..., audio_chunk_index=...)
	pair[0].decode = lambda outputs, skip_special_tokens=True, audio_chunk_index=None: ['hello from nano']
	return pair


def _wav_bytes(rate=16000, seconds=0.25, freq=440):
	buf = io.BytesIO()
	with wave.open(buf, 'wb') as wf:
		wf.setnchannels(1)
		wf.setsampwidth(2)
		wf.setframerate(rate)
		t = np.arange(int(rate * seconds)) / rate
		samples = (np.sin(2 * np.pi * freq * t) * 12000).astype(np.int16)
		wf.writeframes(samples.tobytes())
	return buf.getvalue()


class TestDecode:
	def test_wav16_decodes_directly(self):
		arr = transcribe.decode_to_16k(_write_tmp(_wav_bytes()))
		assert arr.dtype == np.float32
		assert len(arr) == 4000

	def test_other_sample_rate_resamples_via_ffmpeg(self, tmp_path):
		p = _write_tmp(_wav_bytes(rate=22050), suffix='.wav')
		arr = transcribe.decode_to_16k(p)
		assert len(arr) == 4000  # 0.25s at 16 kHz

	def test_transcribe_bytes_roundtrip(self, fake_pipe, monkeypatch):
		monkeypatch.delenv('THUON_TRANSCRIBE_MODEL', raising=False)
		out = transcribe.transcribe_bytes(_wav_bytes(), suffix='.wav')
		assert out['text'] == 'hello from nano'
		assert out['model'].endswith('cohere-transcribe-2.0-nano')
		assert out['device'] in ('cpu', 'mps', 'cuda')

	def test_empty_and_oversize_rejected(self, monkeypatch):
		with pytest.raises(transcribe.TranscribeUnavailable):
			transcribe.transcribe_bytes(b'')
		monkeypatch.setattr(transcribe, '_MAX_BYTES', 10)
		with pytest.raises(transcribe.TranscribeUnavailable):
			transcribe.transcribe_bytes(b'x' * 20, suffix='.wav')

	def test_status_shape(self, monkeypatch):
		monkeypatch.delenv('THUON_TRANSCRIBE_MODEL', raising=False)
		st = transcribe.status()
		assert st['model'].endswith('cohere-transcribe-2.0-nano')
		assert isinstance(st['loaded'], bool)

	def test_env_override_wins(self, monkeypatch):
		monkeypatch.setenv('THUON_TRANSCRIBE_MODEL', 'CohereLabs/cohere-transcribe-2.0')
		assert transcribe.model_id() == 'CohereLabs/cohere-transcribe-2.0'


def _write_tmp(data: bytes, suffix='.wav'):
	import tempfile
	f = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
	f.write(data)
	f.close()
	return f.name


def _create_test_app():
	with patch('interfaces.web_app.OllamaModel', return_value=MagicMock(generate_text=lambda *a, **k: '{}')), \
	     patch('interfaces.web_app.DuckDuckGoSearch', return_value=MagicMock(search=lambda *a, **k: [])), \
	     patch('interfaces.web_app.DatabaseHandler'), \
	     patch('interfaces.web_app.KnowledgeGraphManager'), \
	     patch('interfaces.web_app.RAGEngine'), \
	     patch('interfaces.web_app.TemplateManager'):
		from interfaces.web_app import create_app
		app = create_app()
		app.config['TESTING'] = True
		return app


class TestTranscribeEndpoint:
	def test_post_audio_returns_transcript(self, fake_pipe):
		transcribe._pipeline = fake_pipe
		client = _create_test_app().test_client()
		resp = client.post('/api/transcribe', data={
			'audio': (io.BytesIO(_wav_bytes()), 'dictation.wav'),
			'language': 'auto',
		}, content_type='multipart/form-data')
		assert resp.status_code == 200
		body = resp.get_json()
		assert body['text'] == 'hello from nano'
		assert body['model'].endswith('cohere-transcribe-2.0-nano')

	def test_missing_audio_field_400(self, fake_pipe):
		transcribe._pipeline = fake_pipe
		client = _create_test_app().test_client()
		assert client.post('/api/transcribe', data={}).status_code == 400

	def test_status_endpoint(self, fake_pipe):
		transcribe._pipeline = fake_pipe
		client = _create_test_app().test_client()
		resp = client.get('/api/transcribe/status')
		assert resp.status_code == 200
		assert resp.get_json()['loaded'] is True
