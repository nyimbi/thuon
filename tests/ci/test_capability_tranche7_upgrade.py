# tests/ci/test_capability_tranche7_upgrade.py
"""Tranche-7 upgrades: file, PDF, spreadsheet, calendar, vector and web tools."""

import json
from pathlib import Path

from tools.email_reader import EmailReader
from tools.excel_reader import ExcelReader
from tools.file_writer import FileWriter
from tools.calendar_tool import CalendarTool
from tools.vector_search import VectorSearchTool, _stable_ids
from tools.web_crawler import WebCrawler
from tools.pdf_extractor import PDFExtractor


class _Settings:
	def __init__(self, values: dict):
		self.values = values

	def get_setting(self, key: str, default=None):
		return self.values.get(key, default)


# ── email_reader ─────────────────────────────────────────────────────────

class TestEmailReader:
	def test_strip_tags_unescapes_entities(self):
		assert EmailReader()._strip_tags('<p>a &amp; b</p>') == 'a & b'

	def test_parse_date(self):
		assert EmailReader._parse_date('Wed, 12 Nov 2026 10:00:00 +0000').startswith('2026-11-12')
		assert EmailReader._parse_date('garbage') == ''

	def test_decode_header(self):
		assert EmailReader()._decode_header('=?utf-8?b?SGVsbG8=?=') == 'Hello'

	def test_extract_body_prefers_plain_and_detects_attachment(self):
		import email.message
		msg = email.message.EmailMessage()
		msg['Subject'] = 'x'
		msg.set_content('plain body')
		msg.add_alternative('<p>html body</p>', subtype='html')
		msg.add_attachment(b'bytes', maintype='application', subtype='octet-stream', filename='a.bin')
		body, has_attachments = EmailReader()._extract_body(msg)
		assert body.startswith('plain body')
		assert has_attachments is True

	def test_crlf_in_folder_rejected(self):
		out = EmailReader().read_inbox(folder='INBOX\r\nX')
		assert out['status'] == 'error'
		assert 'CR/LF' in out['error']


# ── excel_reader ────────────────────────────────────────────────────────

class TestExcelReader:
	def test_csv_headers_cleaned_and_ragged_rows_kept(self, tmp_path):
		path = tmp_path / 'data.csv'
		path.write_text('id,,id\n1,a,2,extra\n', encoding='utf-8')
		out = ExcelReader().read(str(path))
		sheet = out['sheets'][0]
		assert sheet['headers'] == ['id', 'column_2', 'id_2']
		assert sheet['rows'][0]['id'] == '2'
		assert sheet['rows'][0]['column_2'] == 'a'
		assert sheet['rows'][0]['extra_1'] == 'extra'

	def test_max_rows_clamped_to_at_least_one(self, tmp_path):
		path = tmp_path / 'data.csv'
		path.write_text('a\n1\n2\n', encoding='utf-8')
		out = ExcelReader().read(str(path), max_rows=0)
		assert out['sheets'][0]['row_count'] == 1
		assert out['truncated'] is True

	def test_unsupported_extension(self, tmp_path):
		path = tmp_path / 'data.txt'
		path.write_text('x', encoding='utf-8')
		out = ExcelReader().read(str(path))
		assert out['status'] == 'error'
		assert 'Unsupported' in out['error']


# ── file_writer ─────────────────────────────────────────────────────────

class TestFileWriter:
	def test_roundtrip(self, tmp_path):
		path = tmp_path / 'nested' / 'note.txt'
		written = FileWriter().write(str(path), 'hello')
		assert written['status'] == 'success'
		read = FileWriter().read_file(str(path))
		assert read['content'] == 'hello'

	def test_invalid_mode_rejected(self, tmp_path):
		out = FileWriter().write(str(tmp_path / 'x.txt'), 'x', mode='r')
		assert out['status'] == 'error'
		assert 'mode must be' in out['error']

	def test_non_string_content_rejected(self, tmp_path):
		out = FileWriter().write(str(tmp_path / 'x.txt'), {'a': 1})
		assert out['status'] == 'error'

	def test_directory_delete_refused(self, tmp_path):
		out = FileWriter().delete_file(str(tmp_path))
		assert out['status'] == 'error'
		assert 'directory' in out['error']

	def test_missing_delete_reported(self, tmp_path):
		out = FileWriter().delete_file(str(tmp_path / 'nope.txt'))
		assert out['status'] == 'error'
		assert 'not found' in out['error'].lower()


# ── calendar_tool ───────────────────────────────────────────────────────

class TestCalendarTool:
	def test_create_then_read(self, tmp_path):
		ics = tmp_path / 'cal.ics'
		tool = CalendarTool()
		created = tool.create_event(
			'Kickoff', '2027-06-01T09:00:00', '2027-06-01T10:00:00', calendar_path=str(ics),
		)
		assert created['status'] == 'success', created
		events = tool.get_events(days_ahead=9999, calendar_path=str(ics))
		assert events['days_ahead'] == 365
		assert events['count'] == 1
		assert events['events'][0]['title'] == 'Kickoff'

	def test_invalid_date(self, tmp_path):
		out = CalendarTool().create_event('x', 'not-a-date', '2030-01-01', calendar_path=str(tmp_path / 'c.ics'))
		assert out['status'] == 'error'

	def test_end_before_start(self, tmp_path):
		out = CalendarTool().create_event(
			'x', '2030-01-02T00:00:00', '2030-01-01T00:00:00', calendar_path=str(tmp_path / 'c.ics'),
		)
		assert out['status'] == 'error'
		assert 'end must be on or after start' in out['error']


# ── vector_search ──────────────────────────────────────────────────────

class _RAG:
	def query_vector_database(self, index_name, query, top_k=5):
		return [{'text': 'doc', 'score': '0.5', 'id': '1'}]

	def index_documents(self, index_name, docs, text_key='text'):
		self.docs = docs
		return True


class TestVectorSearch:
	def test_stable_ids_are_content_addressed(self):
		first = _stable_ids(['hello'], [{'a': 1}])
		assert first == _stable_ids(['hello'], [{'a': 1}])
		assert first != _stable_ids(['hello'], [{'a': 2}])
		assert first != _stable_ids(['other'], [{'a': 1}])

	def test_empty_query_rejected(self):
		out = VectorSearchTool().search('  ')
		assert out['status'] == 'error'

	def test_add_documents_reports_metadata_mismatch(self):
		out = VectorSearchTool(_RAG()).add_documents(['a', 'b'], [{'x': 1}])
		assert out['status'] == 'success'
		assert out['added'] == 2
		assert any('metadata has 1 entries' in w for w in out['warnings'])

	def test_rag_search_normalises_score(self):
		out = VectorSearchTool(_RAG()).search('q')
		assert out['results'][0]['score'] == 0.5


# ── web_crawler ────────────────────────────────────────────────────────

class TestWebCrawler:
	def test_invalid_seed_scheme(self):
		out = WebCrawler().crawl('ftp://example.com')
		assert out['status'] == 'error'
		assert 'http(s)' in out['error']

	def test_crawls_same_domain_pages(self, httpserver, monkeypatch):
		import tools.web_crawler as wc
		monkeypatch.setattr(
			wc, 'get_settings', lambda: _Settings({'tools.web_fetch.allow_private_hosts': True}),
		)
		httpserver.expect_request('/a').respond_with_data(
			'<html><head><title>A</title></head><body><a href="/b">B</a></body></html>',
			content_type='text/html',
		)
		httpserver.expect_request('/b').respond_with_data(
			'<html><head><title>B</title></head><body><a href="/a">A</a></body></html>',
			content_type='text/html',
		)
		out = WebCrawler().crawl(httpserver.url_for('/a'), max_pages=10)
		assert out['status'] == 'success', out
		assert out['total_pages'] == 2
		assert {p['title'] for p in out['pages']} == {'A', 'B'}
		assert out['links_found'] >= 2

	def test_max_pages_clamped(self, httpserver, monkeypatch):
		import tools.web_crawler as wc
		monkeypatch.setattr(
			wc, 'get_settings', lambda: _Settings({'tools.web_fetch.allow_private_hosts': True}),
		)
		httpserver.expect_request('/a').respond_with_data('<html><body>one</body></html>')
		out = WebCrawler().crawl(httpserver.url_for('/a'), max_pages=0)
		assert out['total_pages'] == 1


# ── pdf_extractor ──────────────────────────────────────────────────────

def _make_pdf(path: Path, pages: int = 3) -> Path:
	from reportlab.pdfgen import canvas
	c = canvas.Canvas(str(path))
	for i in range(pages):
		c.drawString(100, 750, f'Page {i + 1} unique text')
		c.showPage()
	c.save()
	return path


class TestPDFExtractor:
	def test_extracts_all_pages(self, tmp_path):
		pdf = _make_pdf(tmp_path / 'doc.pdf')
		out = PDFExtractor().extract(str(pdf))
		assert out['status'] == 'success', out
		assert out['page_count'] == 3
		assert out['truncated'] is False
		assert 'Page 1 unique text' in out['text']

	def test_max_pages_truncates(self, tmp_path):
		pdf = _make_pdf(tmp_path / 'doc.pdf')
		out = PDFExtractor().extract(str(pdf), max_pages=2)
		assert out['page_count'] == 2
		assert out['truncated'] is True

	def test_page_range_is_one_based(self, tmp_path):
		pdf = _make_pdf(tmp_path / 'doc.pdf')
		out = PDFExtractor().extract(str(pdf), page_range='2-3')
		assert [p['page_num'] for p in out['pages']] == [2, 3]

	def test_invalid_page_range(self, tmp_path):
		pdf = _make_pdf(tmp_path / 'doc.pdf')
		assert PDFExtractor().extract(str(pdf), page_range='3-1')['status'] == 'error'
		assert 'page_range' in PDFExtractor().extract(str(pdf), page_range='abc')['error']

	def test_missing_file_and_empty_source(self):
		assert PDFExtractor().extract('')['status'] == 'error'
		assert PDFExtractor().extract('/no/such.pdf')['status'] == 'error'

	def test_max_bytes_is_configurable_and_clamped(self, monkeypatch):
		import tools.pdf_extractor as pe
		monkeypatch.setattr(
			pe, 'get_settings',
			lambda: _Settings({'tools.pdf_extractor.max_bytes': 200 * 1024 * 1024}),
		)
		assert pe._max_bytes() == 200 * 1024 * 1024
		monkeypatch.setattr(
			pe, 'get_settings', lambda: _Settings({'tools.pdf_extractor.max_bytes': 1}),
		)
		assert pe._max_bytes() == 1_048_576
