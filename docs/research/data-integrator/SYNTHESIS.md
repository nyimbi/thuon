# Deep Research: `data_integrator` — Synthesis

**Date:** 2026-12-12 · **Audit trail:** [`README.md`](README.md) ·
**Sources:** [`sources/INDEX.md`](sources/INDEX.md) · **Claims:** `F-DATAINTEGRATOR-*` in `../findings.yaml`

## Executive synthesis

A data-integration plan is not prose: SOTA tools express it as a schema contract
(dlt), a connector spec with secret fields (Airbyte), typed quality checks, and
a fixed observability vocabulary. Thuon's `DataIntegrator` now emits all four.
Confidence: high on the contract shapes (dlt/Airbyte primary docs), medium on the
quality-tool landscape (secondary analyses).

## Problem framing

Question: does the upgraded `DataIntegrator` match SOTA for designing
integration plans? Rejected framings: (1) treat it as a generic "ETL helper"
LLM prompt — loses the contract/state semantics that make plans executable;
(2) actually connect to sources — out of scope and dangerous; plans are
designed here, executed by dlt/Airbyte.

## Historical context and evolution

| Period | Development | Why it mattered |
|---|---|---|
| 2017–2020 | Singer spec (Stitch) standardises taps/targets | CLI/JSON protocol separated extraction from loading |
| 2020–2023 | Airbyte catalog + connector spec | Declarative stream/sync-mode model, secret-field annotation |
| 2023–2026 | dlt schema contracts + state in destination | Contracts become enforceable; incremental state lives with the data |

## Theoretical underpinnings

Schema evolution is a lattice problem: a contract mode is a policy on schema
change (evolve ⊑ discard_value ⊑ discard_row ⊑ freeze in strictness). A stream
contract is a tuple `(name, fields, cursor, keys, disposition)`; incremental
loading is sound iff the cursor is monotone and the disposition matches the
idempotency requirement (append tolerates replays, merge requires keys).

## SOTA synthesis

| Frontier practice | Common practice | Vendor claim | Thuon now |
|---|---|---|---|
| dlt schema contracts per entity | Airbyte spec + catalog | "auto schema" | `schema_contract` + `stream_contracts` |
| Credential fields as secret references | env vars | vault integration | `required_secret_env_vars` (references only) |
| Gates + smoke detectors | hand-written SQL tests | ML observability | `quality_checks` typed checks |
| Fixed observability dimensions | ad-hoc metrics | dashboards | monitoring mapped to freshness/volume/schema/distribution/lineage |

## Contested and open questions

- Which quality engine to check against (GX Core vs dbt tests vs Pandera) —
  unsettled; settled by executing checks, not by prose.
- Whether `discard_value` is ever acceptable for financial data — both sides
  recorded in the README; default stays `evolve` with a warning path.

## Implications for design

From F-DATAINTEGRATOR-01: the plan must carry a contract, not a snapshot.
From F-DATAINTEGRATOR-03: quality output must be checkable rules. From
F-DATAINTEGRATOR-04: monitoring keys are the five observability dimensions.

## Gaps and next research

- Validate contract modes against dlt's API docs (one load-modes source did not
  extract). Re-review trigger: dlt ≥ 1.0 contract changes, or GX Core 1.x
  adoption decision.
