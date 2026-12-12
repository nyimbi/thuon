# Deep Research: `data_integrator`

**Question:** Does Thuon's `DataIntegrator` upgrade match current SOTA for
designing data-integration plans, and what is still missing?

**Date:** 2026-12-12 · **Protocol:** [../../PROTOCOL.md](../../PROTOCOL.md) ·
**Sources:** [`sources/INDEX.md`](sources/INDEX.md)

## Sub-questions

1. How do SOTA tools model schema discovery and schema change?
2. How is ingestion state (incremental cursors, write modes) represented?
3. How are credentials handled in connector specs?
4. What does data quality mean in 2026, and is it checkable rather than prose?

## Findings

**1. Schema is a contract, not a snapshot.** dlt applies a contract per
entity (tables, columns, data_type) with modes `evolve`, `freeze`,
`discard_row`, `discard_value`; a contract can freeze columns while letting
new tables through. Our `schema_discovery` only lists table names, field names
and a count estimate — no field types, nullability, or contract policy.
[`01-dlthub-schema-contracts.html`]

**2. Ingestion state belongs to the framework.** dlt persists incremental
cursor state in the destination (`_dlt_pipeline_state`) and exposes write
dispositions (append / replace / merge), so a pipeline is defined by
`cursor_field`, `primary_key` and `write_disposition`, not by a prose
"sync strategy". Our output has a free-text `sync_strategy` and no state
contract. [`06-pipecode-dlt-load-modes.html` (captured; text extraction blocked),
`01-dlthub-schema-contracts.html`]

**3. Secrets are declared as secret fields.** Airbyte's connector spec marks
credential fields with `airbyte_secret: true` so they are obfuscated in the UI
and API, rather than passing values around. Our recursive redaction is aligned
with the principle, but the output only reports redacted paths; it should hand
back *references* (environment-variable names), never values.
[`02-airbyte-connector-specification.html`]

**4. Data quality in 2026 is two layers: gates and smoke detectors.** Gates
assert rules and block bad data (Great Expectations / GX Core, Soda Core, dbt
tests, Pandera, Deequ); smoke detectors learn baselines and alert on drift
(Elementary, Monte Carlo, Anomalo). Most teams need both. Our
`data_quality_assessment` is LLM prose, which is neither.
[`04-bruin-data-quality-tools-2026.html`, `05-datakitchen-o11y-landscape.html`]

**5. Observability has a fixed vocabulary.** Freshness, volume, schema change,
distribution anomalies and lineage are the canonical dimensions. Our
`monitoring_metrics` is free text, so it cannot be wired to a monitor.
[`05-datakitchen-o11y-landscape.html`]

## Gap analysis vs the current implementation

| Gap | Evidence | Severity |
|---|---|---|
| No schema contract or field types | finding 1 | High |
| No stream state contract (cursor, keys, write mode) | finding 2 | High |
| Secret references not emitted | finding 3 | Medium |
| Quality output not checkable (no gate/anomaly split) | finding 4 | High |
| Monitoring not mapped to the observability taxonomy | finding 5 | Medium |

## Decisions

1. Extend the plan output with `schema_contract` (`tables`, `columns`,
   `data_type` → one of the dlt modes), `stream_contracts`
   (`name`, `fields[{name,type,nullable}]`, `cursor_field`, `primary_key`,
   `write_disposition`) and `quality_checks`
   (`type ∈ {not_null, unique, accepted_values, range, row_count, freshness}`,
   with severity).
2. Map `monitoring_metrics` onto the fixed dimensions
   `freshness | volume | schema | distribution | lineage`.
3. Emit `required_secret_env_vars` derived from redacted paths
   (e.g. `THUON_DATASOURCE_PASSWORD`), never the values.
4. Keep `simulated: true`; Thuon designs plans, dlt/Airbyte execute them.

## Rejected options

- **Claiming a real connection.** The capability never connects; a simulated
  status must stay labelled.
- **Returning secrets encrypted in the plan.** Any secret in output can leak
  through logs; environment-variable references only.
- **Vendoring Soda Core.** It moved to the Elastic Licence 2.0 in 2026;
  GX Core / Pandera semantics (Apache-2.0 / MIT) are the safe reference.

## Open questions / next pass

- Validate the dlt contract-mode mapping against its API docs (one source
  captured; the load-modes page did not extract).
- Implement findings 1–3 in `DataIntegrator` with tests, then re-run this
  protocol on `workflow_automator`.
