# Keeping the architecture clean as capabilities grow

Context: ~40 life/business capabilities queued in
`everyday-life-capabilities.md` on top of today's 159. Diagnosis of
current pressure points (2026-12-15): `interfaces/web_app.py` is
7,064 lines holding the central `CAPABILITY_REGISTRY` *and* all routes;
129 capability files, 74 core modules; caps access
`CompanyProfile._kb` privately at ~25 sites; two scheduler modules
(`core/scheduler.py`, `core/job_scheduler.py`); `core/notification_bus`
exists but is barely consumed; the registry declares only each cap's
default method (builder-only methods are invisible — the notebook
discoverability bug).

## Principles

1. **One way to add a capability.** Module in `capabilities/<name>.py`
   (or `<domain>/` package when a domain grows past ~4 caps), class
   with orchestration-thin methods, engine logic in `core/` when
   non-trivial (notebook pattern: `_synthesize_script` extraction).
   Manifest (`name, description, category, methods+params, effects:
   read|write|irreversible, deps`) declared *in the module*; the
   registry becomes a generated index scanned at startup. One source
   of truth kills registry drift; MCP server, builder introspection
   and the capability page all consume the same manifest — new caps
   get pipeline/UI/MCP exposure for free.
2. **Layering, enforced.** interfaces (HTTP/UI) → capabilities
   (application services) → core (domain services + stores). Caps
   never import interfaces; interfaces contain no business logic;
   core never imports caps (pipeline shim excepted, documented).
   Routes that currently embed logic (document import, wearable
   actions) move behind caps/core services as touched.
3. **Shared domain entities in core/, consumed thinly.** The queued
   life caps must not each invent reminders, people, or stores. Build
   once in `core/`: deadlines/reminders, people graph, household,
   watches (responsibility entity), agent notes, approvals +
   auto-review. New caps are mostly orchestration over these —
   this is the main defence against 40 caps becoming 40 silos.
4. **One store per entity type, one pattern.** SQLite via the
   vector_store pattern (env-overridable path `THUON_*_DB`, atomic
   tmp+rename writes, lock wrapper, in-place migration); JSON only
   for small registries (notebooks.json precedent). No cap creates
   ad-hoc data files. Public APIs on singletons — add
   `CompanyProfile.all_chunks()/chunks_by_source()` and retire
   private `_kb` access behind a grep gate.
5. **One background mechanism.** All scheduling through
   `job_scheduler` (merge/absorb `core/scheduler.py`); all outbound
   notices through `notification_bus`; all side-effecting executions
   through the approvals/auto-review chokepoint (the
   `run_capability` dispatch + pipeline shim are the natural seams).
   Caps never spawn private threads, loops, or notifiers.
6. **Effects are classified in the manifest.** read / reversible-write
   / irreversible. Irreversible requires approval or a scoped
   standing rule — enforced at dispatch, not per-cap honour system.
7. **UI by domain, not by cap.** One page per domain (notebook page
   pattern); the generic capability page renders from the manifest.
8. **Fitness functions in CI** (extend `test_catalog_coverage.py`):
   manifest ↔ signature match; every cap has tests; no cap imports
   `interfaces`; no private cross-module access (`._kb`, `._dir`
   outside owner); cap files over ~800 lines must split engine into
   `core/`; catalog/README counts auto-derived, never hand-bumped.

## Migration path (incremental, behaviour-preserving)

1. Extract `CAPABILITY_REGISTRY` + `_CATEGORY_MAP` from `web_app.py`
   into `core/registry.py`; web_app imports it. (Mechanical, tested.)
2. Manifest-in-module: generate registry by scanning; assert equality
   with the extracted dict in tests; then delete the hand dict.
3. Public KB API on CompanyProfile; migrate the ~25 `._kb` call sites;
   add the grep gate.
4. Merge the two schedulers; route situation_picture/notifications
   through `notification_bus` consistently.
5. Split `web_app.py` routes into per-area blueprints as each area is
   next touched (kb/notebook, connectors, terminals, pipelines) —
   no big-bang rewrite.
6. Capability intake checklist per new cap: domain research →
   spec in `docs/specs/` → plan → cap + manifest + core service if
   shared → tests (incl. architecture gates) → UI entry via manifest.
   Deprecation: manifest flag hides from listings, pipeline compat kept.

## Status audit (2026-12-15, after migration steps 1–5 + caps tranche)

| # | Principle | State | Evidence / remaining gap |
|---|---|---|---|
| 1 | One way to add a cap (manifest-in-module) | **Enacted** | Every manifest declares `category` + `builder`; `CATEGORY_MAP` (core/registry.py) and `_BUILDER_METHOD_CAPS` (web_app.py) are derived from manifests — snapshot-equal to the previous hand lists before deletion. New cap = one file. Fitness asserts both fields on every manifest. |
| 2 | Layering interfaces→caps→core | **Enacted** | Import direction fitness-enforced. ALL route groups live in `interfaces/route_modules/` blueprints (kb, approvals, demo, runs, auth, chat, terminals, connectors, pipelines/workflow/triggers, workspace) registered from create_app via a shared ctx; web_app.py (7,064→~900 lines) is factory wiring + core dispatch only. URL map verified identical to pre-extraction baseline (211/211). |
| 3 | Shared domain entities in core/ | **Enacted** | deadlines, watches, people (personal_crm), household, agent_notes built with caps over them; watch runs append agent notes; scoped approvals + generalized auto-review in core/effects_policy + approvals rules. |
| 4 | One store pattern | **Enacted** | KB chunk store migrated JSON→SQLite in place (transactional, legacy migration tested); all new stores follow the pattern (env-relocatable path, lock, WAL); public CompanyProfile API. Notebook memberships migrated notebooks.json → dual-mode store (core/notebooks.py, PG in cutover mode, JSON kept as mirror). |
| 5 | One background mechanism | **Enacted** | One scheduler (JobStore/JobRunner, builtins as rows); system-originated notifications publish via notification_bus — Telegram is a bus subscriber (core.telegram.handle_notification), approvals publish once with structured data. |
| 6 | Effects classified in manifest | **Enacted** | All 166 manifests declare effects (30 read / 110 write / 23 irreversible + per-method overrides); enforced at ALL dispatch seams sharing `_effects_gate`: HTTP run_capability, chat `_execute_tool`, pipeline `_CapProxy`, and MCP `tools/call` (irreversible executions create a durable approval and fail without executing; standing rules let them run; always-you blocked). Kill-switch env documented. |
| 7 | UI by domain | **Enacted** | Domain pages: /notebook and /personal (expiry radar, SR due+grade, price watches, watches, occasions, household); generic capability page renders from manifest for the long tail. |
| 8 | Fitness functions in CI | **Enacted** | 8 gates: registry load, manifest↔signature, category/builder fields, effects declared, layering imports, private-access, tested-caps (explicit grandfather), size rule >800 lines (explicit grandfather: notebook, long_form, consulting). |

Close-out order: (a) manifest `category` + `builder` fields deriving
CATEGORY_MAP/_BUILDER_METHOD_CAPS, (b) `effects` field + dispatch
enforcement for irreversible caps, (c) size-rule gate with explicit
grandfather list, (d) blueprint split as areas are touched,
(e) remaining core entities (people graph, household, agent notes).

## Explicitly not doing

Microservices, a general event bus, or a plugin marketplace: Thuon is
a single-user local process; in-process calls with clean module
boundaries give the evolvability without the operational cost.
Clean architecture here = contracts + layering + fitness tests,
not distribution.
