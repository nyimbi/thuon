# core/research_provenance.py
"""
Validate research provenance against docs/research/PROTOCOL.md (v2).

A research topic is a pair::

  docs/research/<slug>.md                     the report
  docs/research/<slug>/sources/INDEX.md       local file | URL | type | credibility
  docs/research/<slug>/sources/recorded-urls.md
  docs/research/<slug>/sources/MANIFEST.sha256
  docs/research/<slug>/sources/<captured files>

`validate_topic()` returns a report with errors (protocol violations) and
warnings (quality signals). A topic is compliant when it has zero errors.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

_INDEX_FILE_ROW = re.compile(r'^\|\s*`([^`]+)`\s*\|\s*(https?://[^|\s]+)\s*\|', re.M)
_RECORDED_URL = re.compile(r'<(https?://[^>]+)>')
_ANY_URL = re.compile(r'https?://[^\s)\]>"`|]+')

_RESERVED = {'INDEX.md', 'recorded-urls.md', 'MANIFEST.sha256', 'sources.yaml'}


@dataclass
class TopicReport:
	topic: str
	errors: list[str] = field(default_factory=list)
	warnings: list[str] = field(default_factory=list)
	archived: int = 0
	unavailable: int = 0

	@property
	def ok(self) -> bool:
		return not self.errors

	def summary(self) -> str:
		state = 'OK' if self.ok else 'FAIL'
		return (
			f'{state} {self.topic}: {self.archived} archived, '
			f'{self.unavailable} unavailable, '
			f'{len(self.errors)} error(s), {len(self.warnings)} warning(s)'
		)


def _sha256(path: Path) -> str:
	h = hashlib.sha256()
	with path.open('rb') as fh:
		for chunk in iter(lambda: fh.read(65536), b''):
			h.update(chunk)
	return h.hexdigest()


def _urls(text: str) -> set[str]:
	return {u.rstrip('.,;') for u in _ANY_URL.findall(text)}


def validate_topic(research_dir: Path | str, slug: str) -> TopicReport:
	"""Validate one topic folder. Returns errors for protocol violations."""
	research_dir = Path(research_dir)
	report = TopicReport(topic=slug)
	doc = research_dir / f'{slug}.md'
	if not doc.is_file():
		# Global convention: docs/research/<slug>/README.md beside sources/.
		doc = research_dir / slug / 'README.md'
	src = research_dir / slug / 'sources'

	if not doc.is_file():
		report.errors.append(f'missing topic document: {doc}')
		return report

	doc_text = doc.read_text(encoding='utf-8', errors='ignore')
	doc_urls = _urls(doc_text)
	index_path = src / 'INDEX.md'
	if doc_urls and not index_path.is_file():
		report.errors.append('topic cites URLs but sources/INDEX.md is missing')
		return report
	if not index_path.is_file():
		# No URLs to preserve; nothing further to check.
		return report

	index_text = index_path.read_text(encoding='utf-8', errors='ignore')
	recorded_path = src / 'recorded-urls.md'
	if not recorded_path.is_file():
		report.errors.append('sources/recorded-urls.md is missing')
		recorded_urls: set[str] = set()
	else:
		recorded_urls = set(_RECORDED_URL.findall(recorded_path.read_text(encoding='utf-8', errors='ignore')))

	indexed = {
		local: url for local, url in _INDEX_FILE_ROW.findall(index_text)
		if local not in ('—', '-', '')
	}
	index_urls = _urls(index_text)

	raw_dir = src / 'raw'
	md_dir = src / 'md'
	is_pfct = raw_dir.is_dir()
	if is_pfct:
		raw_names = {p.name for p in raw_dir.iterdir() if p.is_file()}
		indexed_names = {Path(local).name for local in indexed}
		# INDEX rows may reference either the legacy flat path or raw/<name>.
		on_disk = raw_names
		report.archived = len(indexed_names & raw_names) or len(indexed_names)
	else:
		on_disk = {
			p.name for p in src.iterdir()
			if p.is_file() and p.name not in _RESERVED
		}
		indexed_names = set(indexed)
		report.archived = len(indexed)
	report.unavailable = len(recorded_urls - set(indexed.values()))

	for url in sorted(doc_urls - recorded_urls):
		report.errors.append(f'cited URL not preserved in recorded-urls.md: {url}')
	for url in sorted(recorded_urls - index_urls):
		report.errors.append(f'URL neither archived nor marked unavailable in INDEX.md: {url}')
	for local in sorted(indexed_names - on_disk):
		report.errors.append(f'INDEX.md lists a file that does not exist: {local}')
	for name in sorted(on_disk - indexed_names):
		report.errors.append(f'archived file not listed in INDEX.md: {name}')
	for url in sorted(index_urls - recorded_urls):
		report.warnings.append(f'INDEX.md cites a URL absent from recorded-urls.md: {url}')

	if is_pfct:
		# Every raw capture needs its markdown conversion (PFCT form).
		md_names = {p.name for p in md_dir.iterdir() if p.is_file()} if md_dir.is_dir() else set()
		for name in sorted(raw_names):
			stem = Path(name).stem
			if f'{stem}.md' not in md_names:
				report.errors.append(f'raw file has no markdown conversion: {name}')
			extract = src / f'{stem}.md'
			if not extract.is_file():
				report.warnings.append(f'no extract for {name}')
			else:
				md_text = (md_dir / f'{stem}.md').read_text(encoding='utf-8', errors='ignore') if f'{stem}.md' in md_names else ''
				extract_text = extract.read_text(encoding='utf-8', errors='ignore')
				for quote in re.findall(r'^> (.+)$', extract_text, re.M):
					if quote.strip() and quote.strip() not in md_text:
						report.errors.append(f'extract quote not present in markdown for {name}')
						break

	manifest_path = src / 'MANIFEST.sha256'
	if manifest_path.is_file():
		manifest = {}
		for line in manifest_path.read_text(encoding='utf-8').splitlines():
			parts = line.split()
			if len(parts) == 2:
				manifest[parts[1]] = parts[0]
		for name, expected in manifest.items():
			path = src / name
			if not path.is_file() and is_pfct:
				path = src / 'raw' / Path(name).name
			if not path.is_file():
				report.errors.append(f'MANIFEST.sha256 lists a missing file: {name}')
			elif _sha256(path) != expected:
				report.errors.append(f'sha256 mismatch: {name}')
		manifest_names = {Path(name).name for name in manifest}
		for name in sorted(on_disk - manifest_names):
			report.warnings.append(f'archived file absent from MANIFEST.sha256: {name}')
	else:
		report.warnings.append('sources/MANIFEST.sha256 is missing (integrity unverifiable)')

	topic_dir = research_dir / slug
	if not (topic_dir / 'SYNTHESIS.md').is_file():
		report.warnings.append('SYNTHESIS.md is missing (audit trail without a knowledge product)')
	if not (topic_dir / 'findings.yaml').is_file() and not (research_dir / 'findings.yaml').is_file():
		report.warnings.append('findings.yaml is missing (claims are not traceable)')
	if not (src / 'sources.yaml').is_file():
		report.warnings.append('sources.yaml is missing (no machine-readable registry)')

	return report


def validate_all(research_dir: Path | str) -> list[TopicReport]:
	"""Validate every topic that has a sources/ folder or a sources index."""
	research_dir = Path(research_dir)
	slugs = sorted({
		p.parent.parent.name for p in research_dir.glob('*/sources/INDEX.md')
	})
	return [validate_topic(research_dir, slug) for slug in slugs]
