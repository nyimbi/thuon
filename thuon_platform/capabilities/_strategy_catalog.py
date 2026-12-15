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
	"""Return {framework_id: entry} for every catalogued framework.

	Accepts both the v1 bare-list format and the v2 object format
	({catalog_version, provenance, frameworks}) produced by
	scripts/extract_strategy_frameworks.ts."""
	try:
		data = json.loads(_CATALOG_PATH.read_text(encoding='utf-8'))
	except (OSError, json.JSONDecodeError):
		return {}
	rows = data.get('frameworks') if isinstance(data, dict) else data
	if not isinstance(rows, list):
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


# ── application layer (v2 catalog; used by the strategy engine) ──────────────

def framework_steps(entry: dict) -> list[str]:
	"""Ordered step-by-step process for *entry* (may be empty on older rows)."""
	return [str(s) for s in (entry.get('steps') or [])]


def framework_requirements(entry: dict) -> list[str]:
	"""Data the framework needs as inputs before it can run."""
	return [str(s) for s in (entry.get('data_requirements') or [])]


def framework_questions(entry: dict) -> list[str]:
	"""Key questions the framework application must answer."""
	return [str(s) for s in (entry.get('key_questions') or [])]


def when_to_recommend(entry: dict) -> dict:
	"""Recommender signals: situations that call for this framework plus
	the trigger questions that detect them."""
	return {
		'when': [str(s) for s in (entry.get('when_to_recommend') or [])],
		'questions': [str(s) for s in (entry.get('questions_trigger') or [])],
	}


def application_context(entry: dict, max_items: int = 6) -> str:
	"""Prompt block carrying the application layer: required inputs,
	steps to walk, questions to answer, success criteria and known
	mistakes. Empty string when the entry has no application data."""
	if not entry:
		return ''
	sections: list[tuple[str, list]] = [
		('Required inputs (collect these; mark missing ones, never invent)',
		 entry.get('data_requirements') or []),
		('Steps to walk in order', entry.get('steps') or []),
		('Key questions to answer', entry.get('key_questions') or []),
		('Success criteria (check the result against these)',
		 entry.get('success_criteria') or []),
		('Common mistakes to avoid', entry.get('common_mistakes') or []),
	]
	lines: list[str] = []
	for title, items in sections:
		if items:
			lines.append(f'{title}:')
			lines += [f'- {p}' for p in items[:max_items]]
	return '\n'.join(lines)
