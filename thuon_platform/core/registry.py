# core/registry.py
"""Capability registry + category map.

Extracted from interfaces/web_app.py (migration step 1 of
docs/plans/architecture-for-growth.md): the hand-written registry is
data only — no Flask, no cap imports — so interfaces stay thin and
the manifest-in-module generator (step 2) can replace this dict
without touching call sites, which import CAPABILITY_REGISTRY and
_CATEGORY_MAP from here.
"""

from typing import Any

# Manifests in capability modules are the source of truth (architecture
# step 2); this empty base remains only so load_registry() has a merge
# target if a module fails to import (see _LOAD_ERRORS). The original
# hand-written registry that lived in web_app.py was deleted after the
# generated registry was proven equal to it (159/159 caps, 0 diffs).
_EXTRACTED_REGISTRY: dict[str, dict[str, Any]] = {}


# Derived from manifest `category` fields after load_registry() below
# (architecture principle 1: a new cap is one file edit). Caps with
# category other/general are omitted, preserving the previous
# CATEGORY_MAP.get(name, default) semantics exactly.
CATEGORY_MAP: dict[str, str] = {}




# --- Manifest-in-module generated registry (architecture step 2) ----------
# Each capability module declares CAPABILITIES; load_registry() merges
# those over the extracted hand registry above (fallback for any module
# that fails to import — failures recorded in _LOAD_ERRORS, never fatal).

_LOAD_ERRORS: list[str] = []


def load_generated_registry() -> dict[str, dict[str, Any]]:
	"""Scan capability modules for CAPABILITIES manifests."""
	import importlib
	import pkgutil
	from pathlib import Path as _Path

	out: dict[str, dict[str, Any]] = {}
	errors: list[str] = []
	module_names = {str(e.get('module') or '') for e in _EXTRACTED_REGISTRY.values()}
	root = _Path(__file__).resolve().parent.parent
	for pkg in ('capabilities', 'tools'):
		for info in pkgutil.iter_modules([str(root / pkg)]):
			module_names.add(f'{pkg}.{info.name}')
	for module_name in sorted(m for m in module_names if m):
		try:
			mod = importlib.import_module(module_name)
		except Exception as exc:  # noqa: BLE001 — one bad module must not kill startup
			errors.append(f'{module_name}: {type(exc).__name__}: {exc}')
			continue
		caps = getattr(mod, 'CAPABILITIES', None)
		if isinstance(caps, dict):
			for cap_name, cap_entry in caps.items():
				if cap_name in out:
					errors.append(f'duplicate capability {cap_name!r} in {module_name} (keeping first)')
					continue
				out[cap_name] = cap_entry
	_LOAD_ERRORS[:] = errors
	return out


def load_registry() -> dict[str, dict[str, Any]]:
	merged: dict[str, dict[str, Any]] = dict(_EXTRACTED_REGISTRY)
	merged.update(load_generated_registry())
	return merged


CAPABILITY_REGISTRY: dict[str, dict[str, Any]] = load_registry()

CATEGORY_MAP = {name: str(entry.get('category'))
				for name, entry in CAPABILITY_REGISTRY.items()
				if entry.get('category') not in (None, 'other', 'general')}
_CATEGORY_MAP = CATEGORY_MAP
