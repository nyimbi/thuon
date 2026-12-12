# Deep Research: `project_task_manager` — Synthesis

**Date:** 2026-12-12 · **Audit trail:** [`README.md`](README.md) ·
**Sources:** [`sources/INDEX.md`](sources/INDEX.md) · **Claims:** `F-PROJ-*` in `../findings.yaml`

## Executive synthesis

SOTA project tools model work as a hierarchy of work packages with a dependency
DAG, Kanban state groups and a computable critical path. The capability now
emits all four. Confidence: medium-high (primary READMEs; Plane's cycle
semantics are marketing-shaped).

## Problem framing

Question: what does SOTA project management model that a flat task list does
not? Rejected framings: (1) build a board/Gantt UI inside the capability —
the Flask UI renders; the capability emits the plan; (2) trust the model's
ordering — ordering comes from the repaired DAG.

## Historical context and evolution

| Period | Development | Why it mattered |
|---|---|---|
| 1950s | CPM/PERT (DuPont, US Navy) | Critical path from dependencies + durations |
| 1990s–2000s | Microsoft Project, OpenProject work packages | Gantt scheduling as the plan of record |
| 2020s | Plane/Vikunja issue trackers | Cycles, modules, API-first plans |

## Theoretical underpinnings

Critical path: with durations `d_i` and precedence edges, the earliest finish
`EF(v) = d_v + max(EF(u) for u ∈ pred(v))` (0 if no predecessors); the critical
path is the chain achieving `max EF`. Complexity O(V + E) by topological order.
A cycle in the dependency graph makes EF undefined — hence cycle repair before
scheduling. Hours are conserved: `total = Σ d_i` over all tasks regardless of
ordering.

## SOTA synthesis

| Frontier practice | Common practice | Vendor claim | Thuon now |
|---|---|---|---|
| Work-package hierarchy (OpenProject) | Flat task lists | AI planning | validated `parent_task_id` + `task_hierarchy` |
| Gantt scheduling on a DAG | due dates by hand | smart scheduling | `critical_path` + hours, `blocked_by` |
| Cycles/sprints with burn-down (Plane) | ad-hoc deadlines | velocity AI | Kanban `state_group` per task |
| API-first plans (Vikunja OpenAPI) | export CSV | integrations | structured plan dict |

## Contested and open questions

- Cycles as a first-class validated field — deferred; state groups landed
  first (see README).

## Implications for design

From F-PROJ-01: hierarchy is validated and exported. From F-PROJ-02: progress
is grouped, not a single status word. From the critical-path identity:
`critical_path_hours ≤ estimated_total_hours` always.

## Gaps and next research

- Cycle/sprint modelling and burn-down. Re-review trigger: Plane's cycle model
  is adopted in the UI.
