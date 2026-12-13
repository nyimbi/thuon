# Platform parity — who else matters besides n8n, and why

_Overview written 2026-12-13. The evidence-grade version of this analysis
(lifecycle, USP/moat per platform, capability matrix, feature build list) is
the deep-research topic at `docs/research/workflow-platform-parity/` with
synthesis in its `SYNTHESIS.md` and build detail in
`docs/specs/platform-parity-build-spec.md` companion notes there._

## Framing

n8n is an *integration fabric* first: breadth of connections and data-flow
plumbing. Thuon is a local-first agent/research platform that grew a builder.
The gaps cluster in five places: integration/trigger breadth, how flows
start, data-flow core nodes, in-workflow AI + human-in-the-loop, and
enterprise/scaling machinery.

## Priority parity targets

| Platform / family | Why it matters for Thuon | Parity features worth considering | Priority |
|---|---|---|---|
| **Windmill** | Closest architectural cousin: scripts, flows, schedules, webhooks, self-hosting, Git-backed development, internal apps. | Attach **multiple triggers to any runnable** (cron, webhook, API, form, queue/topic); turn any capability/script into an endpoint + generated operator UI; Git versioning/diff/rollback for flows; script/flow version promotion; SQL/data-pipeline nodes; secrets and workspace permissions per runnable. | **P0** |
| **Pipedream** | Developer-first event integration; workflows triggered by reusable **event sources**, with an inspector for captured events and destinations after execution. | Decouple **sources** from workflows (one source, many flows); execution/event inspector with payload inspection and **replay**; async destinations (webhook/file/warehouse); connected-account abstraction; workflow deployment/versioning. | **P0** |
| **Zapier / Make** | Market expectation for app breadth: Zapier claims 9,000+ apps, Make 3,000+; both normalise instant/polling triggers, filters/paths/routers, formatters, delays, storage, replayable history. | Polling triggers for APIs without webhooks; formatter/utility nodes (text, date, list, lookup, digest); data stores/tables as nodes; business-user trigger/action UX. Cheaper path for Thuon: HTTP presets + Singer taps, not thousands of native connectors. | **P1** |
| **Microsoft Power Automate** | Enterprise process parity: approvals, desktop RPA, governance, managed environments, process analytics. | Richer approvals (sequential, parallel, first-response, custom responses); durable waits; desktop/browser UI automation; environments and DLP/governance; process/run analytics. Thuon already has adjacent pieces: agent terminals, demo capture, basic approvals. | **P1/P2** |
| **LangGraph / Temporal-like durability** | Thuon’s agent terminals, supervisors, checkpoints and long-running flows need durable semantics, not just visuals. | Persist waits/approvals across restarts (**current gap: approval store is in-memory**); deterministic resume; interrupt/resume as a first-class primitive; step-level trace/eval hooks; replay from checkpoint. | **P0 correctness** |
| **Activepieces / Node-RED / Huginn** | Open-source n8n peers; mostly covered by the n8n comparison. Node-RED is strongest for edge/IoT event flows. | Borrow only if edge/IoT or lightweight event agents become a goal. | P3 |
| **Workato / Boomi / Tray / MuleSoft** | Enterprise iPaaS: recipes, API management, EDI/B2B, governance, lifecycle promotion. | Relevant only if Thuon moves to multi-team enterprise integration. Avoid for now. | P3 / avoid |

## Cross-platform checklist to steal selectively

1. **Uniform triggers per runnable** — schedule, webhook, API call, chat/form
   submit, polling source attached to any flow/script.
2. **Execution inspector + replay** — per-step inputs/outputs/retries/errors,
   re-run from a step, replay a captured webhook/polling event.
3. **Durable waits and approvals** — persisted human tasks, timeouts,
   escalations, multi-approver policies, restart-safe resume.
4. **Versioning and promotion** — Git-backed definitions, diffs, rollback,
   draft vs published, dev/test/prod environments.
5. **Utility/formatter nodes** — text/date/list transforms, lookup, dedupe,
   aggregate, delay, digest.
6. **Data stores/tables and destinations** — read/write a lightweight table;
   emit results to webhook/file/warehouse without a custom capability.
7. **Generated operator surfaces** — auto-generated forms/apps per flow.
8. **Secrets/environments/RBAC** — typed credentials, per-environment
   secrets, sharing controls; valuable later, overkill before multi-user
   demand is proven.

## Recommended order for Thuon

1. **Persist approvals/waits to SQLite + approvals UI page** — correctness
   before breadth.
2. **Execution inspector/replay** for pipelines and webhooks.
3. **Uniform runnable triggers** (schedule + webhook + API/form on any
   saved pipeline without redesigning the first step each time).
4. **Flow version snapshots/diff/rollback** in the builder.
5. **Utility nodes + polling-source catalog** via HTTP/Singer.
6. **Richer approval policies + desktop/browser automation** only if
   Power Automate-style enterprise processes become a target segment.

## What Thuon has that these platforms do not

Local-first single-process operation on SQLite (zero infra); PFCT
deep-research with archived, hash-verified evidence; domain → competitive →
PRD → plan gated authoring loops; autonomous tmux agent terminals with an
AI supervisor and intent/spec/plan loops; native demo-video capture with
cursor/narration; local voice (Cohere Nano STT, pluggable TTS); Singer-tap
execution into repo artifacts.
