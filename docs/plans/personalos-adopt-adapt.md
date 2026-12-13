# PersonalOS → Thuon: capabilities to copy, adopt, adapt, or skip

_Examined 2026-12-13 against `~/src/pjs/personalOS` (386 service modules,
200 API route modules, 21 plugin domains, bots, ambient voice/vision,
Next.js + Tauri frontends) and Thuon's 134-capability registry at the same
date. Verdicts: **Copy** = port the concept as a Thuon capability/page with
little change · **Adopt** = take the concept, rebuild in Thuon idiom ·
**Adapt** = partial idea worth a slice · **Skip** = personal-life scope or
duplicates what Thuon has._

## Shortlist (build these first)

| # | PersonalOS source | Verdict | Thuon shape | Why |
|---|---|---|---|---|
| 1 | `signal_fusion_service.py` (watermark SituationPicture from 7 sources) + `advisory_engine.py` + `advisory_learning_service.py` | **Adopt** | Upgrade `daily_brief` into a `situation_picture` capability: incremental, watermark-tracked aggregation of calendar/tasks/approvals/failed runs/schedules into one picture; advisory follow-through tracked (EMA-style) in the memory store | Thuon has alerts scattered across pages; a fused picture is the single highest-leverage personalOS idea |
| 2 | `action_compiler.py` (extract actions/decisions from text) | **Copy** | `action_extract` capability: transcript/text → structured actions + decisions → tasks (existing task store) | Meeting/chat transcripts are a daily Thuon input; extraction is well-bounded |
| 3 | `decision_service.py` (probability forecasts + outcomes) | **Adopt** | `decision_log` capability: decisions with forecast % and later outcome resolution for calibration | Thuon records decisions in chat prose only; calibration is the valuable part |
| 4 | `command_center_service.py` / executive queue | **Adapt** | Unified inbox page (pending approvals, failed runs, due schedules, webhook failures) reusing `/approvals` + run history | Cheap page, daily-use surface |
| 5 | `knowledge_radar_service.py` (RSS → executive briefs) | **Adopt** | `news_radar` capability + scheduled pipeline template feeding `daily_brief` | Thuon briefs exist but have no ingestion radar |
| 6 | Receipt pipeline (`receipt_pipeline_service.py`, `email_receipt_parser.py`, `receipt_finance_bridge.py`) | **Adapt** (Thuon already has `receipt_analyzer` OCR) | Pipeline template: Gmail receipts → parse → journal entry via existing finance caps | The pipeline composition is the missing piece, not the parser |
| 7 | `subscription_intelligence_service.py` + contract renegotiation | **Adapt** | `subscription_radar`: detect renewals/price changes from Gmail + calendar, alert via notifications; reuse `contract_renegotiator` | High daily value, fits existing connectors/schedules |
| 8 | `hybrid_search_service.py` (BM25 + vector fusion) | **Adapt** | Fuse Thuon's existing BM25 ingestion index with the RAG vector search (RRF) in KB search | Both halves exist; the fusion ranking is the delta |
| 9 | `vault_markdown_writer.py` / `vault_sync_service.py` | **Adapt** | KB/decisions export to the Obsidian vault as Obsidian-flavoured markdown | User already runs an Obsidian vault + skill |
| 10 | `usage_tracker.py` (operations) | **Copy (concept)** | Per-capability-run time/token/cost rollups in the runs UI (data mostly persisted already) | Near-zero cost, daily visibility |

## Agent-system ideas worth adopting

- **Multi-agent planner/executor/critic + goal scoring**
  (`multi_agent_manager.py`, `agent_goal_service.py`): Thuon's terminal
  supervisor already does plan/spec loops with critique; adopt the
  *goal scoring* for queued terminal sessions (which session matters most
  right now) and the critic-as-separate-role pattern where missing. **Adopt, P1.**
- **Policy service** (cognitive-load governance): adapt as interruption
  policy — approvals/notifications respect quiet windows (Thuon already has
  `active_window` for flows; extend the idea to notifications). **Adapt, P2.**
- **Advisory learning** (follow-through EMA): fold into item 1 above. **Adopt, P0 with #1.**

## Channels and capture surfaces

| Source | Verdict | Notes |
|---|---|---|
| Bots: Telegram/WhatsApp/Signal/iMessage/Discord/Alexa (`bots/`) | **Adapt (Telegram only), P2** | Approval decisions + chat-trigger entry point from your phone; needs a security review first (bot tokens, command authz). WhatsApp/Signal/Alexa: skip |
| Browser extension capture (Chrome/Firefox/Safari) | **Adapt, P2** | Clip-to-KB: extension posts URL/selection to existing knowledge ingestion endpoint. The extension itself is the work |
| Hotkey capture (`hotkey_capture_service.py`) | **Adapt, P2** | Global hotkey → quick task/note into Thuon chat/tasks. Small macOS listener; opt-in only |
| Screen capture + retention + context bridges (`screen_capture/`, `screen_context_bridge.py`) | **Skip** | Ambient always-on capture is a different privacy/scope class; Thuon's intentional demo capture covers the legitimate need |
| Camera/gesture/facial-distress, ambient voice + wake word (`voice/`, `camera_capture_service.py`) | **Skip** | Personal-assistant scope; push-to-talk transcription already covers Thuon's voice loop |

## Personal-life domains — skip (with two exceptions)

Fitness, meals/nutrition, home, shopping, geography, civic, health,
education, emergency detection, energy/ergonomic orchestration, coaching,
flashcards/skill-tree/journal-as-learning, travel compiler (business-travel
briefs are the only adaptable slice, P2 at most), and the **M-Pesa/finance
suite** (budget/debt/portfolio/tax/CFO-coach/SMS parsers): all personal-OS
scope. Thuon's business-finance caps (statements, journal, reconciliation,
variance, forecasting) already cover the professional side, and
`receipt_analyzer` covers receipt OCR. **Decision: skip**, except optionally
(a) the receipt→journal pipeline (#6 above) and (b) M-Pesa import *only* if
you want Thuon to double as your personal finance book — that is a scope
decision for you, not a parity gap.

## Infrastructure — mostly skip, two adapts

- **Daemon supervisor / heartbeat / menubar manager**: Thuon's job worker +
  scheduler cover the personal-tool need. **Skip.**
- **VM platform, tunnel service, device discovery, k8s/terraform/**: deployment machinery for a multi-service system Thuon deliberately isn't. **Skip.**
- **Usage tracker** (#10 above) and **tunnel** (exposing webhook endpoints
  when travelling — the existing localtunnel pattern) are the only ops
  ideas worth adapting. **Adapt, P2.**

## Already covered (no action)

BM25 ingestion indexing, receipt OCR, contract renegotiation, daily briefs,
memory consolidation, Gmail/Calendar connectors, approval workflows,
scheduled cron/daily/weekly jobs, knowledge graphs/lineage stores,
document generation pipeline, agent terminals with supervision — all exist
in Thuon in some form; the items above are the deltas on top of them.

## Recommended build order

1. **P0:** SituationPicture/advisory upgrade to `daily_brief` (#1) +
   `action_extract` (#2) — the two concepts with daily leverage.
2. **P1:** unified inbox page (#4), `news_radar` (#5), receipt→journal
   pipeline (#6), `subscription_radar` (#7), hybrid-search fusion (#8),
   vault export (#9), usage rollups (#10), goal scoring for terminal queue.
3. **P2 (opt-in):** Telegram approvals channel, browser-extension clip-to-KB,
   hotkey quick-capture, business-travel briefs, tunnel/webhook exposure.
4. **Skip:** personal-life plugin domains, ambient camera/mic/screen
   sensing, M-Pesa/personal finance suite, VM/k8s machinery, multi-user RBAC
   (settled: Thuon is personal).
