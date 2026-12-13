# Platform parity — build specification

**Evidence basis:** `docs/research/workflow-platform-parity/SYNTHESIS.md`
(claims F-PARITY-* in `docs/research/findings.yaml`).
**Overview:** `docs/plans/platform-parity.md`.
**Decision date:** 2026-12-13.

This spec turns the parity research into buildable items. P0 items close
correctness/robustness gaps that the archived evidence establishes
(F-PARITY-Q9-01, F-PARITY-Q10-01); P1 items close market-expectation gaps;
P2 items are designed-but-gated on demand signals. Each item names its
acceptance criteria and the claims it discharges.

## Non-goals (explicit)

- Connector-count race with Zapier/Make (F-PARITY-Q4-01 is a single-source
  vendor claim; breadth via HTTP/Code/Singer substrates instead).
- Queue-mode workers, multi-main failover, environments/RBAC (P2-8, gated).
- Enterprise iPaaS surface (EDI/API-management) — no buyer evidence.
- JavaScript code node (Python in-process-subprocess only, as shipped).

## P0-1 Durable human waits (approvals persist across restart)

*Discharges:* F-PARITY-Q6-01/Q6-02/Q6-03 → F-PARITY-Q9-01. LangGraph
checkpointed interrupts and Temporal replay both guarantee a paused flow
resumes from persisted state; Thuon's ApprovalStore is in-memory today.

Build:
- SQLite-backed approval store (`data/approvals.db`): id, message,
  created_at, timeout_s, on_timeout, decision, decided_at, decided_by.
  Pending approvals re-register their wait events on startup; a
  decision made while any run thread is blocked resolves it as today.
- Approvals UI page at `/approvals`: pending list with Approve/Reject
  buttons (multi-approver fields reserved, see P2-7), recent decisions
  history; notification bus deep-link points here (today it points at
  `/connectors`).
- `human_approval` node unchanged externally (message/timeout_s/
  on_timeout); timeouts computed from persisted created_at so a restart
  does not extend the wait.

Acceptance criteria:
1. Start a pipeline with `human_approval` (timeout 3600), restart the
   server, `GET /api/approvals` still lists it with correct age.
2. Approving from the UI page resumes the blocked run to completion.
3. Timeout fires at the original deadline across a restart.
4. Tests: store persistence round-trip, restart simulation, UI endpoint.

## P0-2 Execution inspector + event replay

*Discharges:* F-PARITY-Q3-02 (inspector), F-PARITY-Q3-01 (event sources).

Build:
- Run-detail view per pipeline run: ordered steps with resolved params,
  result, status (incl. skipped/stopped from `when`/windows), retries,
  delays, timings — assembled from checkpoint store + run payloads.
- Retry-from-step: resume endpoint that re-runs a pipeline from a chosen
  step with prior step results replayed from the checkpoint.
- Webhook event capture: every `POST /api/webhooks/<pipeline>` stores the
  payload (schema + secret presence, no secret value) in
  `data/webhook_events.db`; `POST /api/webhooks/<pipeline>/replay/<event_id>`
  re-executes the pipeline with that payload.
- Retention: capped rows per pipeline (default 100, oldest pruned) —
  storage sized from measured step-IO volume before enabling replay
  storage beyond the cap.

Acceptance criteria:
1. A webhook-triggered run is visible in the inspector with the exact
   payload and per-step results.
2. Replaying a captured event reproduces the run (same step results for
   deterministic steps) without the original caller.
3. Retry-from-step does not re-execute earlier steps (asserted via a
   counting fake capability in tests).

## P0-3 Uniform triggers per pipeline

*Discharges:* F-PARITY-Q2-01, F-PARITY-Q3-01.

Build:
- Pipeline-level `triggers:` block in YAML (and builder flow-inspector
  fields), independent of step shape:
  `triggers: [{type: webhook, secret: ..., respond: result},
              {type: schedule, spec: 'daily:08:00'}]`
- The webhook endpoint accepts pipelines whose trigger is declared
  top-level (today it requires a trigger step); the runner injects
  payload inputs identically in both forms.
- Schedule dialog on /pipelines already writes schedule rows; extend it
  to also offer "attach webhook trigger" showing the exact URL +
  secret field, copying the P0-2 capture behaviour.

Acceptance criteria:
1. A pipeline with only top-level `triggers.webhook` runs end-to-end via
   POST (200 sync / 202 immediate), secret enforced.
2. Step-form and top-level-form triggers behave identically (contract
   test with both shapes).
3. Trigger config survives builder save/load.

## P0-4 Flow version snapshots, diff, rollback

*Discharges:* F-PARITY-Q2-03 (Git-kept flows), F-PARITY-Q8-01 (change
management gating).

Build:
- Every builder Save (and API save) also writes a timestamped snapshot
  to `data/pipelines/.versions/<slug>/<epoch>.yaml` (+ layout).
- `GET /api/workflows/<slug>/versions` lists snapshots;
  `POST /api/workflows/<slug>/rollback/<version>` restores one as the
  live YAML (itself snapshot first).
- Builder: Versions dropdown in the load menu showing step-level diff
  summary vs current (added/removed/changed steps by name).

Acceptance criteria:
1. Two saves → two snapshots; rollback restores the first byte-for-byte
   (modulo YAML serialisation) and snapshots the pre-rollback state.
2. Diff summary names changed steps correctly in tests.

## P1-5 Polling sources + utility nodes

*Discharges:* F-PARITY-Q1-01, F-PARITY-Q4-01; polling cost model in
SYNTHESIS §Theoretical underpinnings.

Build:
- `poll_source` capability: HTTP poll with `interval_s`, change
  detection (etag/hash of JSON body), emits only new/changed payload;
  usable as a scheduled pipeline's first step or standalone. Document
  the cost equation in its help text (polls/day = 86400/Δ).
- `transform` capability: text (trim/case/split/join/replace/regex
  extract), date (parse/format/add), list (filter/map-pluck/sort/
  dedupe) operations as named methods — the Zapier Formatter/Make
  utility surface at Thuon scale.
- Singer taps documented as polling sources (sync with state) in the
  connectors Configure dialog help links.

Acceptance criteria: poll emits once per change (fake transport);
transform ops table-tested per method; cost/latency guidance in help.

## P1-6 Data tables + destinations

*Discharges:* F-PARITY-Q3-03 (destinations), matrix rows 19 (README).

Build:
- `data_table` capability: named SQLite tables with upsert/query methods
  (`put`, `get`, `list`, `delete`) usable as flow memory between runs.
- Pipeline top-level `destinations: [{type: webhook, url}, {type: file, path}]`
  executed after a successful run with the run payload; failures logged
  on the run record, never failing the run itself.

Acceptance criteria: table round-trip across runs; destination failure
does not fail the pipeline (test with unreachable URL).

## P2-7 Richer approval policies (gated on multi-approver demand)

*Design only until P0-1 ships and a second approver is needed.*
Extend approvals schema: `approvers[]`, policy `sequential|parallel|
first_response`, custom response options; decisions recorded per
approver; node params `approvers`, `policy`. Mirrors Power Automate
patterns (F-PARITY-Q5-01) at Thuon scale.

## P2-8 Environments/RBAC/workers (explicit non-goals for now)

*Discharges:* F-PARITY-Q8-01 boundary decision. Revisit only on a
multi-team or enterprise pilot signal. Until then: single-process
SQLite, local user, server-global credentials remain the architecture.

## Sequencing and testing

P0-1 → P0-2 → P0-3 → P0-4 (each independently shippable; P0-2's replay
storage depends on P0-3's trigger uniformity). P1-5/P1-6 parallel-safe.
Every item: failing tests first (builder/runner/API), implementation,
full suite green (`uv run pytest tests/ci thuon_platform/tests/ci -q`),
docs (`docs/CAPABILITY_CATALOG.md`, README counts) updated in the same
commit. Research return-trigger: after P0-1/P0-2 ship, re-verify
F-PARITY-Q9-01 against code and update the synthesis Depth review.
