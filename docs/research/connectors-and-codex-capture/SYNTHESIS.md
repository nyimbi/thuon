# Connectors catalog + Codex Capture — synthesis

Researched 2026-12-13. Decisions informed: which connectors Thuon builds next
and on what substrate; whether/how Thuon implements Codex-Capture-class features.

## Executive synthesis

Two answers. **(1) "Codex Capture" is OpenAI's Capture plugin for Codex**
([sidekickhero-codex-capture-guide](https://www.sidekickhero.co/blog/codex-capture-help-center-guide),
[sulat-codex-capture-review](https://news.sulat.com/2026/12/08/codex-capture/),
[alphasignal-codex-capture](https://alphasignal.ai/news/openai-s-capture-plugin-turns-codex-sessions-into-pull-request-videos)):
announced 7 Dec 2026, still early (v0.2.1), it records the running app via the
bundled **Cirro** recorder/editor and attaches screenshots or captioned demo
videos to GitHub PRs / GitLab MRs. It is *not* a session-transcript capture tool —
the similarly-named OSS tools (dekyon, codex-mem, watchtower, task-trace) solve
a different job (session memory) and are catalogued separately below.
**(2) Thuon's connector strategy should be Singer-first**: adopt Meltano SDK taps
where listed and maintained (Microsoft Graph mail/calendar/Teams, Gmail read,
NetSuite/Salesforce read), hand-roll thin vendor-API connectors only where taps
are absent or write-semantics demand it (ERP writes, Gmail send/labels), and
keep Thuon's existing IMAP/local-calendar/Slack pieces as the zero-config floor.
Hosted ELT is rejected for the local-first credential posture.

Confidence: Capture's existence/shape — high (3 independent accounts + vendor
blog). Tap existence — high for listed taps. Tap *quality/maintenance* — low
until per-tap audit (Q5 open). Graph/Gmail quota mechanics — high (vendor docs).

## Problem framing

The user asked for two things that share one root: Thuon should reach the
applications where work actually happens (mail, calendar, chat, ERP/CRM), and
it should stop asking humans to describe UI changes in prose when a recording
or screenshot pair settles it instantly. Rejected framing: "Codex Capture" as a
session-transcript tool — the evidence shows the canonical referent is OpenAI's
PR-demo recorder; transcript capture is a neighbouring tool class Thuon already
half-implements (agent-terminal scrollback + supervisor log, `docs/specs/`).

## Historical context and evolution

| Date | Development | Why it mattered |
|---|---|---|
| 2017 | Singer spec published (Stitch) | Tap/target contract: discovery, catalog, SCHEMA/RECORD/STATE |
| 2020–22 | Meltano founded; SDK grows | `Tap`/`Stream` abstractions make taps mostly declarative |
| 2026-03 | Cohere-style cassette… (n/a) | — |
| 2026-12-07 | OpenAI announces Capture plugin | Codex gains record/edit/attach demo media for PRs |
| 2026-12-08 | Sulat hands-on; clone (open-capture) appears next day | Independent verification + OSS clone for other agents |

Dead end worth not re-proposing: bespoke per-vendor auth/pagination code where a
maintained tap exists — the Hub already carries that maintenance cost.

## Theoretical underpinnings

A Singer tap is a function `sync(config, catalog, state) -> (records, state')`
with invariants: **(I1)** discovery is pure — `catalog = D(config)` depends only
on config, never on live data; **(I2)** state monotonicity — `state'` after a
successful sync dominates the input state (`bookmark >= bookmark₀`) so resume
never re-reads; **(I3)** at-least-once delivery — a record may repeat after a
crash, never disappear, so targets must upsert by key. Cost identity for vendored
sync: `C_sync = Σ_streams (requests_stream × unit_cost) + LLM_tokens × price`,
bounded by quota `Q`: feasibility requires `Σ requests <= Q` per window, where
Graph's `Q` is scoped per (service × app × tenant × mailbox) with 429 +
`Retry-After` on breach ([learn-microsoft-graph-throttling](https://learn.microsoft.com/en-us/graph/throttling-limits))
and Gmail's `Q` is quota-units/minute/day ([developers-google-gmail-quota](https://developers.google.com/workspace/gmail/api/reference/quota)).
Worked instance: a mailbox delta sync polling folders every 15 min spends
`4 folders × 96 polls/day = 384` requests/day saying "nothing changed"; delta
query + change notifications collapse that to O(changes) — the theory behind
preferring delta/webhook sync over polling taps for mail/calendar.

## SOTA synthesis

**Codex Capture (F-CONNECTOR-Q1-01..Q2-03):** eight skills — capture-demo-video,
capture-screenshot, create-demo-video, plan-demo, offer-pr-demo,
check-auto-capture, share-demo-video, cirro-setup
([sulat-codex-capture-review](https://news.sulat.com/2026/12/08/codex-capture/)).
Invocation is conversational (`@Capture …`) or CLI `$capture:capture-demo-video`;
Cirro adds captions, zooms, cursor animation, input badges, privacy masks on
macOS/Windows 11/Linux. PR flow: `offer-pr-demo` assesses visibility after a PR
opens (Ask-each-time default / Always / Never); before/after pairs are laid out
side-by-side with comparable app state. Measured cost in Sulat's test: 33K tokens
raw recording, 43K edited demo + screenshot (F-CONNECTOR-Q3-01). AlphaSignal
adds version 0.2.1 + the scrub-private-data warning (F-CONNECTOR-Q1-02).

| Capability | Capture (OpenAI) | OSS clones (dekyon/codex-mem/watchtower/task-trace) | Thuon today |
|---|---|---|---|
| Record running app → video | yes (Cirro) | no (transcripts) | no (scrollback only) |
| Before/after screenshot pairs | yes | no | no |
| Privacy masks in edit | yes (post-hoc) | n/a | redact in exports only |
| Attach to PR/MR | yes | n/a | no |
| Session-end memory notes | no | yes (their core job) | partial (supervisor log, docs/specs) |
| Playwright-driven capture | via app connection | n/a | browser tools exist, unused for capture |

**Connectors (F-CONNECTOR-Q4-01..Q6-02):** the Singer contract
([singer-io-spec-md](https://github.com/singer-io/getting-started/blob/master/docs/SPEC.md))
makes taps interchangeable; the SDK generates discovery/catalog/state from
`discover_streams()` + `Stream.schema`
([sdk-meltano-discovery-docs](https://sdk.meltano.com/en/latest/implementation/discovery.html),
[gh-meltano-sdk-readme](https://github.com/meltano/sdk)). Listed taps verified:
tap-gmail ([hub-meltano-tap-gmail](https://hub.meltano.com/taps/gmail)),
singer-io tap-ms-teams ([gh-singer-io-tap-ms-teams-readme](https://github.com/singer-io/tap-ms-teams)),
Slalom tap-ms-graph ([gh-slalom-tap-ms-graph-readme](https://github.com/Slalom-Consulting/tap-ms-graph)),
tap-netsuite ([hub-meltano-tap-netsuite](https://hub.meltano.com/extractors/tap-netsuite)),
tap-salesforce — with the Hub itself warning its recorded capabilities may be
stale ([hub-meltano-tap-salesforce](https://hub.meltano.com/extractors/tap-salesforce--singer-io)).

## Contested and open questions

- **Is there an official OpenAI Capture docs page?** `developers.openai.com/codex/plugins/capture`
  and the help-center URL 404'd (recorded negative result); corroboration rests on
  Sulat + AlphaSignal + Sidekick + the plugins overview
  ([openai-codex-plugins-overview](https://learn.chatgpt.com/docs/plugins)).
  Settled by: an indexed OpenAI page appearing.
- **Capture/Cirro licensing (corrected 2026-12-13):** the official plugin and Cirro engine are proprietary (not in the published OSS repos; not installed in this workspace's plugin cache — verified by measurement). The inspectable implementation is the community Apache-2.0 clone ([gh-fcakyon-capture-plugin](https://github.com/fcakyon/claude-codex-settings/tree/main/plugins/capture)), whose skills download pinned Cirro builds (v0.4.0, sha256 lockfile). Thuon should adopt the clone's skill workflow and treat Cirro as an optional external binary, never as vendored source.
- **Tap maintenance quality per connector** (commits, issues, auth-model fit) —
  existence is proven, health is not. Settled by: per-tap audit (Q5 follow-up).
- **Capture pricing/GA**: undocumented in all three accounts; token-cost evidence
  is one reviewer's numbers. Settled by: OpenAI pricing page.

## Implications for design

- **Build a Thuon "capture" capability** (F-CONNECTOR-Q2-01, F-CONNECTOR-Q1-04): adopt the Apache-2.0 clone's eight-skill workflow as Thuon skills; backend is pluggable — vendored MIT open-capture engine preferred ([gh-shubhamsaboo-open-capture](https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/plugins/open-capture); doctor/validate/render verified on this machine), Cirro CLI when present, else Playwright+ffmpeg. Playwright-driven
  screenshot + short-video recording of a running local app, before/after pairs
  on the same route/state, privacy masking at capture time (deterministic, like
  Sidekick's, not post-hoc AI), output as artifact attachable to a chat/project
  and downloadable — Thuon's equivalent of `@Capture`, available to *every*
  harness through the agent-terminal/capability surface rather than Codex-only.
- **Connector catalog as data, not code sprawl** (F-CONNECTOR-Q10-01): a registry
  (name, substrate: meltano-tap | vendor-api | builtin, streams, auth env vars,
  maturity, quota notes) rendered in the UI; syncs run the tap as a subprocess
  emitting Singer messages into Thuon's store via a small target.
- **Credentials by env only** (F-CONNECTOR-Q8-01): tap config assembled from
  `THUON_*` env at sync time; never persisted into catalog/state artifacts.
- **Quota-aware sync** (F-CONNECTOR-Q6-01/Q6-02): delta queries and
  `Retry-After` backoff are table stakes for Graph/Gmail connectors; polling
  intervals derive from the cost identity, not fixed timers.

## Gaps and next research

- Per-tap maintenance audit for gmail/ms-graph/netsuite/salesforce (commits in
  last 12 months, open-issue ratio, auth scopes) — trigger: before first connector build.
- OpenAI Capture pricing/GA + output format spec — trigger: docs page indexed.
- ERP write paths (NetSuite SuiteTalk, Odoo XML-RPC/JSON-RPC, SAP OData) — taps
  are read-mostly; write-back design is its own note.
- Re-review condition: 2027-03 or when Meltano Hub adds/removes a listed tap above.
