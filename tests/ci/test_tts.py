# tests/ci/test_tts.py
"""Local text-to-speech output."""

import os
import shutil
import sys

import pytest

from core.tts import synthesize

_HAS_SAY = sys.platform == 'darwin' and shutil.which('say') is not None


def test_empty_text_returns_error():
	assert synthesize('   ')['status'] == 'error'


def test_missing_engine_returns_error(monkeypatch):
	import core.tts as tts

	monkeypatch.setattr(tts.shutil, 'which', lambda _: None)
	monkeypatch.setattr(tts.importlib.util, 'find_spec', lambda _: None)
	out = tts.synthesize('hello')
	assert out['status'] == 'error'
	assert 'No TTS engine available' in out['error']
	assert 'edge-tts' in out['error']  # names install options per engine


@pytest.mark.skipif(not _HAS_SAY, reason='macOS `say` not available')
def test_synthesizes_audio_file():
	out = synthesize('Thuon test', engine='say')
	try:
		assert out['status'] == 'success'
		assert os.path.getsize(out['path']) > 0
		assert out['path'].endswith('.aiff')
	finally:
		if out.get('path') and os.path.exists(out['path']):
			os.unlink(out['path'])


def test_tts_route_requires_text():
	from tests.ci.test_web_security import _create_test_app

	client = _create_test_app().test_client()
	resp = client.post('/api/tts', json={})
	assert resp.status_code == 400
