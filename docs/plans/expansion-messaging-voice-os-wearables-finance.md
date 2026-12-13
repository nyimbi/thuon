# Expansion plan: messaging connectors, voice unification, OS integration, wearables, financial intelligence

Date: 2026-12-14 · Status: approved tranche plan ("comprehensive and careful")

## Audit of current state (measured, not assumed)

| Area | Exists today | Gap |
|---|---|---|
| Messaging | `telegram_notify` (send + approval buttons, webhook/polling), `slack_api`, `slack_tool` webhook, MS Teams via `microsoft_graph` | No WhatsApp, Google Chat, iMessage, Discord. Telegram not in connectors catalog. |
| Connectors catalog | 21 entries in `data/connectors.json`; 9 `available` (live cap), rest tap-only via `singer_tap` | ERP/CRM entries (`catalogued`) have no live capability — usable only with a tap binary installed. New messaging channels absent entirely. |
| Voice | `core/tts.py` (pluggable, auto-detect), `POST /api/tts`, `core/transcribe.py` (local Cohere Nano), browser recorder in chat UI | Transcribe route + `whisper_transcriber` cap use the separate `tools/whisper_transcribe` (openai-whisper) path, not the local Cohere core. No unified `voice` capability for pipelines/chat dispatch. |
| OS integration | `desktop_automation` (cua-driver), `fleet_health_monitor`, `linux_admin_assistant`, agent terminals | No menubar/tray companion. No cross-platform system audit/optimize capability. |
| Wearables | Nothing | No event ingress, no micro-interaction protocol. |
| Finance | `FinancialAccountant`, `financial_forecasting_analyst`, `receipt_analyzer`, `receipt_to_table` pipeline | No personal-finance intelligence (portfolio/budget/runway/net-worth from user data). |

## Principles (carry-overs from the review tranches)

1. **Local-first, loopback-bound.** Inbound webhooks fail closed without a secret (503), following the Telegram precedent. Outbound polling preferred where a platform supports it.
2. **Scoped tokens over god tokens.** Clip-style scoping extended: `THUON_CLIP_TOKEN` (clip only), `THUON_WEARABLE_TOKEN` (wearable events only). Extension/hotkey/wearable clients never need the full API token.
3. **Official APIs only.** WhatsApp via Meta Cloud API (no unofficial scraping/Baileys), Google Chat via incoming webhooks, Discord via bot API, iMessage via macOS-native surfaces only (gated: structured error off macOS).
4. **Read-only by default for system actions.** Optimization = audit + plan; destructive steps are dry-run-default and allowlisted to regenerable caches.
5. **Deterministic before clever for finance.** Portfolio/budget/runway are arithmetic over user-supplied data with an explicit not-financial-advice disclaimer; no fabricated market data.
6. **Every capability is also connector-surface**: registry entry, category, builder-method exposure, catalog entry + `CAP_TO_CONNECTOR_IDS` mapping + GUI config fields where credential-bearing.

## Tranches

### T1 — Messaging connectors (this tranche)
- `whatsapp` cap: send text/images via Meta Cloud API (`THUON_WHATSAPP_TOKEN`, `THUON_WHATSAPP_PHONE_ID`); webhook `GET` verify + `POST` events (HMAC `X-Hub-Signature-256` when `THUON_WHATSAPP_APP_SECRET` set, else 503 fail-closed; events published to notification bus).
- `google_chat` cap: send via incoming webhook (`THUON_GOOGLE_CHAT_WEBHOOK_URL`), optional `thread_key`.
- `imessage` cap: macOS only — send via Messages AppleScript, read recent from `~/Library/Messages/chat.db` (read-only; permission errors structured).
- `discord_bot` cap: channel message send via bot token (`THUON_DISCORD_BOT_TOKEN`).
- Catalog: +5 entries (whatsapp, google-chat, imessage, discord, telegram), `CAP_TO_CONNECTOR_IDS` + config fields + help links for the four new caps.
- Acceptance: faked-transport tests per cap; webhook verify/signature tests; iMessage off-mac structured error (simulated); registry/catalog contract tests green; counts bumped (144 → 148 + catalog).

### T2 — Voice unification
- `voice` cap: `speak` (core.tts), `transcribe` (core.transcribe Cohere local, whisper fallback), `engines`, `status`. Language param shape `{file_path, language}` mirrors existing conventions; `model_size` accepted-and-ignored on the Cohere path (documented).
- `/api/transcribe` route and `whisper_transcriber` tool prefer local Cohere when the model is present, falling back to whisper — one engine story, matching the "run locally" decision.
- Acceptance: faked-engine tests (monkeypatched core functions), route test with stubbed transcribe.

### T3 — OS integration: system audit/optimize + menubar/tray
- `system_optimize` cap: `audit` (platform, load, memory best-effort per OS, disk, battery best-effort, top processes, cache sizes) and `plan` (sized suggestions); `purge_caches(dry_run=true)` deletes only allowlisted regenerable cache dirs under home.
- `scripts/thuon_tray.py`: pystray tray (Open Thuon, pending approvals count, server health, Quit) with graceful no-pystray degradation and a `--check` mode that only probes `GET /health` + `/api/approvals`. SwiftBar plugin script under `scripts/thuon_tray/` for macOS menubar users.
- Acceptance: audit test (keys present, errors list shape), purge never outside allowlist (tmp HOME test), tray `--check` against stub server.

### T4 — Wearables micro-interactions
- `core/wearables.py` SQLite event store (mirrors approvals store conventions, env-isolated path).
- `POST /api/wearables/events` with scoped `THUON_WEARABLE_TOKEN` (same `_require_token` special-case mechanism as clip). Event types: `capture` (→ company KB clip), `approve`/`reject` (→ approval decide), `status` (pending approvals + stored events), `note`/`dictate` (stored; dictate optionally transcribes via voice core when `audio_path` given).
- `wearable_events` cap: `list_events`, `clear`, `status` (default `list_events`).
- Protocol contract documented for watch/phone companions (iOS Shortcuts, Tasker, Watch apps POSTing JSON — no native watch app binary in this tranche).
- Acceptance: endpoint tests per event type incl. scoped-token 401s, store round-trip.

### T5 — Financial intelligence
- `finance_intelligence` cap: `portfolio` (holdings JSON → values/weights/total), `budget` (transactions JSON + optional balance → monthly category burn, median-burn runway, anomaly months), `networth` (assets/liabilities JSON). All deterministic; every result carries `disclaimer: informational only, not financial advice`.
- Acceptance: arithmetic tests with fixed fixtures; malformed rows skipped-and-counted, never fatal.

## Full connector suite — honest scope

Catalog entries already `available` keep live caps. `catalogued` ERP/CRM entries (Salesforce, HubSpot, NetSuite, Odoo, SAP, Dynamics 365, QuickBooks, Xero, Google Drive) run today via the `singer_tap` capability when their tap binary is installed, with install hints on `/connectors`. Building bespoke vendor-API caps for all nine is out of scope for this tranche (each is a project); the plan records them as tap-backed and prioritizes the messaging channels users asked for by name. Any future bespoke cap follows the `google_workspace`/`microsoft_graph` pattern (one-click OAuth where the vendor supports it).

## Non-goals

- Native watchOS/Wear OS app binaries (protocol + Shortcuts/Tasker contract instead).
- Unofficial WhatsApp clients, iMessage on non-macOS, reading message DBs beyond the local user's own store.
- Automatic destructive system "optimization" (no service killing, no registry edits, no deletion outside allowlisted caches).
- Personalized financial advice, order execution, or live market-data fabrication.
- Multi-user/RBAC (personal single-user stands).

## Sequencing

T1 → T2 → T3 → T4 → T5, each independently shippable with tests + catalog/registry counts updated in the same commit (enforced by `test_catalog_coverage.py` / `test_registry_contracts.py`).
