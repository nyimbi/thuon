# PersonalOS → Thuon adoption, round 2

Review of `/Users/nyimbiodero/src/pjs/PersonalOS` against Thuon's
159-cap registry, cross-referenced with `everyday-life-capabilities.md`.
Method note: PersonalOS's own `personalos_catalog.txt` (2026-02-23) is
structurally stale — reality is `src/PersonalOS/` with 389 service
files (mostly shims → 641 files in `domains/`), 200 route modules,
1,935 route decorators, 787 test files, 20 plugins, profession packs
dm001–dm020, a governance pack, Next.js + React Native + Tauri shells.
~85 real user-facing capability groups. 13 catalogued `*_bridge.py`
files are dead (logic inlined into their scheduler); Scopus/PubMed
research sources are key-gated placeholders.

**Form guidance (unchanged from round 1):** PersonalOS is FastAPI +
SQLAlchemy + Postgres; Thuon is caps over SQLite/JSON stores. Canonical
PersonalOS modules import `SessionLocal`, their settings and their
models (verified on `domains/spaced_repetition/service.py`), so direct
code import drags the whole stack. **Clean-room adopt the design**
(round-1 pattern, docstring attribution "adopted from PersonalOS
concepts"), porting only deterministic algorithms (SM-2 intervals,
finance-import dedup hashing). No LICENSE file exists in PersonalOS;
code is the user's own, but coupling — not licence — is the blocker.

## A. Already adopted in round 1 (no action)

situation_picture, action_extract, decision_log, /inbox, news_radar,
receipt_to_table pipeline, subscription_radar, hybrid_search (now
delegates to kb_query), vault_export, usage_stats, rank_sessions,
telegram_notify + approvals, clip-to-KB, hotkey capture, travel_brief.
Refs: `docs/plans/personalos-adopt-adapt.md`, commits `3b4178c`,
`b6927b5`.

## B. Adopt now — clean-room, fills a named everyday-life gap

| PersonalOS source | Thuon build | Gap it closes | Effort |
|---|---|---|---|
| `domains/documents/renewal_service.py` (417 ln, tested) + `domains/deadlines` | **`expiry_radar`** cap: passports/licences/insurance/warranties with renewal ladder; findings surface in daily_brief/situation_picture | #1 expiry radar + reminder entity | S — subscription_radar is a working template |
| `domains/spaced_repetition/service.py` (SM-2, CAP-064) + `domains/flashcard/service.py` (231 ln) | **`spaced_repetition`** cap over notebook flashcards: SM-2 schedule in SQLite, due queue, again/hard/good/easy grading, retention stats; player UI gains grading buttons | spaced-repetition scheduler (notebook flashcards exist, schedule doesn't) | S–M — algorithm is deterministic, ~150 ln logic |
| `domains/social/crm.py` (345 ln) + `counterparty/relationship` + `conversation_continuity_service` (open loops/promises) | **`personal_crm`** cap: people graph from iMessage/email history, birthdays, last-contact, open commitments; **`occasion_radar`** (birthdays/anniversaries/gift journal) | personal CRM + occasion radar | M — iMessage query + email_reader substrate live |
| `domains/price/watch.py` (215 ln) | **`price_watch`** cap: product URL/name → scheduled fetch → history + drop alerts (job_scheduler substrate) | price watch | S |
| `domains/finance/import_service.py` (448 ln) + `ingestion_spine` (dedup by content hash; M-Pesa/CSV/SMS/statement parsers) | **`finance_import`** methods on finance_intelligence: statement/CSV/M-Pesa-SMS → persisted transactions (SQLite), dedup on import | bank-feed ingestion — finance_intelligence today takes hand-made JSON | M |
| `services/github_service.py` (S A T C) | **`github`** cap: issues/PRs/Actions → inbox/tasks, repo activity digest | Thuon has *no* GitHub surface at all (verified in registry) | M — vendor-API connector pattern exists (google_workspace) |
| `services/policy_service.py` quiet-window half (round-1 residue) | **Interruption policy** in situation_picture/notifications: quiet windows for nudges (pipeline `active_window` already exists; extend to notifications) | round-1 deferred item | S |
| `domains/agents/multi_agent_manager.py` critic role (round-1 residue) | **Critic role** in agent_terminal supervisor: separate adversarial pass before destructive-action approval | round-1 deferred item | S–M |
| `domains/travel/compiler.py` (723 ln) beyond the brief slice | Expand **`travel_brief` → trip planner**: itinerary doc from calendar+bookings (Gmail harvest), packing list from weather leg | trip planner/wallet/packing | M |

## C. Adapt — merge into an existing Thuon cap (no new cap)

| PersonalOS source | Into | Change |
|---|---|---|
| `domains/finance/budget_service.py`, `budget_monitor`, `coach`, `prevention`, `debt_service`, `goal_service`, `forecast_service` | `finance_intelligence` | Persisted budgets + variance alerts + debt payoff + goals + preventive nudges, on the new finance_import ledger (round-1 verdict was skip; revisit *only* with the ledger in B — the M-Pesa parser slice already landed via extract_to_table) |
| `services/receipt_{capture,pipeline}_service`, `email_receipt_parser` | `extract_to_table` / `image_index` | Photo-receipt capture method (vision → table → ledger); email-receipt harvest into finance_import. Pipeline template exists; capture leg missing |
| `domains/finance/nl_service` (text → transaction) | `extract_to_table` / chat tool | Natural-language transaction entry |
| `services/journal_service` (morning/evening) | `daily_brief` / `weekly_review_generator` | Journaling sessions feeding the weekly review; cheap, pairs with decision_log |
| `services/skill_tree_service`, `plugins/education` | `course_creator` / `notebook` | Skill-tree view over courses + notebook collections; defer until spaced_repetition proves daily use |
| `services/communication_coach/digest` | `daily_brief` | Comms digest section (open loops from conversation_continuity) |
| `services/audit_chain/ledger`, `approval_receipt_ledger` | capability runs (`core` run store) | Hash-chained run receipts — tamper-evident history. Medium; do after B |
| `skills/safety.py` (AST validator) | `capability_builder` | Validate generated code before register/run (Thuon builds caps from generated code today with no AST gate) |
| `services/usage_tracker` + LLM budget tiers | `usage_stats` / health | Per-capability token/cost budgets (ollama_usage already tracked at health level) |
| `coaching/` framework (10 test files; plans + adherence review) | habits/medication/fitness (future) | The adherence-loop design is the reusable piece for habit_tracker & medication_schedule when built; PersonalOS's own health/fitness/nutrition plugins are thin routes — take the framework, not the plugins |
| `plugins/meals` (192 ln routes) | future `meal_planner` | Design reference only; build native on recipe_vault when sequenced |

## D. Import-code candidates — verdict: none wholesale

Checked canonical modules import PersonalOS DB session/settings/models
(e.g. spaced_repetition imports `SessionLocal`, `FlashcardReviewEvent`,
`CalibrationRegistry`). Even the small deterministic cores (SM-2,
price-watch polling, finance dedup) are welded to that layer. Port the
*algorithms* clean-room (SM-2 easiness/interval math; finance-import
content-hash dedup; renewal-cascade conflict checks) with attribution
docstrings, per round-1 precedent. Profession packs dm001–dm020
(farmer…doctor…teacher, each fully tested) are best used as a
*reference library* when building the medical/teacher/farmer-shaped
surfaces — Thuon already has profession-shaped caps (legal, accounting,
HR) built natively.

## E. Skip / defer (with reasons)

- **Ambient/screen capture, camera gesture/facial-distress, wake-word/
  ambient listening** — privacy class; round-1 skip stands. Thuon's
  demo_capture + vision captioning already cover deliberate capture.
- **Tunnel service** (`domains/tunnel`, ngrok/Cloudflare) — round-1
  residue; defer until a real remote-access need exists (polling +
  scoped tokens removed the blocker). Tailscale domain: defer, fleet
  SSH covers the same ground today.
- **VM platform/sandbox, k8s/terraform, daemon supervisor, device
  discovery** — platform, not capability; Thuon runs on the host.
- **NLU intent parser (47 intents)** — superseded by Thuon's model
  tool-calling dispatch (`core/chat_tools`).
- **Research pipeline (8-stage PRISMA)** — Thuon's PFCT protocol is
  the stronger, archived-evidence variant. Scopus/PubMed: placeholders
  in PersonalOS too; skip.
- **Knowledge ontology/packs/conflict/versioning, bitemporal records,
  AGE encryption, trust gates, theory-of-change** — research programme
  surface; Thuon's KB (hybrid + rerank + citation drift) covers the
  daily job. Revisit entity-extraction (wikilinks/KG) only if notebook
  mindmap needs real graph structure.
- **Governance pack (17 route modules), commerce/UCP, crypto, payments
  allocation, marketplace/skill-marketplace, model packs** — PersonalOS-
  specific or speculative; Thuon's own audit/redaction/0600-credential
  posture covers the operational needs.
- **Alexa/Signal bots** — Signal needs signal-cli plumbing; defer
  until a messaging gap is felt (WhatsApp/Telegram/iMessage/Discord/
  Google Chat already live). Mobile app / Tauri / TUI / Next.js —
  skip; native mobile was a later-phase decision, phone shell stands.
- **Engine diagnosis (FFT), pest triage, phenology, Swahili WER gate,
  tender search** — niche/personal projects; Thuon's RFP suite and
  extract_to_table cover the transferable parts. Keep in PersonalOS.
- **Dead bridges (13)** — nothing to import; functions already inlined
  in PersonalOS's scheduler and equivalently covered by Thuon pipelines.
- **Finance long tail** (double-entry core, CFO agent, KRA tax,
  scenarios, portfolio rebalancing) — adopt *only* the B/C items above
  (import → ledger → budget/debt/goals). Full double-entry/CFO-agent
  is a product of its own; Thuon's financial_accountant +
  finance_intelligence cover invoicing and informational analysis.
  Revisit if Thuon should become the household book.
- **Health/fitness/nutrition/emergency plugins** — thin (routes only,
  stub pages); build Thuon's medical suite new (medication_schedule,
  symptom_diary, screening radar) borrowing the coaching adherence
  loop, not these surfaces. Emergency detection: defer.

## Recommended tranche order

1. **expiry_radar + deadline/reminder surface** (S) — renewal_service design.
2. **spaced_repetition** (S–M) — SM-2 port onto notebook flashcards.
3. **price_watch** (S) + **interruption policy** (S, round-1 residue).
4. **personal_crm + occasion_radar** (M) — conversation_continuity design.
5. **finance_import → finance budgets/debt/goals** (M) — closes the money loop.
6. **github cap** (M) + **critic role** (S–M, round-1 residue).
7. **trip planner expansion** (M); then medical suite, meal planner,
   habit tracker built new on Thuon substrate with coaching-loop design.
