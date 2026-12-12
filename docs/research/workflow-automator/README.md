# Deep Research: `workflow_automator`

**Question:** What does SOTA workflow automation model that Thuon's
`WorkflowAutomator` does not, and which of those should the capability adopt?

**Date:** 2026-12-12 · **Protocol:** [../../PROTOCOL.md](../../PROTOCOL.md) ·
**Sources:** [`sources/INDEX.md`](sources/INDEX.md)

## Sub-questions

1. How are steps, retries and failure handling represented?
2. How is durability/state modelled?
3. How are human approvals handled?
4. How are dependencies and ordering expressed?

## Findings

**1. Retries are structured, not prose.** Prefect advertises retries as a first-class
feature alongside scheduling, caching and dependencies; Temporal retries failed
operations automatically as part of durable execution. Our upgrade filled a
*string* default ("exponential backoff, max 3 attempts"), which cannot be
executed or validated. [`03-temporal-readme.md`, `04-prefect-readme.md`]

**2. Durability is the core abstraction.** Temporal calls itself a *durable
execution platform*: workflow state survives failures and is resumed. Windmill
keeps all workspace state and its job queue in PostgreSQL, with stateless
workers pulling jobs. Our plan has no checkpoint/state contract at all.
[`03-temporal-readme.md`, `01-windmill-readme.md`]

**3. Human approval is a first-class step.** Windmill's `waitForApproval`
suspends the workflow and releases the worker (`const approval = await
waitForApproval({ timeout: 3600 })`). n8n describes human approvals as part of
the multi-step workflow model. We only validate decision branches.
[`01-windmill-readme.md`, `02-n8n-readme.md`]

**4. Ordering and branching are explicit.** Prefect flows handle dependencies
and branching logic; Windmill runs each task as its own job with its own logs.
Our steps have no dependency field, so ordering is only the list order.

## Gap analysis

| Gap | Evidence | Severity |
|---|---|---|
| Retry policy is a string | finding 1 | High |
| No checkpoint/durability hint | finding 2 | High |
| No approval step semantics | finding 3 | Medium |
| No dependency graph / ordering validation | finding 4 | High |
| No per-step idempotency key | finding 2 (durable retries) | Medium |

## Decisions

1. `retry_policy` becomes an object: `{max_attempts (1–10), backoff
   (fixed|linear|exponential), initial_delay_seconds (0–3600), retry_on}`;
   a string from the model is preserved as `note` and defaults are used.
2. `error_handling` becomes `{on_error: stop|continue|branch, fallback_step,
   notify}`; `fallback_step` must reference an existing step.
3. Each step gets `timeout_seconds` (1–86400, default 300), `checkpoint` (true
   for approval/irreversible steps) and an `idempotency_key`
   (`workflow_id:step_number:step`).
4. `depends_on` is normalised, unknown targets dropped, steps topologically
   ordered, cycles reported and left in declared order. Output exposes
   `entry_steps`/`terminal_steps`.
5. Approval steps are detected from the action type and flagged
   `requires_approval: true, checkpoint: true`.
6. `portable_spec` moves to version 2 carrying retries, timeouts, error policy
   and idempotency keys.

## Rejected options

- **Executing the workflow inside the capability.** Thuon designs specs; the
  runner/dedicated orchestrator executes them.
- **Inventing a state store.** Checkpointing belongs to the pipeline runner,
  which already has `pipeline_checkpoint_store`; the workflow only marks which
  steps need it.
- **Trusting the model's retry text.** Unparseable policies degrade to
  defaults with a note.

## Open questions / next pass

- Whether `checkpoint` should be derived from action type (e.g. anything that
  writes) rather than only approvals.
- Whether decisions should be compiled into explicit `branch` edges in the
  portable spec (n8n-style) instead of a side table.
