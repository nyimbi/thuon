# Synthesis: Long-Form Document Generation with LLMs

**Date range:** original 2026-06-13; reviewed 2026-12-12 ·
**Audit trail:** [`../long-document-generation.md`](../long-document-generation.md) ·
**Sources:** [`sources/INDEX.md`](sources/INDEX.md) · **Claims:** `F-LONGDOC-*` in `../findings.yaml`

## Executive synthesis

Long documents (200+ pages) need hierarchical planning, consistency
enforcement, cross-reference resolution and a paged-media renderer. Thuon has
the engines (`core/document_engine.py`, `long_form_document_engine`) and
durable pipeline checkpointing; what remains unverified is whether each
researched technique is actually implemented as specified. Confidence: medium
(implementation exists; technique-by-technique audit outstanding).

## Problem framing

Question: what architecture produces book-length documents from small local
models? Chosen framing: hierarchical decomposition with per-section context
budgets, rather than one giant prompt (context limits make that infeasible).

## Historical context and evolution

| Period | Development | Why it mattered |
|---|---|---|
| 2022–2024 | Long-context models arrive (100K+ tokens) | Whole-document drafting becomes possible but inconsistent |
| 2024–2025 | Hierarchical planning + self-consistency | Reliability via decomposition beats raw context |
| 2025–2026 | Paged-media rendering maturity (WeasyPrint, Typst) | Print-quality PDF from structured sources |

## Theoretical underpinnings

Consistency is a global property; generation is local. A document of `n`
sections drifts unless each section conditions on a shared outline/state —
formally, error compounds as `O(n)` independent samples vs `O(1)` shared-state
conditioning. Checkpointing turns a quadratic-cost rerun into `O(remaining)`.

## SOTA synthesis

| Practice | Evidence | Thuon today |
|---|---|---|
| Hierarchical outline → sections | this research | `long_form_document_engine` |
| Durable per-step checkpointing | pipeline checkpoint store | implemented |
| HTML/CSS paged media (WeasyPrint) | archived docs | `document_engine` renderers |
| Declarative charts (Vega-Lite) | archived schema | `diagram_generator` (Mermaid) |

## Contested and open questions

- LaTeX vs HTML/CSS paged media for books — unsettled; both archived, neither
  adopted exclusively.
- Whether self-consistency voting helps prose quality — asserted in the
  original research, not yet measured here.

## Implications for design

From the checkpointing finding: every long-running capability must be
resumable. From the renderer finding: content is structured markdown first,
rendering second.

## Gaps and next research

- Section-by-section audit of the researched techniques against
  `long_form_document_engine`. Re-review trigger: that audit is scheduled.
