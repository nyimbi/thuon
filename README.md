# Thuon

Thuon is a locally-run AI platform for a **one-person company** — one person wearing every hat (strategy, finance, sales, ops, support, research) plus a life. It chains 182 atomic capabilities — each producing structured JSON — into YAML pipelines that cover the full business development cycle (lead discovery, RFP response, content creation, competitive intelligence, finance, projects) *and* the personal operations that share the same calendar, wallet and brain (knowledge base + notebook, trips, people, health, household).

All inference runs through a local **Ollama** server (local models need no API keys; the default cloud model needs only `OLLAMA_API_KEY` in the environment). Runs as a macOS menu-bar app, a web server, or a CLI.

---

## Quick start

### Desktop app (recommended)

```bash
uv sync
uv run python thuon_platform/main.py desktop
```

Thuon appears as a `T` icon in your menu bar. No Dock icon. Click the icon to show/hide the panel.

### Web server

```bash
uv run python thuon_platform/main.py web
# → http://localhost:5000
```

### CLI

```bash
uv run python thuon_platform/main.py cli research --query "AI in drug discovery"
uv run python thuon_platform/main.py cli report --type market_analysis --context "EV sector 2025"
```

---

## Prerequisites

| Requirement | Version | Notes |
|---|---|---|
| Python | 3.11+ | |
| [uv](https://docs.astral.sh/uv/) | latest | package manager |
| [Ollama](https://ollama.ai) | latest | local LLM server |
| PostgreSQL | 14+ | optional — DB-backed capabilities only |
| Weaviate | 1.24+ | optional — RAG capabilities only |

```bash
# Pull required Ollama models (see "Model requirements" below)
ollama pull qwen3:8b        # local text generation / reasoning (offline fallback)
ollama pull qwen2.5vl:3b    # vision: image captioning, diagram/receipt reading (~3.2GB)
# Default chat model is Ollama Cloud (deepseek-v4.1-flash:cloud, needs OLLAMA_API_KEY env)
```

### Model requirements

All models run **locally** via Ollama/HuggingFace caches unless marked cloud. Nothing is downloaded at runtime except the two auto-cached embedding models (first use only).

| Purpose | Model | How obtained | Required? |
|---|---|---|---|
| Chat / reasoning (default) | `deepseek-v4.1-flash:cloud` | Ollama Cloud (`OLLAMA_API_KEY` env only, never in config files) | Default config; swap `ollama.model` in `config.yaml` |
| Chat / reasoning (offline) | `qwen3:8b` | `ollama pull qwen3:8b` | Recommended local fallback (Qwen-first: local + vision are Qwen; no current Qwen cloud flagship — qwen3.5/qwen3-coder cloud retired Jul–Sep 2026 — so the cloud default remains DeepSeek for now) |
| Vision (captioning, diagrams, receipts) | `qwen2.5vl:3b` | `ollama pull qwen2.5vl:3b` (~3.2 GB) | Optional — image indexing degrades to OCR+CLIP without it; set `ollama.vision_model` in config or `THUON_VISION_MODEL` env |
| Speech-to-text | Cohere Transcribe 2 Nano (`CohereLabs/cohere-transcribe-2.0-nano`) | Local mirror at `~/Models/cohere-transcribe-2.0-nano` (or HF download) | Optional — falls back to openai-whisper (`uv add openai-whisper`) |
| Text embeddings (semantic search) | ONNX MiniLM-L6-v2 (384-dim, via Chroma's embedding function) | Auto-downloaded to the HF cache on first vector index (~80 MB) | Automatic |
| Image embeddings (CLIP) | `openai/clip-vit-base-patch32` (512-dim) | Auto-downloaded to the HF cache on first image index (~600 MB) | Automatic |
| Text-to-speech | edge-tts / gTTS / pyttsx3 / `say` / espeak-ng | Auto-detected (`THUON_TTS_ENGINE` to force) | Optional — degrades gracefully |

Notes:

- **Vision captioning** (`image_index` with `caption=true`, `receipt_analyzer`): `qwen2.5vl:3b` was live-tested on real diagrams — it reads timeline/diagram labels accurately (~20 s/image locally). Bulk directory imports leave captioning off by default (`caption=false`) because of that latency; OCR + CLIP still index every image.
- **Embeddings are infrastructure, not configuration**: the vector store is dimension-locked to MiniLM (text) and CLIP (images). Swapping embedders means re-indexing those collections.
- Cloud models bill against your Ollama Cloud quota; local models cost only electricity. `GET /health` reports the active model and cloud/local status.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                   Interfaces                                     │
│  Desktop (menubar)   Flask Web (:5000)   CLI (argparse)          │
└──────────────────────────┬──────────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────────┐
│                   Capability Layer  (182 capabilities)           │
│  RFP: ingester · bid_evaluator · section_writer · assembler      │
│  Content: blog_researcher · blog_writer · seo_optimizer          │
│  Intel: deep_researcher · competitive_intel · niche_finder       │
│  Strategy: proposal · rfp_win_strategy · lead_discovery · website_refresh │
└──────┬─────────────┬──────────────┬─────────────┬───────────────┘
       │             │              │             │
 ┌──────▼──────┐ ┌────▼────┐ ┌──────▼──────┐ ┌───▼──────────────┐
 │  AI Engine  │ │ Search  │ │  Knowledge  │ │  Persistent Data  │
 │ OllamaModel │ │DuckDuckG│ │    Store    │ │  SQLite (all      │
 │ deepseek-v4.1 │ │ Tavily  │ │ BM25+vec0   │ │  stores) · YAML   │
 │  qwen3:8b  │ └─────────┘ │ entities ·  │ │  tasks · calendar │
 └──────┬──────┘             │ provenance  │ │  ledger · health  │
                            └─────────────┘ └───────────────────┘
       │
┌──────▼──────────────────────────────────────────────────────────┐
│                  YAML Pipeline Runner                            │
│  rfp_response · blog_post · website_refresh · social_posts       │
│  Template vars: {input.x}  {steps.step_name.key}                │
└─────────────────────────────────────────────────────────────────┘
```

Capabilities are **manifest-declared** (`CAPABILITIES` in each
capability module: params, category, builder exposure, and an
*effects* class — read/write/irreversible). The registry is generated
by scanning manifests; routes live in per-domain blueprint modules
(`interfaces/route_modules/`); every dispatch seam (HTTP, chat tools,
pipelines, MCP) enforces the effects policy — irreversible actions
need a standing approval rule or a fresh approval, always-you classes
(credentials/payments) are hard-blocked. State lives in small SQLite
stores in `core/` behind public APIs. Architecture gates (manifest ↔
signature, layering, private-access, size, tested-caps) run in CI:
`tests/ci/test_architecture_fitness.py`. See
`docs/plans/architecture-for-growth.md`.

---

## Configuration

`thuon_platform/config/config.yaml`:

```yaml
ollama:
  endpoint: http://localhost:11434
  model: deepseek-v4.1-flash:cloud  # text generation, reasoning (cloud; use qwen3:8b for fully local)
  chat_model: deepseek-v4.1-flash:cloud  # tool-calling agent loop
  vision_model: qwen2.5vl:3b  # image captioning / diagram + receipt reading (ollama pull qwen2.5vl:3b)

database:
  host: localhost
  port: 5432
  dbname: thuon_db
  user: thuon_user
  password: thuon_password    # optional — only for DB capabilities

weaviate:
  url: http://localhost:8080   # optional — only for RAG capabilities

api_keys:
  tavily: YOUR_TAVILY_API_KEY  # optional — better search quality

company:
  profile_dir: ""              # absolute path to your company/*.md files
                               # default: thuon_platform/data/company/

obsidian:
  vault_path: ""               # absolute path to Obsidian vault (optional)
  inbox_folder: "Thuon Inbox"
  rfp_folder: "RFPs"
  blog_folder: "Blog Posts"

website:
  url: ""                      # your site URL for the website refresh pipeline
  site_repo_path: ""           # local static site repo root

scheduler:
  enabled: true
  rfp_discovery_interval_hours: 6
  social_daily_hour: 8
```

---

## Desktop app

The desktop app is a macOS menu-bar accessory (no Dock icon, no Cmd-Tab entry). It embeds the full web UI in a WKWebView panel.

```
Menu:  T
       ├── Toggle Thuon
       ├── ─────────────
       ├── Home
       ├── RFPs
       ├── Content
       ├── Company KB
       ├── ─────────────
       ├── ✓ Open at Login   ← toggle LaunchAgent
       ├── ─────────────
       └── Quit Thuon  ⌘Q
```

**Open at Login** installs a LaunchAgent plist at `~/Library/LaunchAgents/com.thuon.app.plist` so Thuon starts automatically at login.

---

## Web interface

| Route | Description |
|---|---|
| `/` | Capability grid — search, filter, NL dispatch bar |
| `/capability/<name>` | Capability form with streaming toggle + export toolbar |
| `/pipelines` | Pipeline card grid |
| `/pipeline/<name>` | Pipeline run form with step-progress visualiser |
| `/rfps` | RFP Kanban board |
| `/rfp/<id>` | RFP detail — bid score, approval buttons |
| `/content` | Content hub — blog, social, website |
| `/content/blog` | Blog post board |
| `/content/social` | Social idea board + generated posts |
| `/content/website` | Website refresh controls |
| `/tasks` | Task / to-do Kanban |
| `/calendar` | Business calendar (RFP deadlines, milestones) |
| `/memory` | Three-tier memory viewer |
| `/settings/company` | Edit company knowledge base files in-browser |
| `/notebook` | Grounded chat, search, reports, flashcards/quiz/mindmap, podcast + video overviews |
| `/personal` | Personal domain: expiry radar, SR reviews, price watches, standing watches, occasions, household |
| `/terminals` | Agent terminal manager (tmux sessions, supervisor, plans/specs) |
| `/connectors` | Live connector status + GUI credential configuration |
| `/inbox` | Unified inbox: approvals, failed runs, due schedules, decisions |
| `/approvals` | Pending human approvals (durable, Telegram-decided) |
| `/demo-editor` | Demo capture drag-timeline editor |
| `/health` | Ollama / DB / scheduler status (+ registry load errors) |

### API endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/api/<capability>` | POST | Call any capability (JSON in, JSON out) |
| `/api/stream/<capability>` | POST | SSE stream — `start` → `token` chunks → `done` |
| `/api/do` | POST | Natural-language dispatch |
| `/api/pipeline/<name>` | POST | Execute a YAML pipeline |
| `/api/history` | GET | Last 50 run records |
| `/api/export` | POST | Download result as `docx`, `pdf`, `xlsx`, `pptx` |
| `/api/capabilities` | GET | All capabilities and parameter schemas |
| `/api/rfp/discover` | POST | Trigger RFP discovery |
| `/api/rfp/<id>/approve` | POST | Advance past a human checkpoint |
| `/api/notifications/stream` | GET | SSE notification feed |
| `/api/tasks` | GET/POST | Task CRUD |
| `/api/events` | GET/POST | Calendar event CRUD |
| `/mcp` | POST | MCP server — all capabilities as effects-gated tools |
| `/llms.txt`, `/.well-known/agent-skills/index.json`, `/.well-known/mcp/server-card.json`, `/.well-known/api-catalog` | GET | Agent discoverability endpoints (generated from the registry) |
| `/api/kb/search`, `/api/kb/documents`, `/api/kb/stats` | GET | Knowledge-base search/listing/stats |
| `/api/clip` | POST | Clip-to-KB (browser extension / hotkey; scoped token) |
| `/api/wearables/events` | GET/POST | Wearable micro-interaction events (scoped token) |

---

## Natural language dispatch

```bash
curl -X POST http://localhost:5000/api/do \
  -H "Content-Type: application/json" \
  -d '{"instruction": "research the competitive landscape for AI coding assistants"}'
# → {"capability": "competitive_intelligence_operative", "result": {...}, "elapsed": 4.2}
```

---

## Streaming

```bash
curl -N -X POST http://localhost:5000/api/stream/research_assistant \
  -H "Content-Type: application/json" \
  -d '{"research_query": "quantum computing timelines"}'
# data: {"type": "start", "capability": "research_assistant"}
# data: {"type": "token", "text": "Quantum computing ..."}
# data: {"type": "done", "result": {...}, "elapsed": 12.4}
```

---

## Pipelines

Chain capabilities with YAML. Drop files in `thuon_platform/data/pipelines/` — they appear automatically.

```yaml
# thuon_platform/data/pipelines/research_brief.yaml
name: research_brief
description: Research a topic then write an executive brief
steps:
  - name: research
    capability: research_assistant
    params:
      research_query: "{input.topic}"
      depth: medium
  - name: brief
    capability: ai_report_writer
    params:
      report_type: executive_brief
      context_data: "{steps.research.summary}"
```

```bash
curl -X POST http://localhost:5000/api/pipeline/research_brief \
  -H "Content-Type: application/json" \
  -d '{"topic": "synthetic biology commercialisation"}'
```

### Pipeline lifecycle hooks

```python
from thuon import Thuon
from core.pipeline_hooks import PipelineHooks, StepEvent

hooks = PipelineHooks()
hooks.on_before(lambda e: print(f"→ {e.step_name}"))
hooks.on_after(lambda e: print(f"✓ {e.step_name} ({e.elapsed:.1f}s)"))

t = Thuon()
result = t.run_pipeline("rfp_response", hooks=hooks, rfp_source="path/to/rfp.pdf")
```

---

## Company knowledge base

Fill in `thuon_platform/data/company/*.md` — all RFP, content, and strategy capabilities pull context from these files automatically.

| File | Contents |
|---|---|
| `profile.md` | Name, tagline, mission, NAICS codes, certifications, diversity status |
| `capabilities.md` | Service catalog, technical specs, differentiators |
| `past_performance.md` | Project write-ups with client, results, contract value |
| `personnel.md` | Key personnel bios, skills, clearances |
| `pricing.md` | Rate cards, overhead/G&A, escalation rules |
| `win_themes.md` | Battle-tested win themes with proof points |
| `compliance_boilerplate.md` | Standard T&Cs, insurance certs |
| `style_guide.md` | Tone of voice, formatting rules |
| `bid_criteria.md` | Bid/no-bid rules: revenue floors, risk thresholds |

Edit files in-browser at `/settings/company` or directly on disk. The knowledge base reloads hourly via the scheduler.

---

## Capabilities

Every capability can be run from its form page, the chat bar (model tool-calling), the Python facade (`t.<name>(...)`), MCP (`thuon__<name>`), pipelines, schedules — and dragged onto the workflow builder canvas. To create your own, see [`docs/creating-capabilities.md`](docs/creating-capabilities.md) (prompt skills need no code; Python capabilities take ~10 minutes with the scaffolder).

### RFP & Proposals

| Module | Description |
|---|---|
| `rfp_ingester` | Parse RFP source (URL/path/text) → structured requirements |
| `rfp_compliance_matrix_builder` | Build shall/should compliance matrix from requirements |
| `rfp_bid_evaluator` | Score bid 0-100, recommend go/no-go with rationale |
| `rfp_customer_researcher` | Customer strategic priorities, pain points, leadership focus |
| `rfp_competitor_analyst` | Incumbents, competitor strengths, differentiation angles |
| `rfp_win_strategy_builder` | Win themes, ghost strategies, executive summary blueprint |
| `rfp_section_writer` | Write a single proposal section against requirements |
| `rfp_consistency_checker` | Cross-check all sections against compliance matrix |
| `rfp_assembler` | Assemble sections into final document |
| `proposal_compositor` | General business proposal composition |
| `contract_renegotiator` | Contract renegotiation strategy |

### Content

| Module | Description |
|---|---|
| `blog_topic_researcher` | Discover SEO-optimised blog topics with keyword targets |
| `blog_outliner` | Section-by-section outline with word targets |
| `blog_section_writer` | Write individual blog sections |
| `blog_seo_optimizer` | Optimize full post for target keyword; output to `data/blog/` |
| `social_trend_researcher` | Platform trends, hashtags, best posting times |
| `social_post_writer` | Platform-specific post text (LinkedIn, Twitter, etc.) |
| `website_content_auditor` | Audit a page for content quality, freshness, SEO |
| `website_gap_analyzer` | Missing topics, outdated claims, SEO gaps vs competitors |
| `website_section_writer` | Rewrite a page section with improvements |
| `website_seo_optimizer` | SEO-optimize page with title tag and meta description |
| `website_change_assembler` | Write optimized pages to site repo |
| `website_creator` | Generate page-by-page website content from scratch |
| `ai_report_writer` | Structured reports from templates |
| `internal_communications_automator` | Memos, announcements, briefings |
| `course_creator` | Course outlines with assessments |
| `long_form_document_engine` | 10k–100k word documents (books, white papers, reports) |
| `document_generator` | General document generation |
| `diagram_generator` | Mermaid diagram generation |

### Research & Intelligence

| Module | Description |
|---|---|
| `research_assistant` | Web + RAG research across 7 depth levels |
| `deep_researcher` | Standalone multi-level research engine |
| `niche_finder` | Strategic niche analysis with GTM propositions |
| `competitive_intelligence_operative` | Competitor landscape, positioning matrix |
| `market_sales_research` | Market sizing, segment analysis, forecasting |
| `consulting_research_engine` | Consulting-grade research synthesis |
| `ma_target_profiler` | M&A target profiling |
| `psychographic_profile_generator_analyzer` | Customer psychographic segmentation |
| `brand_sentiment_orchestrator` | Multi-channel brand sentiment analysis |
| `intellectual_property_strategist` | Patent landscape and IP strategy |
| `tender_scout` | Discover public tenders matching company profile |
| `daily_brief` | Morning brief: emails, todos, calendar, FX, weather |

### Analytics & Finance

| Module | Description |
|---|---|
| `financial_forecasting_analyst` | Financial forecasting from DB data |
| `finance_ledger` | Persisted ledger: CSV/M-Pesa import (deduped), budgets + variance alerts, debt payoff projection, goals, forecast, NL/receipt entry |
| `FinancialAccountant` | Invoice generation and records |
| `process_optimization_analyst` | Process efficiency analysis |
| `sustainability_impact_simulator` | Environmental impact scoring |
| `receipt_analyzer` | Receipt parsing and expense categorization |

### Strategy & Operations

| Module | Description |
|---|---|
| `negotiation_strategy_builder` | BATNA and negotiation tactics |
| `corporate_strategy` | Framework-grounded strategy analysis (110-framework catalog) |
| `market_entry` | Market entry analysis |
| `strategic_planning` | Long-range strategic planning |
| `lead_discovery` | Prospect lead discovery — all 55 TTPs (see below) |
| `supply_chain_resilience_planner` | Supply chain risk and mitigation |
| `crisis_simulation_response_architect` | Crisis simulation and response playbooks |
| `cultural_transformation_designer` | Culture change roadmap |
| `WorkflowAutomator` | Workflow automation blueprints |
| `weekly_review_generator` | Weekly business review synthesis |
| `pre_meeting_brief` | Pre-meeting research and agenda preparation |
| `meeting_notes_extractor` | Extract action items and decisions from meeting notes |

### HR & People

| Module | Description |
|---|---|
| `HumanResourceManager` | Onboarding plans and HR records |
| `talent_analytics_succession_forecaster` | Succession candidate prediction |
| `ProjectTaskManager` | Project and task breakdown |

### Risk & Compliance

| Module | Description |
|---|---|
| `ethical_ai_governance_engine` | Ethical risk scoring for AI systems |
| `CybersecurityGuardian` | Vulnerability assessment reports |
| `LegalComplianceOfficer` | Contract review and compliance gaps |
| `accessibility_compliance_verifier` | WCAG / ADA compliance checklist |
| `regulatory_change_manager` | Regulatory monitoring and impact assessment |

### Knowledge substrate

| Module | Description |
|---|---|
| `notebook` | Grounded chat (citations verified), reports, flashcards/quiz/mindmap, segmented podcast + video overviews, named source collections |
| `kb_query` | Hybrid KB search (BM25 + sqlite-vec, optional rerank), documents/stats |
| `knowledge_graph` | Deterministic entity extraction + mentions/co-occurrence graph, cross-source duplicate groups |
| `federated_search` | KB + web search merged by RRF with provenance tags |
| `directory_import` | Walk-and-ingest trees (vaults, Notes, docs) + Joplin sqlite import |
| `bookmark_import` | Chrome bookmarks → fetched pages as KB sources |
| `image_index` | OCR + CLIP image indexing; vision captions (qwen2.5vl) |

Chunks carry provenance (`ingested_at`, `origin`) and superseded
versions are excluded from search (lineage kept). See
`docs/plans/strategic-thinking-core.md` for the framework/decision roadmap.

### Personal life (one-person company operations)

| Module | Description |
|---|---|
| `expiry_radar` | Passports/licences/insurance/warranties over the shared deadlines store |
| `spaced_repetition` | SM-2 scheduling over notebook flashcards (due queue, grading, retention stats) |
| `price_watch` | Product price watches with history + target/drop alerts |
| `watch` | Standing responsibilities: mandate checks that alert only on source-state change |
| `personal_crm` | People graph: relations, birthdays, last-contact, gift ideas, occasions, commitments |
| `household` | Members, profile facts, assets (vehicles, pets, policies, appliances) |
| `agent_notes` | Per-scope living notes (watch/capability/global), searchable, deletable |
| `health` | Medication schedule + adherence, symptom diary, appointment prep, workouts, meals, weekly coach |
| `journal` | Morning/evening/free entries with mood; week-review rollups |
| `skill_tree` | Category tree over all skills + learning paths to a goal skill |
| `skill_bundle` | Export/import shareable skill sets as zip bundles |
| `travel_brief` | Live destination brief + itinerary planner, packing lists, trip wallet |

### Connectors, messaging & decisions

| Module | Description |
|---|---|
| `google_workspace` / `microsoft_graph` / `slack_api` / `zoom_meetings` | Vendor connectors (OAuth, GUI-configured credentials) |
| `whatsapp` / `telegram_notify` / `discord_bot` / `google_chat` / `imessage` | Messaging channels (approval buttons on Telegram) |
| `github` | Notifications, issues, PRs, Actions runs, activity digest |
| `decision_log` | Decisions with forecasts, outcome resolution, Brier calibration |
| `situation_picture` | Fused advisory picture: approvals, failed runs, schedules, tasks, terminals |
| `action_extract` / `news_radar` / `subscription_radar` | Extraction + radar digests from text/Gmail |

---

## Lead discovery — all 55 TTPs

`lead_discovery` implements the full opc-lead-gen4 model (from Lipa): a winnable lead needs a buying window open (**push**), a weakening incumbent (**inertia** falling), and a credible claim — pure "pull" signals are context, never sufficient alone. Every score point must be backed by a verbatim quote from the source page.

```bash
curl -X POST http://localhost:5000/api/lead_discovery \
  -H "Content-Type: application/json" \
  -d '{"offer_description": "SME invoicing software", "target_segments": ["clinics"], "locations": ["Kenya"]}'
```

| Category | TTPs | Mechanism |
|---|---|---|
| A. Discovery | 01–19 | 19 signal families (finance hires, incumbent failure, procurement awards, licence grants, incorporations, …) with per-family half-lives; TTP-01 job postings classified build/buy/mixed |
| B. Qualification | 20–28, 48, 53 | Tier-3 push/winnability gate, lineage independence keys, copula discount, loss-relevance weighting, Bayesian posterior odds inside the prior-free ordinal fallback, W(c) winnability, 8000 bp urgency cap, phase-transition decay, reproducibility audit |
| C. Elicitation | 29–36, 49–51, 55 | Screening menu, referral verification + hybrid/liquidity-adjusted rewards, entropy-gated peer prediction, dismiss taxonomy, Thompson sampling, cold-start priors, CFR menu optimisation, buy-or-build aid |
| D. Learning | 37–40, 54 | Feedback capture, source kill/throttle criteria, likelihood-ratio recalibration with rollback flag, conformal uncertainty gate |
| E. Governance | 41–47 | Data-class tagging, no-automated-contact enforcement, role-mailbox-only, rate-limit + robots.txt checks, k-anonymity floor (k ≥ 10), consent attestation, synthetic-signal quarantine |
| F. Presentation | 52 | Decision-topology batching — Tier 3 first, clustered by push-signal family |

Design notes:

- **Precision at the top of the queue, not volume** — the scarce resource is founder attention. Candidates are Tier-3-gated (independent push signal + `W(c) ≥ floor` + conformal width within ε) and ranked by posterior odds only once ≥10 accepts and ≥10 dismissals exist (TTP-24/35); before that, prior-free ordinal ranking (TTP-25).
- **No outbound, by construction** — the capability has no send path; contact-shaped actions are refused (TTP-42), personal addresses are dropped (TTP-43, role mailboxes only), previously dismissed organisations are excluded, and low-entropy synthetic signals are quarantined at LR = 1.0 (TTP-47).
- **Deterministic core** — scoring, decay, bandit allocation, peer prediction, CFR weights and recalibration live in `thuon_platform/capabilities/_lead_ttps.py` as pure, unit-tested functions; the LLM is used only for signal extraction from search results. Discovery families run as search-query adapters over the existing search engine (dedicated feeds — PPIP awards, passive DNS, M-Pesa directories — can slot in behind the same registry).
- **Tests:** `uv run pytest tests/ci/test_lead_discovery.py -q` (24 tests, including a registry check that all of TTP-01…55 is present). Output schema: see `docs/CAPABILITY_CATALOG.md`.

---

## Research depth levels

Both `research_assistant` and `deep_researcher` accept a `depth`/`level` parameter:

| Level | Strategy | Approx. time |
|---|---|---|
| `quick` | LLM prior knowledge only | ~2 s |
| `shallow` | Single search batch + synthesis | ~10 s |
| `medium` | Agent loop, 10 iterations *(default)* | ~1 min |
| `deep` | 20 iterations, reads full articles | ~3 min |
| `comprehensive` | 35 iterations, multi-angle search | ~5 min |
| `academic` | Decompose → investigate each sub-question → cross-synthesise → critique | ~10 min |
| `phd` | Systematic review: question formulation → scoped lit search → source evaluation → thematic analysis → gap analysis → original synthesis | ~20 min |

---

## Export

```bash
curl -X POST http://localhost:5000/api/export \
  -H "Content-Type: application/json" \
  -d '{"format": "docx", "data": {"report": "..."}, "title": "Q3 Analysis"}' \
  --output export.docx
```

Supported: `docx`, `pdf`, `xlsx`, `pptx`.

---

## Packaging & distribution

Build a standalone macOS `.app` with no Python or uv dependency:

```bash
make build       # → dist/Thuon.app
make dmg         # → dist/Thuon.dmg  (drag-to-Applications)
make install     # copy to /Applications/
```

Enable login item (run at startup):

```bash
make login-enable    # installs LaunchAgent
make login-disable   # removes it
```

Or toggle from the `T` menu bar icon → **Open at Login**.

---

## Testing

```bash
# All CI tests (no live services required)
uv run pytest tests/ci thuon_platform/tests/ci -q

# Single file
uv run pytest tests/ci/test_deep_researcher.py -v

# Type checking (touched modules)
uvx pyrefly check thuon_platform/capabilities thuon_platform/core thuon_platform/interfaces

# Lint (touched files)
uvx ruff check <files>
```

---

## License

MIT

---

Built by **Datacraft** · nyimbi@gmail.com
