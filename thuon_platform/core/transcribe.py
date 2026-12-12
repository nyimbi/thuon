"""Local speech-to-text with Cohere Transcribe 2 Nano (open weights).

Runs entirely on this machine via Hugging Face `transformers`: the model
(`CohereLabs/cohere-transcribe-2.0-nano`, 450M params, Apache-2.0) is
downloaded once into the HF cache and loaded lazily on first use — MPS on
Apple Silicon when available, otherwise CPU. No audio leaves the device
and no API key is involved.

Audio decoding: WAV is read with the stdlib `wave` module; anything else
(browser MediaRecorder webm/opus, mp3, …) is converted to 16 kHz mono WAV
with `ffmpeg` (already required by other Thuon tooling). The pipeline
receives a raw float32 array, so no `soundfile`/`librosa` dependency is
needed.

Override the model with the `THUON_TRANSCRIBE_MODEL` environment variable
(e.g. the full `CohereLabs/cohere-transcribe-2.0`).
"""
import os
import subprocess
import threading
import tempfile
import time
import wave
from pathlib import Path
from typing import Any

import numpy as np

DEFAULT_MODEL_ID = 'CohereLabs/cohere-transcribe-2.0-nano'
_MAX_BYTES = 25 * 1024 * 1024  # Cohere API parity cap; local dictation is far smaller.

_pipeline: Any = None
_device: str | None = None
_lock = threading.Lock()


class TranscribeUnavailable(RuntimeError):
	"""Raised when the local transcription stack cannot run."""


def model_id() -> str:
	env = os.environ.get('THUON_TRANSCRIBE_MODEL')
	if env:
		return env
	# Prefer a locally mirrored copy (e.g. fetched with aria2c) when present:
	# fully offline, no HF hub round-trip on first load.
	local = Path.home() / 'Models' / 'cohere-transcribe-2.0-nano'
	if (local / 'model.safetensors').is_file():
		return str(local)
	return DEFAULT_MODEL_ID


def _detect_device() -> str:
	global _device
	if _device is not None:
		return _device
	_device = 'cpu'
	try:
		import torch

		if torch.cuda.is_available():
			_device = 'cuda'
		elif getattr(torch.backends, 'mps', None) is not None and torch.backends.mps.is_available():
			_device = 'mps'
	except Exception:
		pass
	return _device


def _get_pipeline() -> Any:
	"""Return the cached (processor, model) pair, loading on first use.

	The generic ASR pipeline cannot drive this model (it needs Cohere's
	decoder prompt built by `processor.apply_transcription_request`), so
	we use AutoProcessor + AutoModelForSpeechSeq2Seq directly, per the
	model card.
	"""
	global _pipeline
	if _pipeline is not None:
		return _pipeline
	# Serialize first load: concurrent from_pretrained calls corrupt
	# transformers' shared meta-device state in this process (verified
	# live: both racers ended with meta tensors). Double-checked locking.
	with _lock:
		if _pipeline is not None:
			return _pipeline
		try:
			from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor
		except ImportError as exc:
			raise TranscribeUnavailable(
				'transformers is not installed — run `uv add transformers` to enable local '
				'Cohere Transcribe 2 Nano voice input') from exc
		mid = model_id()
		processor = AutoProcessor.from_pretrained(mid)
		# Explicit .to(device) instead of device_map='auto' (which needs accelerate).
		model = AutoModelForSpeechSeq2Seq.from_pretrained(mid).to(_detect_device())
		_pipeline = (processor, model)
		return _pipeline


def _decode_one(processor: Any, outputs: Any, inputs: Any) -> str:
	try:
		decoded = processor.decode(
			outputs, skip_special_tokens=True,
			audio_chunk_index=inputs.get('audio_chunk_index') if hasattr(inputs, 'get') else None)
	except TypeError:
		decoded = processor.decode(outputs, skip_special_tokens=True)
	if isinstance(decoded, (list, tuple)):
		return ' '.join(str(s).strip() for s in decoded if str(s).strip())
	return str(decoded).strip()


def status() -> dict:
	return {'model': model_id(), 'loaded': _pipeline is not None, 'device': _detect_device()}


def _read_wav16(path: Path) -> np.ndarray:
	with wave.open(str(path), 'rb') as wf:
		if wf.getframerate() != 16000 or wf.getnchannels() != 1 or wf.getsampwidth() != 2:
			raise TranscribeUnavailable(
				f'expected 16 kHz mono 16-bit WAV, got {wf.getframerate()} Hz / '
				f'{wf.getnchannels()} ch / {wf.getsampwidth() * 8}-bit — convert with ffmpeg first')
		frames = wf.readframes(wf.getnframes())
	return np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0


def decode_to_16k(path: str | Path) -> np.ndarray:
	"""Decode any ffmpeg-readable audio file to a mono 16 kHz float32 array."""
	src = Path(path)
	if src.suffix.lower() == '.wav':
		try:
			return _read_wav16(src)
		except TranscribeUnavailable:
			pass  # wrong format inside the .wav — fall through to ffmpeg
	with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp:
		tmp_path = Path(tmp.name)
	try:
		proc = subprocess.run(
			['ffmpeg', '-y', '-v', 'error', '-i', str(src),
			 '-ac', '1', '-ar', '16000', '-sample_fmt', 's16', str(tmp_path)],
			capture_output=True, timeout=120)
		if proc.returncode != 0:
			raise TranscribeUnavailable(
				f'ffmpeg could not decode the audio: {proc.stderr.decode(errors="replace")[:300]}')
		return _read_wav16(tmp_path)
	finally:
		tmp_path.unlink(missing_ok=True)


def transcribe_array(audio: np.ndarray, language: str = 'auto') -> dict:
	"""Transcribe a mono 16 kHz float32 array with the local Nano model."""
	processor, model = _get_pipeline()
	start = time.time()
	lang = None if (not language or language == 'auto') else language
	# One inference at a time: MPS/CPU generate on a shared model is not
	# safe to run concurrently from multiple request threads.
	with _lock:
		inputs = processor.apply_transcription_request(audio, language=lang)
		inputs = inputs.to(model.device, dtype=model.dtype)
		outputs = model.generate(**inputs)
		text = _decode_one(processor, outputs, inputs)
	return {
		'text': text,
		'model': model_id(),
		'device': _detect_device(),
		'elapsed_ms': int((time.time() - start) * 1000),
		'chunks': None,
	}


def transcribe_file(path: str | Path, language: str = 'auto') -> dict:
	return transcribe_array(decode_to_16k(path), language=language)


def transcribe_bytes(data: bytes, suffix: str = '.webm', language: str = 'auto') -> dict:
	if not data:
		raise TranscribeUnavailable('empty audio upload')
	if len(data) > _MAX_BYTES:
		raise TranscribeUnavailable(f'audio too large ({len(data)} bytes > {_MAX_BYTES})')
	suffix = suffix if suffix.startswith('.') else '.' + suffix
	with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
		tmp.write(data)
		tmp_path = Path(tmp.name)
	try:
		return transcribe_file(tmp_path, language=language)
	finally:
		tmp_path.unlink(missing_ok=True)
