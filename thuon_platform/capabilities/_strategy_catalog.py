# capabilities/_strategy_catalog.py
"""Shared loader for the strategy framework catalog (data/strategy_frameworks.json).

The catalog is extracted from the strategy-execution-platform registry
(110 frameworks: identity, category, theory principles/limitations). Capabilities
validate the requested framework against it and ground their prompts in its
metadata instead of trusting the model to know the framework.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

_CATALOG_PATH = Path(__file__).resolve().parent.parent / 'data' / 'strategy_frameworks.json'


@lru_cache(maxsize=1)
def load_catalog() -> dict[str, dict]:
	"""Return {framework_id: entry} for every catalogued framework."""
	try:
		rows = json.loads(_CATALOG_PATH.read_text(encoding='utf-8'))
	except (OSError, json.JSONDecodeError):
		return {}
	return {row['id']: row for row in rows if isinstance(row, dict) and row.get('id')}


def resolve_framework(requested: str, default: str, warnings: list[str]) -> dict:
	"""Return the catalog entry for *requested*, falling back to *default*."""
	catalog = load_catalog()
	key = str(requested or '').strip().lower()
	entry = catalog.get(key)
	if entry is None:
		# Accept slugs and short names too.
		for row in catalog.values():
			if key and key in {str(row.get('slug', '')).lower(), str(row.get('short_name', '')).lower()}:
				entry = row
				break
	if entry is None:
		warnings.append(f'unknown framework {requested!r}; using {default!r}')
		entry = catalog.get(default, {})
	return entry


def framework_context(entry: dict, max_principles: int = 4) -> str:
	"""Prompt-ready grounding block from catalog metadata."""
	if not entry:
		return ''
	lines = [
		f"Framework: {entry.get('name', entry.get('id', ''))}",
		f"Category: {entry.get('category', '')}",
	]
	if entry.get('description'):
		lines.append(f"Purpose: {entry['description']}")
	if entry.get('originator'):
		year = f" ({entry['year']})" if entry.get('year') else ''
		lines.append(f"Originator: {entry['originator']}{year}")
	principles = entry.get('key_principles') or []
	if principles:
		lines.append('Key principles:')
		lines += [f'- {p}' for p in principles[:max_principles]]
	limitations = entry.get('limitations') or []
	if limitations:
		lines.append('Known limitations (do not repeat these errors):')
		lines += [f'- {p}' for p in limitations[:3]]
	return '\n'.join(lines)
