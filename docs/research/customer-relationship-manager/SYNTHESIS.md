# Deep Research: `customer_relationship_manager` — Synthesis

**Date:** 2026-12-12 · **Audit trail:** [`README.md`](README.md) ·
**Sources:** [`sources/INDEX.md`](sources/INDEX.md) · **Claims:** `F-CRM-*` in `../findings.yaml`

## Executive synthesis

SOTA CRMs are object graphs with identity resolution; our flat profile was
neither. It now carries an identity block with a dedupe key, duplicate lookup,
stage probability with forecast value, and an activity timeline. Confidence:
medium-high (primary repo READMEs; feature depth inferred from positioning).

## Problem framing

Question: what do SOTA open-source CRMs model that Thuon's profile generator
does not? Rejected framings: (1) compare full CRM products — Thuon is a
capability, not a platform; (2) focus on UI — irrelevant to a JSON profile.

## Historical context and evolution

| Period | Development | Why it mattered |
|---|---|---|
| 2000s | SugarCRM/Vtiger record-centric CRMs | Account/contact/opportunity entities |
| 2010s | EspoCRM/SuiteCRM API-first platforms | Custom entities, REST surfaces |
| 2023–2026 | Twenty objects/views/workflows as code | Extensibility as a primitive |

## Theoretical underpinnings

Identity resolution is record linkage: two records are the same entity when
their key attributes match under a similarity threshold. A shared domain
(gmail.com) has low discriminative power (Shannon information ≈ log2 of the
population sharing it), so the domain is a dedupe *hint*, never the identity.
Pipeline stage probability is a calibrated prior over `P(won | stage)`;
forecast value = `Σ opportunity_value × P(stage)`.

## SOTA synthesis

| Frontier practice | Common practice | Vendor claim | Thuon now |
|---|---|---|---|
| Object graph with custom objects (Twenty) | Entities + REST (EspoCRM) | "AI CRM" | stable identity + dedupe key |
| Duplicate detection as a feature | manual dedupe | auto-dedupe | `possible_duplicates` lookup |
| Stage-weighted forecasting | stage lists | pipeline AI | `stage_probability` + forecast value |
| Activity timeline on every record | notes fields | engagement scores | `activity_timeline[profile_created]` |

## Contested and open questions

- Merge vs flag on duplicates — we flag; merging destructively is rejected
  (see README).
- Whether probability should be learned from Thuon's own win data (feedback
  store) rather than fixed constants — open; the constants are the documented
  prior.

## Implications for design

From F-CRM-02: emit stable keys the store can join on instead of embedding a
graph. From F-CRM-01: objects/views/workflows are the platform's job, not this
capability's.

## Gaps and next research

- Learn stage probabilities from `feedback_store` outcomes. Re-review trigger:
  ≥ 50 recorded outcomes for calibration.
