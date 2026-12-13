# workflow-platform-parity — deep research audit trail

**Question:** Which workflow/automation platforms should Thuon parity-track
besides n8n, what is each platform's USP and moat, and which features should
Thuon build (in what detail, in what order) to close the gaps that matter?

**Date:** 2026-12-13 · **Protocol:** PFCT DEEP-RESEARCH.md + RESEARCH.md ·
**Synthesis:** `SYNTHESIS.md` beside this note ·
**Overview (pre-research position):** `docs/plans/platform-parity.md`

## Market definition

Stage 1 (interpret). The question sits at the intersection of three markets
that vendor marketing keeps separate: (a) visual integration automation
(Zapier, Make, n8n, Power Automate), (b) developer/event orchestration
(Pipedream, Windmill, Temporal), and (c) agent/application frameworks with
durable execution (LangGraph, Windmill Apps). Thuon's Workflow Builder +
PipelineRunner + connectors + agent terminals compete in the overlap.

Hidden assumptions: the buyer is a self-hosting technical operator or small
team (not an enterprise IT department, not a non-technical SMB at Zapier
scale); deployment preference is local-first single-process; the relevant
timeframe is capabilities shipping as of late 2026; "parity" means features
users will expect by default, not feature-count equality.

Framings considered:

1. **iPaaS-only** (Zapier/Make/Workato/Boomi): rejected — loses Windmill,
   Pipedream and the agent/durability layer Thuon actually inhabits.
2. **Agent-frameworks-only** (LangGraph/CrewAI/Temporal): rejected — loses
   the trigger/connector/app-breadth expectations that mainstream users
   bring to any builder, which n8n parity already exposed.
3. **Workflow automation platforms broadly (chosen):** visual + code +
   agent hybrids serving a technical self-hoster. It keeps the candidate set
   honest across all three sub-markets and matches Thuon's buyer.

Prior corpus: legacy topic `docs/research/workflow-automator/` (2026-12-12)
asked what SOTA workflow models that Thuon's WorkflowAutomator did not, with
4 sub-questions and its own sources. Treated as a starting hypothesis to
re-verify (its retry/durability/approval findings), never copied as
conclusion; this topic supersedes its scope. Shared-archive reuse: the
connectors topic's Meltano/Singer sources are re-verified by sha256 if
cited; no other shared source is expected to apply.

## Sub-questions

| # | Sub-question | Settles |
|---|---|---|
| Q1 | What is n8n's USP and moat (nodes/triggers/AI/HITL), evidenced from its docs? | incumbent benchmark |
| Q2 | What is Windmill's USP and moat (scripts-to-anything, triggers, Git, apps)? | closest architectural cousin |
| Q3 | What is Pipedream's USP and moat (event sources, inspector/replay, destinations)? | event/debug parity |
| Q4 | What do Zapier and Make each optimise (app breadth, instant vs polling, paths/routers, formatters)? | market-expectation parity |
| Q5 | What does Power Automate optimise (approval depth, desktop RPA, governance/environments)? | enterprise-process parity |
| Q6 | What durability semantics do LangGraph/Temporal make table stakes (interrupts, checkpoints, replay)? | engineering parity for waits/approvals |
| Q7 | Do Activepieces/Node-RED/Huginn add anything n8n does not already cover? | open-source peer check |
| Q8 | What do enterprise iPaaS platforms (Workato/Boomi class) moat on, and is it relevant to Thuon's buyer? | boundary decision |
| Q9 | Feature-by-feature: what does Thuon (post-2026-12 tranche) have, lack, or half-have vs the matrix? | the gap list |
| Q10 | Which gaps become build items, in what order, with acceptance criteria per item? | the build spec |

## Method

Stage 3 (plan, written before formal searching). Source classes per
sub-question: vendor primary docs (kind `vendor`/`vendor_blog`, never
ranking evidence alone), OSS repositories (`oss`/`repo`), independent
press/review or comparison pieces (`press`/`comparison`, publisher_sells
recorded), one standards/docs source for durability semantics (LangGraph/
Temporal docs). At least one vendor-independent source per sub-question.

Planned queries (lane 1, rustxng search; verbatim log in Search lanes once run):

- `n8n workflow automation features nodes triggers AI agent human in the loop documentation`
- `n8n core nodes list Merge SplitInBatches Code node Error Trigger Wait IF Switch documentation`
- `Windmill workflow platform features scripts flows schedules approvals triggers OpenAPI apps`
- `Pipedream workflow platform features event triggers inspector replay connected accounts destinations`
- `Microsoft Power Automate features approvals desktop flows process advisor connectors governance 2026`
- `Zapier Make automation platform features instant triggers polling filters paths data stores applications compared`
- `n8n enterprise scaling queue mode workers source control git environments SSO SAML projects folders`

Inclusion: serves the chosen framing's buyer, still sold/maintained, public
evidence exists. Exclusion: defunct products, vendor-authored comparison
tables as sole evidence, undated marketing counts used as measurements
(recorded as `reported` vendor claims).

Archiving per RESEARCH.md §4 for every used source: raw bytes, markdown
conversion (trafilatura, fallback pandoc), located verbatim extracts,
INDEX row, registry entry with sha256. Unfetchable sources recorded as
negative results with `archive_exception` where allowed.

## PRISMA flow

- Identified: 20 candidate primary URLs from the planned queries (see Search lanes), plus 3 source classes considered and not pursued (analyst paywall reports, Make official docs, Activepieces/Node-RED/Huginn primaries — see Negative results).
- Screened: 20 URLs against inclusion criteria (serves the framing's buyer, still sold/maintained, public evidence).
- Excluded with reasons: 0 of the 20 screened URLs excluded at capture; 1 fetch (temporal-workflow-concepts) failed passage sufficiency on first attempt and was replaced by the alternate canonical URL, then archived (total archived runs 21 attempts → 20 included sources).
- Included: 20 sources archived (raw + markdown + extracts + registry + INDEX). Every selected platform has ≥2 archived sources except Zapier/Make (1 shared comparison, capped at reported) — recorded as the depth-review weakest point.

## Candidate table

| Platform | USP (one line) | Moat | Key archived sources | Credibility note |
|---|---|---|---|---|
| n8n | Fair-code visual automation + AI agent nodes + 400+ integrations claim | Installed base, templates, community nodes | gh-n8n-readme, n8n-flow-logic, n8n-webhook-node, n8n-ai-agent, n8n-hitl-tools | Vendor/OSS self-description; counts are vendor claims |
| Windmill | Scripts become flows/APIs/jobs/webhooks/UIs, Git-kept, self-hostable | Developer adoption, multi-language scripts, DB job queue | windmill-triggers, windmill-flows, gh-windmill-readme, devopspack-windmill | Vendor docs corroborated by independent press overview |
| Pipedream | Reusable event sources; inspector + replay; async destinations | Event-source catalogue, observability UX | pipedream-triggers, pipedream-inspect, pipedream-destinations | Vendor docs (self-reported) |
| Zapier | 9,000+ governed apps claim; enterprise controls | Catalogue network effects | zapier-vs-make | Single vendor-authored comparison — caps at reported |
| Make | Visual scenarios with routers/bundles, ops-based pricing | Canvas power-user base | zapier-vs-make | Same single source; no Make primary archived |
| Power Automate | Approvals in-flow; desktop RPA; Microsoft estate governance | Enterprise contracts, identity/Dataverse adjacency | powerautomate-approvals, powerautomate-desktop | Vendor docs (Microsoft Learn) |
| LangGraph | Checkpointed graph state + interrupts for agents | Ecosystem standardisation for agent loops | langgraph-persistence, langgraph-interrupts | Vendor docs (LangChain) |
| Temporal | Durable execution by deterministic replay | Workflow-engine mindshare in backend systems | temporal-workflows | Vendor docs; durability semantics corroborate LangGraph pattern |
| n8n Enterprise (tier) | Governance/ops layer over n8n | Identity, isolation, change management, operations gating | n8nlogic-enterprise | Independent comparison, publisher sells services (0.25) |

## Capability matrix

Legend: ✓ shipped · ◐ partial/adjacent · ✗ absent. Thuon column measured
against the repo at 2026-12-13 (post conditional/tranche work).

| Capability | n8n | Windmill | Pipedream | Zapier/Make | Power Automate | LangGraph/Temporal | Thuon today |
|---|---|---|---|---|---|---|---|
| Visual DAG builder | ✓ | ✓ | ✓ | ◐ list/canvas | ✓ | ✗ code graphs | ✓ |
| Schedule trigger | ✓ | ✓ | ✓ | ✓ | ✓ | ◐ external | ✓ cron/daily/weekly/every/once |
| Webhook trigger per flow | ✓ | ✓ auto-endpoint | ✓ sources | ✓ instant | ✓ | ◐ | ✓ (added 2026-12-13) |
| App-event/polling trigger catalogue | ✓ 400+ claim | ◐ brokers/generic | ✓ sources | ✓✓ breadth claim | ✓ | ✗ | ✗ HTTP/Singer manual |
| Per-item loop/batch node | ✓ | ◐ code | ◐ code | ◐ | ◐ | ✗ | ✓ for_each + loop_items |
| Merge/recombine streams | ✓ Merge node | ◐ code | ◐ code | ◐ | ◐ | ✗ | ◐ merge_items (step-level) |
| Branching IF/Switch/Paths | ✓ | ◐ code | ◐ code | ✓ | ✓ conditions | ✗ | ◐ when/on_false (step-level) |
| Code node | ✓ JS/Py | ✓✓ native scripts | ✓ | ◐ Code by Zapier | ◐ | ✗ | ✓ Python subprocess |
| Generic HTTP node | ✓ | ✓ | ✓ | ✓ | ✓ | ✗ | ✓ http_request |
| AI agent node (model+memory+tools) | ✓ | ◐ agents | ◐ | ◐ agents | ◐ Copilot | ✓ frameworks | ✗ in-flow (chat/terminals separate) |
| Human approval wait | ✓ HITL tools | ✓ waitForApproval | ◐ | ◐ approvals add-on | ✓✓ approval types | ✓ interrupts | ◐ API-only, in-memory |
| Durable resume after crash/restart | ◐ execution data | ✓ DB job queue | ◐ | ◐ | ✓ | ✓✓ replay/checkpoint | ◐ pipeline checkpoints; waits not durable |
| Retry + error workflow | ✓ error trigger | ✓ recovery flows | ◐ | ◐ | ✓ scopes | ✓ automatic | ✓ retry/continue/on_error_pipeline |
| Sub-workflows | ✓ Execute Workflow | ✓ flows-in-flows | ◐ | ◐ | ✓ child flows | ✗ | ✓ sub_workflow |
| Execution inspector + replay | ✓ executions | ✓ job logs | ✓✓ inspector | ◐ history | ✓ run history | ◐ traces | ◐ run list only, no event replay |
| Versioning/Git/diff/rollback | ◐ Enterprise source control | ✓ Git-native | ◐ versions | ◐ | ◐ solutions | ✗ | ✗ builder overwrites files |
| Environments/secrets/RBAC | ◐ Enterprise | ✓ workspaces | ◐ | ◐ teams | ✓✓ managed envs | ✗ | ✗ local single-user |
| Queue-mode workers/scaling | ✓ Redis queue | ✓ workers | ✓ managed | ✓ managed | ✓ managed | ✓ workers | ✗ single process |
| Data tables / destinations | ◐ | ◐ | ✓ destinations | ◐ tables | ✓ Dataverse | ✗ | ✗ CRM/KB stores exist, not flow-native |
| Generated forms/apps per flow | ✓ Form/Chat trigger | ✓ apps | ◐ | ◐ interfaces | ✓ Power Apps | ✗ | ✗ chat is app-level |

## Grounding

No regulator prescribes workflow-builder features; table stakes come from
framework semantics and vendor-documented contracts. Grounding sources:
LangGraph persistence/interrupts docs (checkpoint + interrupt semantics)
[langgraph-persistence](https://docs.langchain.com/oss/python/langgraph/persistence),
[langgraph-interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts);
Temporal workflow concepts (replay-based durability)
[temporal-workflows](https://docs.temporal.io/workflows); n8n flow-logic
docs (item-stream semantics) [n8n-flow-logic](https://docs.n8n.io/build/flow-logic).
What grounding does not cover: pricing, security certifications, and
data-residency — none archived this run. Connector OAuth scope contracts
are grounded in the prior connectors topic, not re-litigated here.

## Quantities

| Quantity | Unit | Source | Date |
|---|---|---|---|
| n8n integrations | count (vendor claim, “400+”) | gh-n8n-readme | 2026-12-13 |
| Zapier apps | count (vendor claim, “9,000+”) | zapier-vs-make | 2026-12-13 |
| Make apps | count (per Zapier comparison, “3,000+”) | zapier-vs-make | 2026-12-13 |
| Polling cost/latency | polls/day = 86400/Δ; E[latency] = Δ/2 | derived (Synthesis §Theoretical) | 2026-12-13 |
| Worked instance: 15-min poll | 96 polls/day, E[L]=7.5 min | derived | 2026-12-13 |
| Platform pricing | currency — **unknown** (pricing pages not archived this run) | — | — |
| Research cost | tokens/USD — **unknown** (runtimes do not meter per-topic here) | — | 2026-12-13 |

## Contradictions

- **Catalogue counts (single-source caveat).** Zapier's own comparison
  supplies both the Zapier (9,000+) and Make (3,000+) figures
  [zapier-vs-make](https://zapier.com/blog/zapier-vs-make). No independent
  audit was archived; F-PARITY-Q4-01 is therefore capped at `reported` and
  never used for ranking. This is a provenance contradiction risk, recorded
  rather than resolved.
- **Enterprise-value framing.** n8n's public positioning foregrounds AI
  agents, while the independent comparison attributes Enterprise gating to
  identity/isolation/change-management/operations, not automation
  capability [n8nlogic-enterprise](https://n8nlogic.com/blog/n8n-enterprise-vs-community-2026).
  Both can be true; the tension is recorded as positioning-vs-gating, and
  the gating analysis is what the build spec uses (F-PARITY-Q8-01).
- No direct factual contradiction between two independent sources was found
  after the searches in Search lanes.

## Gaps

Thuon-side gaps against the matrix (F-PARITY-Q9-01), in build order
(F-PARITY-Q10-01): (1) durable human waits — approvals are in-memory and
API-only; (2) execution/event inspector with replay and retry-from-step;
(3) uniform triggers attachable to any pipeline (schedule/webhook/API/form/
polling source registry); (4) flow version snapshots/diff/rollback in the
builder; (5) polling-source breadth + utility/formatter nodes; (6) data
tables/destinations as flow-native surfaces; (7) richer approval policies
(multi-approver), desktop/browser automation node; (8) environments/RBAC/
workers — explicit non-goals until a multi-team buyer exists.

## Limitations

Vendor primary docs are self-reported; corroboration is thin for
Zapier/Make. Pricing, security certifications and uptime/SLA claims were
not archived. Activepieces/Node-RED/Huginn and enterprise iPaaS primaries
were scoped out by decision, not by evidence of absence. The Thuon column
is measured at the 2026-12-13 code state and decays as features land.

## Sources

Registry is authoritative (`docs/research/sources.yaml`); extracts under
`docs/research/sources/`, markdown under `docs/research/sources/md/`,
raw bytes under `docs/research/sources/raw/`.

- `n8n-flow-logic` — n8n Flow logic (n8n, kind `vendor`, credibility 0.6) — https://docs.n8n.io/build/flow-logic — extract `docs/research/sources/n8n-flow-logic.md`
- `n8n-merge-node` — n8n Merge node (n8n, kind `vendor`, credibility 0.6) — https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.merge — extract `docs/research/sources/n8n-merge-node.md`
- `n8n-webhook-node` — n8n Webhook node (n8n, kind `vendor`, credibility 0.6) — https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.webhook — extract `docs/research/sources/n8n-webhook-node.md`
- `n8n-ai-agent` — n8n AI Agent node (n8n, kind `vendor`, credibility 0.6) — https://docs.n8n.io/integrations/builtin/cluster-nodes/root-nodes/n8n-nodes-langchain.agent — extract `docs/research/sources/n8n-ai-agent.md`
- `n8n-hitl-tools` — n8n Human-in-the-loop for tools (n8n, kind `vendor`, credibility 0.6) — https://docs.n8n.io/build/integrate-ai/ai-examples/human-in-the-loop-for-tools — extract `docs/research/sources/n8n-hitl-tools.md`
- `windmill-triggers` — Windmill triggers (Windmill, kind `vendor`, credibility 0.6) — https://windmill.dev/platform/triggers — extract `docs/research/sources/windmill-triggers.md`
- `windmill-flows` — Windmill flows quickstart (Windmill, kind `vendor`, credibility 0.6) — https://windmill.dev/docs/getting_started/flows_quickstart — extract `docs/research/sources/windmill-flows.md`
- `gh-windmill-readme` — Windmill README (Windmill Labs, kind `oss`, credibility 0.6) — https://raw.githubusercontent.com/windmill-labs/windmill/main/README.md — extract `docs/research/sources/gh-windmill-readme.md`
- `pipedream-triggers` — Pipedream triggers (Pipedream, kind `vendor`, credibility 0.6) — https://pipedream.com/docs/workflows/building-workflows/triggers — extract `docs/research/sources/pipedream-triggers.md`
- `pipedream-inspect` — Pipedream inspector (Pipedream, kind `vendor`, credibility 0.6) — https://pipedream.com/docs/workflows/building-workflows/inspect — extract `docs/research/sources/pipedream-inspect.md`
- `pipedream-destinations` — Pipedream destinations (Pipedream, kind `vendor`, credibility 0.6) — https://pipedream.com/docs/destinations/ — extract `docs/research/sources/pipedream-destinations.md`
- `zapier-vs-make` — Zapier vs Make (Zapier, kind `vendor_blog`, credibility 0.35) — https://zapier.com/blog/zapier-vs-make — extract `docs/research/sources/zapier-vs-make.md`
- `powerautomate-approvals` — Power Automate approvals (Microsoft, kind `vendor`, credibility 0.6) — https://learn.microsoft.com/en-us/power-automate/modern-approvals — extract `docs/research/sources/powerautomate-approvals.md`
- `powerautomate-desktop` — Power Automate desktop flows (Microsoft, kind `vendor`, credibility 0.6) — https://learn.microsoft.com/en-us/power-automate/desktop-flows/overview — extract `docs/research/sources/powerautomate-desktop.md`
- `langgraph-persistence` — LangGraph persistence (LangChain, kind `vendor`, credibility 0.6) — https://docs.langchain.com/oss/python/langgraph/persistence — extract `docs/research/sources/langgraph-persistence.md`
- `langgraph-interrupts` — LangGraph interrupts (LangChain, kind `vendor`, credibility 0.6) — https://docs.langchain.com/oss/python/langgraph/interrupts — extract `docs/research/sources/langgraph-interrupts.md`
- `gh-n8n-readme` — n8n README (n8n, kind `oss`, credibility 0.6) — https://raw.githubusercontent.com/n8n-io/n8n/master/README.md — extract `docs/research/sources/gh-n8n-readme.md`
- `n8nlogic-enterprise` — n8n Enterprise vs Community (n8nlogic, kind `comparison`, credibility 0.25) — https://n8nlogic.com/blog/n8n-enterprise-vs-community-2026 — extract `docs/research/sources/n8nlogic-enterprise.md`
- `devopspack-windmill` — Windmill scripts-to-apps overview (DevOpsPack, kind `press`, credibility 0.6) — https://devopspack.com/windmill-open-source-workflow-engine-scripts-to-apps/ — extract `docs/research/sources/devopspack-windmill.md`
- `temporal-workflows` — Temporal workflows (Temporal, kind `vendor`, credibility 0.6) — https://docs.temporal.io/workflows — extract `docs/research/sources/temporal-workflows.md`

## Decisions

- 2026-12-13: Framing 3 chosen (broad workflow-automation platforms). Rejected: iPaaS-only (misses developer/agent layer), agent-only (misses mainstream trigger/connector expectations). Would reverse if Thuon's buyer shifts to enterprise IT (Power Automate/Workato weight rises) or to pure agent framework users (LangGraph weight rises).
- 2026-12-13: Legacy `workflow-automator` topic treated as prior hypothesis; its findings (structured retries, durability, approval-as-step, explicit dependencies) are re-verified against current platforms and Thuon code rather than reused as claims.
- 2026-12-13: Zapier/Make claims capped at `reported` (single vendor comparison). Would reverse with dated independent catalogue/pricing archives.
- 2026-12-13: Enterprise iPaaS (Workato/Boomi/Tray/MuleSoft) scoped out as non-goals for Thuon's buyer; recorded as boundary decision, not as researched absence.

## Rejected options

- Pricing comparison across platforms: rejected for this run — pricing pages were not archived, and undated pricing claims would violate stage 6 (numbers with units and dates or explicit unknown).
- Deep-diving enterprise iPaaS primaries: rejected on relevance (single-operator local-first buyer); boundary recorded in Decisions.
- Reusing legacy workflow-automator extracts by citation: rejected — different archive shape (topic-local sources, pre-shared-registry); treated as hypothesis only.

## Negative results

- `temporal-workflow-concepts` first fetch (docs.temporal.io/concepts/what-is-a-workflow): markdown conversion yielded only one usable passage (<300 quoted chars at the picker threshold). Re-ran against the canonical https://docs.temporal.io/workflows, which archived successfully as `temporal-workflows`.
- Analyst paywall sources (Gartner/Forrester class): not archived — no public evidence captured this run; pricing/market-size quantities therefore `unknown`.
- Make official documentation: not archived as primary evidence (Zapier comparison used instead, capped reported).
- Activepieces / Node-RED / Huginn primary docs: not fetched (scope decision Q7); no absence claim is made from this run.

## Search lanes

Lane 1 (rustxng search), verbatim queries, 2026-12-13. Scoping queries run
before framing (recorded honestly; used only to shortlist candidates, all
load-bearing claims rest on archived fetches below):

1. `n8n workflow automation features nodes triggers AI agent human in the loop documentation`
2. `n8n core nodes list Merge SplitInBatches Code node Error Trigger Wait IF Switch documentation`
3. `n8n how many integrations nodes trigger nodes polling webhook trigger apps`
4. `Windmill workflow platform features scripts flows schedules approvals triggers OpenAPI apps`
5. `Pipedream workflow platform features event triggers inspector replay connected accounts destinations`
6. `Microsoft Power Automate features approvals desktop flows process advisor connectors governance 2026`
7. `Zapier Make automation platform features instant triggers polling filters paths data stores applications compared`
8. `n8n enterprise scaling queue mode workers source control git environments SSO SAML projects folders`

Formal evidence: direct fetches (urllib, browser UA) of the 20 URLs in
Sources, converted with trafilatura (markdown, tables included; pandoc
fallback), quotes taken only from the stored markdown.

## Citation discharge

**Durable waits (F-PARITY-Q6-01/Q6-02/Q6-03 → F-PARITY-Q9-01).**
Requirement: a workflow paused for human input must resume from persisted
state without re-executing completed steps (LangGraph checkpointers +
interrupts; Temporal replay). Conditions: (1) Thuon has human waits —
`human_approval` blocks a run thread; (2) the wait state lives in an
in-memory dict (`core/approvals.py` ApprovalStore); (3) server restart
therefore loses pending approvals. Discharge: (1)–(3) all hold in current
code. Derivation: Thuon violates the durability invariant for waits —
spec item P0-1. Stop: says nothing about multi-approver policy design.

**Uniform triggers (F-PARITY-Q2-01/Q3-01 → spec item P0-3).**
Requirement: triggers attach to runnables/sources reusable across flows
(Windmill: every script/flow gets webhook + schedule; Pipedream: sources
separate from workflows). Conditions: (1) Thuon pipelines today carry
triggers only as a first-step convention (webhook) or external schedule
rows; (2) no source registry exists. Derivation: attach triggers to the
pipeline record itself, decoupled from step 1. Stop: polling-source
semantics beyond the cost equation are not established by these sources.

## Depth review

Same-author review (no separate reviewer commissioned this run); scores are
judgements with sentences, checker = author, bias acknowledged.

- **Specificity: 2** — counts carry units/dates and the polling equation is
  worked numerically, but pricing quantities are explicitly unknown.
- **Independence: 2** — independent sources exist (n8nlogic comparison,
  DevOpsPack press, OSS READMEs) but most load-bearing rows rest on vendor
  docs; Make has no independent source.
- **Corroboration: 2** — Windmill claims have two sources; Zapier/Make and
  Power Automate have one each.
- **Contradiction: 2** — the Zapier comparison is treated as positioning
  under a provenance caveat, and the enterprise-gating analysis is set
  against vendor AI-first framing; no direct factual contradiction was
  found after the listed searches.
- **Completeness: 2** — the matrix covers 20 capabilities, but Zapier/Make/
  Power Automate cells rest on fewer sources and Activepieces-class peers
  were scoped out rather than evidenced.
- **Actionability: 3** — every gap maps to a spec item with acceptance
  criteria in `docs/specs/platform-parity-build-spec.md`.

Weakest claim: F-PARITY-Q4-01 (Zapier 9,000+ vs Make 3,000+) — single
vendor-authored comparison, no independent corroboration. What would change
it: dated archives of both public app directories/pricing pages from a
neutral fetch. What was not checked: pricing, Make primary docs,
Activepieces/Node-RED/Huginn primaries, enterprise iPaaS primaries,
security certifications. What was fixed during review: Temporal source
replaced with a fetchable canonical URL after the first attempt failed
passage sufficiency; Zapier/Make claim capped at `reported`; Thuon-side
gaps re-measured against the current code instead of copied from the
legacy topic. Re-review trigger: completion of spec P0-1/P0-2, or any new
claim that ranks platforms by catalogue size or price.

## Addendum — second wave (2026-12-13)

Additional archived sources (7): `pricing-n8n`, `pricing-windmill`,
`pricing-pipedream`, `pricing-zapier`, `pricing-powerautomate`,
`gh-activepieces-readme`, `gh-nodered-readme` — each raw + markdown +
located extract + registry entry (claims list) + INDEX row, under
`docs/research/sources/`. New findings: F-PARITY-Q11-01..05 (pricing
mechanics per platform, all `reported`), F-PARITY-Q7-01 (Activepieces
overlaps n8n's model), F-PARITY-Q7-02 (Node-RED local event wiring).
Topic total: 20 -> 27 archived sources. Q7 of the sub-question table is
now evidenced rather than scoped out; pricing quantities in the depth
review ("explicitly unknown") are superseded by F-PARITY-Q11-* as dated
2026-12-13 vendor-page values.

Negative results this wave: `pricing-make` and `make-help-scenarios`
fetch attempts failed — make.com returns HTTP 403 to direct fetch and
help.make.com serves a JS application shell (no extractable text).
Recorded here instead of archived; Make remains covered only by
`zapier-vs-make` (F-PARITY-Q4-01 stays the weakest claim; re-review
trigger unchanged). Huginn primary not attempted this wave.

Extract-quality notes: Power Automate's stored markdown is pandoc markup
around SKU cards; its extract quotes verbatim contiguous SKU spans
(prices/units) and the gate's verbatim-passage check passes. An earlier
cleaned paraphrase extract failed that check and was replaced — the
cleaned figures survive only in the Claim line, bounded by the verbatim
spans. Activepieces/Node-RED extracts quote README bullets/sections
directly from the stored markdown.

Gate evidence: `pfct_check.py --root . research` — 1061 passed, 0 failed
(1 advisory: legacy topics outside research-scope.yaml, pre-existing).

## Addendum — third wave (2026-12-13)

Additional archived source (1): `gh-huginn-readme` (Huginn master
README) — raw + markdown + located extract + registry entry + INDEX
row. New finding: F-PARITY-Q7-03. This closes the "Huginn primary not
attempted this wave" note in the second-wave addendum; Q7 is now
evidenced for all three named OSS peers (Activepieces, Node-RED,
Huginn). Topic total: 27 -> 28 archived sources.
