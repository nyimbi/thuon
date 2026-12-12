# tests/ci/test_capability_tranche11_upgrade.py
"""Tranche-11 upgrades: documents, SEC, website, memory, RFP assembly."""

import json
from pathlib import Path

import pytest

from tools.whisper_transcribe import WhisperTranscriber
from tools.sec_edgar import SECEdgarTool, _filing_record, _recent_annuals
from capabilities.document_generator import DocumentGenerator
from capabilities.website_change_assembler import WebsiteChangeAssembler
from capabilities.memory_consolidator import MemoryConsolidator
from capabilities.rfp_assembler import RFPAssembler


class _FakeAI:
	def __init__(self, payload):
		self.payload = json.dumps(payload) if not isinstance(payload, str) else payload

	def generate_text(self, prompt: str, generation_parameters: dict | None = None) -> str:
		return self.payload


class _Memory:
	def __init__(self, fail: bool = False):
		self.user: list[str] = []
		self.memory: list[str] = []
		self.fail = fail

	def read_user(self) -> str:
		return 'User profile: prefers bullet lists'

	def read_memory(self) -> str:
		return 'won a contract in june 2026'

	def add_user_fact(self, fact: str) -> None:
		if self.fail:
			raise RuntimeError('disk full')
		self.user.append(fact)

	def add_memory_fact(self, fact: str) -> None:
		self.memory.append(fact)

	def recent_episodes(self, limit: int = 20):
		return []


# ── document_generator ──────────────────────────────────────────────────

class TestDocumentGenerator:
	def test_unsupported_format_rejected_without_llm(self):
		class _Exploding:
			def generate_text(self, *a, **k):
				raise AssertionError('must not be called')
		out = DocumentGenerator(_Exploding(), output_dir='/tmp/thuon_test_docs').generate(
			'Topic', format='xyz',
		)
		assert out['status'] == 'error'
		assert 'unsupported format' in out['error']

	def test_empty_topic_rejected(self):
		import pytest
		from core.capability_support import CapabilityInputError
		with pytest.raises(CapabilityInputError):
			DocumentGenerator(_FakeAI('x')).generate('   ')

	def test_rows_are_validated(self, monkeypatch, tmp_path):
		import capabilities.document_generator as dg
		monkeypatch.setattr(
			'core.document_engine.generate_document',
			lambda fmt, content, title, out, rows=None, slides=None: out,
		)
		out = DocumentGenerator(_FakeAI('unused')).generate(
			'Data', format='xlsx', rows=[{'a': 1}, 'bad', {'b': 2}], output_path=str(tmp_path / 'x.xlsx'),
		)
		assert out['status'] == 'ok'
		assert out['row_count'] == 2
		assert any('row 1' in w for w in out['warnings'])

	def test_pptx_program_supplied_slides_validated(self, monkeypatch, tmp_path):
		def fake(fmt, content, title, out, rows=None, slides=None):
			fake.slides = slides
			return out
		monkeypatch.setattr('core.document_engine.generate_document', fake)
		out = DocumentGenerator(_FakeAI('# body')).generate(
			'Deck', format='pptx', slides=['Intro', {'content': 'c'}],
			output_path=str(tmp_path / 'x.pptx'),
		)
		assert out['slide_count'] == 2
		assert fake.slides[0] == {'title': 'Slide 1', 'content': ''} or fake.slides[0]['content'] == 'Intro'


# ── sec_edgar ──────────────────────────────────────────────────────────

class TestSecEdgar:
	def test_filing_record_builds_archive_url(self):
		record = _filing_record(
			{'_id': '0001-23-000001',
			 '_source': {'entity_id': '0000123456', 'display_names': ['Acme (ABC)'],
			             'form_type': '10-K', 'file_date': '2024-02-01'}},
			'Acme', '10-K',
		)
		assert record['cik'] == '123456'
		assert 'edgar/data/123456/' in record['url']
		assert '000123000001' in record['url']
		assert record['url'].endswith('/0001-23-000001-index.htm')

	def test_recent_annuals_usd_sorted(self):
		units = {'USD': [
			{'form': '10-K', 'end': '2023-12-31', 'val': 3},
			{'form': '10-Q', 'end': '2024-03-31', 'val': 9},
			{'form': '10-K', 'end': '2022-12-31', 'val': 2},
			{'form': '10-K', 'end': '2024-12-31', 'val': 'oops'},
		]}
		out = _recent_annuals(units)
		assert [v['val'] for v in out] == [2, 3]

	def test_invalid_inputs_without_network(self):
		assert SECEdgarTool().search_filings('   ')['status'] == 'error'
		assert SECEdgarTool().get_company_facts('not-numeric')['status'] == 'error'


# ── website_change_assembler ────────────────────────────────────────────

class TestWebsiteAssembler:
	def test_writes_pages_into_repo(self, tmp_path):
		out = WebsiteChangeAssembler().assemble(
			'/about', '# About', title_tag='About "Us"', site_repo_path=str(tmp_path),
		)
		assert out['file_count'] == 1
		text = (tmp_path / 'about.md').read_text(encoding='utf-8')
		assert 'title: "About \\"Us\\""' in text
		assert '# About' in text

	def test_missing_repo_warns_and_uses_fallback(self, tmp_path):
		out = WebsiteChangeAssembler().assemble(
			'/about', '# About', site_repo_path=str(tmp_path / 'missing'),
		)
		assert any('does not exist' in w for w in out['warnings'])
		assert out['repo_path'] == ''

	def test_empty_content_skipped(self, tmp_path):
		out = WebsiteChangeAssembler().assemble(
			'/about', '   ', site_repo_path=str(tmp_path),
		)
		assert out['file_count'] == 0
		assert any('empty content' in e for e in out['errors'])

	def test_bad_extra_json_reported(self, tmp_path):
		out = WebsiteChangeAssembler().assemble(
			'/about', '# About', site_repo_path=str(tmp_path), additional_pages='not json',
		)
		assert out['file_count'] == 1
		assert any('not valid JSON' in e for e in out['errors'])


# ── memory_consolidator ────────────────────────────────────────────────

class TestMemoryConsolidator:
	def test_dedupe_and_existing_filtered(self, monkeypatch):
		memory = _Memory()
		monkeypatch.setattr('core.memory_store.get_memory_store', lambda: memory)
		ai = _FakeAI({
			'user_facts': ['likes short meetings', 'likes short meetings'],
			'memory_facts': ['Won a contract in June 2026'],
		})
		out = MemoryConsolidator(ai).consolidate('Ana prefers bullet lists')
		assert out['user_facts_added'] == 1
		assert out['memory_facts_added'] == 0
		assert any('duplicate user fact' in w for w in out['warnings'])

	def test_new_facts_saved(self, monkeypatch):
		memory = _Memory()
		monkeypatch.setattr('core.memory_store.get_memory_store', lambda: memory)
		out = MemoryConsolidator(_FakeAI({
			'user_facts': ['Likes short meetings'],
			'memory_facts': ['Hired a designer'],
		})).consolidate('Ana likes short meetings')
		assert out['user_facts_added'] == 1
		assert out['memory_facts_added'] == 1
		assert memory.user == ['Likes short meetings']

	def test_save_failure_reported(self, monkeypatch):
		memory = _Memory(fail=True)
		monkeypatch.setattr('core.memory_store.get_memory_store', lambda: memory)
		out = MemoryConsolidator(_FakeAI({'user_facts': ['Likes short meetings']})).consolidate('x')
		assert out['user_facts_added'] == 0
		assert any('failed to save user fact' in w for w in out['warnings'])

	def test_unparseable_output_warns(self, monkeypatch):
		memory = _Memory()
		monkeypatch.setattr('core.memory_store.get_memory_store', lambda: memory)
		out = MemoryConsolidator(_FakeAI('not json')).consolidate('some text')
		assert out['user_facts_added'] == 0
		assert any('could not be parsed' in w for w in out['warnings'])


# ── rfp_assembler ──────────────────────────────────────────────────────

class TestRFPAssembler:
	def test_sections_ordered_and_word_count_measured(self, tmp_path, monkeypatch):
		import capabilities.rfp_assembler as ra
		monkeypatch.setattr(ra, '_OUTPUT_DIR', tmp_path)
		out = RFPAssembler().assemble(
			{
				'pricing_narrative': {'content': 'one two three', 'word_count': 999},
				'executive_summary': 'four five',
				'extra_section': 'six',
			},
			[{'req_id': 'L-1|2', 'text': 'must | do', 'type': 'shall',
			  'response_location': '3.2', 'status': 'to_address'}],
			rfp_title='Response', rfp_id='../../etc',
		)
		assert out['status'] == 'success'
		assert out['word_count'] == 6
		assert [s['section_key'] for s in out['section_index']] == [
			'executive_summary', 'pricing_narrative', 'extra_section',
		]
		assert 'L-1\\|2' in out['document_md']
		assert out['word_count'] == 6
		assert Path(out['output_path']).parent.parent.name == tmp_path.name

	def test_empty_sections_error(self):
		out = RFPAssembler().assemble({})
		assert out['status'] == 'error'
		assert 'non-empty' in out['error']

	def test_json_string_sections(self, tmp_path, monkeypatch):
		import capabilities.rfp_assembler as ra
		monkeypatch.setattr(ra, '_OUTPUT_DIR', tmp_path)
		out = RFPAssembler().assemble('{"executive_summary": "hello world"}')
		assert out['status'] == 'success'
		assert out['word_count'] == 2
