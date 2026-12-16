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


class TestFilterCallKwargs:
	def test_varkw_delegate_receives_all(self):
		import inspect

		from core.capability_support import filter_call_kwargs

		def delegate(*args, **kwargs):
			return kwargs

		sig = inspect.signature(delegate)
		assert filter_call_kwargs(sig, {'topic': 'x', 'count': 2}) == {
			'topic': 'x', 'count': 2}

	def test_explicit_signature_still_filtered(self):
		import inspect

		from core.capability_support import filter_call_kwargs

		def explicit(topic=''):
			return topic

		sig = inspect.signature(explicit)
		assert filter_call_kwargs(sig, {'topic': 'x', 'bogus': 1}) == {'topic': 'x'}


class TestNotebookSlidesHttp:
	def test_slides_over_http_builder_dispatch(self, tmp_path, monkeypatch):
		# Regression: **kwargs delegates lost all args at HTTP dispatch
		# (sig filter kept only 'args'/'kwargs'), so topic arrived empty.
		from unittest.mock import MagicMock, patch

		cap = _setup(tmp_path, monkeypatch, transcriber=None)
		try:
			cap._profile().ingest_document(
				'notes/alpha.md',
				'# Alpha handbook\n'
				'Alpha beta gamma handbook testing rollout procedures and '
				'responsibilities for the wider team during launch week. '
				'Alpha beta gamma handbook testing rollout procedures and '
				'responsibilities for the wider team during launch week.\n')
			with patch('interfaces.web_app.OllamaModel',
					   return_value=MagicMock(generate_text=lambda *a, **k: '{}')), \
				 patch('interfaces.web_app.DuckDuckGoSearch',
					   return_value=MagicMock(search=lambda *a, **k: [])), \
				 patch('interfaces.web_app.DatabaseHandler'), \
				 patch('interfaces.web_app.KnowledgeGraphManager'), \
				 patch('interfaces.web_app.RAGEngine'), \
				 patch('interfaces.web_app.TemplateManager'):
				from interfaces.web_app import create_app

				app = create_app()
				app.config['TESTING'] = True
			resp = app.test_client().post(
				'/api/notebook',
				json={'method': 'slides', 'topic': 'alpha handbook',
					  'count': 2})
			assert resp.status_code == 200, resp.get_data(as_text=True)[:500]
			out = resp.get_json()
			assert out['status'] == 'success' and out['count'] >= 1
		finally:
			_teardown()


class TestNotebookInfographic:
	def _seeded(self, tmp_path, monkeypatch, ai_response, body=None):
		cap = _setup(tmp_path, monkeypatch, transcriber=None)
		cap._profile().ingest_document(
			'notes/alpha.md',
			body or ('# Alpha handbook\n'
					 'Alpha beta gamma handbook testing rollout procedures and '
					 'responsibilities for the wider team during launch week. '
					 'Alpha beta gamma handbook testing rollout procedures and '
					 'responsibilities for the wider team during launch week.\n'))
		class FakeAI:
			def generate_text(self, prompt, generation_parameters=None):
				return ai_response

		return cap.__class__(ai_engine=FakeAI())

	def test_infographic_from_llm_json(self, tmp_path, monkeypatch):
		import json as _json
		from pathlib import Path as _Path

		payload = _json.dumps([
			{'label': 'Reach', 'value': '42%',
			 'detail': 'of <teams> adopted <b>it</b>'}])
		nb = self._seeded(tmp_path, monkeypatch, payload)
		try:
			out = nb.infographic(topic='alpha handbook')
			assert out['status'] == 'success' and out['count'] == 1
			assert out['stats'][0]['value'] == '42%'
			html = _Path(out['html_path']).read_text(encoding='utf-8')
			assert '42%' in html and '&lt;teams&gt;' in html
			assert '<b>it</b>' not in html
			assert out['saved_note']
		finally:
			_teardown()

	def test_infographic_numeric_fallback(self, tmp_path, monkeypatch):
		body = ('# Market numbers\n'
				'Revenue grew to $4.2 million in 2025 across all regions '
				'and business units during the year. '
				'Customer retention reached 87% this quarter overall. '
				'Alpha beta gamma handbook testing rollout procedures and '
				'responsibilities for the wider team during launch week.\n')
		nb = self._seeded(tmp_path, monkeypatch, 'not json', body=body)
		try:
			out = nb.infographic(topic='market numbers revenue')
			assert out['status'] == 'success' and out['count'] >= 1
			assert any('$4.2 million' in s['value'] or '87%' in s['value']
					   for s in out['stats'])
		finally:
			_teardown()

	def test_infographic_no_sources(self, tmp_path, monkeypatch):
		nb = self._seeded(tmp_path, monkeypatch, '[]')
		try:
			out = nb.infographic(topic='zzqqx nonexistenttopicxyz')
			assert out['status'] == 'error'
		finally:
			_teardown()


class TestNotebookSite:
	def _seeded(self, tmp_path, monkeypatch):
		cap = _setup(tmp_path, monkeypatch, transcriber=None)
		body = ('# Alpha handbook\n'
				'Alpha beta gamma handbook testing rollout procedures and '
				'responsibilities for the wider team during launch week. '
				'Alpha beta gamma handbook testing rollout procedures and '
				'responsibilities for the wider team during launch week.\n')
		cap._profile().ingest_document('notes/alpha.md', body)
		cap._profile().ingest_document(
			'notes/beta.md', body.replace('Alpha', 'Beta <b>bold</b>'))
		cap._profile().ingest_document('other/gamma.md',
									   body.replace('Alpha', 'Gamma'))
		return cap

	def test_site_from_collection(self, tmp_path, monkeypatch):
		from pathlib import Path as _Path

		nb = self._seeded(tmp_path, monkeypatch)
		try:
			out = nb.site(collection='imports/notes/')
			assert out['status'] == 'success' and out['source_count'] == 2
			assert out['chunk_count'] >= 2
			index = _Path(out['index_path']).read_text(encoding='utf-8')
			assert 'notes/alpha.md' in index
			assert 'other/gamma.md' not in index
			page = _Path(out['site_dir'], out['sources'][1]['page']) \
				.read_text(encoding='utf-8')
			assert '&lt;b&gt;bold&lt;/b&gt;' in page
			assert out['saved_note']
		finally:
			_teardown()

	def test_site_from_topic(self, tmp_path, monkeypatch):
		nb = self._seeded(tmp_path, monkeypatch)
		try:
			out = nb.site(topic='alpha handbook')
			assert out['status'] == 'success' and out['source_count'] >= 1
			assert any('alpha' in s['source'] for s in out['sources'])
		finally:
			_teardown()

	def test_site_requires_selector(self, tmp_path, monkeypatch):
		nb = self._seeded(tmp_path, monkeypatch)
		try:
			assert nb.site()['status'] == 'error'
			assert nb.site(collection='imports/nonexistent/')['status'] == 'error'
		finally:
			_teardown()


class TestNotebookComics:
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

	def test_comics_from_llm_json(self, tmp_path, monkeypatch):
		import json as _json
		from pathlib import Path as _Path

		payload = _json.dumps([
			{'caption': 'Launch <day>', 'visual': 'team enters office',
			 'dialogue': [{'speaker': 'Lead', 'text': 'Go <b>now</b>'}]}])
		nb = self._seeded(tmp_path, monkeypatch, payload)
		try:
			out = nb.comics(topic='alpha handbook', panels=4)
			assert out['status'] == 'success' and out['count'] == 1
			assert out['panels'][0]['dialogue'][0]['text'] == 'Go <b>now</b>'
			html = _Path(out['html_path']).read_text(encoding='utf-8')
			assert 'Launch &lt;day&gt;' in html and 'Go &lt;b&gt;now&lt;/b&gt;' in html
			assert '<b>now</b>' not in html
			assert out['saved_note']
		finally:
			_teardown()

	def test_comics_extractive_fallback(self, tmp_path, monkeypatch):
		nb = self._seeded(tmp_path, monkeypatch, 'not json')
		try:
			out = nb.comics(topic='alpha handbook', panels=3)
			assert out['status'] == 'success' and out['count'] >= 1
			assert out['panels'][0]['caption']
		finally:
			_teardown()
