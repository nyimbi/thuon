# Capability SOTA Upgrade Plan

Scope: the six lowest-scoring capabilities from the thinness audit
(`data_integrator`, `workflow_automator`, `customer_relationship_manager`,
`human_resource_manager`, `financial_accountant`, `project_task_manager`).
Audit signals: 24–48 LOC, no test references, silent `except: pass`, LLM JSON
parsed with a regex and trusted as-is.

Every entry follows the same phases:

- **P0 correctness** — input validation, structured output, no silent failure.
- **P1 determinism** — IDs, arithmetic, scores and references computed in code,
  never trusted from the model.
- **P2 persistence** — writes are transactional and their outcome is reported.
- **P3 depth** — domain logic borrowed from the SOTA projects below.
- **P4 tests** — one deterministic test per rule, fake LLM only.

SOTA repositories were verified live (HTTP 200) on 2026-12-12.

## Shared foundation

`core/capability_support.py` provides the primitives all six adopt:

| Primitive | Purpose |
|---|---|
| `CapabilityInputError` | Typed validation failure, surfaced to the API as a 4xx |
| `require_text` / `require_list` / `require_date` | Argument validation with precise messages |
| `redact_secrets` | Recursive redaction before anything enters a prompt |
| `structured_call` | `validated_llm_call` + a guaranteed dict with `status` (`success`/`degraded`) and raw fallback text |
| `persist_record` | One write; a failure is logged and returned as `{saved: false, error}`, never swallowed |
| `stable_id` / `clamp` | Deterministic slugs and bounded numerics |

---

## 1. `data_integrator`

**Current:** 24 LOC. Builds a prompt, redacts secrets only at the top level,
returns whatever JSON the model emits, and relabels a parse failure as
`status: success`.

**SOTA references**

| Project | URL | What to borrow |
|---|---|---|
| dlt | https://github.com/dlt-hub/dlt | Declarative source/pipeline model, schema inference, incremental state |
| Airbyte | https://github.com/airbytehq/airbyte | Connector spec (config schema), catalog discovery, sync modes |
| Meltano | https://github.com/meltano/meltano | ELT config as versioned metadata, plug-in isolation |

**Gaps:** secrets leak through nested dicts; `connection_id` is invented by the
LLM; a failed parse is reported as success; no validation of the discovered
schema; no record of what was redacted.

**Phases**

- **P0:** validate `source_name`/`source_type`, require a dict of connection
  parameters; recursive redaction; `required_keys=['schema_discovery']`;
  degraded status on parse failure with the raw text preserved.
- **P1:** deterministic `connection_id = <source>-<type>`; normalise
  `schema_discovery` into `[{name, fields: [...], record_count_estimate}]`;
  reject entries without a name; clamp negative counts to `null`.
- **P2:** optional `data_handler` persistence into `data_sources` with a
  reported outcome; never persist credentials.
- **P3:** emit a connector-spec-shaped config (host/port/database/user, secret
  *references* only) so it can feed dlt/Airbyte-style pipelines.
- **P4:** tests for nested redaction, degraded fallback, deterministic id,
  schema normalisation, persistence failure reporting.

## 2. `workflow_automator`

**Current:** 25 LOC. Formats triggers/actions into a prompt and returns the
model's JSON; parse failures are relabelled `success`; no structural checks.

**SOTA references**

| Project | URL | What to borrow |
|---|---|---|
| Windmill | https://github.com/windmill-labs/windmill | Step graph as code, retries, per-step isolation |
| n8n | https://github.com/n8n-io/n8n | Trigger/action node model, error branches |
| Temporal | https://github.com/temporalio/temporal | Durable execution, retry policies, activity semantics |
| Prefect | https://github.com/PrefectHQ/prefect | Task/flow state machine, retries and caching |

**Gaps:** no validation of triggers/actions; steps may be unordered,
duplicated, or missing retry/error policy; `workflow_id` is model-invented.

**Phases**

- **P0:** require a non-empty name, description, triggers and actions;
  `required_keys=['workflow_steps']`; degraded fallback.
- **P1:** deterministic `workflow_id` slug; renumber steps `1..n`; dedupe step
  names; fill `retry_policy` and `error_handling` defaults when absent; echo
  `trigger_count`/`action_count`.
- **P2:** validate decision nodes: every `true_branch`/`false_branch` names an
  existing step (drop invalid branches with a warning).
- **P3:** emit a portable JSON workflow spec (`{triggers, steps, retries}`) that
  could be compiled to Windmill/n8n.
- **P4:** tests for renumbering, dedupe, default policies, invalid decision
  branches, fallback.

## 3. `customer_relationship_manager`

**Current:** 37 LOC. Raw `generate_text` + regex JSON; insert failures are
swallowed; no id or health-score normalisation.

**SOTA references**

| Project | URL | What to borrow |
|---|---|---|
| SuiteCRM | https://github.com/SuiteCRM/SuiteCRM | Account/contact/opportunity data model, activity history |
| EspoCRM | https://github.com/espocrm/espocrm | REST API entity model, relationship graph |
| Odoo CRM | https://github.com/odoo/odoo | Pipeline stages, lead scoring, next-activity planning |

**Gaps:** silent persistence failure; model-invented `customer_id`; unbounded
`account_health_score`; no contact validation.

**Phases**

- **P0:** validate name/industry, require a dict of contact details; structured
  call; no silent `except`.
- **P1:** deterministic `customer_id` slug; clamp `account_health_score` to
  0–100; coerce pain points/buying signals to lists; normalise the relationship
  stage to a known pipeline value.
- **P2:** persist `{name, industry, contact_details}` and return
  `persistence: {saved, error?}`; validate email/phone shape as warnings, not
  hard failures.
- **P3:** emit a next-activity record (`action`, `owner`, `due`) per
  recommended action.
- **P4:** tests for clamping, id, persistence success/failure, degraded AI.

## 4. `human_resource_manager`

**Current:** 40 LOC. Raw LLM JSON, swallowed insert errors, no date validation.

**SOTA references**

| Project | URL | What to borrow |
|---|---|---|
| Frappe HR | https://github.com/frappe/hrms | Onboarding checklist, 30/60/90 goals, employee lifecycle |
| OrangeHRM | https://github.com/orangehrm/orangehrm | Employee records, access provisioning, compliance tracking |

**Gaps:** invalid `start_date` accepted; silent persistence; model-invented id;
no schedule normalisation.

**Phases**

- **P0:** validate all four inputs, `start_date` must be ISO `YYYY-MM-DD`;
  structured call.
- **P1:** deterministic `employee_id`; sort the onboarding schedule by day;
  coerce `30_60_90_day_goals` to `{day_30: [...], day_60: [...], day_90: [...]}`;
  ensure every required training item has a `mandatory` bool.
- **P2:** persist the employee record with a reported outcome.
- **P3:** derive access requests from `systems_access_needed` with a
  least-privilege default and a request date.
- **P4:** tests for date rejection, schedule ordering, goal coercion,
  persistence failure.

## 5. `financial_accountant`

**Current:** 41 LOC. Trusts the LLM for money. `subtotal`, `tax_amount`,
`total_amount` and `line_total` are whatever the model wrote; insert failures
are swallowed.

**SOTA references**

| Project | URL | What to borrow |
|---|---|---|
| Beancount | https://github.com/beancount/beancount | Double-entry invariants, decimal arithmetic |
| Invoice Ninja | https://github.com/invoiceninja/invoiceninja | Invoice lifecycle, line items, payment terms |
| Akaunting | https://github.com/akaunting/akaunting | Tax handling, journal linkage, numbering |

**Gaps:** arithmetic is non-deterministic and can be wrong; no date ordering
check; no item validation; silent persistence.

**Phases**

- **P0:** validate `customer_id`, non-empty items with `quantity > 0` and
  `unit_price >= 0`, ISO dates with `due_date >= invoice_date`.
- **P1 (critical):** recompute every `line_total = quantity × unit_price`,
  `tax = line_total × tax_rate`, then `subtotal`, `tax_amount`,
  `total_amount = subtotal + tax − discount` using `Decimal`, rounding to 2 dp.
  The model's numbers are overwritten, never trusted.
- **P2:** deterministic invoice number `INV-<date>-<hash>`; persist the
  recomputed total with a reported outcome.
- **P3:** balance check: sum of accounting-code amounts must equal
  `total_amount`, else attach a `warning`.
- **P4:** tests for recomputation, rounding, date ordering, bad items,
  persistence failure.

## 6. `project_task_manager`

**Current:** 43 LOC. Raw LLM JSON; tasks can have duplicate ids, dangling
dependencies and unknown statuses; silent persistence.

**SOTA references**

| Project | URL | What to borrow |
|---|---|---|
| OpenProject | https://github.com/opf/openproject | Work packages, dependencies, Gantt scheduling |
| Plane | https://github.com/makeplane/plane | Issue hierarchy, cycles, state groups |
| Vikunja | https://github.com/go-vikunja/vikunja | Task lists, labels, Kanban states |
| Taiga | https://github.com/taigaio/taiga-back | Backlog/sprint model, user stories, roles |

**Gaps:** no dependency integrity, no id uniqueness, no status whitelist,
model-computed total hours, silent persistence.

**Phases**

- **P0:** validate name/description/team/deadline (`YYYY-MM-DD`, future or
  today); structured call.
- **P1:** deterministic `project_id`; assign missing `task_id`s; drop
  dependencies that reference unknown tasks (with warnings); whitelist status
  (`todo|in_progress|blocked|done`); recompute
  `estimated_total_hours = Σ task.estimated_hours`.
- **P2:** detect dependency cycles (DFS) and break them with a warning;
  persist the project with a reported outcome.
- **P3:** derive milestones from task groups when the model returns none.
- **P4:** tests for dangling deps, duplicates, cycle breaking, status
  whitelist, recomputed hours, persistence failure.

## Sequencing

1. `core/capability_support.py` + its tests.
2. `financial_accountant` (highest correctness risk: money).
3. `project_task_manager`, `customer_relationship_manager`,
   `human_resource_manager` (persistence + normalisation).
4. `data_integrator`, `workflow_automator` (structural specs).
5. Full suite after each capability.

---

# Tranche 2

Seven capabilities scoring ≥ 6 in the audit. LOC 53–187. All SOTA URLs verified
live (HTTP 200) on 2026-12-12.

## P0 bug common to `pre_meeting_brief`, `meeting_notes_extractor`, `weekly_review_generator`

They call `self._ai.generate(prompt)`, but `AIModel` only defines
`generate_text` / `generate_stream` (`core/ai_engine.py:35`). Every invocation
through the standard engine raises `AttributeError`. P0: resolve
`generate_text` first, fall back to `generate` only for custom engines, and add
a regression test.

## `rfp_competitor_analyst` (103 LOC)

SOTA: [loootai/looot-battlecards](https://github.com/loootai/looot-battlecards)
(battlecards with a source and date per claim), [agno-agi/context](https://github.com/agno-agi/context)
(work context as a private CRM).
Gaps: search failures crash the run; lists may hold duplicates/empties; graph
upsert errors are swallowed.
Phases: P0 validate title, wrap both searches with a warning on failure;
P1 `structured_call` with required `known_incumbents`/`likely_bidders`;
normalise to unique non-empty names; P2 report `graph_updates`
(`competitors`, `appearances`, `errors`) instead of `pass`; P3 attach the
search queries and source counts to every claim.

## `CybersecurityGuardian` (59 LOC)

SOTA: [projectdiscovery/nuclei](https://github.com/projectdiscovery/nuclei)
(template-driven checks), [aquasecurity/trivy](https://github.com/aquasecurity/trivy)
(dependency/container evidence), [greenbone/openvas-scanner](https://github.com/greenbone/openvas-scanner),
[wazuh/wazuh](https://github.com/wazuh/wazuh).
Gaps: raw JSON trusted; severity free-form; risk score unbounded; NVD failure
silent.
Phases: P0 validate description and `scan_type ∈ {quick, deep}`; P1
`structured_call` required `vulnerabilities`; clamp `risk_score` 0–10;
whitelist severity; dedupe CVE ids and reject malformed ones with a warning;
P2 report whether NVD enrichment succeeded; P3 separate observed CVEs from
model-inferred risks.

## `LegalComplianceOfficer` (99 LOC)

SOTA: [The-Atticus-Project/cuad](https://github.com/The-Atticus-Project/cuad)
(expert-annotated contract dataset and clause taxonomy).
Gaps: per-chunk parse failures are swallowed; no record of which chunks failed;
final score unbounded; fallback says `success`.
Phases: P0 validate contract text and standards; P1 track `chunks_failed` and
surface it; P2 `structured_call` for the synthesis with required
`overall_compliance_score`/`standards_analysis`; clamp 0–100; whitelist
`legal_risk_rating`; P3 label the fallback `degraded`, keep the raw text.

## `website_seo_optimizer` (65 LOC)

SOTA: [StJudeWasHere/seonaut](https://github.com/StJudeWasHere/seonaut),
[wojcikdominik/openspider](https://github.com/wojcikdominik/openspider),
[StanGirard/seo-audits-toolkit](https://github.com/StanGirard/seo-audits-toolkit).
Gaps: silent empty fallback with no reason; no length checks on metadata.
Phases: P0 validate content; P1 `structured_call` required
`optimized_content`/`title_tag`/`meta_description`; P2 warn when the title is
not 30–65 chars or the description not 120–165; normalise
`heading_structure` to `{level, text}`; default `canonical_url` to `page_path`.

## `pre_meeting_brief` (151 LOC)

SOTA: [airweave-ai/sales-context-agent](https://github.com/airweave-ai/sales-context-agent),
[arc-claw-bot/openclaw-meeting-briefer](https://github.com/arc-claw-bot/openclaw-meeting-briefer).
Gaps: the `generate` crash; unbounded `duration_minutes`; unvalidated date;
list fields may be non-lists.
Phases: P0 fix the call, validate attendees, ISO date check, clamp duration
5–480; P1 `structured_call` with required `talking_points`; coerce every list
field; P2 echo normalised `_meta` and a `status`.

## `meeting_notes_extractor` (158 LOC)

SOTA: [elmoghany/meeting-scribe](https://github.com/elmoghany/meeting-scribe),
[alinur527/ai-meeting-minutes](https://github.com/alinur527/ai-meeting-minutes)
(Whisper + diarization + evidence).
Gaps: the `generate` crash; task/calendar/memory side effects swallowed; action
items unvalidated.
Phases: P0 fix the call, validate transcript; P1 `structured_call` required
`summary`/`action_items`/`decisions`; normalise items (non-empty task, priority
1–3, ISO deadline or empty); P2 return `side_effects` with created ids and
errors for tasks/calendar/memory; P3 keep the raw model text on degradation.

## `weekly_review_generator` (187 LOC)

SOTA: [SimonTheSalesBooster/ceo-weekly-review](https://github.com/SimonTheSalesBooster/ceo-weekly-review),
[aryamccarthy/weekly-review](https://github.com/aryamccarthy/weekly-review).
Gaps: the `generate` crash; invalid `week_ending` raises a raw `ValueError`;
the model can rewrite the week date; severity free-form.
Phases: P0 fix the call, validate `week_ending` with a clear error; P1
`structured_call` required `headline`/`pipeline`/`tasks`; force
`week_ending`/`week_start` to the computed values; whitelist risk severity and
clamp counts to non-negative ints; P2 report which stores were unavailable.

---

# Tranche 3

Seven capabilities from the next audit band. SOTA URLs verified live (HTTP 200)
on 2026-12-12. Status: **implemented and tested** (`tests/ci/test_capability_tranche3_upgrade.py`).

## `skills_run` (in `skill_hub.py`)

SOTA: [enthrium/open-enthrium-ai-agent-runtime](https://github.com/enthrium/open-enthrium-ai-agent-runtime),
[LingyiChen-AI/OpenSkills](https://github.com/LingyiChen-AI/OpenSkills) (progressive disclosure),
[Geeksfino/openskills](https://github.com/Geeksfino/openskills) (sandboxed skill runtime).
Implemented: non-empty skill required; runner exceptions returned as
`{status: error}` instead of propagating; results annotated with `skill` and
`status`; non-dict results wrapped.
Remaining: sandboxing skill execution (the SOTA runtimes isolate with seatbelt /
Landlock) is a security phase, not yet done.

## `website_section_writer`

SOTA: [Demilade01/LauncCraft](https://github.com/Demilade01/LauncCraft),
[TheMattBerman/landing-page-factory](https://github.com/TheMattBerman/landing-page-factory)
(strategy-first, no invented proof).
Implemented: validated output, `word_count` recomputed, keyword
dedupe/normalisation, degraded status with raw text preserved.
Remaining: claims-vs-company-context checking ("no invented proof").

## `social_post_writer`

SOTA: [SamurAIGPT/social-post](https://github.com/SamurAIGPT/social-post),
[msk0442/AI-Social-Media-Post-Generator](https://github.com/msk0442/AI-Social-Media-Post-Generator).
Implemented: platform whitelist with warning fallback, `character_count`
recomputed, hashtag dedupe, thread normalisation, over-limit warning.
Remaining: per-platform hard limits beyond Twitter (Instagram/LinkedIn).

## `blog_section_writer`

SOTA: [Juliusolsson05/openSEO](https://github.com/Juliusolsson05/openSEO),
[IamRamgarhia/BlogPilot-Open-Source-AI-SEO-Content-Studio](https://github.com/IamRamgarhia/BlogPilot-Open-Source-AI-SEO-Content-Studio),
[hassanrrraza/omnisearch-ai](https://github.com/hassanrrraza/omnisearch-ai),
[SamurAIGPT/blogger-cms](https://github.com/SamurAIGPT/blogger-cms).
Implemented: heading required for sections, `word_target` clamped 50–3000,
`word_count` recomputed, short-section warning, degraded raw text preserved.
Remaining: keyword placement/structure scoring from the SEO studios above.

## `rfp_customer_researcher`

SOTA: [valinorintelligence/rfpilot](https://github.com/valinorintelligence/rfpilot).
Implemented: issuer required, search/market-signal/CRM failures reported as
warnings, string lists deduplicated, validated output with status.
Remaining: cite which search results support each priority.

## `course_creator`

SOTA: [adnanahmaddev/synapse](https://github.com/adnanahmaddev/synapse),
[justaddwater-in/coursetitan](https://github.com/justaddwater-in/coursetitan),
[course-code-framework/coursecode](https://github.com/course-code-framework/coursecode) (SCORM/LTI export).
Implemented: objectives required, duration clamped 1–200, modules renumbered and
hours summed, assessment array parsed with `extract_json_array` and a warning on
failure.
Remaining: SCORM/LTI export (CourseCode is the reference).

## `supply_chain_resilience_planner`

SOTA: [carbon-evolution/horus](https://github.com/carbon-evolution/horus),
[jithinmathws/supplyChainRiskAnalyzer](https://github.com/jithinmathws/supplyChainRiskAnalyzer) (graph digital twin),
[virbahu/supplier-risk-scoring](https://github.com/virbahu/supplier-risk-scoring).
Implemented: description required, search failures warned, risk entries
normalised (likelihood/impact whitelist, score clamped 1–10, lists coerced),
resilience score clamped.
Remaining: graph-based cascade simulation (the NetworkX digital-twin pattern).
