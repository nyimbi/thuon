# core/long_form_engine_parts.py
"""Long-form engine stages extracted from
capabilities/long_form_document_engine.py (800-line cap rule).

Functions take the engine instance as `eng` and call back into its
retained helpers (_llm_text/_llm_json/_extract_json_span/_clean_response)
so behaviour is unchanged; the cap keeps thin delegating methods.
Static helpers keep their no-receiver shape.
"""

from __future__ import annotations

import re
from collections import defaultdict

from core.long_form_models import (
	DocumentPlan,
	ExhibitSpec,
	GeneratedSection,
	RefRegistry,
	SectionSpec,
)


# Mirrors the cap module constants (kept in sync).
_SELF_CONSISTENCY_N    = 3
_ROLLING_SUMMARY_LIMIT = 3
_MAX_CONTEXT_CHARS     = 4_000
_SUMMARY_MAX_CHARS     = 500
_DEFAULT_WORD_TARGET   = 50_000
_WORD_COUNT_MIN_RATIO  = 0.50     # retry if actual < 50% of target
_MAX_EXPAND_RETRIES    = 2
_INDEX_TERMS_TARGET    = 40
from core.bundle import writable_data_dir as _wdd
_OUTPUT_DIR            = _wdd() / 'long_documents'

_DOCUMENT_TYPE_GUIDES: dict[str, str] = {
	'report': (
		'Structure: Executive Summary → Introduction → Background → '
		'Analysis (3–5 major sections) → Findings → Recommendations → '
		'Conclusion → Appendices → Index. '
		'Data-driven. Each section has specific findings, not generic commentary.'
	),
	'whitepaper': (
		'Structure: Abstract → Problem Statement → Current State → '
		'Proposed Framework → Implementation → Case Studies → Conclusion → References. '
		'Thought-leadership tone. Position paper, not a description.'
	),
	'proposal': (
		'Structure: Executive Summary → Understanding of Requirements → '
		'Technical Approach → Management Plan → Team Qualifications → '
		'Past Performance → Pricing Rationale → Risk Management → Conclusion. '
		'Compliance-oriented. Address all requirements explicitly.'
	),
	'strategy': (
		'Structure: Situation Assessment → Market/Competitive Analysis → '
		'Strategic Options (≥3) → Recommended Strategy → Implementation Roadmap → '
		'Financial Model → Risk Analysis → Governance & KPIs → Conclusion. '
		'BCG/McKinsey style. Each option needs pros/cons and selection rationale.'
	),
}

_MERMAID_KEYWORD_MAP = {
	'flow':        'flowchart LR',
	'process':     'flowchart TD',
	'timeline':    'gantt',
	'roadmap':     'gantt',
	'gantt':       'gantt',
	'2x2':         'quadrantChart',
	'matrix':      'quadrantChart',
	'quadrant':    'quadrantChart',
	'sequence':    'sequenceDiagram',
	'interaction': 'sequenceDiagram',
	'pie':         'pie',
	'share':       'pie',
	'breakdown':   'pie',
	'bar':         'xychart-beta',
	'revenue':     'xychart-beta',
	'trend':       'xychart-beta',
	'class':       'classDiagram',
	'entity':      'erDiagram',
	'state':       'stateDiagram-v2',
}


def _minimal_plan(eng, topic: str, doc_type: str, audience: str, words: int) -> DocumentPlan:
	n_body = max(4, words // 3_000)
	sections = [
		SectionSpec(id='executive_summary', title='Executive Summary',
		            level=1, word_target=1_000, is_key=True),
		SectionSpec(id='introduction', title='Introduction and Background',
		            level=1, word_target=800),
	]
	for i in range(1, n_body + 1):
		sections.append(SectionSpec(
			id=f'chapter_{i}', title=f'Chapter {i}: Analysis',
			level=1, word_target=words // n_body,
		))
	sections.append(SectionSpec(
		id='conclusions', title='Conclusions and Recommendations',
		level=1, word_target=1_000, is_key=True,
	))
	return DocumentPlan(
		title=topic, document_type=doc_type, target_audience=audience,
		sections=sections, total_word_target=words,
	)

# ── Stage 2: Topological Sort ──────────────────────────────────────────────

def _sort_by_dependencies(
	eng, sections: list[SectionSpec]
) -> tuple[list[SectionSpec], list[str]]:
	"""
	Kahn's algorithm over section dependencies.
	Returns (generation_order, issues).
	Cycle members are appended at end with a warning; plan order otherwise preserved.
	Document order (plan.sections) is NOT modified by this method.
	"""
	id_to_sec   = {s.id: s for s in sections}
	in_degree:  dict[str, int] = {s.id: 0 for s in sections}
	dependents: dict[str, list[str]] = defaultdict(list)

	for sec in sections:
		for dep in sec.dependencies:
			if dep in id_to_sec:
				in_degree[sec.id] += 1
				dependents[dep].append(sec.id)

	queue  = [s.id for s in sections if in_degree[s.id] == 0]
	result: list[SectionSpec] = []
	while queue:
		sid = queue.pop(0)
		result.append(id_to_sec[sid])
		for nxt in dependents[sid]:
			in_degree[nxt] -= 1
			if in_degree[nxt] == 0:
				queue.append(nxt)

	topo_issues: list[str] = []
	seen   = {s.id for s in result}
	cyclic = [sec for sec in sections if sec.id not in seen]
	if cyclic:
		ids = [s.id for s in cyclic]
		topo_issues.append(f'Dependency cycle detected in sections {ids} — appended in declaration order')
		result.extend(cyclic)

	return result, topo_issues

# ── Stage 5: Exhibit Generation ───────────────────────────────────────────

def _generate_exhibit(eng, exhibit: ExhibitSpec, section_title: str, doc_topic: str = '') -> str:
	if exhibit.type == 'table':
		return eng._generate_table_exhibit(exhibit, section_title, doc_topic)
	if exhibit.type in ('mermaid', 'chart'):
		return eng._generate_mermaid_exhibit(exhibit, section_title, doc_topic)
	return ''

def _generate_table_exhibit(eng, exhibit: ExhibitSpec, section_title: str, doc_topic: str = '') -> str:
	"""Two-step: LLM → structured JSON → validated + pipe-escaped GFM table."""
	domain = doc_topic or section_title
	prompt = f"""/no_think
Generate data for the following table. ALL rows MUST be about: {domain}

Exhibit title: {exhibit.title}
Section: {section_title}
Description: {exhibit.description}

CRITICAL: Every row must contain data specifically about "{domain}".
Do NOT include data about unrelated industries (e.g. consumer electronics, automotive, energy, smart home).

Return ONLY valid JSON matching this exact structure:
{{
  "headers": ["[column relevant to {domain}]", "[metric 1]", "[metric 2]"],
  "rows": [
    ["[{domain} segment or item]", "[value]", "[value]"],
    ["[{domain} segment or item]", "[value]", "[value]"],
    ["[{domain} segment or item]", "[value]", "[value]"],
    ["[{domain} segment or item]", "[value]", "[value]"],
    ["[{domain} segment or item]", "[value]", "[value]"]
  ],
  "source": "[Source relevant to {domain} (Year)]"
}}

Rules:
- 5–8 data rows with realistic, specific values
- Consistent financial units (all $M or all $B, not mixed)
- Replace the bracketed placeholders with real data about "{domain}" """

	data = eng._llm_json(prompt, {})
	if not data or 'headers' not in data or not isinstance(data.get('rows'), list):
		return ''
	return eng._render_gfm_table(data)

def _escape_cell(s: object) -> str:
	return str(s).replace('|', '\\|').replace('\n', ' ')

def _render_gfm_table(eng, data: dict) -> str:
	headers = data.get('headers', [])
	rows    = data.get('rows', [])
	source  = data.get('source', '')
	if not headers or not isinstance(rows, list):
		return ''
	n_cols = len(headers)
	ec     = eng._escape_cell
	lines: list[str] = []
	lines.append('| ' + ' | '.join(ec(h) for h in headers) + ' |')
	lines.append('|' + '|'.join(' :--- ' for _ in headers) + '|')
	for row in rows:
		if not isinstance(row, (list, tuple)):
			continue
		padded = list(row) + [''] * n_cols
		lines.append('| ' + ' | '.join(ec(c) for c in padded[:n_cols]) + ' |')
	if source:
		lines.append(f'\n*Source: {ec(source)}*')
	return '\n'.join(lines)

def _generate_mermaid_exhibit(eng, exhibit: ExhibitSpec, section_title: str, doc_topic: str = '') -> str:
	"""Focused Mermaid generation. Extracts code from fences if model added them."""
	desc_lower = exhibit.description.lower()
	chart_type = next(
		(v for k, v in _MERMAID_KEYWORD_MAP.items() if k in desc_lower),
		'flowchart LR',
	)
	type_guidance = {
		'flowchart LR':    'Declare all nodes before edges. Use clear labels.',
		'flowchart TD':    'Top-down. Declare all nodes before edges.',
		'gantt':           'Use dateFormat YYYY-MM. Organise by phase sections.',
		'quadrantChart':   'Set both axis labels. Place 5–8 items.',
		'sequenceDiagram': '3–5 actors, clear message labels.',
		'pie':             'title line first. 6–8 slices max.',
		'xychart-beta':    'title + axis labels. bar or line marks.',
		'classDiagram':    'Show relationships + key attributes.',
		'erDiagram':       'Correct cardinality notation.',
		'stateDiagram-v2': 'States and labelled transitions.',
	}.get(chart_type, '')

	topic_line = f'Document topic: {doc_topic}\n' if doc_topic else ''
	prompt = f"""/no_think
Generate a Mermaid diagram specific to the document topic.

{topic_line}Section: {section_title}
Exhibit: {exhibit.title}
Description: {exhibit.description}
Chart type: {chart_type}
{type_guidance}

Return ONLY the raw Mermaid diagram syntax.
Do NOT include markdown fences, prose, or explanation."""

	code = eng._llm_text(prompt).strip()
	# Extract content between fences if model added them despite the instruction
	fence_m = re.search(r'```(?:mermaid)?\s*\n(.*?)```', code, re.DOTALL)
	if fence_m:
		code = fence_m.group(1).strip()
	else:
		code = re.sub(r'^```(?:mermaid)?\s*\n?', '', code, flags=re.MULTILINE)
		code = re.sub(r'\n?```\s*$', '', code, flags=re.MULTILINE).strip()
	return f'```mermaid\n{code}\n```' if code else ''

# ── Stage 6: Section Generation ───────────────────────────────────────────

def _enforce_word_count(eng, raw: str, spec: SectionSpec, original_prompt: str) -> str:
	"""
	Retry expansion if output < 50% of word target.
	Keeps the best (longest) candidate — never regresses to a shorter draft.
	original_prompt is prepended to the expansion for entity-state / registry continuity.
	"""
	best = raw
	for _ in range(_MAX_EXPAND_RETRIES):
		wc = len(best.split())
		if wc >= spec.word_target * _WORD_COUNT_MIN_RATIO:
			break
		expansion = (
			f'{original_prompt}\n\n'
			f'The previous attempt was only {wc} words (target: {spec.word_target}).\n'
			f'EXPAND significantly — add examples, case studies, data, analysis, implications.\n'
			f'Previous draft:\n{best}\n\n'
			f'Write the complete expanded section ({spec.word_target} words):'
		)
		candidate = eng._llm_text(expansion)
		if len(candidate.split()) > len(best.split()):
			best = candidate
	return best

# ── Stage 7: Executive Summary Refinement ─────────────────────────────────

def _refine_executive_summary(
	eng,
	exec_sec:     GeneratedSection,
	doc_generated: list[GeneratedSection],
	plan:          DocumentPlan,
	registry:      RefRegistry,
) -> GeneratedSection:
	other_summaries = '\n'.join(
		f'- {gs.summary}' for gs in doc_generated
		if gs.spec.id != exec_sec.spec.id
	)
	spec         = exec_sec.spec
	heading_mark = '#' * spec.level

	prompt = f"""/no_think
Rewrite the executive summary for "{plan.title}" — the full document is now written.

Section findings:
{other_summaries}

Current draft (IMPROVE upon this):
{exec_sec.content[:2_000]}

Requirements:
1. First sentence = governing conclusion (Pyramid Principle)
2. 2–3 sentences per major section's key finding
3. 3–5 clear, actionable recommendations
4. End with critical path / next step
5. Target: {spec.word_target} words

Write directly (heading added separately):"""

	candidates = [eng._llm_text(prompt) for _ in range(_SELF_CONSISTENCY_N)]
	best_raw   = max(candidates, key=lambda t: len(t.split()))
	best_raw   = eng._enforce_word_count(best_raw, spec, prompt)
	best_raw   = re.sub(r'^#{1,6}\s+[^\n]*\n?', '', best_raw.strip(), count=1).strip()
	best_raw   = re.sub(r'^Section\s+\d[\d\.]*\s*\n?', '', best_raw, flags=re.IGNORECASE, count=1).strip()

	# Re-attach any exhibits from the original exec summary section
	exhibit_blocks: list[str] = []
	for ex in spec.exhibits:
		label   = registry.exhibits.get(ex.id, ex.id)
		pattern = re.escape(f'**{label}: {ex.title}**')
		orig_m  = re.search(pattern + r'(.*?)(?=\n\n\*\*|\Z)', exec_sec.content, re.DOTALL)
		if orig_m:
			exhibit_blocks.append(f'\n\n**{label}: {ex.title}**{orig_m.group(1)}')

	full_raw = f'{heading_mark} {spec.title}\n\n{best_raw.strip()}{"".join(exhibit_blocks)}'
	resolved = registry.resolve(full_raw)

	return GeneratedSection(
		spec       = spec,
		content    = resolved,
		raw        = full_raw,
		word_count = len(resolved.split()),
		summary    = eng._summarize_section(spec.title, resolved),
		issues     = registry.audit(full_raw),
	)

# ── Stage 8: Contradiction Sweep ──────────────────────────────────────────

def _contradiction_sweep(eng, generated: list[GeneratedSection], plan: DocumentPlan) -> list[str]:
	sample = '\n\n'.join(
		f'[{gs.spec.title}]: {gs.summary}' for gs in generated
	)
	result = eng._llm_json(
		f"""/no_think
Review these section summaries for contradictions in "{plan.title}".

{sample[:3_000]}

Identify ONLY concrete contradictions — where section A states X and section B states not-X.

Return JSON: {{"contradictions": [{{"section_a":"...", "section_b":"...", "issue":"..."}}]}}
Return {{"contradictions": []}} if none found.""",
		{'contradictions': []},
	)
	return [
		f'Contradiction: [{c.get("section_a","?")}] vs [{c.get("section_b","?")}] — {c["issue"]}'
		for c in result.get('contradictions', [])
		if isinstance(c, dict) and c.get('issue')
	]

# ── Stage 9: Back-Matter Index ─────────────────────────────────────────────

def _generate_back_index(eng, generated: list[GeneratedSection], registry: RefRegistry) -> str:
	# Build listing in document order (generated is already in doc order)
	section_listing = '\n'.join(
		f'  Section {registry.sections.get(gs.spec.id, "?")}: {gs.spec.title}'
		for gs in generated
	)
	result = eng._llm_json(
		f"""/no_think
Extract an alphabetical back-matter index for this document.

Sections:
{section_listing}

Find the {_INDEX_TERMS_TARGET} most important terms (proper nouns, frameworks, technical concepts).
Only include terms appearing in ≥2 sections.

Return JSON: {{"entries": [{{"term": "...", "sections": ["1", "2.3"], "see_also": ["..."]}}]}}""",
		{'entries': []},
	)
	entries = result.get('entries', [])
	if not entries:
		return ''
	lines = ['## Index\n']
	for e in sorted(entries, key=lambda x: x.get('term', '').lower()):
		if not isinstance(e, dict) or not e.get('term'):
			continue
		sections = ', '.join(str(s) for s in e.get('sections', []))
		see_also = e.get('see_also', [])
		line     = f'**{e["term"]}** — {sections}'
		if see_also:
			line += f' *(see also: {", ".join(see_also)})*'
		lines.append(line)
	return '\n'.join(lines)

# ── Entity State ───────────────────────────────────────────────────────────

def _init_entity_state(eng, topic: str, plan: DocumentPlan) -> dict:
	return {
		'topic':          topic,
		'document_title': plan.title,
		'defined_terms':  {},
		'key_statistics': [],
	}

def _update_entity_state(eng, state: dict, content: str) -> None:
	# Require currency prefix for bare M/B/T to avoid false positives (4th, 5th, 3M, 1B)
	stats = re.findall(
		r'(?:[\$£€]\s?)?\d+(?:\.\d+)?\s*(?:percent\b|million\b|billion\b|trillion\b|bn\b|mn\b)'
		r'|(?:[\$£€]\s?)\d+(?:\.\d+)?\s*[MBT](?!\w)'
		r'|\d+(?:\.\d+)?\s*%',
		content,
	)
	combined = list(dict.fromkeys(state['key_statistics'] + stats))
	state['key_statistics'] = combined[-25:]
	# Exclude newlines in bold term capture to prevent multi-line garbage
	for t in re.findall(r'\*\*([A-Z][^*\n]{3,60})\*\*', content):
		if t not in state['defined_terms']:
			state['defined_terms'][t] = ''

def _build_entity_block(eng, entity_state: dict) -> str:
	parts: list[str] = []
	if entity_state['key_statistics']:
		parts.append(
			'ESTABLISHED STATISTICS (do NOT contradict): '
			+ '; '.join(entity_state['key_statistics'][-12:])
		)
	if entity_state['defined_terms']:
		terms = list(entity_state['defined_terms'].keys())[:10]
		parts.append(f'DEFINED TERMS (use consistently): {", ".join(terms)}')
	return '\n'.join(parts)

# ── Rolling Context ────────────────────────────────────────────────────────

def _build_rolling_context(
	eng, summaries: list[str], generated: list[GeneratedSection]
) -> str:
	parts: list[str] = []
	recent = summaries[-_ROLLING_SUMMARY_LIMIT:]
	if recent:
		parts.append('PRIOR SECTIONS (maintain consistency):')
		offset = max(0, len(summaries) - _ROLLING_SUMMARY_LIMIT)
		for i, s in enumerate(recent):
			parts.append(f'  {offset + i + 1}. {s}')
	# Add last section's opening prose for smooth transition.
	# The last summary is already in `recent` — include the raw excerpt separately
	# for prose-level continuity, not as a duplicate summary.
	if generated and summaries:
		parts.append(f'\nLAST SECTION EXCERPT (for prose transition):\n{generated[-1].content[:800]}')
	text = '\n'.join(parts)
	if len(text) > _MAX_CONTEXT_CHARS:
		text = text[:_MAX_CONTEXT_CHARS]
		last_nl = text.rfind('\n')
		if last_nl > _MAX_CONTEXT_CHARS // 2:
			text = text[:last_nl]
	return text

# ── RAG Integration ────────────────────────────────────────────────────────

def _retrieve_section_evidence(eng, spec: SectionSpec) -> str:
	if not eng.search_engine:
		return ''
	results: list[dict] = []
	for q in ([spec.title] + spec.key_points[:2])[:2]:
		try:
			r = eng.search_engine.search(q, max_results=3)
			if isinstance(r, list):
				results.extend(r)
		except Exception:
			pass
	return eng._format_evidence(results[:6])

def _format_evidence(eng, results: list[dict]) -> str:
	lines: list[str] = []
	for r in results:
		title   = r.get('title', 'Source')
		url     = r.get('href', r.get('url', ''))
		snippet = (r.get('body') or r.get('snippet') or '')[:350]
		lines.append(f'[{title}]({url})\n{snippet}')
	return '\n\n'.join(lines)

# ── Section Summary ────────────────────────────────────────────────────────

def _summarize_section(eng, title: str, content: str) -> str:
	lines = [
		l.strip() for l in content.splitlines()
		if l.strip()
		and not l.startswith('#')
		and not l.startswith('|')
		and not l.startswith('*Source:')
		and not l.startswith('```')
	]
	if lines:
		text = ' '.join(lines[:3])[:_SUMMARY_MAX_CHARS]
		return f'{title}: {text}'
	return title

# ── Assembly ───────────────────────────────────────────────────────────────

