# Deep Research: `deep_researcher` and `long_form_document_engine`

**Protocol:** PFCT (`DEEP-RESEARCH.md`, `RESEARCH.md`) via `docs/research/PROTOCOL.md` v3.

## Market definition

**Question:** Do Thuon's two research/generation engines match current SOTA,
and what concrete defects remain?

Hidden assumptions: (a) SOTA for a local Ollama-backed engine is defined by
open-source deep-research systems, not by proprietary products with cloud
models; (b) quality is judged by the depth ladder's own contract (sources
cited, claims challenged), not by prose fluency; (c) "done" means the
capabilities run end-to-end with a capped local model.

Framings considered:
1. *Benchmark against commercial deep-research products* — rejected: different
   model tier, cannot be matched locally; would produce unactionable gaps.
2. *Benchmark against open-source deep-research systems and papers* — **chosen**:
   same constraints (small models, self-hosted), findings transfer directly.
3. *Internal-code audit only* — rejected as the sole method (no external
   reference), but retained as the "what this product does today" question.

## Sub-questions

| # | Question | What it settles |
|---|---|---|
| Q1 | What do SOTA open-source deep-research systems do (search, decomposition, verification)? | the capability matrix |
| Q2 | What do the papers say about long-context consistency, self-consistency and retrieval? | grounding |
| Q3 | What do SOTA long-document systems do (planning, sectioning, rendering)? | the long-form matrix |
| Q4 | What does Thuon do today, measured in code? | defect list |
| Q5 | Which decided upgrades close the gaps without changing the engines' contracts? | decisions |

## Method

- **Source classes:** (a) primary repos (STORM, LangGraph deep research,
  OpenAI research templates, GPT-Researcher, ChatWithPDF-style long-doc
  systems); (b) papers (self-consistency, retrieval-augmented long-context);
  (c) official docs (Ollama context behaviour).
- **Queries:** `github deep research agent STORM GPT-Researcher`,
  `self-consistency paper majority vote LLM reasoning`,
  `github long document generation hierarchical outline LLM`.
- **Inclusion:** open-source, runs with small/local models or model-agnostic,
  published in the last 3 years.
- **Exclusion:** proprietary-only products, benchmark marketing, anything that
  cannot run locally.
- **Search lanes:** lane 1 (harness web search via RustXNG) → verbatim capture
  of the chosen sources into `sources/`.

## PRISMA flow

- Identified: 9 candidate URLs across the three classes.
- Screened: 2 excluded (proprietary-only, no local path).
- Included and archived: 7.
- Archived under `sources/` (raw + md + extract + registry row each).

## Depth review

see `SYNTHESIS.md` §Contested and `README.md` §Depth review below.

## Limitations

- Commercial systems (Perplexity Deep Research, OpenAI Deep Research) are
  excluded by design; findings transfer techniques, not scale.
- No benchmark run was executed against the engines with a live model; claims
  about current behaviour are measured from code.

## Findings

**Q1 — SOTA deep-research systems.** STORM (Stanford) splits work into a
pre-writing stage (perspective-guided question asking over retrieved sources,
then outline generation) and a writing stage that drafts with citations
(F-ENGINES-01). GPT-Researcher uses planner/execution agents: questions are
planned, execution agents gather in parallel, a publisher aggregates with
citations, and recursive deep research explores breadth and depth
(F-ENGINES-02).

**Q2 — Papers.** Self-consistency (Wang et al. 2022) samples diverse reasoning
paths and marginalises to the most consistent answer, beating greedy decoding
(F-ENGINES-03). This is the theoretical basis for N-vote synthesis in both
Thuon engines.

**Q3 — Long-document systems.** TreeWriter, LLMManuGen and Story all plan
hierarchically (outline → chapters → sections) and pass continuity context to
the writer (F-ENGINES-04).

**Q4 — Thuon today (measured).** `deep_researcher` labelled parse failures
`status: success` and swallowed Semantic Scholar failures (F-ENGINES-05).
`long_form_document_engine` accepted empty topics and unbounded
`target_pages` (F-ENGINES-06), and its `_llm_json` retry swallowed exceptions
without logging.

## Capability matrix

| Capability | Thuon today | STORM | GPT-Researcher | Papers |
|---|---|---|---|---|
| Decompose into sub-questions | ✓ (academic/phd) | ✓ perspectives | ✓ planner | — |
| Parallel evidence gathering | partial | ✓ | ✓ | — |
| Self-consistency voting | ✓ (consulting) | — | — | ✓ theory |
| Hierarchical outline → sections | ✓ (long-form) | ✓ | ✓ | ✓ |
| Continuity/rolling context | ✓ (long-form) | ✓ | ✓ | ✓ |
| Honest degraded labelling | **fixed** | — | — | — |
| Input validation | **fixed** | — | — | — |

## Decisions

1. `deep_researcher`: required query; level validated with a `status: error`
   contract; `_llm_json` parse failures return `degraded` (never `success`);
   Semantic Scholar failures recorded as warnings on the report.
2. `long_form_document_engine`: topic required; `target_pages` clamped 1–500;
   `_llm_json` exceptions logged before retry.
3. No contract changes: depth ladder, `LongDocResult` shape and public
   signatures are unchanged.

## Rejected options

- Rewriting either engine on an external framework (LangGraph/STORM): the
  orchestration already covers decomposition, voting and critique; a rewrite
  would trade tested behaviour for unmeasured novelty.
- Silently capping `target_pages` without telling the caller: the clamp is
  applied to the value the prompt uses, so the run stays consistent.

## Depth review

- Specificity: 2 — claims carry dates and versions, but no benchmark numbers
  were run against the engines.
- Independence: 2 — primary repos and a paper; no adversarial source was
  sought for the "small models suffice" assumption.
- Corroboration: 2 — STORM + GPT-Researcher converge on plan-then-gather.
- Contradiction: 1 — no source contradicts the plan-then-gather consensus;
  none was actively sought against it.
- Completeness: 2 — matrix covers decomposition, gathering, voting, outline,
  continuity; rendering/export out of scope.
- Actionability: 3 — every gap became a code change with a test.
- Weakest claim: F-ENGINES-02's "recursive deep research" breadth/depth
  benefit is upstream marketing copy without independent measurement.
- Not checked: end-to-end quality runs with a live model (no local Ollama in
  the test environment); commercial systems excluded by design.
