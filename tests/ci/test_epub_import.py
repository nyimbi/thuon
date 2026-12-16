# tests/ci/test_epub_import.py
"""EPUB extraction for directory import: spine order, title, script stripping."""
import os
import sys
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../thuon_platform'))


def _epub(path):
	container = ('<?xml version="1.0"?><container><rootfiles>'
				 '<rootfile full-path="OEBPS/content.opf"/></rootfiles></container>')
	opf = ('<?xml version="1.0"?><package><metadata>'
			'<dc:title xmlns:dc="http://purl.org/dc/elements/1.1/">ZZ Probe Book</dc:title>'
			'</metadata><manifest>'
			'<item id="c1" href="ch2.xhtml"/><item id="c2" href="ch1.xhtml"/>'
			'</manifest><spine><itemref idref="c2"/><itemref idref="c1"/></spine></package>')
	ch1 = ('<html><head><style>x{}</style></head><body>'
			'<h1>Chapter One</h1><p>Alpha &amp; beta.</p>'
			'<script>evil()</script></body></html>')
	ch2 = '<html><body><p>Second chapter text.</p></body></html>'
	with zipfile.ZipFile(str(path), 'w') as zf:
		zf.writestr('mimetype', 'application/epub+zip')
		zf.writestr('META-INF/container.xml', container)
		zf.writestr('OEBPS/content.opf', opf)
		zf.writestr('OEBPS/ch2.xhtml', ch2)
		zf.writestr('OEBPS/ch1.xhtml', ch1)
	return path


class TestEpubExtraction:
	def test_spine_order_and_title(self, tmp_path):
		from capabilities.directory_import import _extract_epub

		text = _extract_epub(_epub(tmp_path / 'book.epub'))
		assert text.startswith('# ZZ Probe Book')
		assert text.index('Chapter One') < text.index('Second chapter text')
		assert 'Alpha & beta.' in text
		assert 'evil()' not in text

	def test_dispatch_and_default_include(self, tmp_path):
		from capabilities.directory_import import _DEFAULT_INCLUDE, extract_file_text

		assert 'epub' in _DEFAULT_INCLUDE.split(',')
		text = extract_file_text(_epub(tmp_path / 'book.epub'))
		assert 'ZZ Probe Book' in text

	def test_fallback_without_container(self, tmp_path):
		from capabilities.directory_import import _extract_epub

		path = tmp_path / 'bare.epub'
		with zipfile.ZipFile(str(path), 'w') as zf:
			zf.writestr('b.xhtml', '<p>Bravo</p>')
			zf.writestr('a.xhtml', '<p>Alpha</p>')
		text = _extract_epub(path)
		assert text.index('Alpha') < text.index('Bravo')

	def test_corrupt_epub_raises(self, tmp_path):
		import pytest

		from capabilities.directory_import import _extract_epub

		bad = tmp_path / 'bad.epub'
		bad.write_bytes(b'not a zip')
		with pytest.raises(zipfile.BadZipFile):
			_extract_epub(bad)
