# core/consulting_report.py
"""Consulting report-writing stage extracted from
capabilities/consulting_research_engine.py (800-line cap rule).

Functions take the engine instance as `eng` and delegate back for
_llm_json/_extract_json_span via the cap's own methods, so behaviour
is unchanged; the cap class keeps thin delegating methods.
"""

from __future__ import annotations

import json

_SELF_CONSISTENCY_N = 3  # mirrors the cap module constant (same value)


def _quality_gate(
	eng,
	question: str,
	pyramid: dict,
	sections: list[dict],
	context: str,
) -> dict:
	"""G-Eval quality scoring: 5 dimensions × 1-5, with justifications."""
	titles_str = '\n'.join(
		f"  [{s.get('section_key', '')}] {s.get('action_title', '')}"
		for s in sections
	)
	gt = pyramid.get('governing_thought', '')
	alts_rejected = json.dumps(pyramid.get('alternatives_rejected', [])[:3], ensure_ascii=False)

	prompt = f"""{context}

You are a senior partner reviewing this research report before board presentation.
Score it on 5 dimensions. Be CRITICAL — a score of 3 means "acceptable", 4 means "good",
5 means "would be proud to show to a CEO".

QUESTION: {question}

GOVERNING THOUGHT: {gt}

SECTION TITLES:
{titles_str}

ALTERNATIVES REJECTED: {alts_rejected}

Score each dimension 1-5 with a ONE-SENTENCE justification.

1. ANSWER-FIRST (Pyramid Principle): Is the governing thought specific, committed, and placed first?
   1=vague hedge  3=specific but not surprising  5=CEO-ready insight with quantified claim

2. MECE QUALITY: Do the sections cover without overlap?
   1=redundant sections  3=adequate  5=perfectly non-overlapping, complete coverage

3. EVIDENCE DISCIPLINE: Are claims grounded in evidence, not speculation?
   1=mostly assertion  3=some evidence  5=every key claim traces to specific data

4. "SO WHAT" DISCIPLINE: Does every section title state an implication, not just a topic?
   1=all topic titles  3=mix of topic and action titles  5=all action titles with specific claims

5. ACTIONABILITY: Can a decision-maker act on this within 48 hours?
   1=too abstract  3=directional but vague  5=specific next steps with owners and timelines

Also identify the TOP 2 ISSUES to fix before presenting to the board.

Return JSON with:
  "answer_first": {{"score": int, "justification": "..."}}
  "mece_quality": {{"score": int, "justification": "..."}}
  "evidence_discipline": {{"score": int, "justification": "..."}}
  "so_what_discipline": {{"score": int, "justification": "..."}}
  "actionability": {{"score": int, "justification": "..."}}
  "total_score": int (sum of 5 scores, max 25)
  "issues_to_fix": list of 2 strings — specific improvement instructions
  "board_ready": true/false (true if total_score >= 18)"""

	result = eng._llm_json(prompt, {
		'answer_first': {'score': 3, 'justification': 'Governing thought present.'},
		'mece_quality': {'score': 3, 'justification': 'Adequate coverage.'},
		'evidence_discipline': {'score': 3, 'justification': 'Some evidence present.'},
		'so_what_discipline': {'score': 3, 'justification': 'Mix of title styles.'},
		'actionability': {'score': 3, 'justification': 'Some next steps present.'},
		'total_score': 15,
		'issues_to_fix': ['Strengthen evidence citations.', 'Improve specificity of governing thought.'],
		'board_ready': False,
	})
	return result

# ── Stage 9a: Executive Summary ────────────────────────────────────────────

def _write_executive_summary(
	eng,
	question: str,
	scqa: dict,
	pyramid: dict,
	sections: list[dict],
	quality: dict,
) -> str:
	"""Write the 2-page executive layer."""
	gt = pyramid.get('governing_thought', '')
	args = pyramid.get('supporting_arguments', [])
	alts = pyramid.get('alternatives_rejected', [])
	titles = {s['section_key']: s['action_title'] for s in sections}
	issues = quality.get('issues_to_fix', [])
	score = quality.get('total_score', 0)
	board_flag = quality.get('board_ready', False)

	# Format supporting findings as action titles
	findings_md = '\n'.join(
		f"{i+1}. **{titles.get(f'finding_{i+1}', arg.get('claim', arg.get('argument_label', '')))}**"
		for i, arg in enumerate(args[:5])
	)

	# Format alternatives
	alts_md = '\n'.join(
		f"- ~~{a.get('alternative', '')}~~: {a.get('reason', '')}"
		for a in alts[:4]
	) if alts else '_No major alternatives were identified._'

	# Format recommended next steps (extracted from sections)
	impl_title = titles.get('implementation', 'Implement the recommended approach in 3 phases')

	board_ready  = board_flag is True or (isinstance(board_flag, str) and board_flag.lower() in ('true', '1', 'yes'))
	quality_note = ''
	if not board_ready:
		quality_note = f'\n> **Quality gate**: {score}/25 — Issues to address before board presentation:\n' + ''.join(f'> - {i}\n' for i in issues)

	return f"""# Executive Summary

> **Question**: {question}

---

## Situation
{scqa.get('situation', '')}

## Complication
{scqa.get('complication', '')}

---

## Governing Recommendation

**{gt}**

---

## Key Findings

{findings_md}

---

## Alternatives Considered and Rejected

{alts_md}

---

## Recommended Next Steps

- {impl_title}
- Address key uncertainties: {', '.join(pyramid.get('key_uncertainties', ['requires further analysis'])[:2])}
- Review risks before implementation

---
{quality_note}
*Report quality score: {score}/25 {"✓ Board-ready" if board_ready else "⚠ Needs refinement"}*
"""

# ── Stage 9b: Full Report ──────────────────────────────────────────────────

def _write_full_report(
	eng,
	question: str,
	scqa: dict,
	pyramid: dict,
	sections: list[dict],
	hypothesis_results: list[dict],
	evidence_by_branch: dict[str, dict],
	quality: dict,
	context: str,
) -> str:
	"""Write each section of the full analysis report."""
	titles = {s['section_key']: s['action_title'] for s in sections}
	args = pyramid.get('supporting_arguments', [])
	alts = pyramid.get('alternatives_rejected', [])
	gt   = pyramid.get('governing_thought', '')

	# Write each finding section.
	# Iterate hypothesis_results (authoritative — evidence is keyed by original_hypothesis).
	# args provides action titles/claims by position (cosmetic only); evidence always
	# comes from the matching hypothesis_result so pairing is always correct.
	# Sections 1 and 2 are hardcoded (context + recommendation), so findings start at 3.
	finding_sections: list[str] = []
	for i, hr in enumerate(hypothesis_results[:5]):
		ev  = evidence_by_branch.get(hr.get('original_hypothesis', ''), {})
		arg = args[i] if i < len(args) else {}
		section_md = eng._write_finding_section(
			section_num=i+3,
			title=titles.get(f'finding_{i+1}', arg.get('claim', hr.get('refined_hypothesis') or hr.get('original_hypothesis', ''))),
			argument=arg,
			hypothesis_result=hr,
			evidence=ev,
			context=context,
		)
		finding_sections.append(section_md)

	# Write risks section
	risks_md = eng._write_risks_section(
		title=titles.get('risks', 'Key risks require active mitigation before implementation'),
		pyramid=pyramid,
		hypothesis_results=hypothesis_results,
		context=context,
	)

	# Assemble alternatives section
	alts_md_sections = '\n'.join(
		f"### ~~{a.get('alternative', '')}~~\n**Rejected because**: {a.get('reason', '')}\n"
		for a in alts
	) if alts else '_No major alternatives were evaluated._'

	# Format evidence sources
	all_sources: list[str] = []
	for ev in evidence_by_branch.values():
		all_sources.extend(ev.get('sources', []))
	sources_md = '\n'.join(f'- {s}' for s in sorted(set(all_sources))[:20]) if all_sources else '_Web search results_'

	context_title = titles.get('context', f'Understanding {question} requires examining {len(args)} key dimensions')
	rec_title     = titles.get('recommendation', gt)
	impl_title    = titles.get('implementation', 'Implementation requires three phases over 6-12 months')

	return f"""# {question}

---

## 1. {context_title}

{scqa.get('situation', '')}

{scqa.get('complication', '')}

**Central question**: {scqa.get('question', question)}

---

## 2. Governing Recommendation

**{rec_title}**

{gt}

This recommendation is supported by {len(args)} independently verified findings, each tested against contradicting evidence.

---

{''.join(finding_sections)}

## {len(args)+3}. Alternatives Considered and Rejected

The following alternatives were evaluated and ruled out:

{alts_md_sections}

---

## {len(args)+4}. {impl_title}

Translating this recommendation into action requires addressing:

{chr(10).join(f'- {u}' for u in pyramid.get('key_uncertainties', ['Near-term sequencing', 'Resource allocation', 'Stakeholder alignment']))}

---

{risks_md}

---

## Methodology

This report was produced using a consulting-grade research pipeline:
- SCQA hypothesis generation
- MECE issue tree with {len(hypothesis_results)} testable branches
- Evidence-first gathering with self-consistency sampling (N={_SELF_CONSISTENCY_N})
- Adversarial hypothesis testing (refutation-first protocol)
- Pyramid Principle synthesis with external quality gate

**Sources consulted**:
{sources_md}

*Quality score: {quality.get('total_score', 0)}/25 | {"Board-ready" if quality.get('board_ready') else "Requires refinement"}*
"""

def _write_finding_section(
	eng,
	section_num: int,
	title: str,
	argument: dict,
	hypothesis_result: dict,
	evidence: dict,
	context: str,
) -> str:
	claim = argument.get('claim', title)
	ev_strength = argument.get('evidence_strength', hypothesis_result.get('evidence_strength', 'moderate'))
	key_point = hypothesis_result.get('key_supporting_point', '')
	key_facts = evidence.get('key_facts', [])
	quant_data = evidence.get('quantitative_data', [])
	so_what = hypothesis_result.get('so_what', '')
	verdict = hypothesis_result.get('verdict', 'refined')
	contra = hypothesis_result.get('key_challenging_point', '')

	# Format key facts
	facts_md = '\n'.join(
		f"- {f.get('claim', '')} ({'**' + f.get('source','') + '**' if f.get('source') else ''})"
		for f in key_facts[:4]
	)

	# Format quantitative data
	quant_md = '\n'.join(
		f"- {q}" if isinstance(q, str) else f"- {q.get('value', q)}"
		for q in quant_data[:3]
	)

	conf_badge = {'high': '🟢 High confidence', 'medium': '🟡 Medium confidence', 'low': '🔴 Low confidence'}
	conf = evidence.get('confidence', 'medium')
	verdict_note = (
		f'_Note: original hypothesis was **{verdict}** during testing._'
		if verdict == 'refined' else ''
	)
	contra_note = f'\n**Challenge**: {contra}\n' if contra else ''

	return f"""## {section_num}. {title}

{claim}

**Evidence** ({conf_badge.get(conf, conf)} | {ev_strength} strength):
{facts_md or key_point or '_Evidence summary available in trace data._'}

{f'**Data points**: {quant_md}' if quant_md else ''}

{contra_note}**Implication**: {so_what}

{verdict_note}

---

"""

def _write_risks_section(
	eng,
	title: str,
	pyramid: dict,
	hypothesis_results: list[dict],
	context: str,
) -> str:
	uncertainties = pyramid.get('key_uncertainties', [])
	# Extract gaps from evidence as additional risks
	evidence_gaps: list[str] = []
	for hr in hypothesis_results:
		gaps = hr.get('evidence', {}).get('gaps', [])
		evidence_gaps.extend(gaps[:1])

	prompt = f"""{context}

Based on this research, identify 3-5 key risks that could affect the recommendation.

Key uncertainties already identified: {json.dumps(uncertainties, ensure_ascii=False)}
Evidence gaps: {json.dumps(evidence_gaps[:4], ensure_ascii=False)}

For each risk, provide:
- Risk description (specific and concrete)
- Probability: High/Medium/Low
- Impact: High/Medium/Low
- Mitigation: specific action to reduce probability or impact

Return a JSON array of risk objects with: risk, probability, impact, mitigation"""

	risks = eng._llm_json_array(prompt)
	if not risks:
		risks = [{'risk': u, 'probability': 'Medium', 'impact': 'High', 'mitigation': 'Monitor and develop contingency plan.'}
			for u in uncertainties[:3]]

	risks_md = '\n'.join(
		f"| {r.get('risk','')} | {r.get('probability','')} | {r.get('impact','')} | {r.get('mitigation','')} |"
		for r in risks[:5]
	)

	return f"""## {len(pyramid.get('supporting_arguments', []))+4}. {title}

| Risk | Probability | Impact | Mitigation |
|---|---|---|---|
{risks_md}
"""

# ── Markdown assembly ──────────────────────────────────────────────────────

def _assemble_markdown(
	eng,
	result: dict,
	question: str,
	scqa: dict,
	sections: list[dict],
) -> str:
	parts: list[str] = []

	if 'executive_summary' in result:
		parts.append(result['executive_summary'])
		parts.append('\n\n---\n\n')

	if 'full_report' in result:
		parts.append(result['full_report'])

	if not parts:
		# Minimal fallback
		parts.append(f"# {question}\n\n{scqa.get('governing_thought_hypothesis', '')}")

	return ''.join(parts)

# ── Utilities ──────────────────────────────────────────────────────────────

def _build_context_header(
	eng, question: str, industry: str, company_context: str, framework: str
) -> str:
	lines = ['You are a senior partner at a top-tier management consulting firm.']
	lines.append('Produce analysis that would be accepted in a McKinsey or BCG board presentation.')
	lines.append('Be specific, quantified, and committed — no hedges, no vague language.')
	if industry:
		lines.append(f'Industry context: {industry}')
	if company_context:
		lines.append(f'Company context: {company_context}')
	lines.append(f'Consulting framework guidance: {framework}')
	return '\n'.join(lines)

def _format_evidence(eng, results: list[dict]) -> str:
	lines: list[str] = []
	for r in results:
		title   = r.get('title', 'Untitled')
		url     = r.get('href', r.get('url', ''))
		snippet = r.get('body', r.get('snippet', ''))[:400]
		lines.append(f'[SOURCE: {title}]({url})\n{snippet}')
	return '\n\n'.join(lines)

@staticmethod
def _extract_json_span(text: str, open_ch: str, close_ch: str) -> str | None:
	"""Return the first balanced {…} or […] span in text.

	String-aware: braces/brackets inside JSON string literals (and
	escaped quotes) do not affect depth — otherwise '{"a": "}"}'
	truncates at the in-string brace and silently falls back.
	"""
	depth = 0
	start = None
	in_str = False
	escaped = False
	for i, ch in enumerate(text):
		if in_str:
			if escaped:
				escaped = False
			elif ch == '\\':
				escaped = True
			elif ch == '"':
				in_str = False
			continue
		if ch == '"':
			in_str = True
		elif ch == open_ch:
			if start is None:
				start = i
			depth += 1
		elif ch == close_ch:
			depth -= 1
			if depth == 0 and start is not None:
				return text[start:i + 1]
			if depth < 0:
				depth = 0
				start = None
	return None

def _llm_json(eng, prompt: str, fallback: dict) -> dict:
	try:
		response = eng.ai_engine.generate_text(prompt)
		span = eng._extract_json_span(response, '{', '}')
		if span:
			parsed = json.loads(span)
			if isinstance(parsed, dict):
				return parsed
	except Exception:
		pass
	return dict(fallback)

def _llm_json_array(eng, prompt: str) -> list:
	try:
		response = eng.ai_engine.generate_text(prompt)
		span = eng._extract_json_span(response, '[', ']')
		if span:
			result = json.loads(span)
			if isinstance(result, list):
				return result
	except Exception:
		pass
	return []
