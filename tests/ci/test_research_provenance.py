# tests/ci/test_research_provenance.py
"""Protocol enforcement for docs/research (PROTOCOL.md v2)."""

import hashlib
from pathlib import Path

from core.research_provenance import TopicReport, validate_all, validate_topic

RESEARCH_DIR = Path(__file__).resolve().parents[2] / 'docs' / 'research'
RESERVED = {'INDEX.md', 'recorded-urls.md', 'MANIFEST.sha256'}


def _sha(path: Path) -> str:
	return hashlib.sha256(path.read_bytes()).hexdigest()


def _topic(
	root: Path,
	slug: str = 'demo',
	urls: tuple[str, ...] = ('https://example.com/a',),
	archive: bool = True,
	manifest: bool = True,
) -> Path:
	(root / f'{slug}.md').write_text(f'# Report\n\nSee {urls[0]}\n', encoding='utf-8')
	src = root / slug / 'sources'
	src.mkdir(parents=True)
	rows = []
	for i, url in enumerate(urls, 1):
		if archive:
			name = f'{i:02d}-source.html'
			(src / name).write_bytes(b'<html>source</html>')
			rows.append(f'| `{name}` | {url} | Web page | Medium |')
		else:
			rows.append(f'| `\u2014` | {url} | Web page | Medium |')
	(src / 'INDEX.md').write_text(
		'# Sources Index\n\n| Local file | URL | Type | Credibility |\n|---|---|---|---|\n'
		+ '\n'.join(rows) + '\n',
		encoding='utf-8',
	)
	(src / 'recorded-urls.md').write_text(
		'| # | Source |\n|---|---|\n'
		+ '\n'.join(f'| {i} | <{u}> |' for i, u in enumerate(urls, 1)) + '\n',
		encoding='utf-8',
	)
	if manifest:
		lines = [
			f'{_sha(p)}  {p.name}'
			for p in sorted(src.iterdir()) if p.name not in RESERVED
		]
		(src / 'MANIFEST.sha256').write_text('\n'.join(lines) + '\n', encoding='utf-8')
	return src


class TestValidateTopic:
	def test_compliant_topic_passes(self, tmp_path):
		_topic(tmp_path)
		report = validate_topic(tmp_path, 'demo')
		assert report.ok, report.errors
		assert report.archived == 1

	def test_unavailable_source_marked_with_dash_passes(self, tmp_path):
		_topic(tmp_path, archive=False)
		report = validate_topic(tmp_path, 'demo')
		assert report.ok, report.errors
		assert report.unavailable == 1

	def test_cited_url_must_be_recorded(self, tmp_path):
		src = _topic(tmp_path)
		(src / 'recorded-urls.md').write_text('| # | Source |\n|---|---|\n', encoding='utf-8')
		report = validate_topic(tmp_path, 'demo')
		assert any('not preserved' in e for e in report.errors)

	def test_recorded_url_must_be_indexed_or_unavailable(self, tmp_path):
		src = _topic(tmp_path)
		(src / 'INDEX.md').write_text('# Sources Index\n', encoding='utf-8')
		report = validate_topic(tmp_path, 'demo')
		assert any('neither archived nor marked unavailable' in e for e in report.errors)

	def test_indexed_file_must_exist(self, tmp_path):
		src = _topic(tmp_path)
		(src / '01-source.html').unlink()
		report = validate_topic(tmp_path, 'demo')
		assert any('does not exist' in e for e in report.errors)

	def test_unlisted_archived_file_is_an_error(self, tmp_path):
		src = _topic(tmp_path)
		(src / 'extra.html').write_bytes(b'x')
		report = validate_topic(tmp_path, 'demo')
		assert any('not listed in INDEX.md' in e for e in report.errors)

	def test_sha256_mismatch_is_an_error(self, tmp_path):
		src = _topic(tmp_path)
		(src / '01-source.html').write_bytes(b'tampered')
		report = validate_topic(tmp_path, 'demo')
		assert any('sha256 mismatch' in e for e in report.errors)

	def test_missing_manifest_is_a_warning(self, tmp_path):
		_topic(tmp_path, manifest=False)
		report = validate_topic(tmp_path, 'demo')
		assert report.ok, report.errors
		assert any('MANIFEST' in w for w in report.warnings)

	def test_topic_readme_layout_is_accepted(self, tmp_path):
		_topic(tmp_path)
		(tmp_path / 'demo.md').rename(tmp_path / 'demo' / 'README.md')
		report = validate_topic(tmp_path, 'demo')
		assert report.ok, report.errors

	def test_missing_synthesis_is_a_warning(self, tmp_path):
		_topic(tmp_path)
		report = validate_topic(tmp_path, 'demo')
		assert report.ok
		assert any('SYNTHESIS' in w for w in report.warnings)

	def test_missing_topic_document(self, tmp_path):
		report = validate_topic(tmp_path, 'nope')
		assert not report.ok
		assert any('missing topic document' in e for e in report.errors)


def test_repository_research_tree_is_compliant():
	reports: list[TopicReport] = validate_all(RESEARCH_DIR)
	assert reports
	failures = [(r.topic, r.errors) for r in reports if not r.ok]
	assert failures == []
