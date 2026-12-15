# Thuon — project instructions

Local-first AI platform for a **One Person Company**: one user wearing every hat
(strategy, finance, sales, ops, support, research) plus a life. Every design
decision is judged through that lens (see `docs/plans/one-person-company.md`):
role compression over breadth, attention budget as the scarce resource,
one approver (no handoffs/RBAC), life and business in one tenant, leverage
measured in specialist-hours returned per unit of user attention.

## Commands

```bash
uv run pytest tests/ci thuon_platform/tests/ci -q   # full suite (~1,850 tests)
uvx ruff check <touched files>
uvx pyrefly check <touched files>
PYTHONPATH=thuon_platform uv run python -c "from interfaces.web_app import run_app; run_app(port=5111)"
```

Server runs on :5111 in dev (restart after code changes; background shell).
Live probes: `/health` (cap count + registry load errors), domain pages,
capability dispatch via `POST /api/<cap>`.

## Architecture (enforced by tests/ci/test_architecture_fitness.py)

Layers: **interfaces → capabilities → core**. Rules that CI will reject:

- Capabilities declare a `CAPABILITIES` manifest in their own module
  (`description, method, params, deps, module, class, category, builder,
  effects` + optional `method_effects`). The registry is *generated* by
  scanning manifests (`core/registry.py`) — never edit a central registry;
  there isn't one. Manifest params must match the default method signature
  (names + required flags; order may differ for UI).
- No `interfaces` imports below the web layer. No private cross-module
  access (`._kb`, `profile._dir` outside `core/company_profile.py`) —
  use public APIs (`profile.all_chunks()`, `active_chunks()`, `profile_dir`).
- Routes live in `interfaces/route_modules/*_routes.py` blueprints;
  `web_app.py` is factory wiring + core dispatch only (~900 lines).
  New route groups go in a blueprint module, registered in `create_app`.
- Shared entities live in `core/` stores (deadlines, watches, people,
  household, agent_notes, health, finance_ledger, entities, llm_budgets):
  SQLite via `writable_data_dir()`, lock-guarded, `busy_timeout`, atomic
  writes. Caps are thin orchestration over core; cap files >800 lines must
  split their engine into `core/` (grandfather list in the fitness test).
- Every cap must be named in tests (grandfather list in fitness test only shrinks).
- Catalog/README counts are enforced by `tests/ci/test_catalog_coverage.py` —
  update `docs/CAPABILITY_CATALOG.md` (+ header count) and README counts
  in the same commit as any cap add/remove.

## Effects & governance (principle 6)

Every manifest declares `effects: read|write|irreversible` (+ per-method
overrides). Enforcement is centralized in `core/effects_policy.evaluate`
and applied at **all** dispatch seams via web_app's `_effects_gate`:
HTTP `run_capability`, chat `_execute_tool`, pipeline `_CapProxy`, MCP
`tools/call`, stream/voice/NL routes. Irreversible without a standing
approval rule → durable approval created, execution refused (202 /
pending_approval). Always-you classes (password/credential/secret/payment
mechanics) are hard-blocked. LLM budgets (`core/llm_budgets.py`) block
over-budget caps at the same gate; `usage_stats` is exempt (admin surface).

## Background & notification discipline

- One scheduler: `core/job_scheduler.py` (JobStore + JobRunner). Built-in
  jobs are `kind='builtin'` rows dispatched via `core/scheduler.run_builtin`.
  Caps never spawn private threads/loops.
- System-originated notifications publish once via `core/notification_bus`
  (history + SSE + handler subscribers off-thread). Telegram approval
  delivery is a bus subscriber (`core.telegram.handle_notification`),
  subscribed in `create_app`. Quiet windows
  (`notifications.quiet_windows` setting) suppress non-urgent dispatch;
  `approval_requested`/`terminal_waiting`/`watch_alert` always go through.
- Approvals are durable (SQLite); standing rules are scoped
  (capability+method, optional expiry) in `core/approvals.py`.

## Code standards

- Python: async where the surrounding code is async; **tabs** for indentation
  in `thuon_platform/` (ruff `indent-style = "tab"`); modern typing
  (`str | None`, `list[str]`, `dict[str, Any]`).
- Logging: `_log_`-prefixed helpers where the module pattern uses them;
  never swallow exceptions silently on new code paths — surface as
  structured `error` fields (house rule; silent fallbacks caused the
  empty-source fabrication bug class).
- Models: Pydantic v2, `model_config = ConfigDict(extra='forbid', ...)`.
- Structure: main logic in `service.py`-style core modules; models in
  `views.py` unless complex. Caps orchestrate; engines live in `core/`.
- IDs: UUID7 strings via the existing shim (`libs/situ-cloudevents/.../_uuid7.py` pattern).
- Assertions: runtime checks at function boundaries for invariants.
- Never read API keys from config files — env only (`OLLAMA_API_KEY`, `THUON_*`).
  Connector credentials: 0600 files under the data dir, env always wins,
  never echoed to the browser.

## Testing

- Tests: `tests/ci/` (integration) + `thuon_platform/tests/ci/` (unit).
  No mocks except LLM/engine fakes via monkeypatch; pytest fixtures +
  real objects + pytest-httpserver. Async tests: plain async functions,
  no `@pytest.mark.asyncio`.
- Every new capability: manifest signature-exact, tests naming the cap,
  catalog entry, README count bump — in the same commit.
- Architecture fitness gates must stay green; if a gate blocks you,
  fix the architecture, don't weaken the gate (grandfather lists shrink only).

## Adding a capability (checklist)

1. Domain research first for new domains (`docs/research/`, PFCT protocol for deep research).
2. Spec in `docs/specs/`, plan in `docs/plans/` — plans/iterations always written to `docs/plans/`.
3. Core store/service in `core/` if state is shared or reusable; cap in
   `capabilities/<name>.py` with manifest (category, builder, effects).
4. Tests: happy path + refusal/edge paths (empty sources, bad input,
   dedupe, budget/effects gates where relevant).
5. Catalog entry + count bumps; live probe on :5111; full suite; commit per tranche.

## Key docs

- `docs/plans/everyday-life-capabilities.md` — the single capability planning list.
- `docs/plans/strategic-thinking-core.md` — decision lifecycle design (SEP frameworks).
- `docs/plans/architecture-for-growth.md` — the 8 principles + audit status.
- `docs/plans/one-person-company.md` — the OPC design lens.
- `docs/plans/proactive-agents-duet-dots-lessons.md` — watch/responsibility pattern.
- `docs/CAPABILITY_CATALOG.md` — every capability documented (enforced).

## Servers & secrets

- Dev server: port 5111 via the command above (restart after changes).
- Ollama cloud key: `OLLAMA_API_KEY` env only. Scoped tokens:
  `THUON_CLIP_TOKEN`, `THUON_WEARABLE_TOKEN`; full token `THUON_AUTH_TOKEN`.
- Telegram webhook is fail-closed without `THUON_TELEGRAM_WEBHOOK_SECRET`;
  polling is opt-in (`THUON_TELEGRAM_POLLING=1`) and requires an allow-list.
- PersonalOS is a reference corpus, not a runtime dependency: adopt designs
  clean-room in Thuon idiom; port only deterministic algorithms.
  See `docs/plans/everyday-life-capabilities.md` appendix for what's
  deliberately not adopted and why.
