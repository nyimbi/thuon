# tests/ci/test_catalog_coverage.py
"""The capability catalog must stay in sync with CAPABILITY_REGISTRY."""

import re
from pathlib import Path

from interfaces.web_app import CAPABILITY_REGISTRY, _CATEGORY_MAP

ROOT = Path(__file__).resolve().parents[2]
CATALOG = ROOT / 'docs' / 'CAPABILITY_CATALOG.md'
README = ROOT / 'README.md'


def _catalog_text() -> str:
	return CATALOG.read_text(encoding='utf-8')


def _documented() -> set[str]:
	return set(re.findall(r'^### `([^`]+)`\s*$', _catalog_text(), re.M))


def test_every_registered_capability_is_documented():
	assert set(CAPABILITY_REGISTRY) - _documented() == set()


def test_catalog_has_no_stale_capabilities():
	assert _documented() - set(CAPABILITY_REGISTRY) == set()


def test_catalog_header_count_matches_registry():
	match = re.search(r'^(\d+) capabilities across', _catalog_text(), re.M)
	assert match is not None
	assert int(match.group(1)) == len(CAPABILITY_REGISTRY)


def test_readme_capability_count_matches_registry():
	readme = README.read_text(encoding='utf-8')
	diagram = re.search(r'Capability Layer\s+\((\d+) capabilities\)', readme)
	intro = re.search(r'chains (\d+) atomic capabilities', readme)
	assert diagram is not None and intro is not None
	assert int(diagram.group(1)) == len(CAPABILITY_REGISTRY)
	assert int(intro.group(1)) == len(CAPABILITY_REGISTRY)


def test_catalog_category_table_covers_all_business_categories():
	filters = set(re.findall(
		r'^\| \[[^\]]+\]\([^)]*\) \| `([^`]+)` \|',
		_catalog_text(),
		re.M,
	))
	expected = {_CATEGORY_MAP.get(k, 'general') for k in CAPABILITY_REGISTRY} - {'general'}
	assert filters == expected
