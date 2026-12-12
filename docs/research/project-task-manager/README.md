# Deep Research: `project_task_manager`

**Question:** What does SOTA project management model that Thuon's
`ProjectTaskManager` does not, and what should it adopt?

**Date:** 2026-12-12 · **Protocol:** [../../PROTOCOL.md](../../PROTOCOL.md) ·
**Sources:** [`sources/INDEX.md`](sources/INDEX.md)

## Sub-questions

1. What is the unit of work, and is it hierarchical?
2. How is work scheduled (dependencies, durations, critical path)?
3. How is progress visualised (states, cycles, boards)?
4. What makes the output usable by other tools?

## Findings

**1. The unit of work is a hierarchical work package.** OpenProject's model is
the work package, shown with GitHub tabs, boards and Gantt scheduling. Plane
organises issues, cycles and modules into a roadmap. Our tasks are flat with no
parent/child relation, so an epic cannot contain stories.

**2. Scheduling is dependency + duration, not a list.** OpenProject advertises
"project planning and scheduling with Gantt charts", which requires task
dependencies and durations to compute a schedule. We repair dependencies but
never use them for scheduling: no blocked state, no critical path.

**3. Progress is grouped into cycles and state groups.** Plane runs "cycles"
with burn-down charts; OpenProject has Kanban, Scrum and SAFe boards. Our
statuses are a flat whitelist with no Kanban state group and no cycle field.

**4. API-first is the norm.** Vikunja publishes OpenAPI docs; Taiga maintains a
documented API reference. Output should be a spec another tool can ingest, not
prose.

## Gap analysis

| Gap | Evidence | Severity |
|---|---|---|
| No hierarchy (epic → story → task) | finding 1 | High |
| No blocked-by state or critical path | finding 2 | High |
| No Kanban state groups | finding 3 | Medium |
| Assignees not validated against the team | finding 4 | Medium |

## Decisions

1. **Hierarchy:** tasks carry `parent_task_id`, validated (must exist, not
   self, acyclic; invalid links dropped with a warning), exported as
   `task_hierarchy: {parent: [children]}`.
2. **State groups:** every task gets a Kanban group
   (`unstarted | started | completed`) derived from its status.
3. **Blocked-by:** a task is blocked by each dependency whose status is not
   `done`; `blocked_tasks` lists them.
4. **Critical path:** longest dependency chain by estimated hours, computed
   after cycle repair, exported as `critical_path` and `critical_path_hours`.
5. **Assignee validation:** an assignee that matches no team member produces a
   warning (matched case-insensitively by containment).

## Rejected options

- **Building a full board/Gantt UI in the capability.** The capability emits
  the plan; the Flask UI renders it.
- **Trusting the model's task order.** Order comes from the repaired DAG.
- **Dropping tasks with bad parents.** The task survives without the parent;
  only the link is dropped.

## Open questions / next pass

- Whether cycles/sprints should be a first-class field validated against a
  cycle list (Plane's model).
- The remaining tranche-1 research queue is complete; the next work is the
  broader thin-capability tranches.
