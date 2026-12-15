# tests/ci/test_architecture_fitness.py
"""Architecture fitness functions (docs/plans/architecture-for-growth.md).

These gates keep the migration from step 2/3/4 regressing:
manifest-in-module registry, layering (no interfaces imports below the
web layer), public-only CompanyProfile access, signature==manifest,
and every capability named in tests (with an explicit grandfather list
for pre-existing debt that can only shrink).
"""

import inspect
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLAT = ROOT / 'thuon_platform'

# Caps that pre-date the fitness gate and are not yet named in any test.
# The gate asserts this set EXACTLY matches the untested set: remove an
# entry here when you add the test, never add without a reason.
KNOWN_UNTESTED = {
	'code_node', 'cybersecurity_guardian', 'fx_rates_tool', 'http_request',
	'human_approval', 'knowledge_reviewer', 'legal_compliance_officer',
	'loop_items', 'merge_items', 'news_radar', 'poll_source',
	'sec_edgar_tool', 'subscription_radar', 'wait_node', 'wearable_events',
}


def _registry():
	import sys

	if str(PLAT) not in sys.path:
		sys.path.insert(0, str(PLAT))
	from core.registry import CAPABILITY_REGISTRY, _LOAD_ERRORS

	assert not _LOAD_ERRORS, f'capability modules failed to import: {_LOAD_ERRORS}'
	return CAPABILITY_REGISTRY


def test_registry_loads_every_manifested_cap():
	registry = _registry()
	assert len(registry) >= 159
	for name, entry in registry.items():
		assert entry.get('module') and entry.get('class') and entry.get('method'), name


def test_manifest_matches_default_method_signature():
	import importlib

	for name, entry in sorted(_registry().items()):
		mod = importlib.import_module(entry['module'])
		cls = getattr(mod, entry['class'])
		meth = getattr(cls, entry['method'], None)
		assert meth is not None, f'{name}: missing method {entry["method"]}'
		params = inspect.signature(meth).parameters
		sig = [p for p in params if p != 'self'
			   and params[p].kind not in (inspect.Parameter.VAR_KEYWORD,
										  inspect.Parameter.VAR_POSITIONAL)]
		# Order may differ (manifest order drives the UI form; e.g.
		# capability_builder puts capability_name first) — names and
		# required flags must match the signature exactly.
		declared = entry.get('params') or []
		assert {p['name'] for p in declared} == set(sig), \
			f'{name}: signature {sig} != manifest {[p["name"] for p in declared]}'
		for p in declared:
			# Signature-required (no default) must be declared required.
			# Declared-required with a default is the house convention for
			# ''-defaulted params enforced via require_text in the body.
			sig_required = params[p['name']].default is inspect.Parameter.empty
			assert not sig_required or bool(p.get('required')), \
				f'{name}.{p["name"]}: signature-required param not declared required'


def test_manifests_declare_category_and_builder():
	registry = _registry()
	for name, entry in sorted(registry.items()):
		assert isinstance(entry.get('category'), str) and entry['category'], \
			f'{name}: manifest missing category'
		assert isinstance(entry.get('builder'), bool), \
			f'{name}: manifest missing builder flag'
	# CATEGORY_MAP is derived from those fields (principle 1: hand lists deleted)
	from core.registry import CATEGORY_MAP

	expected = {n: str(e['category']) for n, e in registry.items()
				if e.get('category') not in (None, 'other', 'general')}
	assert CATEGORY_MAP == expected


def test_every_manifest_declares_effects():
	for name, entry in sorted(_registry().items()):
		assert entry.get('effects') in ('read', 'write', 'irreversible'), \
			f'{name}: effects must be read|write|irreversible, got {entry.get("effects")!r}'
		for m, eff in (entry.get('method_effects') or {}).items():
			assert eff in ('read', 'write', 'irreversible'), f'{name}.{m}: bad method effect {eff!r}'


# Caps grandfathered over the 800-line rule (engine extraction debt).
# The set must match reality exactly: split a file's engine into core/
# and delete its entry here; never add without a linked extraction plan.
SIZE_GRANDFATHER = {'notebook.py', 'long_form_document_engine.py',
					'consulting_research_engine.py'}
SIZE_LIMIT = 800


def test_capability_file_sizes_within_limit_or_grandfathered():
	violators = set()
	for f in sorted((PLAT / 'capabilities').glob('*.py')):
		lines = len(f.read_text(encoding='utf-8', errors='replace').splitlines())
		if lines > SIZE_LIMIT:
			violators.add(f.name)
	assert violators == SIZE_GRANDFATHER, (
		f'oversized cap files changed: new={sorted(violators - SIZE_GRANDFATHER)} '
		f'now-compliant (remove from SIZE_GRANDFATHER)={sorted(SIZE_GRANDFATHER - violators)}')


def test_no_interfaces_imports_below_web_layer():
	pattern = re.compile(r'^\s*(from|import)\s+interfaces\.', re.M)
	offenders = []
	for base in (PLAT / 'capabilities', PLAT / 'tools', PLAT / 'core'):
		for f in sorted(base.glob('*.py')):
			if pattern.search(f.read_text(encoding='utf-8', errors='replace')):
				offenders.append(str(f.relative_to(ROOT)))
	assert offenders == [], f'layering violation (interfaces import): {offenders}'


def test_no_private_company_profile_access():
	# ._kb / profile._dir etc. outside the owner module. Own-attribute
	# access (self._kb inside company_profile.py) is exempt by path.
	pattern = re.compile(r'\._kb\.|profile\._dir\b|_profile\(\)\._|get_company_profile\(\)\._|profile\._lock\b')
	offenders = []
	for base in (PLAT / 'capabilities', PLAT / 'interfaces', PLAT / 'tools'):
		for f in sorted(base.rglob('*.py')):
			if 'company_profile.py' in f.name:
				continue
			for i, line in enumerate(f.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
				if pattern.search(line):
					offenders.append(f'{f.relative_to(ROOT)}:{i}: {line.strip()[:100]}')
	assert offenders == [], f'private CompanyProfile access: {offenders}'


def test_every_cap_named_in_tests():
	registry = _registry()
	test_text = ''
	for f in list((ROOT / 'tests' / 'ci').glob('*.py')) + list((PLAT / 'tests' / 'ci').glob('*.py')):
		test_text += f.read_text(encoding='utf-8', errors='replace')
	# this file itself names the grandfathered caps; exclude it
	self_text = Path(__file__).read_text(encoding='utf-8')
	test_text = test_text.replace(self_text, '')
	untested = {name for name in registry if name not in test_text}
	assert untested == KNOWN_UNTESTED, (
		f'untested caps changed: new={sorted(untested - KNOWN_UNTESTED)} '
		f'now-tested (remove from KNOWN_UNTESTED)={sorted(KNOWN_UNTESTED - untested)}')
