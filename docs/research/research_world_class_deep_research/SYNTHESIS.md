# Synthesis: World-Class Deep Research Architecture

**Date range:** original 2026-06-13; reviewed 2026-12-12 ·
**Audit trail:** [`../research_world_class_deep_research.md`](../research_world_class_deep_research.md) ·
**Sources:** [`sources/INDEX.md`](sources/INDEX.md) · **Claims:** `F-DEEPRES-*` in `../findings.yaml`

## Executive synthesis

Consulting-grade research is answer-first synthesis over a MECE issue tree,
opened with SCQA. Thuon's `deep_researcher` and `consulting_research_engine`
implement the depth ladder (quick → phd) and the consulting pipeline
(SCQA → MECE → evidence → hypotheses → pyramid). The methodology claims in the
original note were never given URLs; they are recorded here as bibliographic
references with status `unresolved` until re-verified against current
literature. Confidence: medium on implementation, low on the methodology
citations (see Limitations).

## Problem framing

Question: what makes consulting research world-class, and can a small local
model reach it by orchestration? Chosen framing: structure compensates for
model size (decompose, gather, vote, critique), rather than scaling the model.

## Historical context and evolution

| Period | Development | Why it mattered |
|---|---|---|
| 1973 | Minto's Pyramid Principle formalised at McKinsey | Answer-first structuring becomes doctrine |
| 1980s–2000s | SCQA + MECE issue trees standardised | Hypothesis-driven casework |
| 2023–2026 | Deep-research systems (search + synthesis loops) | Evidence-first generation at scale |

## Theoretical underpinnings

MECE is a partition constraint: branches must be disjoint and exhaustive, so
`Σ P(branch_i) = 1` over the hypothesis space. Pyramid synthesis inverts
induction: the governing thought is stated first, then grouped supporting
arguments, then evidence — minimising reader search cost. Self-consistency
(N=3 majority vote) reduces variance as `O(1/√N)` for independent samples,
which small-model orchestration is not — hence the external-critic stage.

## SOTA synthesis

| Practice | Evidence | Thuon today |
|---|---|---|
| Pyramid/SCQA/MECE structuring | Minto (bibliographic, unverified) | `consulting_research_engine` stages 1–7 |
| Depth ladder to systematic review | this research | `deep_researcher` quick→phd |
| Competing-hypothesis testing | this research | stage 4 hypothesis tests |

## Contested and open questions

- Whether MECE validation by the same model that generated the tree is worth
  anything (it validates its own assumption) — genuinely unsettled; recorded
  as unresolved in findings.

## Implications for design

From F-DEEPRES-01/02: structure first, evidence second, verdict last. The
depth-review stage of the research protocol (v3 §9) is the same discipline
applied to the research itself.

## Gaps and next research

- Re-verify the methodology citations against current literature with archived
  sources. Until then F-DEEPRES-* stay `unresolved`. Re-review trigger: that
  re-verification pass.
