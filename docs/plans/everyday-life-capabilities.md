# Everyday-life capability list (single planning list)

The one list to plan against. Merges (a) the 2026-12-15 gap analysis of
what a person needs weekly that Thuon (159 caps) cannot do, with (b) the
PersonalOS adoption review (`/Users/nyimbiodero/src/pjs/PersonalOS`:
389 service files, 641 canonical files in `domains/`, ~85 capability
groups — its own catalog is stale). Every item is annotated with its
source: **[POS adopt]** = clean-room reimplementation of a tested
PersonalOS design (round-1 pattern: Thuon idiom, Thuon stores, no
runtime dependency; PersonalOS modules import their SQLAlchemy stack,
so wholesale code import is never the right form — port deterministic
algorithms only), **[POS adapt]** = merge the design into an existing
Thuon cap, **[new]** = build fresh on Thuon substrate.

Already adopted from PersonalOS in round 1 (no action): situation_picture,
action_extract, decision_log, /inbox, news_radar, receipt_to_table
pipeline, subscription_radar, hybrid_search, vault_export, usage_stats,
rank_sessions, telegram approvals, clip-to-KB, hotkey capture,
travel_brief. See `personalos-adopt-adapt.md`.

Thuon's centre of gravity is work-shaped (RFPs, fleet SSH, content,
connectors, research); life-shaped jobs are mostly absent — and
Thuon's substrates (local-first single-user store, notebook/KB, voice,
vision, wearable events, schedulers, messaging caps) fit them
unusually well, especially privacy-sensitive ones (medical, family,
money) where a cloud assistant is a hard sell.

## Per-domain gaps (exists → missing, capability-shaped)

### Trips and documents
Exists: `travel_brief` (destination brief only), `calendar_tool`.
Missing:
- `trip_planner` + `trip_wallet` + `packing_list` — **[POS adopt]** expand
  `travel_brief` using `domains/travel/compiler.py` (723 ln, tested):
  day-by-day itinerary, bookings harvested from Gmail/calendar into one
  wallet document with disruption re-checks, weather-driven packing list.
- `flight_price_watch` — **[new]** route+date polling (shares the
  price_watch substrate below).
- `trip_expenses` — **[POS adapt]** receipt capture/pipeline design into
  `extract_to_table`; split by traveller, settled totals.
- `expiry_radar` — **[POS adopt]** `domains/documents/renewal_service.py`
  (417 ln, tested) + `domains/deadlines`: passports, licences, insurance,
  warranties, vehicle inspection — one deadline surface (Thuon's
  `subscription_radar` is the template) surfacing in daily_brief /
  situation_picture.

### Shopping & household money
Exists: `finance_intelligence` (budget/portfolio over *supplied JSON* —
no ingestion), `extract_to_table`, `subscription_radar`.
Missing:
- `price_watch` — **[POS adopt]** `domains/price/watch.py` (215 ln):
  product URL/name → price history + drop alerts.
- `finance_import` — **[POS adopt]** `domains/finance/import_service.py`
  (448 ln) + ingestion spine: statement/CSV/M-Pesa/SMS → persisted
  transactions with content-hash dedup — the ingestion finance_intelligence
  lacks — then **[POS adapt]** `budget_service`, `budget_monitor`, `debt`,
  `goal`, `forecast`, `coach`/`prevention` nudges into
  `finance_intelligence` as persisted budgets + variance alerts.
- `bill_calendar` — **[new]** due dates harvested from email/docs,
  reminder ladder (deadlines domain supplies the entity).
- `receipt_vault` — **[POS adapt]** `receipt_{capture,pipeline}_service`,
  `email_receipt_parser` → photo/email receipts with warranty and
  return-window alerts (pipeline template exists; capture leg missing).
- `grocery_list` / `pantry` — **[new]** photo of fridge/pantry → stock
  list (vision captioning exists).
- NL transaction entry — **[POS adapt]** `domains/finance/nl_service`
  into chat/`extract_to_table`.

### Food
Nothing food-shaped. Missing:
- `recipe_vault` — **[new]** save/normalize recipes from web/bookmarks.
- `meal_planner` — **[POS adapt]** `plugins/meals` design (thin routes);
  build native: week plan from dietary profile + recipes → grocery list.
- `fridge_expiry` — **[new]** expiry tracking from receipt dates/labels.

### Meetings & communication rhythm
Exists: `zoom_meetings`, `meeting_notes_extractor`, `pre_meeting_brief`,
`email_reader/sender`, messaging caps.
Missing:
- `meeting_followthrough` — **[new]** chased action items (owner nudges
  via messaging caps, overdue escalation into situation_picture).
- `recording_to_notes` — **[new]** one-shot glue (Zoom recording → Cohere
  transcribe → notes → tasks); pieces exist.
- `scheduler_assistant` — **[new]** propose times across calendars,
  timezone-fair.
- Open-loop tracking — **[POS adapt]** `conversation_continuity_service`
  (promises/commitments) + `communication_coach/digest` into `daily_brief`
  and inbox triage below.

### Home & living
Nothing home-shaped (PersonalOS `plugins/home`, `plugins/assets` are
thin routes — design reference only). Missing, all **[new]**:
- `home_maintenance` — appliances, service dates, contractor history.
- `insurance_vault` — policies, renewals (feeds expiry_radar), claim packs.
- `local_services` — vetted tradespeople directory in KB.
- `energy_dashboard` — utility bills → usage/cost trend.
- `assets_register` — **[POS adapt]** `plugins/assets` design: what you
  own, warranty/service state (pairs with receipt_vault).

### Medical & health (local-first is the differentiator)
Nothing. PersonalOS health/fitness/nutrition plugins are thin routes;
take only the `coaching/` adherence-loop framework (plans + adherence
review, 10 test files) as **[POS adapt]** design. Build **[new]**:
- `medication_schedule` — doses, refills, adherence log (wearable check-off).
- `symptom_diary` — voice/wearable capture → doctor-ready timeline; photos.
- `appointment_prep` — questions list + records pack from KB.
- `screening_radar` — vaccinations/screenings due dates (expiry_radar kin).
- `lab_trends` — lab PDFs → longitudinal table (`extract_to_table`).

### People, relationships, social
Exists: work CRM only. Missing:
- `personal_crm` — **[POS adopt]** `domains/social/crm.py` (345 ln) +
  `counterparty/relationship`: people graph (birthdays, last contact,
  topics, how-you-know) fed by iMessage/email read locally.
- `occasion_radar` — **[POS adopt]** (same source): birthdays/anniversaries
  + gift journal (ideas captured year-round, given/received log).
- `hosting_planner` — **[new]** guest list, invites via messaging caps,
  RSVP tracking, menu from meal_planner.

### Exercise, habits, body
Exists: `wearable_events` (micro-interaction bus), `voice`.
Missing:
- `workout_planner` — **[new]** weekly plan by goal/equipment/time.
- `habit_tracker` — **[POS adapt]** coaching adherence loop: streaks/
  check-ins from wearable events + voice, reviewed in daily_brief.
- `nutrition_log` — **[new]** meal photo → estimate + diary (vision exists).

### Study & learning
Exists (strong): notebook chat/flashcards/quiz/podcast/video, course_creator.
Missing:
- `spaced_repetition` — **[POS adopt]** `domains/spaced_repetition`
  (deterministic SM-2, CAP-064) + `domains/flashcard` over notebook
  flashcards: SQLite schedule, due queue, again/hard/good/easy grading
  in the player UI, retention stats. Port the SM-2 math clean-room.
- `skill_tree` — **[POS adapt]** `skill_tree_service` into
  `course_creator`/notebook (after spaced_repetition proves daily use).
- `reading_queue` — **[new]** read-later triage over bookmark_import.
- `teach_back` — **[new]** Feynman grading via notebook (voice/text).
- `language_tutor` — **[new]** conversation practice with correction.
- `journal` — **[POS adapt]** morning/evening journal into
  `daily_brief`/`weekly_review_generator` (cheap; pairs decision_log).

### Work rhythm & platform (smaller gaps, from the POS review)
Exists: tasks, calendar, daily_brief, decision_log, agent terminals,
capability_builder, run store.
Missing:
- `github` cap — **[POS adopt]** `services/github_service.py` (S A T C):
  Thuon has *no* GitHub surface — issues/PRs/Actions → inbox/tasks digest.
- `inbox_triage` — **[new]** priority sorting + draft replies (email_reader).
- `focus_blocks` — **[new]** calendar timeboxing from task estimates.
- `review_evidence` — **[new]** performance-review pack from decision_log.
- Interruption policy — **[POS adopt]** `policy_service` quiet-window half
  (round-1 residue): notifications respect quiet windows; pipeline
  `active_window` already exists, extend the idea to nudges/alerts.
- Supervisor critic role — **[POS adopt]** multi-agent critic pattern
  (round-1 residue): adversarial pass before destructive-action approval
  in `agent_terminal`.
- AST safety gate — **[POS adapt]** `skills/safety.py` validator into
  `capability_builder` (generated code is registered today with no AST gate).
- Audit receipts — **[POS adapt]** `audit_chain`/`approval_receipt_ledger`
  into the capability-run store: hash-chained, tamper-evident run history.
- LLM budgets — **[POS adapt]** `usage_tracker` into `usage_stats`
  (per-capability token/cost ceilings; health already tracks ollama_usage).

### Family, kids, pets
Nothing. Missing, all **[new]** (expiry_radar above covers documents):
- `pet_care` — feeding/meds/vet schedules.
- `school_radar` — term dates, permission slips, kit lists from email/docs.

### Making big decisions (life + business) — from strategy-execution-platform

Exists: `decision_log` (forecast %, outcome resolution, Brier calibration —
adopted from PersonalOS round 1), and a shallow import of SEP's
110-framework catalog (`data/strategy_frameworks.json`: identity, theory
principles, limitations — used as prompt grounding in
`corporate_strategy`, `strategic_planning`, `market_entry`).
What that import missed is the *application layer* in SEP's
`lib/frameworks/definitions/*.ts` (113 files): `stepByStepProcess`,
`keyQuestions`, `dataRequirements`, `outputDeliverables`,
`successCriteria`, `commonMistakes`, `whenToRecommend` triggers.
Missing, in import order:
- **Framework application data [SEP]** — deepen the catalog JSON with the
  application fields above (extract via the platform's own `tsx`:
  definitions are serializable typed objects; strip functions/zod).
  Then upgrade the 3 grounding caps to *run* frameworks: collect the
  framework's `dataRequirements` as inputs, execute its steps in order,
  score deterministically where the framework is arithmetic (BCG
  quadrants, GE-McKinsey/EFE/IFE weighted matrices), LLM only for
  narrative. Saves the analysis as a KB source + decision_log entry.
- **`recommend_framework` [SEP adapt]** — SEP's recommender
  (`lib/frameworks/recommender.ts` 925 ln + `framework-selector/` 631 ln)
  simplified onto Thuon catalog fields (tags, `whenToRecommend`,
  `questionsTrigger`, archetype): "decision about X, stakes Y,
  reversibility Z" → ranked frameworks with why.
- **`big_decision` workflow cap [new glue]** — frame (focal question,
  deadline, reversibility) → recommend_framework → evidence from KB/web
  → options → weighted criteria scoring (deterministic) → scenario
  stress (SEP scenario-planning steps; driver impact×uncertainty matrix
  computed, narratives by LLM) → pre-mortem/devil's-advocate pass (Thuon
  skill pattern; SEP has no pre-mortem definition) → decision recorded
  in decision_log with forecast % + review date + obligations (below).
  Same workflow serves a job change, a house purchase, a market entry.
- **Decision follow-through [SEP adapt]** — SEP's decision ledger
  (`lib/decisions/service.ts`: expectedOutcome + reviewAt, one-way
  grading PENDING→ACHIEVED/MISSED/INCONCLUSIVE, append-only) merged into
  `decision_log`; Guardian obligation lifecycle (acceptance criteria,
  grace/lapse, cadence compliance) as obligations spawned by a decision,
  surfaced when lapsed in situation_picture, compliance in weekly review.
  Today Thuon records forecasts but nothing tracks *doing* the thing.
- **OKR completion forecast [SEP adapt]** — Forecast Agent pattern
  (pace-based completion probability) into `strategic_planning`/
  `project_task_manager` milestones. Deterministic, cheap.
- Phase 2: cross-framework coherence check (SEP framework-analysis
  agent / drift signals): contradictions across frameworks applied to
  the same decision. The Monte Carlo scenario simulation engine
  (`lib/scenarios/simulation-engine.ts`, Prisma-coupled) — adapt the
  concept (seeded sampling over decision variables) only if a numeric
  decision needs it; do not port.
- Skip: Nerve Center UI (Thuon home/situation surfaces exist), the 8
  autonomous agents as daemons (patterns fold into situation_picture +
  scheduled pipelines), multi-tenancy/collaboration/billing (single-user).

## Proactive-agent pattern (from Claude Duet / OpenAI Dots)

Both Oct–Dec 2026 flagships converge on standing agents: a named
responsibility (not requests), periodic read-only checks with
threshold alerts, living per-agent notes, scoped approvals +
auto-review, coordinator-over-workers. Thuon has the substrate
(situation_picture, daily_brief, job_scheduler, approvals, AI
supervisor) but not the abstraction. Full analysis:
`docs/plans/proactive-agents-duet-dots-lessons.md`. Headline builds:
`watch` responsibility entity (substrate for price_watch, expiry_radar,
bill_calendar…), read-only `proactive_scan`, per-agent notes, scoped
standing approvals, generalized auto-review. Insert at build-order
step 1 as the enabler the other watchers consume.

## Cross-cutting enablers (build once, many caps consume)

1. **Reminder/deadline entity** — pipelines can schedule, but there is
   no first-class "remind me" object surfacing in daily_brief /
   situation_picture. **[POS adopt]** `domains/deadlines` supplies the
   design; expiry_radar is its first consumer.
2. **People graph** — **[POS adopt]** social CRM substrate: shared by
   personal CRM, meetings, hosting, gifts, medical contacts.
3. **Location context** — **[new]** current/searched place feeds local
   services, restaurants, weather, trip legs (travel_brief has place APIs;
   nothing remembers *where the user is*).
4. **Household entity** — **[new]** residents, dietary/allergy profile,
   vehicles, pets, policies: static facts life caps key off.

## Build order (frequency × substrate readiness, POS source annotated)

1. **Proactive-agent substrate [Duet/Dots]** — the enabler under
   items 2–5 (full analysis: `proactive-agents-duet-dots-lessons.md`):
   - `watch` responsibility entity (mandate, sources, cadence,
     alert threshold, prohibitions, approval scope) over the
     pipeline runner, with diff-vs-last-check alerting.
   - `proactive_scan` — scheduled read-only sweep (connectors + KB
     + inbox) with write tools structurally withheld; findings to
     /inbox + situation_picture.
   - Agent notes — per-responsibility living notes updated per
     interaction, shared across chat/voice/messaging channels.
   - Scoped standing approvals (channel + action-kind + window
     rule objects) + always-you action classes in the supervisor.
   - Generalized auto-review — run/ask/block pre-action review for
     all side-effecting caps (supervisor beyond terminals; absorbs
     the critic-role item in step 8).
   - Browser takeover + server-side credential form for
     `browser_automation`; scoped email ingress (per-watch Gmail
     filters) instead of whole-mailbox grants; memory viewer page
     (per-fact edit/delete — the anti-Dots feature).
2. `expiry_radar` + deadline entity **[POS adopt]** — pattern exists, cheap.
3. `spaced_repetition` **[POS adopt]** — flashcards exist; SM-2 port is small.
4. `price_watch` **[POS adopt]** + interruption policy **[POS adopt]** (S each).
5. `personal_crm` + `occasion_radar` **[POS adopt]** — iMessage/email local.
6. `trip_planner` expansion **[POS adopt]** (+ packing, wallet).
7. Money loop: `finance_import` **[POS adopt]** → budgets/debt/goals
   **[POS adapt]**; `bill_calendar` **[new]**.
8. `github` cap **[POS adopt]** + supervisor critic **[POS adopt]**.
9. `medication_schedule` + `symptom_diary` **[new**, coaching-loop design**]**.
10. `meal_planner` → grocery list; `habit_tracker`/`workout_planner` **[new]**.
11. `home_maintenance`, `insurance_vault`, `pet_care`, `school_radar` **[new]**.
12. `language_tutor`, `teach_back`, `reading_queue` **[new]**; skill_tree
    **[POS adapt]**; journal **[POS adapt]**; AST gate + audit receipts
    **[POS adapt]** platform hardening alongside.
13. Big decisions **[SEP]**: deepen framework catalog with application
    data → `recommend_framework` → `big_decision` workflow → decision
    follow-through obligations in decision_log/situation_picture.
    Full design: `docs/plans/strategic-thinking-core.md`.

## Appendix: PersonalOS items deliberately not adopted

- Ambient screen capture, camera gesture/facial-distress, wake-word/
  ambient listening — privacy class; deliberate-capture (demo_capture,
  vision) already covers the job.
- Tunnel service, Tailscale domain — defer until a real remote-access
  need (polling + scoped tokens removed the blocker); fleet SSH covers
  today's ground. VM/sandbox/k8s/daemon-supervisor/device-discovery —
  platform, not capability.
- NLU intent parser — superseded by model tool-calling dispatch.
  8-stage research pipeline + Scopus/PubMed placeholders — Thuon's PFCT
  protocol is the stronger variant.
- Knowledge ontology/packs/conflict/versioning, bitemporal records, AGE
  encryption, trust gates, theory-of-change — research programme;
  revisit entity-extraction only if notebook mindmap needs real graph
  structure. Governance pack, commerce/UCP, crypto, marketplaces —
  PersonalOS-specific or speculative.
- Alexa/Signal bots (no signal-cli plumbing; messaging gap not felt),
  mobile/Tauri/TUI/Next.js shells (native mobile is a later phase).
- Engine FFT diagnosis, pest triage, phenology, Swahili WER gate,
  tender search — niche/personal projects; stay in PersonalOS.
- Full double-entry bookkeeping + CFO agent + KRA tax + portfolio
  rebalancing — a product of its own; adopt only import→ledger→
  budget/debt/goals (above). Revisit if Thuon should become the
  household book.
- Health/fitness/nutrition/emergency plugins — thin routes/stub pages;
  build the medical suite new (above). Emergency detection deferred.
- Dead `*_bridge.py` (13) — nothing to import; functions already
  inlined in PersonalOS's scheduler, covered by Thuon pipelines.
- Profession packs dm001–dm020 — reference library for building
  profession-shaped surfaces (doctor→medical suite, teacher→learning);
  Thuon's profession caps are already native.
