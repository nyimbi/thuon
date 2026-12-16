# capabilities/long_form_document_engine.py
"""
Long-form document engine (v2) — generates 50,000–200,000-word (100–400+ page)
documents of consulting-grade quality from Ollama models.

Research basis (docs/research/long-document-generation.md):
  RaPID (ACL 2025), DOME (NAACL 2025), LongWriter (ICLR 2025),
  ChatProtect (arXiv:2305.15852), RAPTOR (ICLR 2024), ConvergeWriter (2025).

Full pipeline:
  Plan (/think) → topological generation order (doc order preserved separately) →
  pre-number exhibits (tree-based, parent_id-aware) →
  pre-generate all exhibits (dedicated calls: JSON→GFM table, focused Mermaid) →
  serial section generation in topo order (rolling context + entity state + optional RAG) →
  word-count enforcement (retain best candidate, max 2 retries) →
  executive summary post-generation refinement (self-consistency N=3, written last) →
  contradiction sweep (ChatProtect) →
  back-matter index (LLM term extraction) →
  ToC + assembly in DOCUMENT ORDER → optional PDF (Pandoc Typst) / DOCX render

Key correctness guarantees:
  - Document order ≠ generation order: topological sort only controls WHEN sections
    are written, not the order they appear in the output or their section numbers.
  - RefRegistry uses parent_id tree walk → correct nested numbers regardless of
    section ordering or topological reordering.
  - _extract_json_span tracks string state → immune to braces inside string literals.
  - _enforce_word_count keeps best candidate, never regresses to a shorter draft.
  - Entity-state stats regex requires currency prefix for bare M/B/T → no ordinal
    false-positives (4th, 5th, 3M, 1B no longer pollute the statistics block).
"""

from __future__ import annotations

import json
import logging
import re
import subprocess
import time
from pathlib import Path

logger = logging.getLogger('thuon.long_form_document_engine')


from core.ai_engine import AIModel
from core.capability_support import clamp as _clamp
from core import long_form_engine_parts as _parts
from core.long_form_models import (
	DocumentPlan,
	ExhibitSpec,
	GeneratedSection,
	LongDocResult,
	RefRegistry,
	SectionSpec,
	_build_toc,
	_github_slug,
	_parse_headings,
)

__all__ = ['LongFormDocumentEngine', 'DocumentPlan', 'ExhibitSpec',
		   'GeneratedSection', 'LongDocResult', 'RefRegistry', 'SectionSpec',
		   '_build_toc', '_github_slug', '_parse_headings']  # re-exports (tests import these here)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

_SELF_CONSISTENCY_N    = 3
_ROLLING_SUMMARY_LIMIT = 3
_MAX_CONTEXT_CHARS     = 4_000
_SUMMARY_MAX_CHARS     = 500
_DEFAULT_WORD_TARGET   = 50_000
_WORD_COUNT_MIN_RATIO  = 0.50     # retry if actual < 50% of target
_MAX_EXPAND_RETRIES    = 2
_INDEX_TERMS_TARGET    = 40
from core.bundle import writable_data_dir as _wdd, app_root as _app_root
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


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------

class LongFormDocumentEngine:
	"""
	Generates 50,000–200,000-word documents via hierarchical planning + serial
	section generation with rolling context and entity state consistency.

	IMPORTANT: generation order (topological) ≠ document order (planner intent).
	Output body always follows document order; topological ordering only controls
	which section's LLM call fires first.

	Args:
	    ai_engine:     AIModel (Ollama wrapper)
	    search_engine: Optional search backend for evidence-first RAG
	"""

	def __init__(self, ai_engine: AIModel, search_engine=None):
		self.ai_engine     = ai_engine
		self.search_engine = search_engine

	# ── Public API ─────────────────────────────────────────────────────────────

	def generate(
		self,
		topic:           str,
		document_type:   str = 'report',
		target_audience: str = '',
		context:         str = '',
		target_pages:    int = 50,
		sections_hint:   str = '',
		render_pdf:      bool = False,
		render_docx:     bool = False,
		save_output:     bool = True,
		on_progress:     object = None,
	) -> dict:
		def _progress(stage: str, i: int, n: int) -> None:
			if callable(on_progress):
				on_progress(stage, i, n)

		from core.capability_support import clamp as _clamp, require_text as _require_text
		_require_text(topic=topic)
		target_pages = int(_clamp(target_pages, 1, 500, default=50))

		start  = time.time()
		issues: list[str] = []

		# Stage 1 — Plan
		_progress('planning', 0, 1)
		target_words = target_pages * 250
		plan = self._plan_document(topic, document_type, target_audience, context, target_words, sections_hint)
		if not plan.sections:
			return {'status': 'error', 'error': 'Planning produced no sections', 'topic': topic}
		_progress('planning', 1, 1)

		# Stage 2 — Topological GENERATION order; plan.sections stays as document order.
		gen_order, topo_issues = self._sort_by_dependencies(plan.sections)
		issues.extend(topo_issues)

		# Stage 3 — Pre-number using document order (tree walk, parent_id-aware)
		registry = RefRegistry(plan)

		# Stage 4 — Entity state
		entity_state = self._init_entity_state(topic, plan)

		# Stage 5 — Pre-generate all exhibit content
		n_exhibits = sum(len(s.exhibits) for s in plan.sections)
		_progress('exhibits', 0, n_exhibits)
		pre_exhibits: dict[str, str] = {}
		ex_done = 0
		for sec in gen_order:
			for ex in sec.exhibits:
				pre_exhibits[ex.id] = self._generate_exhibit(ex, sec.title, plan.title)
				ex_done += 1
				_progress('exhibits', ex_done, n_exhibits)

		# Stage 6 — Generate sections in generation order; store by id for doc-order assembly
		n_sections      = len(gen_order)
		generated_map:  dict[str, GeneratedSection] = {}
		gen_list:       list[GeneratedSection] = []   # generation order (rolling ctx)
		summaries:      list[str] = []

		for i, sec in enumerate(gen_order):
			_progress('writing', i, n_sections)
			rolling_ctx = self._build_rolling_context(summaries, gen_list)
			evidence    = self._retrieve_section_evidence(sec) if self.search_engine else ''
			gs = self._generate_section(
				sec, plan, registry, rolling_ctx, entity_state, context, evidence, pre_exhibits
			)
			generated_map[sec.id] = gs
			gen_list.append(gs)
			summaries.append(gs.summary)
			self._update_entity_state(entity_state, gs.content)
			issues.extend(gs.issues)

		_progress('writing', n_sections, n_sections)

		# Reconstitute in document order for all downstream stages
		doc_generated = [generated_map[s.id] for s in plan.sections if s.id in generated_map]

		# Stage 7 — Refine executive summary (written last, full doc available)
		exec_sec_id = next(
			(s.id for s in plan.sections
			 if s.id in ('executive_summary', 'exec_summary', 'summary')
			 or 'exec' in s.id.lower()
			 or 'executive' in s.title.lower()),
			None,
		)
		if exec_sec_id and exec_sec_id in generated_map:
			_progress('refining', 0, 1)
			generated_map[exec_sec_id] = self._refine_executive_summary(
				generated_map[exec_sec_id], doc_generated, plan, registry
			)
			doc_generated = [generated_map[s.id] for s in plan.sections if s.id in generated_map]
			_progress('refining', 1, 1)

		# Stage 8 — Contradiction sweep
		_progress('consistency', 0, 1)
		issues.extend(self._contradiction_sweep(doc_generated, plan))
		_progress('consistency', 1, 1)

		# Stage 9 — Back-matter index
		_progress('index', 0, 1)
		index_md = self._generate_back_index(doc_generated, registry)
		_progress('index', 1, 1)

		# Stage 10 — Assemble in document order
		body_md = '\n\n'.join(gs.content for gs in doc_generated)
		if index_md:
			body_md = body_md + '\n\n' + index_md
		headings    = _parse_headings(body_md)
		toc_md      = _build_toc(headings)
		document_md = self._build_final_document(plan, toc_md, body_md)

		total_words   = sum(len(gs.content.split()) for gs in doc_generated)
		exhibit_count = sum(len(gs.spec.exhibits) for gs in doc_generated)

		# Stage 11 — Save + render
		output_path: str | None = None
		pdf_path:    str | None = None
		docx_path:   str | None = None

		if save_output:
			output_path = self._save_markdown(plan.title, document_md)
		if render_pdf and output_path:
			pdf_path = self._render_pdf(output_path)
		if render_docx and output_path:
			docx_path = self._render_docx(output_path)

		return LongDocResult(
			title           = plan.title,
			markdown        = document_md,
			toc             = toc_md,
			index           = index_md,
			word_count      = total_words,
			section_count   = len(doc_generated),
			exhibit_count   = exhibit_count,
			issues          = issues[:20],
			elapsed_seconds = round(time.time() - start, 1),
			output_path     = output_path,
			pdf_path        = pdf_path,
			docx_path       = docx_path,
			status          = 'ok',
		).model_dump()

	# ── Stage 1: Planning ──────────────────────────────────────────────────────

	def _plan_document(
		self,
		topic: str, document_type: str, audience: str,
		context: str, word_target: int, sections_hint: str,
	) -> DocumentPlan:
		page_target = word_target // 250
		type_guide  = _DOCUMENT_TYPE_GUIDES.get(document_type, _DOCUMENT_TYPE_GUIDES['report'])
		hint_block  = f'\nPreferred sections (include these): {sections_hint}' if sections_hint else ''
		ctx_block   = f'\nContext/background:\n{context[:2000]}' if context else ''

		prompt = f"""/think
You are an expert document architect. Design a comprehensive hierarchical outline.

Topic: {topic}
Audience: {audience or 'business professionals'}
Target: {word_target:,} words (~{page_target} pages)
Document type: {type_guide}{hint_block}{ctx_block}

Requirements:
- 3 hierarchy levels: level=1 (H1), level=2 (H2), level=3 (H3)
- 6–12 H1 sections; each H1 with 3–6 H2 subsections
- word_target values MUST sum to ~{word_target:,}
- Include exhibits (type:"table"|"mermaid") where data adds value
- Mark is_key=true for: executive_summary, main_findings, recommendations, conclusion
- H2 sections MUST set parent_id to their parent H1's id
- Set dependencies: if section B needs section A, include A's id in B's dependencies[]
- Use snake_case IDs

Return ONLY valid JSON:
{{
  "title": "Full document title",
  "subtitle": "Optional subtitle",
  "document_type": "{document_type}",
  "target_audience": "{audience or 'business professionals'}",
  "executive_summary_brief": "One sentence central conclusion",
  "total_word_target": {word_target},
  "sections": [
    {{
      "id": "executive_summary",
      "title": "Executive Summary",
      "level": 1,
      "parent_id": null,
      "key_points": ["key finding", "core recommendation"],
      "word_target": 1000,
      "is_key": true,
      "exhibits": [],
      "dependencies": []
    }},
    {{
      "id": "market_analysis",
      "title": "Market Analysis",
      "level": 1,
      "parent_id": null,
      "key_points": ["market size", "growth trends"],
      "word_target": 3000,
      "is_key": false,
      "exhibits": [
        {{"id": "market_size_table", "type": "table",
          "title": "Market Size 2024-2030 ($B)", "description": "Revenue by segment with CAGR", "data": null}}
      ],
      "dependencies": []
    }},
    {{
      "id": "market_segments",
      "title": "Key Market Segments",
      "level": 2,
      "parent_id": "market_analysis",
      "key_points": ["segment breakdown"],
      "word_target": 1500,
      "is_key": false,
      "exhibits": [],
      "dependencies": ["market_analysis"]
    }}
  ]
}}"""

		raw = self._llm_json(prompt, {})
		if not raw or 'sections' not in raw:
			return self._minimal_plan(topic, document_type, audience, word_target)

		try:
			sections: list[SectionSpec] = []
			for s in raw.get('sections', []):
				if not isinstance(s, dict) or not s.get('id') or not s.get('title'):
					continue
				exhibits = [
					ExhibitSpec(
						id=e['id'], type=e['type'], title=e['title'],
						description=e.get('description', ''), data=e.get('data'),
					)
					for e in (s.pop('exhibits', []) or [])
					if isinstance(e, dict) and e.get('id') and e.get('type') and e.get('title')
				]
				sections.append(SectionSpec(
					id           = str(s.get('id', '')),
					title        = str(s.get('title', '')),
					level        = int(_clamp(s.get('level', 1), 1, 6, default=1)),
					parent_id    = s.get('parent_id'),
					key_points   = list(s.get('key_points') or []),
					word_target  = int(_clamp(s.get('word_target', 500), 0, 200000, default=500)),
					exhibits     = exhibits,
					dependencies = list(s.get('dependencies') or []),
					is_key       = bool(s.get('is_key', False)),
				))
			if not sections:
				return self._minimal_plan(topic, document_type, audience, word_target)
			return DocumentPlan(
				title                   = str(raw.get('title', topic)),
				subtitle                = str(raw.get('subtitle', '')),
				document_type           = document_type,
				target_audience         = audience,
				executive_summary_brief = str(raw.get('executive_summary_brief', '')),
				sections                = sections,
				total_word_target       = word_target,
			)
		except Exception:
			return self._minimal_plan(topic, document_type, audience, word_target)

	def _minimal_plan(self, *args, **kwargs):
		return _parts._minimal_plan(self, *args, **kwargs)

	def _sort_by_dependencies(self, *args, **kwargs):
		return _parts._sort_by_dependencies(self, *args, **kwargs)

	def _generate_exhibit(self, *args, **kwargs):
		return _parts._generate_exhibit(self, *args, **kwargs)

	def _generate_table_exhibit(self, *args, **kwargs):
		return _parts._generate_table_exhibit(self, *args, **kwargs)

	@staticmethod
	def _escape_cell(*args, **kwargs):
		return _parts._escape_cell(*args, **kwargs)

	def _render_gfm_table(self, *args, **kwargs):
		return _parts._render_gfm_table(self, *args, **kwargs)

	def _generate_mermaid_exhibit(self, *args, **kwargs):
		return _parts._generate_mermaid_exhibit(self, *args, **kwargs)

	def _generate_section(
		self,
		spec:           SectionSpec,
		plan:           DocumentPlan,
		registry:       RefRegistry,
		rolling_ctx:    str,
		entity_state:   dict,
		source_context: str,
		evidence:       str,
		pre_exhibits:   dict[str, str],
	) -> GeneratedSection:
		heading_mark = '#' * spec.level
		entity_block = self._build_entity_block(entity_state)
		src_block    = f'\nSOURCE MATERIAL:\n{source_context[:1_200]}' if source_context else ''
		evi_block    = f'\nRETRIEVED EVIDENCE (use facts):\n{evidence[:1_200]}' if evidence else ''

		prompt = f"""/no_think
Writing section {registry.sections.get(spec.id, '?')} of {plan.document_type}: "{plan.title}"
Audience: {plan.target_audience or 'business professionals'}
Central conclusion: {plan.executive_summary_brief}

{rolling_ctx}
{entity_block}
{registry.to_prompt_block()}

RULES:
1. Use [[SEC:id]] / [[EX:id]] tokens — NEVER write bare numbers like "Section 3"
2. Do NOT contradict established statistics above
3. Write ONLY this section's content — no meta-commentary
4. Target: {spec.word_target} words. Be specific, substantive, analytical.
5. **Bold** new key terms on first use. Use markdown lists and tables naturally.
6. End with a clear transition or summary sentence.
{src_block}{evi_block}

WRITE SECTION:
{heading_mark} {spec.title}

Key points:
{chr(10).join(f'- {p}' for p in spec.key_points) if spec.key_points else '- Cover comprehensively'}

Section content (do not repeat the heading):"""

		if spec.is_key:
			candidates = [self._llm_text(prompt) for _ in range(_SELF_CONSISTENCY_N)]
			raw_text   = max(candidates, key=lambda t: len(t.split()))
		else:
			raw_text = self._llm_text(prompt)

		raw_text = self._enforce_word_count(raw_text, spec, prompt)

		# Strip artefacts the model prepends. Loop until stable — model sometimes
		# emits multiple heading lines, a [[SEC:]] token, or a bare "Section N"
		# before any real content. Each pass removes one offending line; we stop
		# once the first line is genuine prose.
		_PREAMBLE = re.compile(
			r'^(?:#{1,6}\s+[^\n]*|\[\[SEC:[\w\-]+\]\]|Section\s+\d[\d\.]*)\s*\n?',
			re.IGNORECASE,
		)
		raw_text = raw_text.strip()
		prev = None
		while prev != raw_text:
			prev = raw_text
			raw_text = _PREAMBLE.sub('', raw_text, count=1).strip()

		exhibit_blocks: list[str] = []
		for ex in spec.exhibits:
			content = pre_exhibits.get(ex.id, '')
			if content:
				# Use token so audit() only catches genuine model bypasses, not our
				# own label. resolve() converts [[EX:id]] → "Exhibit N" in the final pass.
				exhibit_blocks.append(f'\n\n**[[EX:{ex.id}]]: {ex.title}**\n\n{content}')

		full_raw = f'{heading_mark} {spec.title}\n\n{raw_text.strip()}{"".join(exhibit_blocks)}'
		issues   = registry.audit(full_raw)
		resolved = registry.resolve(full_raw)

		return GeneratedSection(
			spec       = spec,
			content    = resolved,
			raw        = full_raw,
			word_count = len(resolved.split()),
			summary    = self._summarize_section(spec.title, resolved),
			issues     = issues,
		)

	def _enforce_word_count(self, *args, **kwargs):
		return _parts._enforce_word_count(self, *args, **kwargs)

	def _refine_executive_summary(self, *args, **kwargs):
		return _parts._refine_executive_summary(self, *args, **kwargs)

	def _contradiction_sweep(self, *args, **kwargs):
		return _parts._contradiction_sweep(self, *args, **kwargs)

	def _generate_back_index(self, *args, **kwargs):
		return _parts._generate_back_index(self, *args, **kwargs)

	def _init_entity_state(self, *args, **kwargs):
		return _parts._init_entity_state(self, *args, **kwargs)

	def _update_entity_state(self, *args, **kwargs):
		return _parts._update_entity_state(self, *args, **kwargs)

	def _build_entity_block(self, *args, **kwargs):
		return _parts._build_entity_block(self, *args, **kwargs)

	def _build_rolling_context(self, *args, **kwargs):
		return _parts._build_rolling_context(self, *args, **kwargs)

	def _retrieve_section_evidence(self, *args, **kwargs):
		return _parts._retrieve_section_evidence(self, *args, **kwargs)

	def _format_evidence(self, *args, **kwargs):
		return _parts._format_evidence(self, *args, **kwargs)

	def _summarize_section(self, *args, **kwargs):
		return _parts._summarize_section(self, *args, **kwargs)

	def _build_final_document(self, plan: DocumentPlan, toc: str, body: str) -> str:
		parts = [f'# {plan.title}']
		if plan.subtitle:
			parts.append(f'*{plan.subtitle}*')
		if plan.target_audience:
			parts.append(f'*Prepared for: {plan.target_audience}*')
		if plan.executive_summary_brief:
			parts.append(f'\n> {plan.executive_summary_brief}')
		parts.extend(['', '---', '', toc, '', '---', '', body])
		return '\n'.join(parts)

	# ── Save & Render ──────────────────────────────────────────────────────────

	def _save_markdown(self, title: str, content: str) -> str:
		_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
		slug = re.sub(r'[^\w\-]', '_', title.lower())[:60].strip('_')
		ts   = time.strftime('%Y%m%d_%H%M%S')
		frac = str(time.time()).split('.')[-1][:4]  # sub-second suffix avoids collisions
		path = _OUTPUT_DIR / f'{slug}_{ts}_{frac}.md'
		path.write_text(content, encoding='utf-8')
		return str(path)

	def _render_pdf(self, md_path: str) -> str | None:
		out_path = md_path.replace('.md', '.pdf')
		for extra in (
			['--to=typst', '--pdf-engine=typst'],
			['--pdf-engine=xelatex', '--variable=mainfont=DejaVu Serif'],
			[],
		):
			try:
				r = subprocess.run(
					['pandoc', md_path, '-o', out_path,
					 '--toc', '--number-sections',
					 '--variable=geometry:margin=2.5cm',
					 '--variable=fontsize=11pt', *extra],
					capture_output=True, timeout=180,
				)
				p = Path(out_path)
				if r.returncode == 0 and p.exists() and p.stat().st_size > 0:
					return out_path
			except (FileNotFoundError, subprocess.TimeoutExpired):
				continue
		return None

	def _render_docx(self, md_path: str) -> str | None:
		out_path = md_path.replace('.md', '.docx')
		template = _app_root() / 'data' / 'templates' / 'corporate-template.docx'
		extra    = ['--reference-doc', str(template)] if template.exists() else []
		try:
			r = subprocess.run(
				['pandoc', md_path, '-o', out_path, '--toc', *extra],
				capture_output=True, timeout=120,
			)
			p = Path(out_path)
			if r.returncode == 0 and p.exists() and p.stat().st_size > 0:
				return out_path
		except (FileNotFoundError, subprocess.TimeoutExpired):
			pass
		return None

	# ── Utilities ──────────────────────────────────────────────────────────────

	@staticmethod
	def _extract_json_span(text: str, open_ch: str, close_ch: str) -> str | None:
		"""
		Depth-counting span extractor with string-state tracking.
		Immune to { } inside string literals — a common LLM prose preamble pattern.
		"""
		depth, start = 0, None
		in_str, esc  = False, False
		for i, ch in enumerate(text):
			if in_str:
				if esc:
					esc = False
				elif ch == '\\':
					esc = True
				elif ch == '"':
					in_str = False
				continue
			if ch == '"':
				in_str = True
				continue
			if ch == open_ch:
				if start is None:
					start = i
				depth += 1
			elif ch == close_ch:
				depth -= 1
				if depth == 0 and start is not None:
					return text[start:i + 1]
		return None

	def _llm_text(self, prompt: str) -> str:
		"""
		Call the LLM and strip model-internal reasoning blocks.

		Handles Qwen3/lfm2.5-style <think>...</think> tokens and partial blocks
		where the model never closes the tag.
		Content after the LAST </think> tag is the answer; if no closing tag is
		found, everything from <think> onward is stripped.
		"""
		raw = self.ai_engine.generate_text(prompt)
		return self._clean_response(raw)

	@staticmethod
	def _clean_response(text: str) -> str:
		"""Strip <think>...</think> reasoning blocks from model output."""
		if '<think>' not in text:
			return text
		# Split on </think> — take everything after the LAST closing tag as the answer
		parts = text.split('</think>')
		if len(parts) > 1:
			return parts[-1].strip()
		# Unclosed <think> block — strip from the opening tag to end
		return text[:text.index('<think>')].strip()

	def _llm_json(self, prompt: str, fallback: dict) -> dict:
		# _llm_text may emit thinking (<think>) tokens and brace noise inside
		# strings, so we keep its span-aware extraction rather than calling
		# validated_llm_call (which would bypass _llm_text and regress on
		# thinking models). Retry on parse failure to mirror the shared helper's
		# retry loop without downgrading the extraction logic.
		active_prompt = prompt
		for _attempt in range(2):
			try:
				response = self._llm_text(active_prompt)
				stripped = response.strip()
				if stripped.startswith('{'):
					try:
						return json.loads(stripped)
					except json.JSONDecodeError:
						pass
				span = self._extract_json_span(response, '{', '}')
				if span:
					return json.loads(span)
			except Exception as exc:
				logger.warning('long_form _llm_json attempt %d failed: %s', _attempt + 1, exc)
			active_prompt = (
				prompt + '\n\nYour previous response was not parseable as JSON. '
				'Return ONLY a raw JSON object (no markdown, no explanations).'
			)
		return dict(fallback)


# Capability manifest — merged by core.registry.load_registry().
# Declares this module's cap(s); keep in sync with the class below
# (tests/ci/test_architecture_fitness.py enforces manifest == signature).
CAPABILITIES: dict[str, dict] = {
	'long_form_document_engine': {'description': 'Generates 50,000–200,000-word (100–400+ page) documents of consulting-grade '
	                'quality. Architecture: hierarchical outline planning → LaTeX-style two-pass '
	                'exhibit numbering → serial section generation (rolling context + entity-state '
	                'consistency) → cross-reference token resolution → ToC assembly → optional Pandoc '
	                'PDF render. Supports Mermaid diagrams, GFM tables, and self-consistency N=3 for '
	                'key sections.',
	 'method': 'generate',
	 'params': [{'name': 'topic', 'type': 'str', 'required': True},
	            {'name': 'document_type', 'type': 'str', 'required': False, 'default': 'report'},
	            {'name': 'target_audience', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'context', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'target_pages', 'type': 'int', 'required': False, 'default': 50},
	            {'name': 'sections_hint', 'type': 'str', 'required': False, 'default': ''},
	            {'name': 'render_pdf', 'type': 'bool', 'required': False, 'default': False},
	            {'name': 'render_docx', 'type': 'bool', 'required': False, 'default': False},
	            {'name': 'save_output', 'type': 'bool', 'required': False, 'default': True},
	            {'name': 'on_progress', 'type': 'str', 'required': False, 'default': None}],
	 'deps': ['ai_engine'],
	 'module': 'capabilities.long_form_document_engine',
	 'class': 'LongFormDocumentEngine',
	 'category': 'content',
	 'builder': False,
	 'effects': 'write'},
}
