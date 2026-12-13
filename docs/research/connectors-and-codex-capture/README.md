# Connectors catalog + Codex Capture — deep research audit trail

Date started: 2026-12-13. Topic slug: `connectors-and-codex-capture`.

## Market definition

**Question (one sentence):** Which external-application connectors should Thuon
build (and on what substrate — Meltano SDK / Singer taps, vendor APIs, or
existing Thuon tools), and what is "Codex Capture" as a new tool whose features
Thuon should implement or adopt?

Hidden assumptions made explicit:
- "Codex Capture" is ambiguous (see framings). It may be a GitHub project, a
  feature of Muse, or a screen/session capture utility. Stage 1 resolves
  the referent before any feature claim is made.
- "Connectors" means read/write integrations with third-party SaaS/ERP systems
  (mail, calendar, chat, CRM, finance/ERP), not outbound webhooks Thuon emits.
- Buyer/deployment: Thuon's local-first, single-operator deployment on one Mac;
  credentials live in env/config, never in a cloud vault Thuon doesn't control.
- Geography/timeframe: global SaaS APIs as of 2026-12; Kenyan/East-African
  relevance matters for ERP (e.g. M-Pesa-adjacent, local ERPs) only where a
  producer actually ships one.

Framings considered:
1. **Connector catalog as a Singer/Meltano tap inventory** — adopt the ecosystem
   rather than hand-roll. *Chosen*, because Thuon already ships a `data_integrator`
   capability built on dlt/Airbyte-style specs (prior corpus F-DATAINTEGRATOR-*),
   and Singer's spec is the de-facto tap contract with hundreds of taps.
2. **Hand-rolled vendor API clients per app** (Gmail API, Graph, HubSpot...) —
   rejected as the *default*: each is a bespoke auth/pagination/rate-limit surface;
   chosen only where no acceptable tap exists or write-back semantics differ.
3. **Codex Capture = a Muse feature to clone** vs **= an independent OSS tool
   to adopt/integrate** vs **= a capture-for-transcription utility**. All three are
   carried into stage 2 as separate sub-questions; the referent is settled by
   evidence (does a canonical project/feature with that name exist?).

## Sub-questions

DAG (≥8; each independently answerable, one researcher lane each):

- Q1: What is "Codex Capture" — canonical referent, publisher, license, maturity?
- Q2: What does Codex Capture actually do feature-by-feature (capture mechanics,
  outputs, formats, integrations)?
- Q3: How do comparable code-session capture tools work (terminal recording,
  transcript/artifact capture, Codex/Claude session export)?
- Q4: What is the Meltano SDK / Singer spec contract (discovery, catalog, state,
  schema/SDK classes), and what does adopting it cost/buy?
- Q5: Which Singer taps exist for Gmail, Google Calendar, Microsoft (Outlook/
  Teams/Graph), Slack, and ERPs (NetSuite, SAP, Odoo, Dynamics, QuickBooks,
  Xero, Salesforce)? Maturity, license, maintenance signal per tap.
- Q6: Where no tap qualifies, what do the vendor APIs require (auth model,
  scopes, quotas, write semantics) — Gmail API, Google Calendar API, Microsoft
  Graph (mail/calendar/Teams), Slack API, HubSpot/Salesforce, NetSuite/SAP/Odoo?
- Q7: What do Thuon's *existing* tools already cover (IMAP email reader/sender,
  local calendar/ICS, Slack webhook, SQL executor) and what is the gap list?
- Q8: Security/credential handling: how do taps store secrets (config/env/state),
  what does Singer's spec mandate, and what must Thuon add (env-only keys rule)?
- Q9: Economics: self-host tap vs vendor API vs hosted (Fivetran/Airbyte Cloud)
  — cost per record/connection, rate limits, operational burden.
- Q10: What should Thuon's connector catalog contain (prioritised build order for
  its actual users: PSC/security ops, RFP/consulting, EA professionals), and on
  which substrate per connector?

## Method

Plan-before-searching (stage 3). Source classes per sub-question, minimum one
independent (non-vendor) source per sub-question:

| Q | Primary class | Independent class |
|---|---|---|
| Q1–Q3 | vendor/project docs + repo | press/OSS discussion, independent reviews |
| Q4 | SDK docs (meltano) | Singer spec repo, third-party guides |
| Q5 | tap READMEs (GitHub) | Meltano Hub listings, community issues |
| Q6 | vendor API docs | independent API guides/comparisons |
| Q7 | in-repo measurement (tools/) | — (repo measurement, RESEARCH.md §1) |
| Q8 | Singer spec + SDK docs | security analyses |
| Q9 | vendor pricing pages | independent cost comparisons |
| Q10 | synthesis of Q4–Q9 | — |

Boolean queries (lane 1 = native web search; recorded verbatim in
`## Search lanes` as executed):
- `"Codex Capture" tool capture codex sessions`
- `Meltano SDK Singer tap tutorial discovery catalog state`
- `Singer tap Gmail Google Calendar Microsoft Graph Outlook`
- `Singer tap NetSuite SAP Odoo ERP connector`
- `Microsoft Graph API mail calendar Teams quotas scopes`
- `Gmail API quotas authentication scopes limits`

Inclusion: serves this deployment (local, single-operator), public evidence,
maintained within ~24 months or explicitly marked stale. Exclusion: defunct
repos with no commits, vendor-authored comparisons as sole source, anything
behind a paywall without an archive path.

Prior corpus: `docs/research/findings.yaml` F-DATAINTEGRATOR-01.. (dlt schema
contracts, Airbyte secret handling) reused by id; `docs/research/data-integrator/`
topic is the closest prior lane. No `sources.yaml` exists yet in this repo
(pre-PFCT topics predate it); this run creates the registry from scratch and
records that as a decision.

## Quantities

| Quantity | Unit | Source | Date |
|---|---|---|---|
| Singer taps in Meltano Hub | count | repo | TBD (Q5) |
| Gmail API quota | units/day | TBD (Q6) | 2026-12 |
| Graph API request units | units/second/app | TBD (Q6) | 2026-12 |
| Research cost | tokens | this run | 2026-12 |

## Sources

Registry: `docs/research/sources.yaml` (created by this run — the repo had none). Extracts: `docs/research/sources/<id>.md`; raw `sources/raw/`; conversions `sources/md/`; manifest `sources/INDEX.md`.

| id | kind | tier | credibility |
|---|---|---|---|
| sidekickhero-codex-capture-guide | vendor_blog (sells) | T3 | 0.35 |
| sulat-codex-capture-review | press | T2 | 0.60 |
| alphasignal-codex-capture | press | T2 | 0.60 |
| openai-codex-plugins-overview | vendor (sells) | T2 | 0.60 |
| gh-fcakyon-claude-codex-settings-readme | repo | T3 | 0.30 |
| gh-fcakyon-capture-plugin | repo | T3 | 0.30 |
| codex-docs-open-source | vendor | T2 | 0.50 |
| gh-openai-plugins-readme | repo (sells) | T3 | 0.30 |
| gh-petehottelet-dekyon-readme | repo | T3 | 0.30 |
| gh-2kdarki-codex-mem-readme | repo | T3 | 0.30 |
| gh-braintied-watchtower-readme | repo | T3 | 0.30 |
| gh-wzhang35-task-trace-readme | repo | T3 | 0.30 |
| sdk-meltano-discovery-docs | vendor | T2 | 0.50 |
| singer-io-spec-md | oss | T2 | 0.70 |
| gh-meltano-sdk-readme | repo | T3 | 0.30 |
| hub-meltano-tap-gmail | repo | T3 | 0.30 |
| gh-singer-io-tap-ms-teams-readme | repo | T3 | 0.30 |
| gh-slalom-tap-ms-graph-readme | repo | T3 | 0.30 |
| hub-meltano-tap-netsuite | repo | T3 | 0.30 |
| hub-meltano-tap-salesforce | repo | T3 | 0.30 |
| learn-microsoft-graph-throttling | vendor (sells) | T2 | 0.60 |
| developers-google-gmail-quota | vendor (sells) | T2 | 0.60 |

PRISMA: identified 24 (search hits across lanes) → screened 22 → excluded 2 (guessed OpenAI URLs 404 — recorded as negative results, not sources) → included 20 archived registry rows (18 initial + clone/codex-docs/plugins-readme; one URL was a 404 page and excluded).

## Decisions

| # | Decision | Alternatives rejected | Evidence that would reverse |
|---|---|---|---|
| D1 | Singer/Meltano as default substrate, vendor APIs where no tap qualifies | Hand-roll everything; buy hosted ELT | Tap quality audit (Q5) showing dead taps for core apps |
| D2 | "Codex Capture" referent settled by evidence before feature claims | Assume Muse feature / assume OSS tool | Q1 findings |

## Rejected options

- Hand-rolling every connector (maintenance surface × N vendors).
- Hosted ELT (Fivetran/Airbyte Cloud) as default — contradicts local-first
  credential posture (revisited in Q9 with costs).

## Negative results

- `developers.openai.com/codex/plugins/capture` → 404 (redirects to a learn.chatgpt.com not-found page). No canonical OpenAI Capture docs page at that path.
- Guessed help-center URL → 404.
- Lane 1 native web search (keyless) unavailable — error recorded; RustXNG lane used instead.
- No single canonical OSS "Codex Capture" project exists: the name resolves to OpenAI's proprietary plugin plus independent session-capture tools (negative result for the naive framing).
- Capture is NOT installed in this workspace (`~/.codex/plugins/cache/openai-curated/` holds github/gmail/google-calendar/google-drive only; no capture/cirro) — measured locally.

## Search lanes

Lane 1 attempted first (native websearch): failed, keyless access unavailable. Lane used: RustXNG search + direct curl fetch/archive (raw bytes stored). Verbatim queries (2026-12-13):
- `"Codex Capture" tool capture Codex sessions transcripts GitHub`
- `Meltano SDK Singer tap discovery catalog state streams`
- `site:hub.meltano.com singer tap gmail google calendar`
- `Singer tap Microsoft Graph Outlook mail calendar Teams tap-microsoft`
- `Singer tap ERP NetSuite SAP Odoo QuickBooks Xero Salesforce Meltano Hub`
- `Microsoft Graph API quotas throttling limits mail calendar delta query`
- `OpenAI Codex Capture plugin @Capture Cirro demo skill December 2026`
- `"capture-demo-video" Codex skill $capture`
Direct fetches: sidekickhero guide (200), alphasignal (200), sulat review (200), fcakyon clone files (200).

## Citation discharge

Requirement: quota feasibility must be checked against published vendor limits before designing a connector (F-CONNECTOR-Q6-01/Q6-02).
Conditions: (1) Graph throttling scoped per service/app/tenant/mailbox with 429+Retry-After — discharged by learn-microsoft-graph-throttling passages. (2) Gmail metered in units/min/day per project+user — discharged by developers-google-gmail-quota passages.
Derivation: Thuon Graph/Gmail syncs must budget against those scopes and honour Retry-After; poll-everything designs are infeasible at mailbox scale.
Stop: neither source covers paid-tier pricing or negotiated tenant limits.

Requirement: a Capture implementation must not depend on unlicensed source (F-CONNECTOR-Q1-03/Q1-04).
Conditions: (1) official Capture/Cirro absent from published OSS enumerations — discharged by codex-docs-open-source + gh-openai-plugins-readme passages and local measurement (no capture/cirro in plugin cache). (2) clone is Apache-2.0 with sha256-pinned Cirro downloads — discharged by gh-fcakyon-capture-plugin passages (plugin.json license + lockfile).
Derivation: Thuon adopts the clone's skill workflow and treats Cirro as an optional external binary.
Stop: Cirro's own license terms were not independently verified beyond the clone's distribution mechanism.

## Depth review

Same-author review (no fresh-context reviewer commissioned; labelled honestly).

| Axis | Score | Sentence |
|---|---|---|
| Specificity | 2 | Claims carry versions (0.2.1), token counts (33K/43K), eight named skills, quota scopes; tap quality unquantified. |
| Independence | 2 | Sulat/AlphaSignal independent of OpenAI; tap existence rests on Hub/repo listings (vendor-adjacent). |
| Corroboration | 2 | Capture identity has 3 independent accounts; per-tap claims mostly single-source. |
| Contradiction | 2 | Initial OSS-tool framing contradicted by proprietary evidence — corrected in synthesis and recorded. |
| Completeness | 2 | Matrix covers capture + connector jobs; ERP write paths not covered (named gap). |
| Actionability | 3 | Build order named: clone skills + pluggable backend; Singer-first catalog with substrate per connector. |

Weakest claim: F-CONNECTOR-Q5-01..04 (tap existence ≠ tap health). Evidence that would change it: per-tap maintenance audit. Not checked: Cirro binary license terms; OpenAI pricing/GA; the reelstack clone article (unarchived). Fixed during review: proprietary-vs-OSS correction (verified + archived), 404 negatives recorded, clone skills archived in full, gate run green.
