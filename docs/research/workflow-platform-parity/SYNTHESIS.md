# Workflow platform parity — synthesis

**Question:** Which workflow/automation platforms should Thuon parity-track
besides n8n, what is each platform's USP and moat, and which features should
Thuon build, in what detail, to close the gaps that matter?
**Date:** 2026-12-13 · **Audit trail:** `README.md` beside this file ·
**Build detail:** `docs/specs/platform-parity-build-spec.md`

## Executive synthesis

Thuon does not need to chase any single platform wholesale. The archived
evidence supports a selective closure: n8n remains the visual-integration
benchmark [gh-n8n-readme](https://raw.githubusercontent.com/n8n-io/n8n/master/README.md);
**Windmill** is the closest architectural cousin (scripts become flows,
endpoints, jobs and UIs, with triggers attached to any runnable)
[windmill-triggers](https://windmill.dev/platform/triggers);
**Pipedream** sets the bar for event sources, execution inspection and
replay [pipedream-inspect](https://pipedream.com/docs/workflows/building-workflows/inspect);
**Zapier/Make** set market expectations for app breadth and polling/instant
triggers [zapier-vs-make](https://zapier.com/blog/zapier-vs-make);
**Power Automate** sets the enterprise bar for approval depth, desktop RPA
and governance [powerautomate-approvals](https://learn.microsoft.com/en-us/power-automate/modern-approvals);
and **LangGraph/Temporal** define the durability semantics (checkpointed
state, interrupts, replay) that long-running agent flows must eventually
meet [langgraph-persistence](https://docs.langchain.com/oss/python/langgraph/persistence)
[temporal-workflows](https://docs.temporal.io/workflows).

What is established (supported, reported-strength vendor/OSS evidence):
the trigger, core-node, AI-agent-node and human-approval feature sets of
n8n/Windmill/Pipedream/Power Automate; LangGraph/Temporal durability
semantics; and Thuon's measured gaps against them (in-memory approvals,
no replay inspector, no flow versioning, no environments/RBAC)
(F-PARITY-Q1-01…Q6-03, F-PARITY-Q9-01).

What is contested: app-catalogue counts (Zapier 9,000+ vs Make 3,000+) rest
on a single vendor-authored comparison and are treated as positioning, not
measurement (F-PARITY-Q4-01). Pricing was not archived and remains unknown.

What it changes: the build order is (1) durable approvals/waits + approvals
UI, (2) execution inspector/replay, (3) uniform per-run­nable triggers,
(4) flow versioning, (5) polling-source/utility breadth, (6) richer
approval policies — detailed with acceptance criteria in the build spec
(F-PARITY-Q10-01). Enterprise iPaaS (Workato/Boomi class) and queue-mode
scaling are explicit non-goals until a multi-team/enterprise buyer appears
(F-PARITY-Q8-01).

## Problem framing

Stage 1 framings (full record in README): iPaaS-only and agent-frameworks-
only were rejected; the chosen framing is **workflow automation platforms
broadly** — visual, code and agent hybrids serving a self-hosting technical
operator or small team. Hidden assumptions recorded there: local-first
deployment preference, late-2026 feature state, parity = default user
expectations rather than feature-count equality. The decision this research
informs is the build spec's P0–P2 feature list. Users/jobs served: the
operator building automations in Thuon's Workflow Builder, the pipelines
they schedule or webhook-trigger, and downstream steps consuming connector
or agent outputs (the same jobs as `docs/plans/platform-parity.md`).

## Historical context and evolution

| Era | Development | Why it mattered |
|---|---|---|
| 2010s | IFTTT/Zapier-style trigger→action lists; Microsoft Flow (2016) brings automation into the Office estate | Established "trigger + actions" as the mainstream mental model and app-catalogue breadth as the moat |
| Late 2010s | Make (ex-Integromat) visual scenarios with routers/bundles; Pipedream (2019) developer event sources; Temporal/Cadence durable execution separates from Amazon SWF lineage | Visual canvases and event-source reuse; durability becomes a named engineering discipline |
| 2019–2022 | n8n launches fair-code visual automation with JS/Python code nodes and self-hosting; Windmill (2022) bets on scripts-as-interface with Git-native flows | Open/self-hostable alternatives attack cloud iPaaS pricing and lock-in |
| 2023–2026 | LLM agent nodes (n8n AI Agent, LangGraph) merge agent loops into workflow DAGs; human-in-the-loop tool approval becomes a documented pattern [n8n-hitl-tools](https://docs.n8n.io/build/integrate-ai/ai-examples/human-in-the-loop-for-tools); enterprise tiers gate SSO/environments/source-control rather than core automation [n8nlogic-enterprise](https://n8nlogic.com/blog/n8n-enterprise-vs-community-2026) | Agents move from chat toys to steps inside governed flows; waits/approvals become first-class |

Dead ends worth not re-proposing: linear-only builders for anything beyond
trivial zaps (Make/Zapier both grew branching), and connector-count races
as a strategy for a local-first tool (the catalogue moat compounds faster
than any small team can follow; HTTP/Code/Singer substrates are the
leverage point). Forcing functions: LLM capability making agent steps
ordinary, and enterprise procurement gating identity/environments rather
than workflow features (F-PARITY-Q8-01).

## Theoretical underpinnings

Three formal models govern the design space; each is stated quantitatively
where it admits it.

**1. Event/trigger model.** A flow is a function from trigger events to
outputs: `run: Event → Output` with per-step transforms. Polling vs push
trades cost for latency. For a polling source with interval `Δ` seconds:

- polls/day `P = 86400 / Δ`
- expected detection latency `E[L] = Δ / 2`, worst case `Δ`
- webhook push: deliveries/day = events/day `E`, latency ≈ network RTT

Worked instance: a 15-minute poll (Make's default cadence in the archived
comparison [zapier-vs-make](https://zapier.com/blog/zapier-vs-make)) costs
`P = 96` polls/day and `E[L] = 7.5 min`; a webhook source for the same
1,000 events/day costs 1,000 deliveries and ~0 latency. Polling wins when
the source offers no push and `P × unit_poll_cost < E × unit_event_cost`;
push wins on latency wherever the vendor supports it. This is the Tripwire
inequality the trigger build items must encode (prefer push, poll only
where no webhook exists).

**2. DAG execution semantics.** Steps form a partial order `(S, ≺)` from
edges; a runner may execute any linear extension. Invariants: (i) a step
runs only after all predecessors complete (`∀s, preds(s) ≺ s`); (ii) step
outputs referenced by templates must be from completed predecessors —
our `when`/`for_each` unresolved-reference errors enforce the boundary;
(iii) with `continue_on_error`, failure is data (`status=error` propagates
as a value) rather than control flow, so the invariant becomes *typed*
failure propagation.

**3. Durability invariant.** A flow that waits (approval, timer, external
event) must satisfy: state at wait entry `σ₀` is serialised before
suspension; on resume, execution continues from `σ₀` composed with the
wait outcome, without re-executing completed steps. LangGraph implements
this with checkpointed thread state [langgraph-persistence](https://docs.langchain.com/oss/python/langgraph/persistence)
and interrupts [langgraph-interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts);
Temporal implements it by replaying event history instead of restoring a
snapshot [temporal-workflows](https://docs.temporal.io/workflows) — the two
mechanisms are duals (state snapshot vs deterministic re-execution), and
both cost `O(|history|)` space or `O(replay)` time respectively. Thuon's
current approval store violates the invariant across process restarts
(F-PARITY-Q9-01), which is why durable waits are P0-1 in the spec.

Boundary: these models formalise execution and triggering; they say nothing
about agent quality, which remains empirical.

## SOTA synthesis

Patterns across sources (before per-platform detail):

1. **Triggers attach to runnables, not just flows.** Windmill: every script
   and flow automatically gets a webhook endpoint, schedules are toggleable
   with error handlers and recovery flows, and brokers stream in
   [windmill-triggers](https://windmill.dev/platform/triggers). Pipedream
   generalises further: event sources are standalone reusable resources
   [pipedream-triggers](https://pipedream.com/docs/workflows/building-workflows/triggers).
2. **Items are the data currency.** n8n nodes process item lists by default;
   branching (IF/Switch), looping (Split in Batches) and recombining (Merge,
   wait-for-all, append/combine) are core nodes, not capability tricks
   [n8n-flow-logic](https://docs.n8n.io/build/flow-logic)
   [n8n-merge-node](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.merge).
3. **Agents become steps.** The AI Agent node connects model + tools in-flow
   [n8n-ai-agent](https://docs.n8n.io/integrations/builtin/cluster-nodes/root-nodes/n8n-nodes-langchain.agent),
   and tool-level human approval is a documented pause point
   [n8n-hitl-tools](https://docs.n8n.io/build/integrate-ai/ai-examples/human-in-the-loop-for-tools).
4. **Observability is a product surface.** Pipedream's inspector lists
   captured events with per-event logs [pipedream-inspect](https://pipedream.com/docs/workflows/building-workflows/inspect);
   destinations deliver output asynchronously off the hot path
   [pipedream-destinations](https://pipedream.com/docs/destinations/).
5. **Enterprise value gates operations, not automation.** SSO, projects/
   RBAC, Git source control, environments and queue-mode workers are the
   paid layer [n8nlogic-enterprise](https://n8nlogic.com/blog/n8n-enterprise-vs-community-2026).

USP / moat per platform:

| Platform | USP | Moat | Threat to Thuon |
|---|---|---|---|
| n8n | Fair-code visual automation + AI agent nodes + code escape hatch [gh-n8n-readme](https://raw.githubusercontent.com/n8n-io/n8n/master/README.md) | Installed base, template/community-node ecosystem, 400+ integrations claim | Default expectation for builder semantics (items, Merge, loops) |
| Windmill | Scripts in many languages become flows, APIs, jobs, webhooks and UIs, Git-kept [devopspack-windmill](https://devopspack.com/windmill-open-source-workflow-engine-scripts-to-apps/) | Developer adoption; DB job-queue architecture; triggers on every runnable | Closest substitute for Thuon's exact buyer |
| Pipedream | Reusable event sources + inspector/replay + destinations [pipedream-triggers](https://pipedream.com/docs/workflows/building-workflows/triggers) | Source catalogue; observability UX | Sets the debugging bar for webhook flows |
| Zapier | 9,000+ governed apps claim; enterprise controls [zapier-vs-make](https://zapier.com/blog/zapier-vs-make) | Catalogue network effects | Mainstream users expect any app to connect |
| Make | Visual scenarios, routers/bundles depth [zapier-vs-make](https://zapier.com/blog/zapier-vs-make) | Ops-based pricing; canvas power users | Builder UX expectations |
| Power Automate | Approval actions in-flow [powerautomate-approvals](https://learn.microsoft.com/en-us/power-automate/modern-approvals); desktop RPA [powerautomate-desktop](https://learn.microsoft.com/en-us/power-automate/desktop-flows/overview) | Microsoft estate distribution, Dataverse/identity governance | Enterprise process buyers |
| LangGraph / Temporal | Checkpointed interrupts [langgraph-interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts); durable replay [temporal-workflows](https://docs.temporal.io/workflows) | Ecosystem standardisation for durable agents | Engineering ceiling for Thuon's waits/retries |

Quantified deltas where sources allow: polling latency/cost per the
equations above; Zapier 9,000+ vs Make 3,000+ apps is a *vendor-reported*
ratio from a single interested comparison (F-PARITY-Q4-01) and is not used
for ranking. Pricing: unknown (not archived this run).

## Contested and open questions

- **Catalogue counts.** Zapier-vs-Make numbers come from Zapier's own blog;
  no independent catalogue audit was archived. Evidence that would settle:
  dated counts from both public app directories. Status: reported, weakest
  load-bearing claim (see Depth review).
- **Enterprise gating characterisation** rests on one comparison publisher
  (n8nlogic) [n8nlogic-enterprise](https://n8nlogic.com/blog/n8n-enterprise-vs-community-2026);
  directionally consistent with Windmill/Pipedream architecture but not
  corroborated by a second independent source this run.
- **Make's own docs** were not archived as primary evidence; Make claims
  ride on the Zapier comparison. Negative result recorded in README.
- **Activepieces/Node-RED/Huginn** were not fetched as primary sources in
  this run; Q7 is answered by scope decision (n8n covers the set), not by
  direct evidence — named gap with re-review trigger below.
- **Pricing** for every platform: unknown, not archived. Any future
  pricing claim requires dated pricing-page captures.

## Implications for design

Derived principles (each names its claims):

1. **Make waits durable or do not offer them.** An approval that vanishes
   on restart violates the durability invariant (F-PARITY-Q6-01/Q6-02/
   Q6-03 → F-PARITY-Q9-01). Persist approvals/waits in SQLite with the
   same checkpoint discipline as pipeline runs; ship an approvals UI.
2. **Treat triggers as attachable resources, not first steps.** Sources
   reusable across flows (Windmill/Pipedream pattern,
   F-PARITY-Q2-01/Q3-01 → F-PARITY-Q10-01 item 3).
3. **Every run must be inspectable and replayable.** Captured events +
   per-step IO + retry-from-step (F-PARITY-Q3-02 → spec item 2).
4. **Version flows like code.** Snapshots on builder save, diff and
   rollback; definitions already live as YAML files (F-PARITY-Q2-03 →
   spec item 4).
5. **Prefer push triggers; poll only where push is impossible, and price
   the interval with the polling equation** (Theoretical underpinnings →
   spec item 5).
6. **Do not chase connector count.** HTTP/Code + Singer substrates give
   breadth at constant marginal cost; native connectors only where OAuth/
   write-back/passkeys make the substrate insufficient (F-PARITY-Q1-05,
   Q4-01 → boundary decision).
7. **Defer enterprise machinery explicitly.** Environments/RBAC/queue-mode
   workers are recorded non-goals until a multi-team buyer appears
   (F-PARITY-Q8-01).

Anti-patterns: in-memory-only human waits; builder saves that overwrite
without a snapshot; webhook endpoints without captured-event inspection;
polling at fixed intervals where a webhook exists.

## Gaps and next research

- **Durable approvals shipped?** Re-review trigger: when spec item 1 lands,
  re-run the Q6/Q9 checks against Thuon code and update F-PARITY-Q9-01.
- **Independent catalogue audit** (Zapier/Make app counts + pricing pages
  archived with dates) — re-review trigger: any future claim that ranks
  platforms by breadth.
- **Make primary docs + Activepieces/Node-RED/Huginn primaries** — fetch
  when the next parity revision runs, or if a self-hosting evaluation
  stakes a decision on them.
- **Pricing archive** — dated pricing pages for n8n/Windmill/Pipedream/
  Zapier/Make/Power Automate before any pricing claim is made.
- **Thuon execution-inspector prototype** — measure step IO volume per run
  to size retention/pruning before building replay storage.

## Addendum — second wave: pricing archives, Activepieces/Node-RED primaries (2026-12-13)

Closes three gaps named above ("Pricing archive", "Make primary docs +
Activepieces/Node-RED/Huginn primaries") for the platforms reachable by
direct fetch. New claims F-PARITY-Q11-01..05 (pricing) and
F-PARITY-Q7-01..02 (OSS peers); sources archived in the shared archive and
registered in sources.yaml, gate `research` green.

**Pricing models differ structurally, not just in level:**

- n8n: tiered by executions/storage/retention/active users; environments
  and version control are Enterprise rows (F-PARITY-Q11-01).
- Windmill: per-builder-seat ($20/mo/builder quoted) + compute units; the
  free Community tier still gets unlimited executions (F-PARITY-Q11-02).
- Pipedream: usage credits ($0.012/credit after 10,000 included on
  Startup); production use and SSO/SCIM/HIPAA gate upward
  (F-PARITY-Q11-03).
- Zapier: per-successful-action tasks; triggers/polling free, higher tiers
  cut cost-per-task (F-PARITY-Q11-04). This strengthens F-PARITY-Q4-01's
  catalogue claim only on pricing mechanics — the app-count claim itself
  remains single-vendor `reported`.
- Power Automate: per-user Premium $15.00/user/month paid yearly vs
  per-bot Process $150/$215 — enterprise identity/bot licensing, a
  different cost shape from usage-priced peers (F-PARITY-Q11-05).

**OSS peer check (Q7) settled:** Activepieces overlaps n8n's piece
ecosystem (280+ TypeScript pieces, also MCP-exposed, approval/delay
pieces) without a distinct execution model (F-PARITY-Q7-01); Node-RED is
the local-first event-wiring tool with a community node/flow library
(F-PARITY-Q7-02). Neither changes the build order in F-PARITY-Q10-01.

**Still open:** Make's own pricing/docs pages return 403 to direct fetch
and its help centre is a JS shell with no extractable text — recorded as
a negative result in the audit trail rather than archived. Make remains
evidenced only via the Zapier-authored comparison (F-PARITY-Q4-01,
weakest claim). Huginn was not fetched this wave.

## Addendum — third wave: Huginn primary (2026-12-13)

Closes the last unfetched OSS peer named in the gaps list. Huginn is a
self-hosted agent system: agents create/consume events along a directed
graph, watching RSS/IMAP/webhooks/MQTT and acting via notifications/APIs
with custom JavaScript/Liquid/jq logic (F-PARITY-Q7-03). Like
Activepieces (F-PARITY-Q7-01) it overlaps Thuon's existing
pipeline/trigger/connector surface; it adds a distinct *agent-event*
framing but no execution semantics Thuon lacks, so the build order in
F-PARITY-Q10-01 is unchanged. Topic total: 27 -> 28 archived sources.
