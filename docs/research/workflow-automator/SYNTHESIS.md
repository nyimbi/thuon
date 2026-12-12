# Deep Research: `workflow_automator` — Synthesis

**Date:** 2026-12-12 · **Audit trail:** [`README.md`](README.md) ·
**Sources:** [`sources/INDEX.md`](sources/INDEX.md) · **Claims:** `F-WORKFLOW-*` in `../findings.yaml`

## Executive synthesis

SOTA workflow engines agree on three things our plan previously lacked:
structured retries, durable checkpointed state, and first-class human approval
steps. Thuon's `WorkflowAutomator` now emits all three plus a validated
dependency DAG. Confidence: high (four primary repo sources converge).

## Problem framing

Question: what do SOTA workflow engines model that Thuon's workflow designer
does not? Rejected framings: (1) evaluate n8n-style visual editors — irrelevant
to a JSON spec emitter; (2) evaluate execution engines — this capability
designs specs, Temporal/Windmill execute them.

## Historical context and evolution

| Period | Development | Why it mattered |
|---|---|---|
| 2019 | Temporal durable execution popularises event-sourced workflows | State survives failure; retries are automatic |
| 2020–2023 | Prefect/Airflow task-flow APIs | Retries, caching, dependencies as code |
| 2023–2026 | Windmill/n8n code-first self-hosted platforms | Git-synced flows, approval suspends workers |

## Theoretical underpinnings

A workflow is a DAG of activities with at-least-once delivery. Retry safety
requires an idempotency key per step: `key = workflow:step:name` (stable across
retries). Expected cost grows as `E[cost] = Σ_step cost_step × (1/(1-p_fail))`
under independent retries — hence bounded attempts and backoff caps. A cycle in
`depends_on` makes scheduling undefined, so cyclic graphs are rejected to
declared order with a warning rather than silently executed.

## SOTA synthesis

| Frontier practice | Common practice | Vendor claim | Thuon now |
|---|---|---|---|
| Durable event-sourced state (Temporal) | Job queue in Postgres (Windmill) | "never lose work" | `checkpoint` flags + idempotency keys |
| Structured retry policies (Prefect) | Try/except wrappers | "automatic retries" | retry object, clamped 1–10 |
| `waitForApproval` suspends worker | email approvals | "human in the loop" | approval steps detected + checkpointed |
| Dependency DAGs with branching | linear scripts | visual editors | topological ordering, entry/terminal steps |

## Contested and open questions

- Fixed vs exponential backoff defaults — unsettled in general; exponential
  chosen because transient-error recovery is typically superlinear.
- Whether decisions should compile to branch edges (n8n-style) rather than a
  side table — left as a spec shape question (see README).

## Implications for design

From F-WORKFLOW-01/02: retries are data, executed by the runner checkpointing
steps (`pipeline_checkpoint_store`). From F-WORKFLOW-03: approval is a step
type, not a note. From F-WORKFLOW-04: ordering comes from the DAG.

## Gaps and next research

- Compile `decision_nodes` into explicit edges; derive `checkpoint` from write
  actions, not only approvals. Re-review trigger: portable spec v3.
