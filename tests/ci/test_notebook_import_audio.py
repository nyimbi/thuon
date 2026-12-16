# tests/ci/test_notebook_import_audio.py
"""Notebook audio import: transcribe (faked) -> KB ingest, failures enumerated."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _setup(tmp_path, monkeypatch, transcriber):
	monkeypatch.setenv('THUON_DATA_DIR', str(tmp_path))
	monkeypatch.setenv('THUON_VECTOR_DB', str(tmp_path / 'vectors.sqlite3'))
	from core.company_profile import reset_company_profile

	reset_company_profile()
	from capabilities.notebook import NotebookCap

	return NotebookCap(transcriber=transcriber)


def _teardown():
	from core.company_profile import reset_company_profile

	reset_company_profile()


class TestNotebookImportAudio:
	def test_imports_and_ingests_transcript(self, tmp_path, monkeypatch):
		audio = tmp_path / 'standup notes.wav'
		audio.write_bytes(b'RIFFfake')
		cap = _setup(tmp_path, monkeypatch,
					 transcriber=lambda p: 'FAKE transcript about alpha beta.')
		try:
			out = cap.import_audio(audio_paths=str(audio), label='meetings')
			assert out['status'] == 'success' and out['count'] == 1
			assert out['imported'][0]['title'] == 'standup notes'
			profile = cap._profile()
			sources = {c['source'] for c in profile._kb.all_chunks()}
			assert any('meetings/audio-standup-notes' in s for s in sources)
		finally:
			_teardown()

	def test_failures_enumerated(self, tmp_path, monkeypatch):
		good = tmp_path / 'ok.mp3'
		good.write_bytes(b'x')
		bad_ext = tmp_path / 'notes.txt'
		bad_ext.write_text('hello', encoding='utf-8')
		cap = _setup(tmp_path, monkeypatch,
					 transcriber=lambda p: 'transcribed words here')
		try:
			out = cap.import_audio(
				audio_paths=f'{good},{bad_ext},{tmp_path}/missing.wav')
			assert out['count'] == 1 and out['failed'] == 2
			errors = [f['error'] for f in out['failures_sample']]
			assert any('unsupported audio extension' in e for e in errors)
			assert any('not found' in e for e in errors)
		finally:
			_teardown()

	def test_transcriber_failure_and_empty(self, tmp_path, monkeypatch):
		audio = tmp_path / 'broken.mp3'
		audio.write_bytes(b'x')

		def boom(p):
			raise RuntimeError('model unavailable')

		cap = _setup(tmp_path, monkeypatch, transcriber=boom)
		try:
			out = cap.import_audio(audio_paths=str(audio))
			assert out['count'] == 0 and out['failed'] == 1
			assert 'transcription failed' in out['failures_sample'][0]['error']
			cap2 = _setup(tmp_path, monkeypatch, transcriber=lambda p: '   ')
			out2 = cap2.import_audio(audio_paths=str(audio))
			assert 'transcription empty' in out2['failures_sample'][0]['error']
		finally:
			_teardown()


class TestFlashcardsToSr:
	def test_generate_and_import(self, tmp_path, monkeypatch):
		cap = _setup(tmp_path, monkeypatch, transcriber=None)
		try:
			# Seed a KB source the fake LLM can turn into cards.
			cap._profile().ingest_document(
				'notes/alpha.md',
				'# Alpha handbook\n'
				'Alpha beta gamma handbook testing rollout procedures and '
				'responsibilities for the wider team during launch week. '
				'Alpha beta gamma handbook testing rollout procedures and '
				'responsibilities for the wider team during launch week.\n')
			import json as _json

			class FakeAI:
				def generate_text(self, prompt, generation_parameters=None):
					return _json.dumps([
						{'front': 'What is alpha?', 'back': 'Alpha beta gamma'},
						{'front': 'What is beta?', 'back': 'Second card'}])

			from capabilities.spaced_repetition import _Store as SrStore

			sr_store = SrStore(db_path=tmp_path / 'sr.sqlite3')
			nb = cap.__class__(ai_engine=FakeAI(), transcriber=None,
							   sr_store=sr_store)
			out = nb.flashcards_to_sr(topic='alpha handbook', count=2)
			assert out['status'] == 'success', out
			assert out['generated'] == 2
			due = sr_store.due(limit=10)
			assert len(due) == 2
		finally:
			_teardown()


class TestNotebookSlides:
	def _seeded(self, tmp_path, monkeypatch, ai_response):
		cap = _setup(tmp_path, monkeypatch, transcriber=None)
		cap._profile().ingest_document(
			'notes/alpha.md',
			'# Alpha handbook\n'
			'Alpha beta gamma handbook testing rollout procedures and '
			'responsibilities for the wider team during launch week. '
			'Alpha beta gamma handbook testing rollout procedures and '
			'responsibilities for the wider team during launch week.\n')
		class FakeAI:
			def generate_text(self, prompt, generation_parameters=None):
				return ai_response

		return cap.__class__(ai_engine=FakeAI())

	def test_slides_from_llm_json(self, tmp_path, monkeypatch):
		import json as _json
		from pathlib import Path as _Path

		payload = _json.dumps([
			{'title': 'Launch <Plan>', 'bullets': ['Alpha <b>step</b>'],
			 'speaker_note': 'open with context'}])
		nb = self._seeded(tmp_path, monkeypatch, payload)
		try:
			out = nb.slides(topic='alpha handbook', count=4)
			assert out['status'] == 'success' and out['count'] == 1
			assert out['slides'][0]['title'] == 'Launch <Plan>'
			html = _Path(out['html_path']).read_text(encoding='utf-8')
			assert 'Launch &lt;Plan&gt;' in html
			assert 'Alpha &lt;b&gt;step&lt;/b&gt;' in html
			assert out['saved_note']
		finally:
			_teardown()

	def test_slides_extractive_fallback(self, tmp_path, monkeypatch):
		nb = self._seeded(tmp_path, monkeypatch, 'not json')
		try:
			out = nb.slides(topic='alpha handbook', count=3)
			assert out['status'] == 'success' and out['count'] >= 1
			assert out['slides'][0]['bullets']
		finally:
			_teardown()
