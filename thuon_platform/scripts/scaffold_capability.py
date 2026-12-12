#!/usr/bin/env python3
"""Scaffold a new Thuon capability file plus registration snippets.

Usage:
    uv run python scripts/scaffold_capability.py lead_scorer "Score inbound leads" [--method score]

Writes capabilities/<name>.py (tabs, capability_support patterns) and prints
the exact snippets to add to web_app.py, thuon.py and the catalog.
See docs/creating-capabilities.md for the full guide.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


def pascal(snake: str) -> str:
	return ''.join(part.capitalize() for part in snake.split('_') if part)


def template(name: str, description: str, method: str) -> str:
	cls = pascal(name)
	lines = [
		f'# capabilities/{name}.py',
		'"""',
		description,
		'',
		'Pattern: validate inputs with capability_support, one structured_call,',
		'honest degraded labelling (structured_call never raises on bad JSON —',
		'it returns status="degraded" with raw_response preserved).',
		'"""',
		'',
		'from core.ai_engine import AIModel',
		'from core.capability_support import require_text, structured_call',
		'',
		'',
		f'class {cls}:',
		'\tdef __init__(self, ai_engine: AIModel):',
		'\t\tself.ai_engine = ai_engine',
		'',
		f'\tdef {method}(self, topic: str) -> dict:',
		'\t\trequire_text(topic=topic)',
		'\t\tprompt = (',
		"\t\t\tf'Analyse this topic: {topic.strip()[:2000]}\\n\\n'",
		'\t\t\t\'Return JSON with keys: summary (string), points (list of strings).\'',
		'\t\t)',
		'\t\tresult = structured_call(',
		'\t\t\tself.ai_engine, prompt,',
		"\t\t\trequired_keys=['summary'],",
		"\t\t\toptional_keys=['points'],",
		'\t\t)',
		'\t\tout: dict = {',
		"\t\t\t'topic': topic.strip()[:300],",
		"\t\t\t'summary': str(result.get('summary') or ''),",
		"\t\t\t'points': result.get('points') if isinstance(result.get('points'), list) else [],",
		"\t\t\t'status': 'success' if result.get('status') == 'success' else 'degraded',",
		"\t\t\t'warnings': list(result.get('warnings') or []),",
		'\t\t}',
		"\t\tif out['status'] == 'degraded':",
		"\t\t\tout['raw_response'] = result.get('raw_response', '')",
		'\t\treturn out',
		'',
	]
	return '\n'.join(lines)


def snippets(name: str, description: str, method: str) -> str:
	cls = pascal(name)
	return f'''
--- Registration snippets for {name!r} ---

1) thuon_platform/interfaces/web_app.py — add to CAPABILITY_REGISTRY
   (and an entry in _CATEGORY_MAP, e.g. 'research'):

\t'{name}': {{
\t\t'description': {description!r},
\t\t'method': '{method}',
\t\t'params': [
\t\t\t{{'name': 'topic', 'type': 'str', 'required': True, 'description': 'Topic to analyse'}},
\t\t],
\t\t'deps': ['ai_engine'],
\t\t'module': 'capabilities.{name}',
\t\t'class': '{cls}',
\t}},

2) thuon_platform/thuon.py — add to _REGISTRY:

\t'{name}': {{
\t\t'module': 'capabilities.{name}',
\t\t'class': '{cls}',
\t\t'deps': ['ai_engine'],
\t\t'method': '{method}',
\t\t'description': {description!r},
\t\t'keywords': ['{name.replace('_', ' ')}'],
\t\t'example': 't.{name}(topic="...")',
\t}},

3) docs/CAPABILITY_CATALOG.md — add a full entry (### `{name}`) and bump
   the counts in the header, category table, and README.md
   (tests/ci/test_catalog_coverage.py enforces all three).

4) tests/ci/test_{name}.py — fake AI returning JSON, assert behaviour
   (see tests/ci/test_lead_discovery.py for the pattern), then restart
   Thuon: the capability appears in the sidebar, catalog, chat
   tool-calling, MCP tools and the workflow builder.
'''


def main(argv: list[str] | None = None) -> int:
	parser = argparse.ArgumentParser(description='Scaffold a new Thuon capability')
	parser.add_argument('name', help='snake_case capability name, e.g. lead_scorer')
	parser.add_argument('description', help='One-line description')
	parser.add_argument('--method', default='run', help='Entry method name (default: run)')
	parser.add_argument('--out-dir', default='', help='Override capabilities/ output directory')
	args = parser.parse_args(argv)

	if not re.fullmatch(r'[a-z][a-z0-9_]*', args.name):
		parser.error('name must be snake_case starting with a letter')
	if not re.fullmatch(r'[a-z][a-z0-9_]*', args.method):
		parser.error('method must be snake_case')

	root = Path(__file__).resolve().parents[1]
	out_dir = Path(args.out_dir) if args.out_dir else root / 'capabilities'
	out_dir.mkdir(parents=True, exist_ok=True)
	target = out_dir / f'{args.name}.py'
	if target.exists():
		print(f'error: {target} already exists', file=sys.stderr)
		return 1
	target.write_text(template(args.name, args.description, args.method), encoding='utf-8')
	print(f'wrote {target}')
	print(snippets(args.name, args.description, args.method))
	return 0


if __name__ == '__main__':
	raise SystemExit(main())
