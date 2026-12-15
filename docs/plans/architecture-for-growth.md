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
| 1 | One way to add a cap (manifest-in-module) | **Partial** | Manifests + generated registry done (159→163 caps, equality-proven). Still hand-touched per cap: `_BUILDER_METHOD_CAPS` set in web_app.py:2659 and `CATEGORY_MAP` in core/registry.py. Next: derive both from manifests (`builder: true`, `category` fields). |
| 2 | Layering interfaces→caps→core | **Partial** | Import direction enforced by fitness tests (zero interfaces imports below web layer). Logic still lives in routes (web_app.py is 4,842 lines; document-import, wearable actions, scheduled-job executor); blueprint split (step 5) not done. |
| 3 | Shared domain entities in core/ | **Partial** | deadlines + watches built and consumed. People graph, household entity, agent notes, scoped approvals, generalized auto-review not built. |
| 4 | One store pattern | **Mostly** | New stores (deadlines/watches/spaced_repetition/price_watch) follow it; public CompanyProfile API done. Legacy JSON stores (company KB) untouched. |
| 5 | One background mechanism | **Mostly** | Schedulers merged (one JobStore/JobRunner); builtins + approvals + watch publish via notification_bus. Telegram transport direct (channel, not bus-originated) — acceptable but undocumented exception. |
| 6 | Effects classified in manifest | **Not enacted** | No `effects` field in any manifest; no dispatch-level enforcement; scoped standing approvals not built. |
| 7 | UI by domain | **Partial** | Generic capability page renders from manifest; notebook is the one domain page. New caps have no domain UI. |
| 8 | Fitness functions in CI | **Partial** | 5 gates live (registry load, manifest↔signature, layering, private-access, tested-caps) + catalog-count test. Size rule (>800-line caps split engine) not gated — violators exist (notebook 1,324; long_form 1,251; consulting 1,239 lines). |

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
