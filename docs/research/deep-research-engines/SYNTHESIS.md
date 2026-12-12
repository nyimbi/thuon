# Deep Research: the two engines — Synthesis

**Date:** 2026-12-12 · **Audit trail:** [`README.md`](README.md) ·
**Sources:** [`sources/INDEX.md`](sources/INDEX.md) · **Claims:** `F-ENGINES-*` in `../findings.yaml`

## Executive synthesis

Both engines already implement the SOTA shapes — decomposition, parallel
evidence, self-consistency voting, hierarchical planning with continuity — so
the gaps were honesty and bounds, not architecture. `deep_researcher` labelled
parse failures `success` and swallowed source failures; `long_form_document_
engine` accepted empty topics and unbounded page targets. Both are fixed and
tested. Confidence: high (measured from code; external systems corroborate the
shapes).

## Problem framing

Question: do `deep_researcher` and `long_form_document_engine` match current
SOTA for local-model research and long-form generation? Chosen framing:
benchmark against open-source systems under the same constraints. Rejected:
commercial deep-research products (different model tier).

## Historical context and evolution

| Period | Development | Why it mattered |
|---|---|---|
| 2022 | Self-consistency (Wang et al.) | Majority-vote over sampled reasoning beats greedy decoding |
| 2023 | GPT-Researcher planner/execution agents | Plan → parallel gather → publish becomes the open-source pattern |
| 2024 | STORM (Stanford): perspective-guided questions + outline | Pre-writing/writing split with citations |
| 2025–2026 | TreeWriter, hierarchical manuscript systems | Outline-first planning with continuity context |

## Theoretical underpinnings

Self-consistency: sample `k` reasoning paths, marginalise to the most
consistent answer; error falls as `O(1/√k)` only for independent samples —
correlated small-model samples gain less, which is why Thuon pairs voting with
an external critic. Long-form coherence: shared outline state conditions every
section, turning `O(n)` independent drift into `O(1)` shared-state error.
Critical path and checkpointing identities carry over from the workflow
research: resumable generation costs `O(remaining)`, not `O(total)`.

## SOTA synthesis

| Practice | Evidence | Thuon today |
|---|---|---|
| Perspective-guided questions (STORM) | archived README | academic/phd decomposition |
| Planner → parallel gather → publish (GPT-Researcher) | archived README + multi-agent doc | agent loop + phases |
| Self-consistency voting | paper abstract (archived) | pyramid N=3, claim voting |
| Hierarchical outline + continuity (TreeWriter et al.) | archived paper + repos | long-form plan + entity state + rolling context |
| Honest degraded labelling | PFCT protocol | **fixed in both engines** |
| Bounded inputs | — | **fixed: query/topic required, pages clamped** |

## Contested and open questions

- Whether recursive breadth/depth exploration (GPT-Researcher's headline
  claim) measurably helps — upstream marketing without independent benchmarks;
  recorded as the weakest claim (F-ENGINES-02 caveat).
- Whether N=3 voting helps prose (vs reasoning answers) — asserted in Thuon's
  design, not measured here.

## Implications for design

From F-ENGINES-03: keep voting but pair it with critique (already done).
From F-ENGINES-05/06: parse failures are `degraded`, never `success`; inputs
are bounded at the boundary. From F-ENGINES-01/04: the pre-writing/writing and
outline/continuity shapes are converged practice — keep them.

## Gaps and next research

- No live-model benchmark run (no local Ollama in the test environment);
  quality deltas vs STORM/GPT-Researcher are unmeasured.
- Re-review trigger: a benchmark harness exists, or a depth level changes.
