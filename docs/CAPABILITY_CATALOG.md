# Thuon Platform — Capability Catalog

220 capabilities across 10 business categories (plus the skills meta-tools). This
catalog gives every capability a full entry: the 36 core business capabilities
are documented inline by category, and the remaining 184 appear under
[Additional capabilities](#additional-capabilities) at the end.
`CAPABILITY_REGISTRY` in `thuon_platform/interfaces/web_app.py` is the source of
truth for both the web UI and the pipeline runner.

Each entry covers: what it does, dependencies, parameters, full output schema, and a usage example.

All capabilities are accessible via:
- **Web UI:** `http://localhost:5000/capability/<name>`
- **REST API:** `POST http://localhost:5000/api/<name>` (JSON body)
- **Python:** instantiate the class directly with injected deps

---

## How to read this catalog

**Parameters table columns:**
- *Name* — parameter name in the JSON request body / Python call
- *Type* — `str`, `int`, `list`, `dict`, `bool`
- *Required* — whether it must be supplied
- *Default* — value used when omitted

**Output schema** lists every top-level key the LLM is asked to produce. Keys marked `(list)` are JSON arrays; `(dict)` are nested objects. Actual content depends on the LLM response — all capabilities fall back to `{"result": "<raw text>", "status": "success"}` if JSON parsing fails.

---

## Categories

| Category | Web UI filter | Capabilities |
|---|---|---|
| [Research & Intelligence](#research--intelligence) | `research` | research_assistant, competitive_intelligence_operative, market_sales_research, ma_target_profiler, psychographic_profile_generator_analyzer, regulatory_change_manager, brand_sentiment_orchestrator, intellectual_property_strategist |
| [Content & Communications](#content--communications) | `content` | ai_report_writer, proposal_compositor, internal_communications_automator, course_creator, website_creator, customer_support_chatbot_builder |
| [Analytics & Finance](#analytics--finance) | `analytics` | financial_forecasting_analyst, financial_accountant, process_optimization_analyst, sustainability_impact_simulator |
| [Strategy & Operations](#strategy--operations) | `strategy` | negotiation_strategy_builder, supply_chain_resilience_planner, crisis_simulation_response_architect, cultural_transformation_designer, workflow_automator, social_media_manager, brand_sentiment_orchestrator, intellectual_property_strategist, niche_finder |
| [HR & People](#hr--people) | `hr` | human_resource_manager, talent_analytics_succession_forecaster, project_task_manager, cultural_transformation_designer |
| [Personal Life](#additional-capabilities) | `personal` | expiry_radar, spaced_repetition, price_watch, watch, personal_crm, household, agent_notes, meal_planner, habit_tracker, recipe_vault, fridge_expiry, workout_planner, nutrition_log, home_maintenance, insurance_vault, pet_care, school_radar, language_tutor, teach_back, reading_queue, bill_calendar, receipt_vault, pantry_scan, meeting_followthrough, scheduler_assistant, flight_price_watch, recording_to_notes, hosting_planner, inbox_triage, focus_blocks, trip_expenses, local_services, energy_dashboard, assets_register, screening_radar, lab_trends, review_evidence, proactive_scan, grocery_list, wish_list, vehicle_log, sleep_log, contracts_register, places_memory, donations_log, domain_radar, garden_log, watchlist, book_log |
| [Risk & Compliance](#risk--compliance) | `risk` | ethical_ai_governance_engine, cybersecurity_guardian, legal_compliance_officer, accessibility_compliance_verifier, crisis_simulation_response_architect, regulatory_change_manager |
| [Data](#data) | `data` | customer_relationship_manager, data_integrator |
| [Dev](#dev) | `dev` | code_writer, deep_researcher, niche_finder |
| [Sysadmin](#sysadmin) | `sysadmin` | backup_operator, deployment_runner, firewall_manager, fleet_health_monitor, incident_analyst, linux_admin_assistant, log_analyzer, openbao_operator, postgres_operator, security_auditor, service_manager, service_status_checker |

---

## Research & Intelligence

---


### `research_assistant`

Performs multi-depth research combining web search, RAG retrieval, and a ReAct agent loop. The depth parameter controls the strategy used — from a quick LLM answer to a PhD-quality systematic review.

**Dependencies:** `ai_engine`, `search_engine`, `rag_engine` (optional), `db_handler` (optional)

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `research_query` | str | yes | — | The question or topic to research |
| `sources` | list | no | `['web','knowledge_graph']` | Hint only — actual sources depend on depth |
| `depth` | str | no | `'medium'` | See depth table below |

**Depth levels:**

| `depth` | Strategy | Time |
|---|---|---|
| `quick` | LLM prior knowledge, no search | ~2 s |
| `shallow` | Single search batch + synthesis | ~10 s |
| `medium` | Agent loop, 10 iterations | ~1 min |
| `deep` | Agent loop, 20 iterations, reads full articles | ~3 min |
| `comprehensive` | 35 iterations, multi-angle search | ~5 min |
| `academic` | Decompose → investigate sub-questions → cross-synthesise → critique → report | ~10 min |
| `phd` | Full systematic review → thesis chapter structure | ~20 min |

**Output schema (shallow depth):**

| Key | Type | Description |
|---|---|---|
| `summary` | str | Narrative synthesis of findings |
| `key_findings` | list | Bullet-level findings |
| `data_points` | list | Quantitative facts extracted |
| `sources_used` | list | URLs / source names referenced |
| `confidence_level` | str | `high` / `medium` / `low` |
| `recommendations` | list | Actionable next steps |
| `query` | str | Echo of input query |
| `depth` | str | Echo of depth used |
| `web_results_count` | int | Number of search results gathered |

For `medium`/`deep` depths the output mirrors the agent loop result — see `deep_researcher` for `academic`/`phd` schemas.

**Example:**
```bash
curl -X POST http://localhost:5000/api/research_assistant \
  -H "Content-Type: application/json" \
  -d '{"research_query": "impact of LLMs on legal research", "depth": "deep"}'
```

---

### `deep_researcher`

Standalone multi-level research engine. Identical depth scale to `research_assistant` but exposes the full multi-phase orchestration directly, including per-phase intermediate results.

**Dependencies:** `ai_engine`, `search_engine`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `query` | str | yes | — |
| `level` | str | no | `'medium'` |

**Output schema — quick:**

| Key | Type | Description |
|---|---|---|
| `summary` | str | Answer from LLM prior knowledge |
| `key_points` | list | Core takeaways |
| `confidence_level` | str | `high` / `medium` / `low` |
| `caveats` | list | Limitations of LLM-only answer |
| `suggested_followup_questions` | list | Directions for deeper research |

**Output schema — shallow:**

| Key | Type | Description |
|---|---|---|
| `summary` | str | Synthesis of search results |
| `key_findings` | list | Key findings from sources |
| `sources` | list | `{title, url, relevance}` per source |
| `confidence_level` | str | |
| `knowledge_gaps` | list | What the search didn't answer |
| `recommendations` | list | |
| `sources_searched` | int | Number of results gathered |

**Output schema — academic:**

| Key | Type | Description |
|---|---|---|
| `abstract` | str | 200-word research abstract |
| `introduction` | str | Context and motivation |
| `literature_review` | str | What the field says |
| `analysis` | str | Synthesis and interpretation |
| `discussion` | str | Implications |
| `conclusion` | str | Summary and outlook |
| `key_citations` | list | URLs found during research |
| `confidence_level` | str | |
| `research_quality_score` | int | 1–10 self-assessment |
| `phases` | dict | Intermediate: `decomposition`, `investigations`, `syntheses`, `integration`, `critique` |

**Output schema — phd:**

| Key | Type | Description |
|---|---|---|
| `title` | str | Chapter title |
| `abstract` | str | 250-word abstract |
| `introduction` | str | ~600 words: background, motivation, structure |
| `theoretical_framework` | str | ~300 words |
| `literature_review` | str | ~1500 words organised by themes |
| `critical_analysis` | str | ~600 words: contradictions, evidence quality |
| `synthesis` | str | ~600 words: original analytical perspective |
| `research_gaps_and_future_directions` | str | ~400 words |
| `conclusion` | str | ~300 words |
| `references` | list | URLs as placeholder citations |
| `word_count_estimate` | int | |
| `academic_quality_score` | int | 1–10 |
| `limitations` | dict | Peer-reviewer-style critique |
| `phases` | dict | All 10 intermediate phase results |

---

### `niche_finder`

Maps a competitive landscape, identifies underserved user needs and product-market gaps, evaluates commercial viability, and synthesises 1–5 concrete niche propositions — each with a GTM path.

**Dependencies:** `ai_engine`, `search_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `industry` | str | yes | — | e.g. `'fintech'`, `'healthtech'`, `'proptech'` |
| `mode` | str | no | `'research'` | `'quick'` (LLM only, ~5 s) or `'research'` (agentic, ~10 min) |
| `num_niches` | int | no | `3` | Clamped to 1–5 |
| `focus_area` | str | no | `''` | Optional sub-domain constraint, e.g. `'SME lending'` |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `landscape_summary` | str | 2–3 sentence competitive overview |
| `key_gaps` | list | Top product-market gaps identified |
| `niches` | list | See niche proposition schema below |
| `methodology_note` | str | How the analysis was conducted |
| `confidence_level` | str | `high` / `medium` / `low` with reasoning |
| `phases` | dict | Research mode only — intermediate phase results |

**Each niche proposition:**

| Key | Description |
|---|---|
| `hypothesis` | One-line value proposition |
| `target_segment` | Precisely who |
| `jtbd` | Underserved job-to-be-done |
| `differentiator` | Vs. incumbents and alternatives |
| `revenue_model` | SaaS / marketplace / usage / services |
| `pricing_logic` | Initial price, rationale, competitive anchors |
| `market_size_estimate` | TAM → SAM → SOM reasoning |
| `competitive_moat` | Why it's hard to replicate |
| `unit_economics_note` | CAC, LTV, payback period intuition |
| `risks` | list of `{risk, mitigation}` |
| `gtm_path` | Step-by-step: first 10 customers → first $1M ARR |

**Example:**
```bash
curl -X POST http://localhost:5000/api/niche_finder \
  -H "Content-Type: application/json" \
  -d '{"industry": "proptech", "mode": "research", "focus_area": "property management", "num_niches": 2}'
```

---

### `competitive_intelligence_operative`

Profiles up to 5 competitors across chosen dimensions using live web search, then produces a comparative landscape analysis with strategic recommendations.

**Dependencies:** `ai_engine`, `search_engine`, `rag_engine` (optional)

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `industry` | str | yes | — |
| `competitors` | list | yes | — |
| `analysis_dimensions` | list | no | `['product','pricing','marketing']` |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `competitors` | dict | Per-competitor profile keyed by name |
| `landscape_summary` | str | Overall market narrative |
| `market_dynamics` | str | Forces shaping competition |
| `strategic_threats` | list | Threats from the competitor set |
| `opportunities` | list | Gaps the requester could exploit |
| `recommendations` | list | Actionable strategic moves |
| `areas_analyzed` | list | Echo of `analysis_dimensions` |

---

### `market_sales_research`

Delivers market sizing, customer segmentation, competitive landscape, and sales intelligence for a product category and region.

**Dependencies:** `ai_engine`, `search_engine`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `product_category` | str | yes | — |
| `region` | str | yes | — |
| `metrics` | list | no | `['market_size','growth_rate','customer_segments']` |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `market_overview` | str | Narrative summary |
| `market_size` | dict | `{value, unit, year}` |
| `growth_rate` | str | CAGR % |
| `market_size_forecast_5yr` | str | |
| `customer_segments` | list | `{segment_name, size_percentage, key_needs, buying_behavior}` |
| `competitive_landscape` | list | Players with `market_share` |
| `key_trends` | list | |
| `opportunities` | list | |
| `threats` | list | |
| `entry_barriers` | list | |
| `sales_channels` | list | |
| `pricing_insights` | str | |
| `recommendations` | list | |

---

### `ma_target_profiler`

Profiles an M&A acquisition target across financials, market position, technology stack, and culture fit, then delivers a deal recommendation.

**Dependencies:** `ai_engine`, `search_engine`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `target_company` | str | yes | — |
| `acquirer_profile` | str | yes | — |
| `areas_of_interest` | list | no | `['financials','technology','market_position']` |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `company_name` | str | |
| `executive_summary` | str | |
| `financials` | dict | `{revenue, profitability, debt_level, valuation_estimate}` |
| `market_position` | dict | `{market_share, competitive_advantages, customer_base}` |
| `technology_stack` | dict | `{key_technologies, ip_assets, tech_debt_risk}` |
| `culture_fit` | dict | `{values, management_style, integration_risk}` |
| `synergy_opportunities` | list | |
| `risk_factors` | list | |
| `acquisition_recommendation` | str | |
| `estimated_deal_value` | str | |

---

### `psychographic_profile_generator_analyzer`

Builds a deep psychographic profile for a customer segment across chosen dimensions, including persona archetypes, messaging recommendations, and product feature priorities.

**Dependencies:** `ai_engine`, `search_engine`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `target_segment_description` | str | yes | — |
| `profile_dimensions` | list | no | `['values','interests','lifestyle','personality']` |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `segment_name` | str | |
| `segment_summary` | str | |
| `psychographic_profile` | dict | One key per dimension |
| `motivators` | list | |
| `pain_points` | list | |
| `decision_making_style` | str | |
| `brand_affinities` | list | |
| `media_consumption_habits` | list | |
| `messaging_recommendations` | list | |
| `product_feature_priorities` | list | |
| `persona_name` | str | Fictional name for the archetype |
| `persona_quote` | str | Representative voice-of-customer quote |

---

### `regulatory_change_manager`

Monitors regulatory news for an industry and jurisdiction, assesses business impact, and surfaces compliance deadlines and required actions.

**Dependencies:** `ai_engine`, `search_engine`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `industry_sector` | str | yes | — |
| `jurisdictions` | list | no | `['US','EU']` |
| `regulation_types` | list | no | `['data_privacy','financial','environmental']` |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `regulatory_summary` | str | Overview of the regulatory environment |
| `recent_changes` | list | `{regulation_name, effective_date, impact_level, description, required_actions}` |
| `compliance_deadlines` | list | |
| `risk_areas` | list | |
| `recommended_actions` | list | |
| `monitoring_frequency` | str | Suggested review cadence |

---

### `brand_sentiment_orchestrator`

Analyses brand perception across channels, scores overall sentiment, surfaces trending topics and reputation risks, and generates strategy recommendations.

**Dependencies:** `ai_engine`, `search_engine`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `brand_name` | str | yes | — |
| `analysis_channels` | list | no | `['news','social_media','reviews']` |
| `time_period_days` | int | no | `30` |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `brand_name` | str | |
| `overall_sentiment` | str | `positive` / `negative` / `neutral` / `mixed` |
| `sentiment_score` | float | –1.0 to 1.0 |
| `source_breakdown` | dict | Per channel: `{sentiment, key_themes, representative_mentions}` |
| `trending_topics` | list | |
| `brand_strengths` | list | |
| `brand_weaknesses` | list | |
| `recommendations` | list | |
| `monitoring_keywords` | list | |

---

### `intellectual_property_strategist`

Conducts a patent landscape analysis across jurisdictions, identifies white spaces, assesses freedom-to-operate, and recommends IP strategy.

**Dependencies:** `ai_engine`, `search_engine`, `rag_engine` (optional)

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `technology_domain` | str | yes | — |
| `company_focus` | str | yes | — |
| `analysis_scope` | list | no | `['filing_trends','key_players','white_spaces']` |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `technology_area` | str | |
| `landscape_summary` | str | |
| `key_patent_holders` | list | |
| `patent_trends` | list | Filing volume, jurisdictions, technology vectors |
| `white_spaces` | list | Unprotected areas with opportunity |
| `jurisdiction_analysis` | dict | Per jurisdiction: `{activity_level, key_players, notable_patents}` |
| `competitive_threats` | list | |
| `ip_opportunities` | list | |
| `strategic_recommendations` | list | |
| `freedom_to_operate_assessment` | str | |

---

## Content & Communications

---

### `ai_report_writer`

Generates a structured business report document (`.docx` or `.md`) from contextual data and a named template. Returns `true`/`false`.

**Dependencies:** `ai_engine`, `template_manager`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `report_type` | str | yes | — | e.g. `'executive_report'`, `'market_analysis_report'`, `'technical_report'` |
| `context_data` | str | yes | — | Background information the report should incorporate |
| `output_path` | str | no | `'ai_report.docx'` | File path to write |

**Available report types:** `executive_report`, `technical_report`, `market_analysis_report`, `business_proposal`, `project_proposal`, `internal_memo`, `announcement`, `course_outline`

**LLM-generated content keys** (merged into template):

| Key | Description |
|---|---|
| `title` | Report title |
| `executive_summary` | |
| `key_findings` | |
| `recommendations` | |
| `conclusion` | |
| `market_overview`, `market_size`, `customer_segments`, `competitive_landscape`, `opportunities_threats` | Market reports |
| `overview`, `methodology`, `analysis`, `results` | Technical reports |

**Returns:** `bool` — `true` if the file was written successfully.

**Example:**
```bash
curl -X POST http://localhost:5000/api/ai_report_writer \
  -H "Content-Type: application/json" \
  -d '{"report_type": "market_analysis_report", "context_data": "EV battery market in Southeast Asia 2025", "output_path": "/tmp/ev_report.docx"}'
```

---

### `proposal_compositor`

Composes a professional business proposal document from contextual data. Supports service proposals, partnership proposals, grant proposals, and project proposals.

**Dependencies:** `ai_engine`, `template_manager`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `proposal_type` | str | yes | — | `'service'`, `'partnership'`, `'grant'`, `'project'` |
| `client_name` | str | yes | — | |
| `project_description` | str | yes | — | |
| `budget_range` | str | no | `'TBD'` | |

**LLM-generated content keys:**

| Key | Description |
|---|---|
| `proposal_title` | |
| `executive_summary` | |
| `problem_statement` | |
| `proposed_solution` | |
| `scope_of_work` | |
| `timeline` | |
| `investment` | Budget/pricing section |
| `why_us` | Differentiators |
| `next_steps` | |
| `project_name`, `project_lead`, `objectives`, `deliverables`, `resources`, `risks`, `budget` | Project proposals |

**Returns:** `bool`

---

### `internal_communications_automator`

Drafts internal communications (memos, announcements, briefings) and writes them to a document file.

**Dependencies:** `ai_engine`, `template_manager`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `communication_type` | str | yes | — | `'memo'`, `'announcement'`, `'briefing'`, `'newsletter'` |
| `key_message` | str | yes | — | Core message to communicate |
| `target_audience` | str | yes | — | e.g. `'all staff'`, `'engineering team'` |
| `tone` | str | no | `'professional'` | `'professional'`, `'casual'`, `'urgent'` |

**LLM-generated content keys:**

| Key | Description |
|---|---|
| `subject` | |
| `to` | Recipient |
| `from_name` | Sender |
| `body` | Full communication body |
| `headline` | Announcement headline |
| `key_messages` | list — bullet points |
| `call_to_action` | |
| `follow_up_date` | |

**Returns:** `bool`

---

### `course_creator`

Designs a complete course outline with module breakdown, learning activities, and assessment strategy.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `course_topic` | str | yes | — | |
| `target_audience` | str | yes | — | |
| `course_duration_hours` | int | no | `10` | |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `course_title` | str | |
| `description` | str | |
| `prerequisites` | list | |
| `modules` | list | `{module_number, title, duration_hours, topics, activities, assessment_type}` |
| `total_duration_hours` | int | |
| `assessment_strategy` | str | |
| `resources` | list | |
| `certification_criteria` | str | |

---


### `website_creator`

Generates complete website copy and information architecture for every page, including SEO keywords, conversion goals, and design direction.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `website_purpose` | str | yes | — | |
| `target_audience` | str | yes | — | |
| `key_features` | list | no | `['homepage','about_us','contact_form','product_catalog']` | Page list |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `site_name_suggestion` | str | |
| `tagline` | str | |
| `value_proposition` | str | |
| `pages` | dict | Per page: `{headline, subheadline, body_content, call_to_action, seo_keywords}` |
| `navigation_structure` | list | |
| `tone_and_voice` | str | |
| `color_palette_suggestion` | str | |
| `typography_suggestion` | str | |
| `social_proof_elements` | list | |
| `trust_signals` | list | |
| `conversion_goals` | list | |

---

### `customer_support_chatbot_builder`

Designs a full chatbot interaction system: intents, conversation flows, escalation logic, fallback responses, and integration requirements.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `support_area` | str | yes | — | e.g. `'e-commerce returns'`, `'SaaS billing'` |
| `common_customer_queries` | list | yes | — | Top questions the bot should handle |
| `desired_chatbot_persona` | str | yes | — | e.g. `'friendly and efficient'` |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `chatbot_name` | str | |
| `persona_description` | str | |
| `intents` | list | `{intent_name, example_utterances, response_template, follow_up_actions}` |
| `conversation_flows` | list | `{trigger, steps: [{message, user_options}]}` |
| `escalation_triggers` | list | Conditions that route to a human |
| `handoff_to_human_criteria` | list | |
| `fallback_responses` | list | Responses when intent is unrecognised |
| `success_metrics` | list | KPIs for measuring chatbot performance |
| `integration_requirements` | list | APIs / systems the bot needs access to |
| `training_data_recommendations` | str | |

---

## Analytics & Finance

---

### `financial_forecasting_analyst`

Loads historical financial data from a PostgreSQL table and produces multi-year forecasts with scenario analysis.

**Dependencies:** `ai_engine`, `db_handler` (optional — uses LLM knowledge if unavailable)

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `financial_data_table` | str | yes | — | PostgreSQL table name |
| `forecast_metrics` | list | no | `['revenue_forecast','profit_margin_forecast','cash_flow_forecast']` | |
| `forecast_period_years` | int | no | `5` | |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `forecast_summary` | str | Narrative overview |
| `assumptions` | list | Key forecasting assumptions |
| `forecasts` | dict | Per metric: `{year_1…year_5, growth_rate, confidence_interval}` |
| `scenario_analysis` | dict | `{optimistic, base, pessimistic}` |
| `key_drivers` | list | Factors driving the forecast |
| `risks_to_forecast` | list | What could make it wrong |
| `recommended_actions` | list | |
| `break_even_analysis` | str | |
| `cash_runway_months` | int | |

---

### `financial_accountant`

Generates a complete structured invoice with line items, tax calculations, payment terms, and accounting codes. Optionally persists to a PostgreSQL `invoices` table.

**Dependencies:** `ai_engine`, `db_handler` (optional)

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `customer_id` | str | yes | — | |
| `invoice_items` | list | yes | — | Each item: `{description, quantity, unit_price}` |
| `invoice_date` | str | yes | — | ISO date string |
| `due_date` | str | yes | — | ISO date string |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `invoice_number` | str | Generated invoice ID |
| `customer_id` | str | |
| `invoice_date` | str | |
| `due_date` | str | |
| `line_items` | list | `{description, quantity, unit_price, tax_rate, line_total}` |
| `subtotal` | float | |
| `tax_amount` | float | |
| `discount_amount` | float | |
| `total_amount` | float | |
| `currency` | str | |
| `payment_terms` | str | |
| `payment_methods_accepted` | list | |
| `late_payment_penalty_percent` | float | |
| `accounting_codes` | list | `{code, amount, description}` |
| `notes` | str | |
| `status` | str | `draft` / `issued` |

---

### `process_optimization_analyst`

Analyses a business process using Lean/Six Sigma framing. Loads process metrics from a DB table, identifies bottlenecks and waste, and produces a prioritised improvement roadmap.

**Dependencies:** `ai_engine`, `db_handler` (optional)

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `process_description` | str | yes | — | Narrative description of the process |
| `process_data_table` | str | yes | — | PostgreSQL table with metrics |
| `efficiency_metrics` | list | no | `['cycle_time','resource_utilization','error_rate']` | |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `process_summary` | str | |
| `current_performance` | dict | Per metric: `{current_value, benchmark, gap}` |
| `bottlenecks` | list | `{step, issue, impact}` |
| `waste_identified` | list | `{waste_type, description, estimated_cost}` |
| `root_causes` | list | |
| `improvement_opportunities` | list | `{opportunity, methodology, estimated_improvement, implementation_effort, priority}` |
| `quick_wins` | list | High-impact, low-effort actions |
| `implementation_roadmap` | list | Phased rollout plan |
| `estimated_efficiency_gain_percent` | float | |
| `roi_estimate` | str | |

---

### `sustainability_impact_simulator`

Simulates environmental impact across a product lifecycle, scores sustainability performance, and produces a net-zero pathway.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `product_lifecycle_description` | str | yes | — | Raw materials → manufacturing → distribution → use → end-of-life |
| `impact_categories` | list | no | `['carbon_footprint','water_usage','waste_generation','resource_depletion']` | |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `product_summary` | str | |
| `impact_assessment` | dict | Per category: `{estimated_value, unit, severity, comparison_to_industry_average, reduction_potential}` |
| `overall_sustainability_score` | int | 1–100 |
| `lifecycle_hotspots` | list | Stages with highest impact |
| `improvement_opportunities` | list | `{action, estimated_reduction_percent, implementation_cost}` |
| `regulatory_compliance` | list | Relevant standards (ISO 14001, GHG Protocol, etc.) |
| `certification_eligibility` | list | Certifications the product could qualify for |
| `net_zero_pathway` | str | Roadmap to carbon neutrality |

---

## Strategy & Operations

---

### `negotiation_strategy_builder`

Develops a comprehensive negotiation playbook: BATNA, opening/target/walk-away positions, concessions, anticipated objections, and psychological tactics.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `negotiation_context` | str | yes | — | What is being negotiated and why |
| `desired_outcomes` | list | yes | — | Priority-ordered list of goals |
| `counterparty_profile` | str | yes | — | Who you're negotiating with |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `strategy_summary` | str | |
| `opening_position` | str | Initial ask |
| `target_position` | str | Ideal outcome |
| `walk_away_point` | str | BATNA |
| `key_arguments` | list | |
| `concessions_to_offer` | list | `{concession, value_to_us, value_to_them}` |
| `anticipated_objections` | list | `{objection, counter_response}` |
| `negotiation_tactics` | list | |
| `red_lines` | list | Non-negotiables |
| `psychological_insights` | str | |
| `success_metrics` | list | |

---

### `supply_chain_resilience_planner`

Assesses supply chain risk across user-specified factors, produces a risk matrix with scores and mitigations, and recommends diversification opportunities.

**Dependencies:** `ai_engine`, `search_engine`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `supply_chain_description` | str | yes | — | |
| `risk_factors` | list | no | `['geopolitical_instability','natural_disasters','supplier_financial_health']` | |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `supply_chain_summary` | str | |
| `risk_assessment` | list | `{risk_factor, likelihood, impact, risk_score (1-10), description, mitigation_strategies}` |
| `overall_resilience_score` | int | 1–10 |
| `critical_vulnerabilities` | list | |
| `recommended_actions` | list | Ordered by priority |
| `diversification_opportunities` | list | |
| `monitoring_indicators` | list | KPIs to track |

---

### `crisis_simulation_response_architect`

Simulates a specified crisis scenario against an organisation profile, assesses multi-dimensional impact, and produces a phased response playbook.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `crisis_type` | str | yes | — | e.g. `'cyberattack'`, `'supply disruption'`, `'executive misconduct'` |
| `organization_description` | str | yes | — | Size, industry, structure |
| `severity_level` | str | no | `'high'` | `'low'` / `'medium'` / `'high'` / `'critical'` |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `scenario_description` | str | Simulated crisis narrative |
| `impact_assessment` | dict | `{financial_impact, operational_impact, reputational_impact, severity_level}` |
| `response_phases` | list | `{phase, timeframe, actions, responsible_parties}` |
| `communication_plan` | str | Internal and external messaging strategy |
| `resource_requirements` | list | |
| `recovery_timeline` | str | |
| `lessons_learned` | list | Post-incident takeaways |
| `prevention_measures` | list | |

---

### `cultural_transformation_designer`

Designs an organisation-wide culture change programme: gap analysis, transformation phases, leadership actions, change agent strategy, and KPI framework.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `current_culture_description` | str | yes | — | How culture is today |
| `desired_culture_description` | str | yes | — | Target state |
| `change_objectives` | list | no | `['improved_collaboration','increased_innovation','enhanced_customer_centricity']` | |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `transformation_vision` | str | |
| `gap_analysis` | list | Current vs. desired deltas |
| `transformation_phases` | list | `{phase_name, duration, key_initiatives, success_metrics, change_agents}` |
| `leadership_actions` | list | What leaders must do differently |
| `employee_engagement_strategies` | list | |
| `resistance_management` | list | How to handle pushback |
| `measurement_framework` | list | KPIs and measurement cadence |
| `timeline_months` | int | |
| `estimated_roi` | str | |
| `risks` | list | |

---

### `workflow_automator`

Produces a complete workflow specification with trigger conditions, step-by-step logic, decision branching, data mappings, error handling, and monitoring alerts.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `workflow_name` | str | yes | — | |
| `description` | str | yes | — | What the workflow should accomplish |
| `triggers` | list | yes | — | Events that start the workflow |
| `actions` | list | yes | — | Operations the workflow performs |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `workflow_id` | str | Slug identifier |
| `workflow_name` | str | |
| `trigger_conditions` | list | `{trigger_type, condition, data_inputs}` |
| `workflow_steps` | list | `{step_number, step_name, action_type, input_mapping, output_mapping, error_handling, retry_policy}` |
| `decision_nodes` | list | `{condition, true_branch, false_branch}` |
| `data_flow` | str | How data moves through the workflow |
| `integration_requirements` | list | External systems needed |
| `monitoring_alerts` | list | Conditions that trigger notifications |
| `estimated_time_saved_hours_per_month` | float | |
| `implementation_notes` | list | |

---

### `social_media_manager`

Analyses social trends across platforms for given keywords, delivers platform-by-platform content recommendations, trending hashtags, and a posting schedule.

**Dependencies:** `ai_engine`, `search_engine`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `brand_name` | str | yes | — | |
| `target_audience` | str | yes | — | |
| `platforms` | list | no | `['Twitter','LinkedIn','Instagram']` | |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `trend_summary` | str | |
| `platform_breakdown` | dict | Per platform: `{sentiment, top_topics, engagement_level, recommended_content_types}` |
| `trending_hashtags` | list | |
| `audience_insights` | str | |
| `content_recommendations` | list | |
| `posting_schedule` | str | |

---

## HR & People

---

### `human_resource_manager`

Creates a comprehensive onboarding plan and optionally persists the employee record to a PostgreSQL `employees` table.

**Dependencies:** `ai_engine`, `db_handler` (optional)

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `employee_name` | str | yes | — | |
| `job_title` | str | yes | — | |
| `department` | str | yes | — | |
| `start_date` | str | yes | — | ISO date |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `employee_id` | str | Generated slug |
| `employee_name` | str | |
| `job_title` | str | |
| `department` | str | |
| `start_date` | str | |
| `onboarding_schedule` | list | `{day, week, activities, responsible_party}` |
| `required_training` | list | `{course_name, duration_hours, deadline, mandatory}` |
| `systems_access_needed` | list | `{system, access_level, request_date}` |
| `equipment_checklist` | list | |
| `buddy_program_suggestions` | str | |
| `30_60_90_day_goals` | dict | `{day_30, day_60, day_90}` each a list of goals |
| `key_contacts` | list | `{name, role, contact_purpose}` |
| `compliance_requirements` | list | |
| `onboarding_completion_criteria` | list | |

---

### `talent_analytics_succession_forecaster`

Loads employee data from a PostgreSQL table, ranks succession candidates for a given role, and produces development recommendations.

**Dependencies:** `ai_engine`, `db_handler` (optional)

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `role_title` | str | yes | — | Role to plan succession for |
| `employee_data_table` | str | no | `'employees'` | PostgreSQL table name |
| `assessment_criteria` | list | no | `['performance_ratings','skill_scores','leadership_potential']` | |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `role` | str | |
| `top_candidates` | list | `{name/id, readiness_level, strengths, development_gaps, estimated_readiness_date, overall_score}` |
| `talent_pipeline_health` | str | |
| `critical_gaps` | list | Skills missing from the pipeline |
| `development_recommendations` | list | |
| `succession_risk_level` | str | `low` / `medium` / `high` / `critical` |

---

### `project_task_manager`

Creates a full project plan with WBS, task dependencies, risk register, and communication plan. Optionally persists to a PostgreSQL `projects` table. Other methods: `forecast_milestones` (deterministic pace forecast: progress vs linear expectation, status, probability band, projected date; spec `Name|start|due|pct_complete;…`).

**Dependencies:** `ai_engine`, `db_handler` (optional)

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `project_name` | str | yes | — | |
| `description` | str | yes | — | |
| `team_members` | list | yes | — | Names or `{name, role}` objects |
| `deadline` | str | yes | — | ISO date |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `project_id` | str | Generated slug |
| `project_name` | str | |
| `description` | str | |
| `team_members` | list | `{name, role, responsibilities}` |
| `milestones` | list | `{name, due_date, deliverables, owner}` |
| `tasks` | list | `{task_id, name, description, assignee, priority, estimated_hours, dependencies, status}` |
| `risks` | list | `{risk, probability, impact, mitigation}` |
| `communication_plan` | dict | `{meeting_cadence, reporting_format, escalation_path}` |
| `success_criteria` | list | |
| `estimated_total_hours` | int | |
| `project_health_indicators` | list | |

---

## Risk & Compliance

---

### `ethical_ai_governance_engine`

Evaluates an AI system description against ethical guidelines and produces a risk assessment with mitigation steps per guideline.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `ai_system_description` | str | yes | — | What the AI system does |
| `ethical_guidelines` | list | no | `['fairness','transparency','privacy','accountability']` | |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `overall_risk_level` | str | `low` / `medium` / `high` / `critical` |
| `guideline_assessments` | dict | Per guideline: `{risk_level, findings, mitigation_steps}` |
| `key_concerns` | list | |
| `recommended_safeguards` | list | |
| `compliance_status` | str | Summary compliance verdict |

---

### `cybersecurity_guardian`

Researches current threat intelligence and CVE data, then produces a vulnerability assessment for a described system.

**Dependencies:** `ai_engine`, `search_engine`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `system_description` | str | yes | — | Architecture, stack, exposure |
| `scan_type` | str | no | `'quick'` | `'quick'` / `'comprehensive'` |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `scan_summary` | str | |
| `risk_score` | float | 0–10 |
| `vulnerabilities` | list | `{cve_id, name, severity, description, affected_component, exploitation_likelihood, remediation, patch_available}` |
| `attack_surface_analysis` | list | Exposed entry points |
| `compliance_gaps` | list | `{standard, gap, remediation}` |
| `immediate_actions` | list | Fix within 24–48 hours |
| `security_hardening_recommendations` | list | |
| `monitoring_recommendations` | list | |
| `estimated_remediation_time_days` | int | |

---

### `legal_compliance_officer`

Reviews contract text against compliance standards (GDPR, CCPA, HIPAA, etc.), identifies gaps and problematic clauses, and recommends changes.

**Dependencies:** `ai_engine`, `search_engine`, `rag_engine` (optional)

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `contract_text` | str | yes | — | Full contract text (truncated to 3000 chars for LLM) |
| `compliance_standards` | list | no | `['GDPR','CCPA','HIPAA']` | |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `overall_compliance_score` | int | 0–100 |
| `standards_analysis` | dict | Per standard: `{compliant, score, gaps: [{clause, issue, severity, recommendation}]}` |
| `risk_areas` | list | `{area, risk_level, description}` |
| `missing_clauses` | list | `{clause_name, why_required, suggested_language}` |
| `problematic_clauses` | list | `{clause_excerpt, issue, recommendation}` |
| `recommended_changes` | list | |
| `legal_risk_rating` | str | `low` / `medium` / `high` / `critical` |
| `requires_legal_counsel` | bool | |
| `summary` | str | |

---

### `accessibility_compliance_verifier`

Evaluates a digital asset description against accessibility standards (WCAG, Section 508, ADA), produces a violation list ordered by severity, and generates a remediation roadmap.

**Dependencies:** `ai_engine`, `search_engine`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `digital_asset_description` | str | yes | — | What the asset is and how it works |
| `compliance_standards` | list | no | `['WCAG','Section508','ADA']` | |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `overall_compliance_score` | int | 0–100 |
| `standards_compliance` | dict | Per standard: `{score, status, violations: [{criterion, description, severity, remediation}]}` |
| `priority_violations` | list | Top 5 by severity |
| `quick_fixes` | list | Lowest effort, highest impact |
| `estimated_remediation_effort` | int | Days |
| `recommended_tools` | list | Axe, Lighthouse, NVDA, etc. |
| `compliance_roadmap` | list | Phased remediation plan |
| `legal_risk_level` | str | |

---

## Data & Development

---

### `customer_relationship_manager`

Creates an enriched CRM profile for a customer, generates relationship health scores and upsell opportunities, and optionally persists to a PostgreSQL `customers` table.

**Dependencies:** `ai_engine`, `db_handler` (optional)

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `customer_name` | str | yes | — | |
| `contact_details` | dict | yes | — | `{email, phone, address, …}` |
| `industry` | str | yes | — | |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `customer_id` | str | Generated slug |
| `customer_name` | str | |
| `industry` | str | |
| `contact_details` | dict | |
| `company_size_estimate` | str | |
| `decision_making_process` | str | |
| `key_pain_points` | list | |
| `buying_signals` | list | |
| `relationship_stage` | str | `prospect` / `active` / `at-risk` / `champion` |
| `recommended_next_actions` | list | |
| `communication_preferences` | str | |
| `account_health_score` | int | 0–100 |
| `upsell_opportunities` | list | |

---

### `data_integrator`

Designs a data integration plan for a given source — schema discovery, data quality assessment, transformation recommendations, and sync strategy. Does not make live connections.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default |
|---|---|---|---|
| `source_name` | str | yes | — | |
| `source_type` | str | yes | — | `'postgresql'`, `'mysql'`, `'rest_api'`, `'csv'`, `'s3'`, `'mongodb'` |
| `connection_parameters` | dict | yes | — | Credentials and endpoint info (passwords are stripped before processing) |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `connection_id` | str | Generated slug |
| `source_name` | str | |
| `source_type` | str | |
| `connection_status` | str | Simulated: `connected` / `failed` |
| `schema_discovery` | list | `{name, fields, record_count_estimate}` |
| `data_quality_assessment` | list | `{field, quality_score, issues}` |
| `recommended_transformations` | list | |
| `sync_strategy` | str | `full` / `incremental` / `streaming` |
| `estimated_data_volume_gb` | float | |
| `integration_pipeline_steps` | list | |
| `monitoring_metrics` | list | |
| `error_handling_strategy` | str | |

> **Security note:** `connection_parameters` values containing `password`, `secret`, `key`, or `token` are stripped before the dict is passed to the LLM.

---

### `code_writer`

Uses a ReAct agent loop (write → execute → observe → fix) to produce working code for any task. Also provides standalone explanation, review, and test-generation methods.

**Dependencies:** `ai_engine`

**Primary method — `write_and_run`:**

| Name | Type | Required | Default |
|---|---|---|---|
| `task_description` | str | yes | — | What the code should do |
| `language` | str | no | `'python'` | |
| `output_file` | str | no | `''` | Path to write the final code file |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `answer` | str | Final agent response |
| `code` | str | Extracted code block |
| `output` | str | Execution output |
| `iterations` | int | Agent loop iterations used |
| `tool_calls` | list | `{tool, args, result_preview}` per call |
| `status` | str | `success` / `max_iterations_reached` |
| `task` | str | Echo of `task_description` |

**Additional methods:**

| Method | Parameters | Description |
|---|---|---|
| `explain_code(code, detail_level='medium')` | | Returns `{summary, line_by_line, time_complexity, space_complexity, potential_bugs, improvement_suggestions, dependencies}` |
| `review_and_fix(code, error_message='')` | | Agent loop to diagnose and fix bugs. Returns agent result + `{original_code, fixed_code}` |
| `generate_tests(code, framework='pytest')` | | Agent loop to write and run a test suite. Returns agent result + `{test_code, framework}` |

**Example:**
```bash
curl -X POST http://localhost:5000/api/code_writer \
  -H "Content-Type: application/json" \
  -d '{"task_description": "Write a Python function that parses a CSV file and returns a list of dicts, with error handling", "language": "python"}'
```

---

## Dependency matrix

| Capability | ai_engine | search_engine | rag_engine | db_handler | template_manager |
|---|:---:|:---:|:---:|:---:|:---:|
| research_assistant | ✓ | ✓ | opt | opt | |
| deep_researcher | ✓ | ✓ | | | |
| niche_finder | ✓ | ✓ | | | |
| competitive_intelligence_operative | ✓ | ✓ | opt | | |
| market_sales_research | ✓ | ✓ | | | |
| ma_target_profiler | ✓ | ✓ | | | |
| psychographic_profile_generator_analyzer | ✓ | ✓ | | | |
| regulatory_change_manager | ✓ | ✓ | | | |
| brand_sentiment_orchestrator | ✓ | ✓ | | | |
| intellectual_property_strategist | ✓ | ✓ | opt | | |
| ai_report_writer | ✓ | | | | ✓ |
| proposal_compositor | ✓ | | | | ✓ |
| internal_communications_automator | ✓ | | | | ✓ |
| course_creator | ✓ | | | | |
| website_creator | ✓ | | | | |
| customer_support_chatbot_builder | ✓ | | | | |
| financial_forecasting_analyst | ✓ | | | opt | |
| financial_accountant | ✓ | | | opt | |
| process_optimization_analyst | ✓ | | | opt | |
| sustainability_impact_simulator | ✓ | | | | |
| negotiation_strategy_builder | ✓ | | | | |
| supply_chain_resilience_planner | ✓ | ✓ | | | |
| crisis_simulation_response_architect | ✓ | | | | |
| cultural_transformation_designer | ✓ | | | | |
| workflow_automator | ✓ | | | | |
| social_media_manager | ✓ | ✓ | | | |
| human_resource_manager | ✓ | | | opt | |
| talent_analytics_succession_forecaster | ✓ | | | opt | |
| project_task_manager | ✓ | | | opt | |
| ethical_ai_governance_engine | ✓ | | | | |
| cybersecurity_guardian | ✓ | ✓ | | | |
| legal_compliance_officer | ✓ | ✓ | opt | | |
| accessibility_compliance_verifier | ✓ | ✓ | | | |
| customer_relationship_manager | ✓ | | | opt | |
| data_integrator | ✓ | | | | |
| code_writer | ✓ | | | | |

`opt` = optional — capability degrades gracefully when this dep is unavailable (uses LLM knowledge instead of live data).

---

## Additional capabilities

Full entries for every remaining capability, in alphabetical order. Generated from
`CAPABILITY_REGISTRY` and each capability's implementation; the registry in
`thuon_platform/interfaces/web_app.py` remains the source of truth.

### `action_extract`

Action compiler: extract structured actions, decisions and commitments from free text (LLM when available, deterministic heuristics offline).

**Dependencies:** ai_engine

**Parameters (extract):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `text` | textarea | yes | `` | Transcript or notes text |
| `assignees` | str | no | `` | Known assignee names (comma-separated) |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `ai_agent`

In-flow AI agent node: bounded JSON-action loop calling allow-listed capability tools, returning result + memory scratchpad. Needs the ai_engine dep.

**Dependencies:** ai_engine

**Parameters (run):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `task` | str | yes | `` | Task for the agent |
| `tools` | str | no | `` | Comma-separated capability names the agent may call |
| `max_steps` | int | no | `5` | Max model/tool turns (1-20) |
| `memory` | str | no | `` | Scratchpad carried in from an earlier agent node |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `app_demo`

Autonomous full-app demo à la Sidekick: inventories the repo (capabilities,
skills, pages, connectors, pipelines, research topics), scores moat signals,
plans scenes (opening → capability highlights → connectors close), records each
scene driving the real UI with scripted actions, narrates with the best
available TTS engine (edge-tts/gTTS/pyttsx3/say/espeak, auto-detected or chosen
via `tts_engine`/`THUON_TTS_ENGINE`), stitches a captioned+narrated MP4, and
builds a guide artifact.

**Dependencies:** `ai_engine` (optional polish), playwright/chromium, ffmpeg, a TTS engine

**Parameters (execute):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `goal` | str | no | `''` | What the demo should prove |
| `base_url` | str | no | `'http://127.0.0.1:5111'` | Running app to record |
| `max_scenes` | int | no | `5` | 2-10 scenes |
| `tts_engine` | str | no | `''` | edge-tts\|gtts\|pyttsx3\|say\|espeak-ng\|espeak |

**Output schema:** `{status, file, scenes, narrated_scenes, moat, guide_artifact_id, backends}`; `explore`/`identify_moat`/`plan` available separately for dry runs.

### `arxiv_searcher`

Queries the arXiv Atom API for academic papers, optionally narrowing by category (`cat:cs.LG OR cat:stat.ML`) combined with an `all:` full-text term. Results are parsed from the Atom feed into structured paper records. `sort_by='citations'` maps to arXiv's `relevance` sort because arXiv exposes no citation count.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `query` | str | yes | — | Search terms to look up on arXiv |
| `max_results` | int | no | `10` | Maximum number of papers to return |
| `sort_by` | str | no | `'relevance'` | `'relevance'`, `'date'` (submittedDate), or `'citations'` (falls back to relevance) |
| `categories` | list | no | `[]` | arXiv category filters, e.g. `['cs.LG', 'stat.ML']` |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `status` | str | `success` / `error` |
| `query` | str | Echo of the query |
| `papers` | list | Paper dicts: `title`, `authors`, `abstract`, `url`, `pdf_url`, `published`, `categories` |
| `count` | int | Number of papers returned |
| `error` | str | Present only on failure (e.g. `requests` not installed) |

**Example:**
```bash
curl -X POST http://localhost:5000/api/arxiv_searcher \
  -H "Content-Type: application/json" \
  -d '{"query": "retrieval augmented generation", "max_results": 5, "categories": ["cs.CL"]}'
```


---

### `backup_operator`

Runs PostgreSQL backup operations over SSH against a host resolved from the fleet inventory: `pg_dump -Fc`, integrity verification with `pg_restore --list`, dump listing, rsync/disk usage checks, and a combined dump-and-verify. Mutating actions are gated behind `dry_run=False`; when a dump fails the AI engine is asked to diagnose the error.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `action` | str | yes | — | `dump_database` \| `verify_dump` \| `rsync_status` \| `list_dumps` \| `check_disk_space` \| `dump_and_verify` |
| `host` | str | no | `'db-main'` | Hostname, IP, or inventory key |
| `database` | str | no | `''` | Required for dump/verify actions |
| `dump_dir` | str | no | `'/var/backups/postgres'` | Dump directory on the remote host |
| `offsite_target` | str | no | `''` | rsync target (`user@host:path`) for offsite copy |
| `dry_run` | bool | no | `true` | Show planned commands without executing |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `action` | str | Action performed |
| `host` | str | Resolved hostname |
| `ip` | str | Resolved IP |
| `success` | bool | Whether the operation succeeded |
| `output` | str | Command output (status/verify actions) |
| `analysis` | str | AI diagnosis or confirmation |
| `dump_output` / `dump_success` | str / bool | Dump command output and result |
| `verify_output` / `verify_success` | str / bool | Verification output and result (`dump_and_verify`) |
| `planned_commands` | list | Dry-run command list |
| `dry_run` | bool | Echo of dry-run mode |
| `note` | str | Dry-run hint |
| `dump_dir` | str | Present for `list_dumps` |
| `error` | str | Present on invalid action/host |

**Example:**
```bash
curl -X POST http://localhost:5000/api/backup_operator \
  -H "Content-Type: application/json" \
  -d '{"action": "dump_and_verify", "host": "db-main", "database": "thuon", "dry_run": true}'
```


---

### `bid_calendar_builder`

Builds a forward-looking federal bid pipeline by paging USASpending.gov award records filtered on NAICS codes and keywords, keeping contracts whose period-of-performance end date falls within the lookahead window, and asking the AI engine to score each for recompete likelihood, value range, rationale, and action items. Results are grouped by month (`YYYY-MM`). When no live opportunities are found it returns a structurally identical sample calendar with an explanatory `api_note`.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `naics_codes` | list | yes | — | NAICS codes to search, e.g. `["541511","541512"]` |
| `keywords` | list | no | `[]` | Additional keywords to filter contracts |
| `months_ahead` | int | no | `12` | How many months forward to look |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `generated_date` | str | ISO date of generation |
| `naics_codes` | list | Echo of input NAICS codes |
| `months_ahead` | int | Echo of lookahead window |
| `opportunities` | list | Enriched contracts: `award_id`, `recipient_name`, `award_amount`, `description`, `naics_code`, `naics_description`, `awarding_agency`, `place_of_performance`, `estimated_recompete_date`, `recompete_likelihood`, `estimated_value_min/max`, `rationale`, `action_items` |
| `total_pipeline_value` | float | Mean of min/max estimated value summed across opportunities |
| `by_month` | dict | `YYYY-MM` → list of opportunities |
| `api_note` | str | Data-source note (live API or sample-data warning) |

**Example:**
```bash
curl -X POST http://localhost:5000/api/bid_calendar_builder \
  -H "Content-Type: application/json" \
  -d '{"naics_codes": ["541511", "541512"], "months_ahead": 12}'
```


---

### `blog_outliner`

Produces a structured, SEO-aware outline for a blog post: H2 sections with H3 subheadings, notes, and per-section word targets, plus an SEO title, meta description, estimated word count, suggested internal links, and a CTA. Uses `validated_llm_call` with `outline` as the required key and returns a safe empty skeleton (with the topic as SEO title) when parsing fails.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `topic` | str | yes | — | Blog post topic |
| `audience` | str | no | `''` | Target audience (defaults to business professionals) |
| `target_length` | int | no | `1200` | Target total word count |
| `seo_keyword` | str | no | `''` | Primary keyword (defaults to the topic) |
| `tone` | str | no | `'authoritative-friendly'` | Writing tone |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `outline` | list | Sections: `heading`, `subheadings`, `notes`, `word_target` |
| `meta_description` | str | 150–160 character meta description |
| `seo_title` | str | 50–60 character SEO title |
| `estimated_word_count` | int | Total estimated words |
| `internal_links_suggested` | list | Topics to link to internally |
| `cta_suggestion` | str | End-of-post call to action |

**Example:**
```bash
curl -X POST http://localhost:5000/api/blog_outliner \
  -H "Content-Type: application/json" \
  -d '{"topic": "zero trust for small businesses", "target_length": 1500, "seo_keyword": "zero trust"}'
```


---

### `blog_section_writer`

Writes a single blog section (given a heading, subheadings, notes, and a word target) or an entire post when `is_full_post=true` and an outline is supplied. Output is markdown returned as JSON; when the model emits no parseable JSON the raw text is returned with a computed word count.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `heading` | str | yes | — | Section heading to write |
| `subheadings` | list | no | `[]` | H3 subheadings to cover |
| `seo_keyword` | str | no | `''` | Primary keyword to weave in naturally |
| `tone` | str | no | `'authoritative-friendly'` | Writing tone |
| `word_target` | int | no | `300` | Target word count per section |
| `is_full_post` | bool | no | `false` | Write the whole post from `outline` |
| `outline` | list | no | `[]` | Full outline used when `is_full_post=true` |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `content` | str | Section or full post in markdown |
| `word_count` | int | Word count of the content |
| `sections_written` | list | Heading names written |

**Example:**
```bash
curl -X POST http://localhost:5000/api/blog_section_writer \
  -H "Content-Type: application/json" \
  -d '{"heading": "Why zero trust matters", "subheadings": ["Perimeter failure", "Least privilege"], "word_target": 400}'
```


---

### `blog_seo_optimizer`

Rewrites a complete blog post for search and readability: keyword placement, SEO title, meta description, keyword density estimate, list of improvements, slug, word count, and reading time. By default it saves the result with YAML frontmatter under `data/blog/<slug>.md` and best-effort opens it in neditor and copies it to Obsidian; `output_path` is added to the result only when saved.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `full_content` | str | yes | — | Complete blog post (truncated to 8000 chars in the prompt) |
| `target_keyword` | str | no | `''` | Primary keyword |
| `meta_description` | str | no | `''` | Existing meta description |
| `save_to_disk` | bool | no | `true` | Write to `data/blog/` |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `optimized_content` | str | Improved post in markdown |
| `seo_title` | str | 50–60 char SEO title |
| `meta_description` | str | 150–160 char description |
| `keyword_density` | float | Estimated density (e.g. `0.012`) |
| `improvements` | list | Changes made |
| `slug` | str | URL-friendly slug |
| `word_count` | int | Final word count |
| `reading_time_min` | int | Estimated reading time |
| `output_path` | str | Saved file path (only when saved) |

**Example:**
```bash
curl -X POST http://localhost:5000/api/blog_seo_optimizer \
  -H "Content-Type: application/json" \
  -d '{"full_content": "# Zero Trust\n\nZero trust assumes no implicit trust...", "target_keyword": "zero trust", "save_to_disk": false}'
```


---

### `blog_topic_researcher`

Generates SEO-informed blog topic ideas for a domain and audience. It first searches for trending context, then asks the LLM for `num_topics` ideas, each carrying an angle, target and secondary keywords, competition level, search intent, timeliness rationale, and an outline hint. Returns `{"topics": []}` when the model emits no parseable JSON.

**Dependencies:** `ai_engine`, `search_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `domain` | str | yes | — | Topic domain, e.g. `cybersecurity` |
| `audience` | str | no | `''` | Target audience |
| `num_topics` | int | no | `5` | Number of topic ideas |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `topics` | list | Each: `title`, `angle`, `target_keyword`, `secondary_keywords`, `competition_level`, `search_intent`, `why_now`, `outline_hint` |

**Example:**
```bash
curl -X POST http://localhost:5000/api/blog_topic_researcher \
  -H "Content-Type: application/json" \
  -d '{"domain": "federal contracting", "audience": "small business owners", "num_topics": 5}'
```


---

### `bookmark_import`

Import Chrome bookmarks and fetch the pages they point to into the KB (BM25 + vectors): resumable bulk import with folder filters, dead-link failures recorded, dry-run available.

**Dependencies:** none

**Parameters (import_bookmarks):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `file_path` | str | no | `` | Chrome Bookmarks JSON path (defaults to the Default profile) |
| `limit` | int | no | `0` | Max bookmarks to process (0 = all matched) |
| `folder` | str | no | `` | Only bookmarks whose folder path contains this substring |
| `fetch_content` | str | no | `true` | true = fetch page text; false = metadata only |
| `concurrency` | int | no | `4` | Parallel fetches (1-8) |
| `dry_run` | str | no | `false` | true = list matches without fetching or writing |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `browser_agent`

Drives a headless Chromium page via Playwright: navigates to a URL, executes an ordered list of actions (`click`, `fill`, `wait`, `scroll`, `press`), then extracts the final URL, page title, and up to 5000 characters of body text. Optionally captures a PNG screenshot returned as base64. Headless mode is read from `tools.browser.headless`.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `url` | str | yes | — | URL to navigate to |
| `actions` | list | no | `[]` | Ordered action dicts; each has `type` plus type-specific keys (`selector`, `value`, `ms`, `delta`, `key`) |
| `screenshot` | bool | no | `false` | Capture a PNG and return it as base64 |
| `timeout` | int | no | `30` | Page load timeout in seconds |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `status` | str | `success` / `error` |
| `url` | str | Final URL after navigation/actions |
| `title` | str | Page title |
| `text` | str | Body inner text (first 5000 chars) |
| `screenshot_base64` | str | Base64 PNG, or `null` when not requested |
| `actions_performed` | int | Number of actions executed |
| `error` | str | Present on failure (e.g. Playwright missing) |

**Example:**
```bash
curl -X POST http://localhost:5000/api/browser_agent \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com", "actions": [{"type": "scroll", "delta": 400}], "screenshot": true}'
```


---

### `browser_automation`

Browser RPA-lite node: drive Chromium through click/fill/press/scroll/wait actions on any URL; returns final URL, title, visible text and the input journal. Optional persistent named profiles (`profile=`, `list_profiles`) so logins survive between calls — takeover: run headed, log in yourself, hand back (Thuon never handles credentials).

**Dependencies:** none

**Parameters (act):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `url` | str | yes | `` | Target URL |
| `actions` | str | no | `` | JSON list of actions [{type,selector,text,ms,key}] |
| `headless` | str | no | `true` | true/false |
| `timeout_s` | int | no | `60` | Timeout seconds (5-600) |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `calculator`

Safely evaluates a mathematical or financial expression by parsing it to an AST and whitelisting only arithmetic operators, numeric constants, and known names. Builtins include `sqrt`, `log`, `exp`, trig, `pi`, `e`, `factorial`, and the financial helpers `npv`, `irr`, `compound`, and `pmt`. Optional `variables` are injected into the namespace. Attribute access, comprehensions, and unknown names are rejected before evaluation.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `expression` | str | yes | — | E.g. `"sqrt(16) + pi"` or `"npv(0.1, [100, 200, 300])"` |
| `variables` | dict | no | `{}` | Variable name → numeric value, e.g. `{"x": 3, "y": 7}` |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `status` | str | `success` / `error` |
| `expression` | str | Echo of the expression |
| `result` | any | Raw numeric (or string) result |
| `result_formatted` | str | Human-formatted result (6 significant digits for numbers) |
| `error` | str | Present on failure |

**Example:**
```bash
curl -X POST http://localhost:5000/api/calculator \
  -H "Content-Type: application/json" \
  -d '{"expression": "npv(0.1, [-1000, 400, 400, 400])"}'
```


---

### `calendar_tool`

Reads and writes iCalendar (`.ics`) files. `get_events` returns events between now and `days_ahead`, sorted by start, with title, start/end, description, location, and UID; `create_event` appends a VEVENT (generating a UID) to an existing or new `.ics` file. When `calendar_path` is empty it falls back to the `tools.calendar.ics_path` setting.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `days_ahead` | int | no | `7` | Days ahead from now to include events |
| `calendar_path` | str | no | `''` | Path to `.ics` file; falls back to config setting |

**Output schema (`get_events`):**

| Key | Type | Description |
|---|---|---|
| `status` | str | `success` / `error` |
| `events` | list | `title`, `start`, `end`, `description`, `location`, `uid` |
| `count` | int | Number of events |
| `days_ahead` | int | Echo of the window |
| `error` | str | Present on failure (missing package/path) |

`create_event(title, start, end, description='', location='', calendar_path='')` returns `status`, `uid`, `title`, `start`, `end`, `calendar_path`.

**Example:**
```bash
curl -X POST http://localhost:5000/api/calendar_tool \
  -H "Content-Type: application/json" \
  -d '{"days_ahead": 14, "calendar_path": "/tmp/work.ics"}'
```


---

### `capability_judge`

Blind A/B quality judge for capability outputs. It scores two outputs against five default criteria (relevance, completeness, clarity, actionability, accuracy), records both trials in the A/B test store, and checks whether accumulated wins justify promoting a variant. `run_trial` looks up the active experiment for a capability and delegates to `judge`; if there is no active experiment it returns an error dict.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `capability_name` | str | yes | — | Capability being A/B tested |
| `input_text` | str | yes | — | Input given to both variants |
| `output_a` | str | yes | — | Output from variant A |
| `output_b` | str | yes | — | Output from variant B |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `winner` | str | `a`, `b`, or `tie` |
| `score_a` / `score_b` | float | Mean score across criteria |
| `scores_a` / `scores_b` | dict | Per-criterion scores |
| `rationale` | str | Judge's explanation |
| `strengths_a` / `strengths_b` | list | Strengths per output |
| `promoted` | bool | True if a variant was promoted this call |
| `error` | str | `no active experiment` when none exists |
| `capability` | str | Capability name (error case only) |

**Example:**
```bash
curl -X POST http://localhost:5000/api/capability_judge \
  -H "Content-Type: application/json" \
  -d '{"capability_name": "blog_outliner", "input_text": "zero trust for SMBs", "output_a": "Outline A...", "output_b": "Outline B..."}'
```


---

### `chart_generator`

Renders a matplotlib chart (dark background) from structured data: line, bar, pie, scatter, or histogram. Supports multiple labelled datasets for line/bar, `points` or parallel `x`/`y` arrays for scatter, and configurable bins for histograms. The PNG is written to disk and returned both as a path and base64.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `chart_type` | str | yes | — | `line`, `bar`, `pie`, `scatter`, or `histogram` |
| `data` | dict | yes | — | line/bar: `{labels, datasets:[{label,data}]}`; pie: `{labels, values}`; scatter: `{points:[{x,y}]}` or `{x, y}`; histogram: `{values, bins}` |
| `title` | str | no | `''` | Chart title |
| `xlabel` | str | no | `''` | X-axis label |
| `ylabel` | str | no | `''` | Y-axis label |
| `output_path` | str | no | `''` | Output path; defaults to `/tmp/thuon_chart_{uuid}.png` |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `status` | str | `success` / `error` |
| `chart_type` | str | Echo of chart type |
| `title` | str | Echo of title |
| `image_path` | str | Path to the written PNG |
| `image_base64` | str | Base64-encoded PNG |
| `error` | str | Present on failure (bad type or missing matplotlib) |

**Example:**
```bash
curl -X POST http://localhost:5000/api/chart_generator \
  -H "Content-Type: application/json" \
  -d '{"chart_type": "line", "data": {"labels": ["Q1","Q2","Q3","Q4"], "datasets": [{"label": "Revenue", "data": [120, 180, 210, 260]}]}, "title": "Revenue by Quarter"}'
```


---

### `chat_trigger`

Chat trigger node: payload injected by the runner from workflow inputs; in production POST /api/chat-triggers/<pipeline> with {message} starts the flow.

**Dependencies:** none

**Parameters (receive):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `message` | str | no | `` | Seed message (usually overridden by the POST body) |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `code_node`

Python code node: runs trusted code in a subprocess (restricted builtins, timeout). Code reads `input` and sets `output`; returns output + captured stdout.

**Dependencies:** none

**Parameters (run):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `code` | textarea | yes | `` | Python code; set output = <value> |
| `input` | str | no | `` | JSON object passed as `input` |
| `timeout_s` | int | no | `30` | Timeout seconds (1-300) |
| `language` | str | no | `python` | python only |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `company_profile_generator`

Turns structured interview answers into the full company knowledge base: nine markdown files (`profile.md`, `capabilities.md`, `personnel.md`, `past_performance.md`, `pricing.md`, `win_themes.md`, `style_guide.md`, `bid_criteria.md`, `compliance_boilerplate.md`) written to the company profile directory. Each file has its own instruction set; failures are collected per file rather than aborting, and the profile is reloaded afterwards when available.

**Dependencies:** `ai_engine`, `company_profile`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `interview_answers` | dict | yes | — | Structured answers; keys become context labels, lists/dicts are expanded |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `files_written` | list | Filenames successfully written |
| `errors` | list | `"<filename>: <error>"` entries |
| `total` | int | Count of files written |
| `summary` | str | Human-readable outcome line |

**Example:**
```bash
curl -X POST http://localhost:5000/api/company_profile_generator \
  -H "Content-Type: application/json" \
  -d '{"interview_answers": {"company_name": "Acme Federal LLC", "services": ["DevSecOps", "data engineering"], "naics_codes": ["541512"]}}'
```


---

### `consulting_research_engine`

Runs an eight-stage McKinsey/BCG-style research pipeline: SCQA framing → MECE issue tree → evidence gathering per branch → competing-hypothesis testing → MECE validation → pyramid synthesis with self-consistency (N=3) → action-title generation → G-Eval quality gate. Output can be an executive summary, a full report, or both, and always includes a machine-readable trace of each stage.

**Dependencies:** `ai_engine`, `search_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `question` | str | yes | — | Central research or strategic question |
| `industry` | str | no | `''` | Industry context |
| `company_context` | str | no | `''` | Company background |
| `report_type` | str | no | `'strategy'` | One of `strategy`, `market`, `competitive`, `operational`, `technology`, `ma` (unknown values fall back to `strategy`) |
| `output_format` | str | no | `'both'` | `executive`, `full`, or `both` |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `question` | str | Echo of the question |
| `report_type` | str | Resolved report type |
| `quality_score` | float | G-Eval total score |
| `quality_detail` | dict | Per-dimension quality assessment |
| `trace` | dict | Stage artifacts: `scqa`, `issue_tree`, `evidence_gathered`, `hypotheses`, `mece`, `pyramid`, `action_titles`, `quality_score` (plus warnings) |
| `executive_summary` | str | 2-page summary (when requested) |
| `full_report` | str | Detailed report (when requested) |
| `report_md` | str | Combined markdown for export |
| `elapsed_seconds` | float | Pipeline runtime |
| `status` | str | `ok` |

**Example:**
```bash
curl -X POST http://localhost:5000/api/consulting_research_engine \
  -H "Content-Type: application/json" \
  -d '{"question": "Should we enter the mid-market SOC-as-a-service segment?", "industry": "managed security", "report_type": "strategy", "output_format": "executive"}'
```


---

### `corporate_strategy`

Corporate strategy analysis grounded in a named framework from the 110-framework strategy catalog extracted from the strategy-execution-platform registry. The framework's own principles and limitations are placed in the prompt so the analysis follows the method. Findings are normalised (importance clamped 1-5, sorted descending); unknown frameworks fall back to SWOT with a warning.

**Dependencies:** `ai_engine`, `search_engine` (optional)

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `company_context` | str | yes | — | Company situation, capabilities and position |
| `framework` | str | no | `'swot'` | Catalog framework id or short name (e.g. `porter`, `bcg`) |
| `industry` | str | no | `''` | Industry context |
| `competitors` | str | no | `''` | Known competitors |
| `horizon_years` | int | no | `3` | Planning horizon in years (1-10) |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `framework` | str | Resolved catalog framework id |
| `framework_name` | str | Human-readable framework name |
| `summary` | str | Executive summary of the analysis |
| `findings` | list | `{finding, evidence, implication, importance (1-5)}`, sorted by importance |
| `strategic_options` | list | `{option, rationale, risk}` |
| `recommendations` | list | Recommended actions |
| `limitations_to_watch` | list | Framework limitations to guard against |
| `horizon_years` | int | Clamped horizon actually used |
| `catalog_size` | int | Number of frameworks in the catalog |
| `status` | str | `success` or `degraded` (raw_response preserved on degraded) |

**Example:**
```bash
curl -X POST http://localhost:5000/api/corporate_strategy \
  -H "Content-Type: application/json" \
  -d '{"company_context": "Mid-size IT services firm, federal focus", "framework": "porter"}'
```

---

### `daily_brief`

Generates a structured daily or weekly digest from live sources: FX rates (KES base), weather, news, economic calendar, calendar events, todos, email summaries, and optional market signals. Section selection is controlled by `include_sections` (defaults to all available, adding `market_signals` only when a provider is configured). Always appends an LLM synthesis and a formatted plain-text rendering.

**Dependencies:** `ai_engine`, `search_engine`, `market_signal_provider`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `date_str` | date | no | today | `YYYY-MM-DD`; defaults to today |
| `include_sections` | list | no | `[]` | Subset of `fx`, `weather`, `news`, `economic_calendar`, `calendar`, `todos`, `emails`, `market_signals` |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `generated_at` | str | UTC ISO timestamp |
| `date` | str | Brief date |
| `display_date` | str | Human-readable date |
| `sections` | dict | Per-section payloads keyed by section name, plus `synthesis` |
| `formatted_text` | str | Rendered plain-text brief |
| `word_count` | int | Word count of the formatted text |
| `status` | str | `ok` |

**Example:**
```bash
curl -X POST http://localhost:5000/api/daily_brief \
  -H "Content-Type: application/json" \
  -d '{"include_sections": ["news", "calendar", "todos"]}'
```


---

### `data_table`

Flow-native data tables: named key->JSON tables in SQLite for lookups, dedupe markers and counters between runs.

**Dependencies:** none

**Parameters (put):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `table` | str | yes | `` | Table name (letters/digits/underscore) |
| `key` | str | yes | `` | Row key |
| `data` | str | no | `` | JSON value to store |
| `limit` | int | no | `100` | List limit (for list method) |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `decision_log`

Decision log with probability forecasts: log decisions with forecast %, resolve outcomes, read calibration (Brier score + buckets).

**Dependencies:** none

**Parameters (log):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `decision` | str | yes | `` | The decision / predicted outcome |
| `forecast_pct` | number | no | `50` | Forecast probability 0-100 |
| `rationale` | str | no | `` | Why this forecast |
| `context` | str | no | `` | Context notes |
| `decision_id` | str | no | `` | For resolve method |
| `outcome` | str | no | `` | For resolve: yes/no |
| `actual` | str | no | `` | What actually happened (resolve) |
| `status` | str | no | `open` | For list method: open/resolved/all |
| `limit` | int | no | `50` | List limit |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `deployment_runner`

Deploys to a remote host over SSH: `git pull --ff-only` in a repo, run a deploy script, and `systemctl reload-or-restart` services, stopping at the first failed step. Each step records its exit code, stdout, stderr, and success; the AI engine summarizes the outcome. Defaults to `dry_run=True`, which returns planned commands without touching the server.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `host` | str | yes | — | Hostname, IP, or inventory key |
| `repo_path` | str | no | `''` | Absolute git repo path on the remote |
| `deploy_script` | str | no | `''` | Absolute path to `deploy.sh` on the remote |
| `services_to_reload` | str | no | `''` | systemd units to reload (implementation accepts a list) |
| `branch` | str | no | `'main'` | Branch to pull |
| `dry_run` | bool | no | `true` | Return planned commands only |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `host` | str | Resolved hostname |
| `ip` | str | Resolved IP |
| `dry_run` | bool | Echo of mode |
| `planned_steps` | list | `{step, command}` list (dry run only) |
| `steps` | list | `{step, command, exit_code, stdout, stderr, success}` (real run) |
| `success` | bool | Overall result (`null` in dry run) |
| `analysis` | str | One-sentence AI summary (real run) |
| `error` | str | Present when no host matches or no steps specified |

**Example:**
```bash
curl -X POST http://localhost:5000/api/deployment_runner \
  -H "Content-Type: application/json" \
  -d '{"host": "web-1", "repo_path": "/srv/thuon", "services_to_reload": ["thuon-web"], "dry_run": true}'
```


---

### `desktop_automation`

Desktop RPA node via cua-driver: optionally launch an app (name or bundle id), then execute raw cua tool calls [{tool,args}] in order (get_window_state/click/type_text/hotkey...).

**Dependencies:** none

**Parameters (act):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `app` | str | no | `` | App name or bundle id to launch first |
| `actions` | str | no | `` | JSON list of {tool,args} cua-driver calls |
| `timeout_s` | int | no | `120` | Per-call timeout seconds (5-600) |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `directory_import`

Import a whole directory tree (Obsidian vault, iCloud Notes export, document folders) into the KB: extracts md/txt/docx/pdf/xlsx/pptx/epub/audio text (epub via OPF spine order), stores normalized markdown under company/imports/<label>/, BM25 + vector indexed. Resumable, dry-run countable.

**Dependencies:** none

**Parameters (import_directory):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `path` | str | yes | `` | Directory to import |
| `include` | str | no | `` | Comma-separated suffixes (default md,txt,docx,pdf,xlsx,pptx,epub,...) |
| `label` | str | no | `import` | Subdirectory label under company/imports/ |
| `limit` | int | no | `0` | Max files to process (0 = all matched) |
| `dry_run` | str | no | `false` | true = count files/words/chunks without writing |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `discord_bot`

Discord bot messaging: post text to a channel via the bot API (THUON_DISCORD_BOT_TOKEN).

**Dependencies:** none

**Parameters (send):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `channel_id` | str | yes | `` | Discord channel id |
| `message` | str | yes | `` | Message text (max 2000 chars) |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `document_generator`

Generates a real document file (DOCX, PDF, PPTX, or XLSX) from a topic and document type. The LLM writes structured content, a title is extracted from the first heading, and the file is produced through the document engine. PPTX slides can be extracted from `##` headings or supplied explicitly; XLSX can bypass the LLM entirely with explicit `rows`.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `topic` | str | yes | — | Subject matter or title |
| `format` | str | no | `'docx'` | `docx`, `pdf`, `pptx`, or `xlsx` |
| `doc_type` | str | no | `'report'` | `report`, `proposal`, `memo`, `presentation`, `spreadsheet` |
| `context` | str | no | `''` | Extra context for the LLM prompt |
| `output_path` | str | no | `''` | Override output path; defaults to `/tmp/thuon_docs/<topic>.<ext>` |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `output_path` | str | Path to the generated file |
| `format` | str | File format |
| `doc_type` | str | Document type (omitted in the XLSX rows shortcut) |
| `title` | str | Extracted title (omitted in the XLSX rows shortcut) |
| `word_count` | int | Word count of the LLM content (omitted in the XLSX rows shortcut) |
| `topic` | str | Echo of the topic |
| `status` | str | `ok` |

**Example:**
```bash
curl -X POST http://localhost:5000/api/document_generator \
  -H "Content-Type: application/json" \
  -d '{"topic": "Q3 security posture review", "format": "docx", "doc_type": "report"}'
```

---

### `email_reader`

Reads messages from an IMAP mailbox over SSL and returns the latest N matching messages with decoded headers and a best-effort body: `text/plain` is preferred, and `text/html` is stripped of tags as a fallback. Attachment parts are not returned, only flagged via `has_attachments`. Connection details (`tools.email.imap_host`, `imap_port`, `username`, `password`) come from the settings manager, so nothing is passed in the request beyond the mailbox query.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `folder` | str | no | `'INBOX'` | IMAP folder to read from |
| `max_messages` | int | no | `20` | Maximum number of messages to fetch (latest N matching the filter) |
| `search_filter` | str | no | `'UNSEEN'` | IMAP search filter (e.g. UNSEEN, ALL, FROM "user@example.com") |
| `mark_read` | bool | no | `False` | Mark fetched messages as read (`\Seen` flag) |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `status` | str | `success` or `error` |
| `folder` | str | Folder that was read |
| `messages` | list | Per message: `uid`, `from`, `to`, `subject`, `date`, `body`, `has_attachments` |
| `count` | int | Number of messages returned |
| `error` | str | Present only on failure (unconfigured email, search failure, exception) |

**Example:**
```bash
curl -X POST http://localhost:5000/api/email_reader \
  -H "Content-Type: application/json" \
  -d '{}'
```


---

### `email_sender`

Sends a plain-text email (optionally with an HTML alternative, CC, and file attachments) over SMTP with STARTTLS. Attachments are read from local paths and base64-encoded as `application/octet-stream` parts. SMTP host, port, credentials, and from-address are pulled from `tools.email.*` settings. Also schedules sends: `schedule_send(to, subject, body, send_at, ...)` queues an immutable payload in the email outbox (declared irreversible, like sending itself), flushed every 5 minutes by the `email_outbox_flush` builtin job with up to 3 attempts; `list_scheduled` and `cancel_scheduled` inspect and cancel queued mail before it fires.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `to` | str | yes | — | Recipient email address |
| `subject` | str | yes | — | Email subject line |
| `body` | str | yes | — | Plain text email body |
| `attachments` | list | no | `[]` | List of file paths to attach |
| `cc` | str | no | `''` | CC recipient email address |
| `html_body` | str | no | `''` | Optional HTML version of the email body |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `status` | str | `success` or `error` |
| `to` | str | Recipient address |
| `subject` | str | Subject line sent |
| `from` | str | Sender address (from settings or username) |
| `attachment_count` | int | Number of attachments sent |
| `sent` | bool | `true` once SMTP accepted the message |
| `error` | str | Present only on failure |

**Example:**
```bash
curl -X POST http://localhost:5000/api/email_sender \
  -H "Content-Type: application/json" \
  -d '{"to": "ops@example.com", "subject": "Weekly status", "body": "All systems nominal."}'
```


---

### `excel_reader`

Reads `.xlsx` and `.csv` files into headers plus row dictionaries per sheet. For CSV the file is parsed with `csv.DictReader` (BOM-tolerant); for XLSX it uses `openpyxl` in read-only/data-only mode, treating the first row as headers. `sheet_name` filters to one sheet (XLSX only; empty reads all), and `max_rows` caps rows per sheet with a `truncated` flag.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `file_path` | str | yes | — | Absolute or relative path to the .xlsx or .csv file. |
| `sheet_name` | str | no | `''` | Sheet name to read (xlsx only). Empty string reads all sheets. |
| `max_rows` | int | no | `500` | Maximum rows to return per sheet. |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `status` | str | `success` or `error` |
| `file_path` | str | Path that was read |
| `sheets` | list | Per sheet: `name`, `headers`, `rows`, `row_count`, `col_count` |
| `sheet_count` | int | Number of sheets returned |
| `truncated` | bool | Whether any sheet hit `max_rows` |
| `error` | str | Present only on failure |

**Example:**
```bash
curl -X POST http://localhost:5000/api/excel_reader \
  -H "Content-Type: application/json" \
  -d '{"file_path": "/data/q3_pipeline.xlsx"}'
```


---

### `extract_to_table`

General text -> structured rows -> spreadsheet extraction: M-Pesa SMS parser, key/value and CSV/TSV parsers, LLM extraction when an engine is available; writes CSV/XLSX under data/exports/. Compose after imessage.query or clip/import ingestion.

**Dependencies:** none

**Parameters (extract):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `text` | str | yes | `` | Free text, M-Pesa messages (one per line), key/value blocks, or CSV/TSV |
| `kind` | str | no | `generic` | generic / mpesa / receipt |
| `schema` | str | no | `` | Optional comma-separated output columns for LLM extraction |
| `output` | str | no | `xlsx` | xlsx / csv / both / none (rows only) |
| `filename` | str | no | `extract` | Spreadsheet basename (timestamp appended) |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `file_writer`

Writes text files with stdlib `pathlib`, creating parent directories by default and supporting overwrite (`w`) or append (`a`) modes. The class also implements `read_file`, `list_files`, and `delete_file`, but the registered entry point is `write`.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `file_path` | str | yes | — | Destination file path to write. |
| `content` | str | yes | — | Text content to write to the file. |
| `mode` | str | no | `'w'` | File open mode: `'w'` (overwrite) or `'a'` (append). |
| `create_dirs` | bool | no | `True` | Create parent directories if they do not exist. |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `status` | str | `success` or `error` |
| `path` | str | Resolved absolute path written |
| `size_bytes` | int | File size after writing |
| `mode` | str | Mode used |
| `error` | str | Present only on failure |

**Example:**
```bash
curl -X POST http://localhost:5000/api/file_writer \
  -H "Content-Type: application/json" \
  -d '{"file_path": "/tmp/thuon/notes.md", "content": "# Notes\nfirst draft"}'
```


---

### `finance_intelligence`

Deterministic personal-finance intelligence over user-supplied JSON: budget burn/runway/anomalies (default), portfolio weights, net worth. Informational only, never advice.

**Dependencies:** none

**Parameters (budget):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `transactions` | str | yes | `` | JSON list of {date, amount, category, merchant} |
| `balance` | str | no | `` | Optional current balance for runway calculation |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `firewall_manager`

Manages UFW rules on fleet hosts over SSH. Read-only actions (`status`, `list_rules`, `audit`) execute immediately; mutating actions (`allow`, `deny`, `delete`, `enable`, `disable`) default to `dry_run=True`, returning only the planned command and target hosts. It refuses to deny SSH ports 22/2222, rejects `reset` as too destructive, and for `audit` feeds firewall/open-port output to the LLM for an exposure analysis.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `action` | str | yes | — | status\|list_rules\|audit\|allow\|deny\|delete\|enable\|disable |
| `host` | str | no | `''` | Target server(s); empty resolves the whole fleet |
| `port` | str | no | `''` | Port, range (`8000:8010`), or rule spec |
| `proto` | str | no | `'tcp'` | tcp or udp |
| `from_ip` | str | no | `'any'` | Source IP/CIDR for allow |
| `comment` | str | no | `''` | UFW rule comment |
| `dry_run` | bool | no | `True` | Show command only for mutating actions |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `action` | str | Action performed |
| `dry_run` | bool | Whether anything was executed |
| `planned_command` | str | Command that would run (dry-run only) |
| `target_hosts` | list | Hostnames targeted (dry-run only) |
| `results` | list | Per-host command results (executed only) |
| `success_count` | int | Hosts where the command succeeded |
| `analysis` | str | LLM exposure analysis for `audit` |
| `error` | str | Present when the action/host is invalid or refused |

**Example:**
```bash
curl -X POST http://localhost:5000/api/firewall_manager \
  -H "Content-Type: application/json" \
  -d '{"action": "audit", "host": "ml"}'
```


---

### `fleet_health_monitor`

Polls fleet servers in parallel over SSH with a single Python one-liner that reports hostname, uptime, load averages, CPU count, RAM, and root-disk usage. Snapshots are flagged for RAM/disk thresholds and load above 2× CPU count, then an optional LLM summary highlights what needs attention. Unreachable hosts are collected separately with their error.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `hosts` | str | no | `'all'` | all \| hostname \| role:X \| tag:X |
| `ram_warn` | int | no | `70` | RAM % alert threshold |
| `disk_warn` | int | no | `70` | Disk % alert threshold |
| `include_ai_summary` | bool | no | `True` | Ask the LLM to summarise anomalies |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `servers` | list | Per-host `HealthSnapshot` (hostname, ip, reachable, uptime_days, load_1m/5m/15m, cpu_count, ram_used/total_gb, ram_pct, disk_used/total_gb, disk_pct, alert_ram/disk/load, error) |
| `alerts` | list | Hosts over threshold: `hostname`, `ip`, `ram_pct`, `disk_pct`, `load_1m`, `flags` |
| `unreachable` | list | `hostname`, `ip`, `error` per unreachable host |
| `reachable_count` | int | Hosts that responded |
| `unreachable_count` | int | Hosts that did not |
| `summary` | str | LLM narrative (empty if disabled or failed) |
| `error` | str | Present when no servers matched |

**Example:**
```bash
curl -X POST http://localhost:5000/api/fleet_health_monitor \
  -H "Content-Type: application/json" \
  -d '{"hosts": "all"}'
```


---

### `form_trigger`

Form trigger node: payload injected by the runner from workflow inputs; a generated form at /api/forms/<pipeline> collects {input.*} fields and submits them.

**Dependencies:** none

**Parameters (receive):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `form_id` | str | no | `` | Optional form identifier label |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `fx_rates_tool`

Fetches live FX rates from the ECB daily XML feed (free, no key) and falls back to exchangerate-api on failure. Because the ECB feed is EUR-denominated, any requested base currency is derived by dividing each rate by the base's EUR rate. Optional currency filtering and an `include_metals` note are supported.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `base` | str | no | `'USD'` | Base currency code (e.g. USD, EUR, GBP). Cross-rates are computed from the EUR-denominated ECB feed. |
| `currencies` | list | no | `[]` | Optional list of currency codes to return. Empty list returns all available currencies. |
| `include_metals` | bool | no | `False` | If True, adds a note that ECB does not provide metals and points to an alternative source. |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `status` | str | `success` or `error` |
| `base` | str | Uppercase base currency |
| `rates` | dict | Currency code → rate against the base |
| `timestamp` | str | ECB feed date or fallback API date |
| `source` | str | `ECB` or `exchangerate-api` |
| `count` | int | Number of rates returned |
| `metals_note` | str | Present only when `include_metals` is true |
| `error` | str | Present on failure |

**Example:**
```bash
curl -X POST http://localhost:5000/api/fx_rates_tool \
  -H "Content-Type: application/json" \
  -d '{"base": "USD", "currencies": ["EUR", "GBP", "JPY"]}'
```


---

### `google_chat`

Google Chat messaging via incoming webhooks: post text to a space (THUON_GOOGLE_CHAT_WEBHOOK_URL), optionally threaded via thread_key.

**Dependencies:** none

**Parameters (send):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `message` | str | yes | `` | Message text |
| `thread_key` | str | no | `` | Optional thread key to post into an existing thread |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `google_workspace`

Two-way Google Workspace connector (Gmail + Google Calendar) over env OAuth
(`THUON_GOOGLE_CLIENT_ID/SECRET/REFRESH_TOKEN`). Gmail: list (query, max_results,
spam/trash flag), get, send, modify labels, trash. Calendar: list calendars/events,
create/update/delete with ISO datetimes. Quota failures surface as structured
errors with `Retry-After` instead of raised exceptions.

**Dependencies:** none (requests)

**Parameters (gmail_list):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `query` | str | no | `''` | Gmail search syntax |
| `max_results` | int | no | `20` | 1-100, clamped |

**Output schema:** `{status, message_ids, result_count}` for list; message/event payloads pass through on success; `{status: error, error, retry_after?}` on failure.

### `http_request`

Generic HTTP node (n8n-style): any method against any URL with headers/body, returns status_code, headers, body and parsed JSON.

**Dependencies:** none

**Parameters (request):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `method` | str | no | `GET` | GET/POST/PUT/PATCH/DELETE/HEAD |
| `url` | str | yes | `` | Target URL |
| `headers` | str | no | `{}` | JSON object of headers |
| `body` | str | no | `` | Request body (sent as-is) |
| `timeout_s` | int | no | `30` | Timeout seconds (1-300) |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `human_approval`

Human-in-the-loop approval node: pauses the flow until a person approves/rejects at /api/approvals (timeout_s=0 waits indefinitely; on_timeout decides after a timeout).

**Dependencies:** none

**Parameters (request):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `message` | str | no | `` | Shown to the approver |
| `timeout_s` | int | no | `0` | Seconds to wait (0 = indefinitely, max 7 days) |
| `on_timeout` | str | no | `reject` | reject/approve |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `hybrid_search`

Hybrid KB search: fuses the BM25 knowledge index with vector search via reciprocal rank fusion.

**Dependencies:** none

**Parameters (search):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `query` | str | yes | `` | Search query |
| `top_k` | int | no | `10` | Results (1-50) |
| `collection` | str | no | `default` | Vector collection name |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `image_index`

Index images/drawings: OCR + metadata sidecars into the KB (text-searchable) and CLIP visual embeddings for semantic image search (text->image and image->image).

**Dependencies:** none

**Parameters (index_image):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `file_path` | str | yes | `` | Image file to index (png/jpg/gif/webp/bmp/tif/svg) |
| `label` | str | no | `images` | Import label under company/imports/<label>/images/ |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `imessage`

iMessage on macOS only: send via the Messages app and read recent messages from the local chat.db (read-only, Full Disk Access). Structured unsupported error on other platforms.

**Dependencies:** none

**Parameters (send):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `to` | str | yes | `` | Recipient handle (phone number or email) |
| `message` | str | yes | `` | Message text |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `incident_analyst`

Gathers a broad diagnostic bundle from a host over SSH (load, memory, disk, top CPU/memory processes, failed units, recent journal errors, network summary, dmesg errors, OOM events, disk I/O) plus optional extra journal/log tails, then asks the LLM for a root-cause analysis. The LLM response is validated against required keys; if parsing fails, a conservative fallback marks severity `unknown` and escalates. Uses the frontier model tier.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `host` | str | yes | — | Hostname or IP of the affected server |
| `symptom` | str | no | `''` | Free-text description of the problem |
| `affected_service` | str | no | `''` | systemd unit to pull extra journal entries for |
| `gather_extra_logs` | str | no | `''` | Extra log sources; implementation iterates `file:/path` entries |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `host` | str | Resolved hostname |
| `ip` | str | Host IP |
| `symptom` | str | Echo of input |
| `affected_service` | str | Echo of input |
| `gathered_data` | dict | Collected diagnostic sections keyed by name |
| `root_cause` | str | Likely root cause, 1–2 sentences |
| `severity` | str | `critical` / `high` / `medium` / `low` (or `unknown` on parse failure) |
| `remediation_steps` | list | Ordered action items |
| `monitoring_recommendations` | list | What to watch after the fix |
| `escalate` | bool | Whether human escalation is needed |
| `error` | str | Present when no server matched |

**Example:**
```bash
curl -X POST http://localhost:5000/api/incident_analyst \
  -H "Content-Type: application/json" \
  -d '{"host": "ml", "symptom": "API latency spiked after deploy", "affected_service": "thuon-api"}'
```


---

### `kb_query`

Query the knowledge base properly: BM25+vector hybrid (or single-leg) search with source-substring filters, relevance/source/newest/oldest ordering, pagination; document listing and KB stats.

**Dependencies:** none

**Parameters (search):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `query` | str | yes | `` | Search query |
| `source` | str | no | `` | Only chunks whose source path contains this substring (e.g. bookmarks/, imports/icloud-notes) |
| `order` | str | no | `relevance` | relevance / source / newest / oldest |
| `mode` | str | no | `hybrid` | hybrid / bm25 / vector |
| `limit` | int | no | `20` | Results per page (1-200) |
| `offset` | int | no | `0` | Pagination offset |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `knowledge_reviewer`

Reviews a proposed contribution against the existing company knowledge-base file, checking for factual contradictions, internal inconsistencies, quality problems, and duplication. The LLM returns JSON with an approval flag, a 0–100 consistency score, typed issues, suggestions, and a summary; the result is normalised (invalid issue types/severities coerced, score clamped) and any high-severity issue forces `approved=false`. The class also queues contributions (`submit_contribution`, `list_pending`) and applies approved ones with a `.bak` backup, but the registered entry point is `review_contribution`.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `file_name` | str | yes | — | Target company KB file (e.g. capabilities.md); `.md` is appended if missing |
| `proposed_content` | str | yes | — | New or updated content to review |
| `contributor` | str | no | `'unknown'` | Who is submitting this |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `approved` | bool | Whether the contribution passes review |
| `consistency_score` | int | 0–100 alignment with the existing KB |
| `issues` | list | `type` (contradiction/inconsistency/quality/duplication), `description`, `severity` |
| `suggestions` | list | Actionable improvements |
| `review_summary` | str | Plain-English review decision |
| `reviewer_notes` | str | Internal notes for the KB curator |

**Example:**
```bash
curl -X POST http://localhost:5000/api/knowledge_reviewer \
  -H "Content-Type: application/json" \
  -d '{"file_name": "capabilities.md", "proposed_content": "## deployment_runner\nRuns approved deployment plans.", "contributor": "ops-team"}'
```


---

### `linux_admin_assistant`

Natural-language sysadmin assistant. When no host is given it asks the LLM to route the question to hosts and propose safe read-only diagnostic commands, then (only with `execute_safe=True`) runs the fleet summary plus up to three LLM-suggested commands, filtered against a mutating-command blocklist. It returns an analysis with recommended commands, safety notes, and confidence; it never executes suggested mutating commands. Uses the frontier model tier.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `question` | str | yes | — | Plain English sysadmin question or instruction |
| `host` | str | no | `''` | Target host(s); empty auto-detects from the question |
| `execute_safe` | bool | no | `False` | If True, runs read-only diagnostic commands |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `question` | str | Echo of input |
| `hosts_queried` | list | Hostnames selected (capped at 10) |
| `gathered_data` | dict | Collected command output, keyed by source/command |
| `execute_safe` | bool | Echo of input |
| `analysis` | str | Answer citing specific data points |
| `recommended_commands` | list | Exact shell commands for the operator |
| `safety_notes` | list | Warnings about destructive commands |
| `confidence` | str | `high` / `medium` / `low` |

**Example:**
```bash
curl -X POST http://localhost:5000/api/linux_admin_assistant \
  -H "Content-Type: application/json" \
  -d '{"question": "Which hosts have failed systemd units right now?", "execute_safe": true}'
```


---

### `log_analyzer`

Tails a log on a remote host over SSH and asks the LLM a question about it. `source` accepts `journald:<unit>`, `file:/path`, or a bare unit name; lines are capped at 200 and output at 40 KB, with an optional server-side `grep -i` pattern. Error-like lines are extracted locally, and the analysis is skipped for missing files or empty logs.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `host` | str | yes | — | Hostname or IP |
| `source` | str | no | `'journald:caddy'` | journald:<unit> or file:/path |
| `lines` | int | no | `100` | Number of log lines (max 200) |
| `pattern` | str | no | `''` | Optional grep filter applied remotely |
| `question` | str | no | `'Are there any errors or anomalies?'` | What to ask the LLM |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `host` | str | Resolved hostname |
| `ip` | str | Host IP |
| `source` | str | Source that was tailed |
| `raw_log` | str | Captured log text |
| `error_lines` | list | Up to 20 lines matching error keywords |
| `analysis` | str | LLM answer (empty if no log or LLM failed) |
| `reachable` | bool | Whether the host responded |
| `error` | str | Present when no server matched |

**Example:**
```bash
curl -X POST http://localhost:5000/api/log_analyzer \
  -H "Content-Type: application/json" \
  -d '{"host": "ml", "source": "journald:thuon-api", "lines": 200, "question": "Why are requests timing out?"}'
```


---

### `lead_discovery`

Prospect lead discovery implementing all 55 TTPs of Lipa's opc-lead-gen4 plan (`capabilities/_lead_ttps.py`): 19 Thompson-allocated discovery families (TTP-01..19, 34) with per-family decay (TTP-23/53); qualification via independence keys + copula discount + loss weighting (TTP-21/22/48), Bayesian posterior odds inside the prior-free ordinal fallback (TTP-24/25), winnability W(c) (TTP-26), the Tier-3 push/winnability gate (TTP-20), the two-independent-signal urgency cap (TTP-28) and the conformal gate (TTP-54); elicitation surfaces for screening menu, referral verification/rewards and peer prediction (TTP-29..33, 49..51, 55); learning via feedback capture, source kill/throttle, LR recalibration (TTP-37..40); governance — data-class tagging, no-automated-contact refusal, role-mailbox-only, rate-limit/robots helpers, k-anonymity floor, consent attestation, synthetic-signal quarantine (TTP-41..47); cognitive batching (TTP-52); reproducibility audit (TTP-27). Every signal requires a verbatim quote; previously dismissed organisations are excluded via the CRM store.

**Dependencies:** `ai_engine`, `search_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `offer_description` | str | yes | — | What we sell and to whom |
| `target_segments` | list | yes | — | Target customer segments |
| `locations` | list | no | `['Kenya']` | Geographies to search |
| `max_candidates` | int | no | `10` | Max ranked candidates (1-25) |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `candidates` | list | `{id, organisation, signals [{signal, force, family, evidence_quote, source_url, lineage_bucket, job_bucket, data_class, quarantined?}], score, posterior_odds, winnability, tier, has_push_signal, quarantined_signal_count}`, ranked by score |
| `candidate_count` | int | Number of candidates returned |
| `tier_3_count` | int | Candidates passing the push gate at Tier 3 |
| `batches` | list | TTP-52 cognitive batches (Tier 3 first, clustered by push family) |
| `discovery_allocation` | dict | TTP-34 Thompson allocation across discovery groups |
| `ttp_count` | int | Registered TTP mechanisms (55) |
| `ranking_mode` | str | `bayesian` (≥10 accepts + ≥10 dismissals) or `ordinal` fallback |
| `summary` | str | Discovery summary |
| `status` | str | `success` or `degraded` (raw_response preserved on degraded) |

**Example:**
```bash
curl -X POST http://localhost:5000/api/lead_discovery \
  -H "Content-Type: application/json" \
  -d '{"offer_description": "SME invoicing software", "target_segments": ["clinics"], "locations": ["Kenya"]}'
```

---

### `long_form_document_engine`

Generates 50,000–200,000-word documents through a multi-stage pipeline: hierarchical outline planning, pre-assigned LaTeX-style section/exhibit numbering, serial section generation with rolling context and entity-state consistency, cross-reference token resolution, table-of-contents assembly, and optional PDF/DOCX rendering. Supports Mermaid diagrams, GFM tables, and self-consistency sampling for key sections. `target_pages` is converted to a word target at ~250 words per page.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `topic` | text | yes | — | Document topic |
| `document_type` | select | no | `'report'` | One of `report`, `whitepaper`, `proposal`, `strategy` |
| `target_audience` | text | no | `''` | Intended reader |
| `context` | textarea | no | `''` | Background material |
| `target_pages` | number | no | `50` | Page target (drives word target) |
| `sections_hint` | text | no | `''` | Preferred sections to include |
| `render_pdf` | checkbox | no | `False` | Render a PDF via Pandoc |
| `render_docx` | checkbox | no | `False` | Render a DOCX |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `title` | str | Planned document title |
| `markdown` | str | Full assembled Markdown document |
| `toc` | str | Generated table of contents |
| `index` | str | Back-matter index |
| `word_count` | int | Total generated words |
| `section_count` | int | Sections generated |
| `exhibit_count` | int | Exhibits generated |
| `issues` | list | Up to 20 consistency/reference issues |
| `elapsed_seconds` | float | Wall-clock duration |
| `output_path` | str | Saved Markdown path (null if not saved) |
| `pdf_path` | str | Rendered PDF path |
| `docx_path` | str | Rendered DOCX path |
| `status` | str | `ok`, or `error` with `error`/`topic` when planning yielded no sections |

**Example:**
```bash
curl -X POST http://localhost:5000/api/long_form_document_engine \
  -H "Content-Type: application/json" \
  -d '{"topic": "State of edge AI in industrial inspection", "document_type": "whitepaper", "target_pages": 60}'
```


---

### `loop_items`

Loop split node: slice a list into batches (items accepts a list or JSON/Python-literal string, e.g. {steps.source.items}). For per-item repetition use the step for_each field.

**Dependencies:** none

**Parameters (batch):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `items` | str | no | `` | List, or JSON/Python-literal string of a list |
| `batch_size` | int | no | `1` | Items per batch (1-1000) |
| `from_index` | int | no | `0` | Start index for paging batches |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `market_entry`

Market-entry assessment grounded in a named framework from the strategy catalog (Ansoff, CAGE distance, Blue Ocean, coopetition, diversification typology). Entry modes are scored, ranked by attractiveness then risk, and the recommendation is derived from the best-scoring mode — never trusted from the model.

**Dependencies:** `ai_engine`, `search_engine` (optional)

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `target_market` | str | no | — | Market, geography or segment to enter |
| `company_context` | str | yes | — | Company capabilities and current position |
| `framework` | str | no | `'ansoff'` | Catalog framework id or short name |
| `current_markets` | str | no | `''` | Markets already served |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `framework` | str | Resolved catalog framework id |
| `target_market` | str | Echo of the target market |
| `summary` | str | Entry assessment summary |
| `entry_options` | list | `{mode, attractiveness (1-5), risk (1-5), requirements, rationale}`, ranked |
| `recommended_entry` | str | Top-ranked entry mode |
| `barriers` | list | Barriers to entry |
| `phased_plan` | list | `{phase, actions, timeframe}` |
| `kill_criteria` | list | Conditions to abandon entry |
| `status` | str | `success` or `degraded` |

**Example:**
```bash
curl -X POST http://localhost:5000/api/market_entry \
  -H "Content-Type: application/json" \
  -d '{"target_market": "Kenya", "company_context": "SME lending software vendor", "framework": "cage-distance"}'
```

---

### `meeting_notes_extractor`

Extracts structured notes from a meeting transcript: summary, key points, decisions, action items, open questions, follow-up dates, sentiment, tags, and risks. When enabled, action items are written to the task store and follow-up dates to the calendar store, and the meeting summary is logged as a memory episode. Company context is injected when a company profile is available.

**Dependencies:** `ai_engine`, `company_profile`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `transcript` | text | yes | — | Raw meeting transcript (first 8000 chars used) |
| `meeting_title` | string | no | `''` | Used as task project and event note |
| `attendees` | string | no | `''` | Attendee list |
| `meeting_date` | string | no | `''` | Meeting date |
| `auto_create_tasks` | bool | no | `True` | Push action items to the task store |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `summary` | str | 2–3 sentence executive summary |
| `key_points` | list | Bullet takeaways |
| `decisions` | list | `decision`, `owner`, `context` |
| `action_items` | list | `task`, `owner`, `deadline`, `priority`, `notes` |
| `open_questions` | list | Unresolved questions |
| `follow_up_dates` | list | `title`, `date`, `type` |
| `sentiment` | str | positive/neutral/tense/mixed |
| `tags` | list | Topic tags |
| `risks_flagged` | list | Risks mentioned |
| `tasks_created` | int | Number of tasks created |
| `task_ids` | list | IDs of created tasks |
| `follow_ups_created` | int | Number of calendar events created |

**Example:**
```bash
curl -X POST http://localhost:5000/api/meeting_notes_extractor \
  -H "Content-Type: application/json" \
  -d '{"transcript": "Alice: We agreed to ship the beta by Friday. Bob will own the release notes.", "meeting_title": "Beta launch sync"}'
```


---

### `memory_consolidator`

Background memory consolidation: extracts durable user and company/context facts from a conversation (or recent memory episodes) and appends them to the user profile and memory store. It distinguishes personal preferences/working style from company facts, avoids re-adding existing facts, and on a full scan processes the 20 most recent episodes. Requires the memory store to be available.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `conversation` | text | no | `''` | Recent conversation text to extract facts from |
| `force_full_scan` | bool | no | `False` | Re-scan recent episodes even when conversation is given |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `user_facts_added` | int | New user facts stored |
| `memory_facts_added` | int | New company/context facts stored |
| `summary` | str | Human-readable consolidation summary |
| `error` | str | Present when the memory store is unavailable |

**Example:**
```bash
curl -X POST http://localhost:5000/api/memory_consolidator \
  -H "Content-Type: application/json" \
  -d '{"conversation": "User: I prefer tables over prose for comparisons. We just won the DHS contract."}'
```


---

### `merge_items`

Merge two item lists: append, combine-by-position (dict merge), or dedupe (by key field or whole item).

**Dependencies:** none

**Parameters (combine):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `a` | str | no | `` | First list (or {steps.x.items}) |
| `b` | str | no | `` | Second list (or {steps.y.items}) |
| `mode` | str | no | `append` | append/combine/dedupe |
| `key` | str | no | `` | Field for dedupe identity |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `microsoft_graph`

Two-way Microsoft Graph connector: Outlook mail (list/get/send/mark-read),
calendar (list/create/delete), Teams directory list. Auth is app-only client
credentials (`THUON_MS_CLIENT_ID/SECRET/TENANT_ID`) or a preset user token
(`THUON_MS_ACCESS_TOKEN`); `/me/*` endpoints need a user token, app-only tokens
work for directory reads. Graph 429 throttling surfaces with `Retry-After`.

**Dependencies:** none (requests)

**Parameters (mail_list):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `folder` | str | no | `'inbox'` | Mail folder name |
| `top` | int | no | `20` | 1-100, clamped |
| `query` | str | no | `''` | KQL search text |

**Output schema:** `{status, value: [...]}` pass-through on success; `{status: error, error, retry_after?}` on failure.

### `news_radar`

RSS/Atom radar: fetch and digest feeds into deduped, date-sorted headlines for briefings.

**Dependencies:** none

**Parameters (digest):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `feeds` | str | no | `` | Comma/newline-separated feed URLs (defaults to HN/Ars/Vege) |
| `max_items` | int | no | `20` | Max digest items |
| `feed_url` | str | no | `` | For fetch method: single feed URL |
| `timeout_s` | int | no | `30` | Fetch timeout seconds |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `news_searcher`

Searches recent news via DuckDuckGo (`ddgs`) and filters results to a rolling time window. Each article is normalised to title, URL, summary, published date, and source; unparseable dates are kept rather than dropped. Defaults for `max_results` and `days_back` fall back to `news.*` settings when omitted.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `query` | str | yes | — | News search query string |
| `max_results` | int | no | `10` | Maximum raw results to fetch from DuckDuckGo |
| `days_back` | int | no | `7` | Only return articles published within this many days |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `status` | str | `success` or `error` |
| `query` | str | Echo of the query |
| `articles` | list | `title`, `url`, `summary`, `published`, `source` |
| `count` | int | Articles returned after date filtering |
| `error` | str | Present on failure (e.g. `ddgs` not installed) |

**Example:**
```bash
curl -X POST http://localhost:5000/api/news_searcher \
  -H "Content-Type: application/json" \
  -d '{"query": "open source vector database", "max_results": 15, "days_back": 3}'
```


---

### `notebook`

NotebookLM-style grounded work over the KB: cited chat (hybrid retrieval), per-source guides, briefing/study/FAQ/timeline reports, flashcards (incl. one-call import into spaced repetition), quizzes, mind maps, slide decks + infographics + static sites + comics (HTML artifacts), two-host audio/video overviews, audio-file import, and web discovery + URL/YouTube import into labelled collections.

**Dependencies:** ai_engine, search_engine

**Parameters (chat):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `question` | str | yes | `` | Question to answer from notebook sources |
| `collection` | str | no | `` | Source collection filter (substring, e.g. imports/icloud-notes/) |
| `style` | str | no | `default` | default / learning_guide / custom instruction |
| `save_note` | str | no | `false` | true = save Q&A as a KB note (becomes a source) |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `openbao_operator`

Inspects an OpenBao (Vault fork) deployment over SSH and returns status, seal state, health, mounts, policies, or token metadata. It never accepts, stores, or logs unseal keys: when the vault is sealed it only returns step-by-step manual unseal instructions. Token lookup strips the token id from the output. If SSH is unavailable it still returns guidance with `ssh_reachable=false`.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `action` | str | yes | — | status\|seal_status\|check_health\|list_mounts\|unseal_instructions\|token_lookup |
| `host` | str | no | `'ml'` | Fleet host running OpenBao |
| `vault_addr` | str | no | `'http://127.0.0.1:8200'` | VAULT_ADDR used on the remote host |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `action` | str | Action performed |
| `host` | str | Resolved hostname |
| `ip` | str | Host IP |
| `vault_addr` | str | Address queried |
| `sealed` | bool | Whether the vault is sealed (defaults true if unknown) |
| `initialized` | bool | Whether the vault is initialized |
| `ha_enabled` | bool | Whether HA is enabled |
| `data` | dict | Parsed status/token JSON (raw text if unparseable) |
| `instructions` | str | Unseal guidance when sealed or requested |
| `ssh_reachable` | bool | Whether the SSH command produced output |
| `error` | str | Present for unknown action or unmatched host |

**Example:**
```bash
curl -X POST http://localhost:5000/api/openbao_operator \
  -H "Content-Type: application/json" \
  -d '{"action": "status"}'
```


---

### `pdf_extractor`

Extracts text and metadata from a PDF at a local path or HTTP(S) URL (URLs are downloaded to a temp file and cleaned up). Page selection supports a 1-indexed range (`"1-5"` or `"3"`, which overrides `max_pages`) or a first-N limit. Each page reports its text and word count, and document metadata includes title, author, subject, creator, and page count.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `source` | str | yes | — | Local file path or HTTP/HTTPS URL to a PDF file |
| `max_pages` | int | no | `0` | Maximum pages to extract; 0 means all pages |
| `page_range` | str | no | `''` | Page range to extract, e.g. "1-5" or "3" (1-indexed); overrides max_pages |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `status` | str | `success` or `error` |
| `source` | str | Original source path/URL |
| `text` | str | Concatenated extracted text |
| `pages` | list | `page_num`, `text`, `word_count` |
| `metadata` | dict | `title`, `author`, `subject`, `creator`, `num_pages` |
| `page_count` | int | Pages extracted |
| `word_count` | int | Total words extracted |
| `truncated` | bool | Whether fewer than all pages were extracted |
| `error` | str | Present on failure (e.g. pypdf not installed) |

**Example:**
```bash
curl -X POST http://localhost:5000/api/pdf_extractor \
  -H "Content-Type: application/json" \
  -d '{"source": "/data/reports/q3-review.pdf", "page_range": "1-10"}'
```

---

### `pipeline_planner`

Adaptive pipeline compiler: reads the live `SkillRegistry`, feeds a one-line catalog of every registered capability to the LLM, and asks it to select and sequence capabilities into a linear pipeline for a plain-language task. Steps are validated against the registry (unknown capabilities are dropped with a warning), names are de-duplicated, and the result is also serialized to YAML ready for `pipeline_runner`. `max_steps` is clamped to 20; on AI/JSON failure it returns an empty-step fallback plan with a warning rather than raising.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `task` | str | yes | — | What needs to be accomplished |
| `context` | dict | no | `{}` | Known input values exposed to the planner as `{input.key}` |
| `max_steps` | int | no | 10 | Cap on steps; clamped to 20 |
| `pipeline_name` | str | no | `''` | Optional slug; derived from `task` when omitted |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `pipeline_name` | str | Slug identifying the pipeline |
| `description` | str | One-sentence description |
| `steps` | list | `{name, capability, params}` per step |
| `estimated_steps` | int | `len(steps)` after validation |
| `warnings` | list | Dropped steps, unknown capabilities, fallback reason |
| `yaml` | str | Plan serialized for `pipeline_runner` |

**Example:**
```bash
curl -X POST http://localhost:5000/api/pipeline_planner \
  -H "Content-Type: application/json" \
  -d '{"task": "Research Agency X and write an executive summary"}'
```


---

### `poll_source`

Polling source node: GET a URL and report whether the payload changed (sha256 vs last_hash). Pair with a schedule; prefer webhook triggers where the source offers push.

**Dependencies:** none

**Parameters (poll):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `url` | str | yes | `` | URL to poll |
| `headers` | str | no | `{}` | JSON object of headers |
| `last_hash` | str | no | `` | Previous poll hash (from an earlier poll_source result) |
| `timeout_s` | int | no | `30` | Timeout seconds (1-300) |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `postgres_operator`

Runs read-mostly PostgreSQL operations on a fleet host over SSH via `psql`/`pg_dump`, resolving the host through the fleet inventory. Supported actions are health, replication lag, database listing, dump, `pg_stat_activity`, replication status, and bloat analysis. Mutating actions (dump) are gated by `dry_run`, which defaults to true and only returns the planned command. For lag/activity/bloat output it optionally asks the LLM for a two-sentence DBA assessment.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `action` | str | yes | — | `health` \| `replication_lag` \| `list_databases` \| `dump` \| `pg_stat_activity` \| `bloat_check` |
| `host` | str | no | `db-main` | Hostname or fleet role/tag |
| `database` | str | no | `''` | Target database (required for `dump`) |
| `dump_dir` | str | no | `/var/backups/postgres` | Remote directory for dump output |
| `dry_run` | bool | no | `true` | When true, mutating actions return the command only |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `action` | str | Echo of the action |
| `host` | str | Resolved hostname |
| `ip` | str | Resolved IP |
| `dry_run` | bool | Whether anything was executed |
| `success` | bool | Remote command succeeded |
| `stdout` | str | Raw psql/pg_dump output |
| `stderr` | str | Remote stderr |
| `analysis` | str | LLM DBA assessment (may be empty) |
| `error` | str | Present instead of the above when the action/host is invalid |
| `planned_command` / `note` | str | Present on a dry-run dump |

**Example:**
```bash
curl -X POST http://localhost:5000/api/postgres_operator \
  -H "Content-Type: application/json" \
  -d '{"action": "health"}'
```


---

### `pre_meeting_brief`

Builds a pre-meeting brief by gathering company-profile context, open tasks matching the attendees, relevant memory episodes, and recent web search results, then asking the LLM for a structured JSON brief. Attendee names are matched against task titles/notes to surface open action items. Output always carries a `_meta` block echoing the inputs; if JSON parsing fails it returns an empty structured brief with the raw text in `context_summary`.

**Dependencies:** `ai_engine`, `search_engine`, `company_profile`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `attendees` | str | yes | — | Comma-separated attendee names |
| `meeting_purpose` | str | no | `''` | Purpose of the meeting |
| `meeting_date` | str | no | `''` | Date of the meeting |
| `duration_minutes` | int | no | 60 | Meeting length |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `attendee_profiles` | list | `{name, role, org, background, communication_style, priorities}` |
| `relationship_history` | str | Summary of past interactions |
| `context_summary` | str | Situation going into the meeting |
| `talking_points` | list | `{point, rationale, desired_outcome}` |
| `open_action_items` | list | Follow-ups from prior interactions |
| `suggested_questions` | list | Questions to ask |
| `things_to_avoid` | list | Sensitive topics |
| `desired_outcomes` | list | What success looks like |
| `prep_checklist` | list | Things to prepare |
| `risks` | list | Potential blockers |
| `_meta` | dict | `{attendees, purpose, date, duration_minutes}` |

**Example:**
```bash
curl -X POST http://localhost:5000/api/pre_meeting_brief \
  -H "Content-Type: application/json" \
  -d '{"attendees": "Jane Doe, Acme Corp"}'
```


---

### `proposal_red_team`

Adversarial proposal evaluation that plays a government Source Selection Evaluation Board. It scores each evaluation criterion 1–5, computes a weighted overall score when the criteria weights sum to ~100 (simple average otherwise), and surfaces critical weaknesses, red flags, missing requirements, ghosting vulnerabilities, executive-summary quality, and a submit/revise/major-revision recommendation. Also exposes `quick_check()` for a fast single-section review with a 1–5 score, issues, strengths, and quick fixes.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `proposal_sections` | dict | yes | — | `{section_name: content}` |
| `evaluation_criteria` | list | yes | — | `{criterion, weight_pct, description}` items; defaults to a standard 4-criterion set if empty |
| `rfp_requirements` | list | no | `[]` | Raw requirement strings to verify |
| `company_context` | str | no | `''` | Offeror context for bias-check |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `overall_score` | float | Weighted score on a 0–5 scale |
| `max_score` | float | 5.0 |
| `score_pct` | float | `overall_score / max_score × 100` |
| `criterion_scores` | list | `{criterion, score, max, feedback, improvement_suggestions}` |
| `critical_weaknesses` | list | Disqualifying/downgrading issues |
| `red_flags` | list | Statements that trigger evaluator skepticism |
| `missing_requirements` | list | RFP requirements not addressed |
| `ghosting_vulnerabilities` | list | Places a competitor could one-up us |
| `executive_summary_quality` | str | Assessment of the exec summary |
| `recommended_actions` | list | Prioritized fixes |
| `submit_recommendation` | str | `submit` \| `revise` \| `major_revision` |

**Example:**
```bash
curl -X POST http://localhost:5000/api/proposal_red_team \
  -H "Content-Type: application/json" \
  -d '{"proposal_sections": {"technical_approach": "We will migrate..."}, "evaluation_criteria": [{"criterion": "Technical Approach", "weight_pct": 40}]}'
```


---

### `proposal_win_probability`

Predicts win probability by combining historical bid outcomes from `FeedbackStore` (win rate by NAICS/issuer, similar past bids within a ±40% budget band, best-performing win themes) with an LLM assessment. The model returns a 0–100 win percentage, confidence, go/no-go recommendation, rationale, risk factors, and suggested win themes. When no history exists confidence is capped at `low`; on unparseable output a heuristic fallback derives the percentage from the historical win rate or bid score.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `scope_summary` | str | yes | — | RFP scope summary |
| `issuer` | str | yes | — | Issuing agency or company |
| `naics` | str | no | `''` | NAICS code, used for history lookup |
| `bid_score` | float | no | 0 | Bid score from the evaluator (0–100) |
| `win_themes` | list | no | `[]` | Proposed win themes |
| `budget_est` | float | no | 0 | Estimated contract value (USD) |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `predicted_win_pct` | int | 0–100 win probability |
| `confidence` | str | `high` \| `medium` \| `low` |
| `recommendation` | str | `go` \| `no-go` \| `conditional-go` |
| `rationale` | str | Explanation of the estimate |
| `historical_context` | dict | `{win_rate, sample_size, similar_outcomes, best_win_themes}` merged with AI commentary |
| `risk_factors` | list | Top risks |
| `suggested_win_themes` | list | Actionable differentiators |

**Example:**
```bash
curl -X POST http://localhost:5000/api/proposal_win_probability \
  -H "Content-Type: application/json" \
  -d '{"scope_summary": "IT modernization of legacy HR systems", "issuer": "Department of Veterans Affairs", "naics": "541511", "bid_score": 72.5}'
```


---

### `narration_edit`

Automatic punch-and-roll narration editing (offline Parakeet ASR): align the read to your script, keep the last good take of every line, rebuild pauses from room tone, master to ACX (WAV+MP3+reports). Also verify finished audio against script + ACX specs.

**Dependencies:** none

**Parameters (clean):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `recording_path` | str | yes | `` | Narration recording (wav/mp3/flac/aiff; retries read straight through) |
| `script_path` | str | no | `` | Script file (.md/.txt); or pass script_text instead |
| `script_text` | str | no | `` | Script text inline (alternative to script_path) |
| `name` | str | no | `` | Output basename (defaults to recording stem) |
| `pickups_path` | str | no | `` | Optional pickups recording appended after the main take |
| `output` | str | no | `both` | wav / both (wav+mp3) |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `python_executor`

Executes arbitrary Python source in a subprocess (`sys.executable`) written to a temp file, capturing stdout/stderr with a timeout. Output is truncated to 10,000 characters per stream and the temp file is always deleted. Returns timing in milliseconds and a `truncated` flag; a timeout or exception yields `status: error` with a message instead of raising.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `code` | str | yes | — | Python source code to execute |
| `timeout` | int | no | 30 | Max execution time in seconds before the subprocess is killed |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `status` | str | `success` or `error` |
| `stdout` | str | Captured standard output (≤10k chars) |
| `stderr` | str | Captured standard error (≤10k chars) |
| `returncode` | int | Process exit code (`-1` on timeout) |
| `execution_time_ms` | int | Wall-clock duration |
| `truncated` | bool | Whether either stream was cut at 10k chars |
| `error` | str | Error message when `status` is `error` |

**Example:**
```bash
curl -X POST http://localhost:5000/api/python_executor \
  -H "Content-Type: application/json" \
  -d '{"code": "print(sum(range(10)))"}'
```


---

### `rfp_assembler`

Pure-Python assembler that stitches proposal sections into one ordered Markdown document (executive summary → technical approach → management plan → past performance → personnel → pricing narrative → corporate capabilities), appends the compliance matrix as Appendix A, and writes the file under `data/rfp_responses/<rfp_id>/`. `rfp_id` and the filename are sanitized to prevent path traversal. It best-effort mirrors the document to Obsidian, opens it in the neditor bridge, and records lineage in the lineage store; each of those side effects is optional and never blocks assembly.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `sections` | dict | yes | — | `{section_name: {content, word_count, ...}}` or string |
| `compliance_matrix` | list | no | `[]` | Matrix items appended as an appendix table |
| `rfp_title` | str | no | `RFP Response` | Document header title |
| `rfp_id` | str | no | `''` | Output directory name; timestamped when empty |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `document_md` | str | Full assembled Markdown |
| `filename` | str | Written file name |
| `word_count` | int | Sum of section word counts |
| `section_index` | list | `{section, word_count}` per included section |
| `output_path` | str | Absolute path of the written file |
| `neditor_opened` | bool | Whether the editor bridge opened it |
| `lineage_doc_id` | str | Lineage document id (empty if unavailable) |

**Example:**
```bash
curl -X POST http://localhost:5000/api/rfp_assembler \
  -H "Content-Type: application/json" \
  -d '{"sections": {"executive_summary": {"content": "Acme will deliver..."}}}'
```


---

### `rfp_bid_evaluator`

Scores an RFP for a bid/no-bid decision, optionally enriching the prompt with historical win rate and top win themes from `FeedbackStore` when a store is injected. Returns an attractiveness score, recommendation, disqualifiers, risk items, win probability, and a six-axis scoring breakdown. Uses `validated_llm_call` with retries, and falls back to a neutral `conditional_go` result if JSON validation fails. A separate `record_outcome()` writes bid results back to the feedback store.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `scope_summary` | str | yes | — | Summary of the work being procured |
| `requirements` | str | no | `''` | Key RFP requirements (text or JSON list) |
| `evaluation_criteria` | str | no | `''` | Evaluation criteria (text or JSON list) |
| `budget` | str | no | `Not disclosed` | Stated budget |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `bid_score` | int | Overall attractiveness 0–100 |
| `bid_recommendation` | str | `go` \| `no_bid` \| `conditional_go` |
| `disqualifiers` | list | Hard reasons to no-bid |
| `risks` | list | `{risk, severity, mitigation}` |
| `rationale` | str | Explanation of the recommendation |
| `estimated_win_probability` | int | Estimated win % |
| `scoring_breakdown` | dict | `{strategic_fit, relationship, win_probability_raw, resource_fit, margin_potential, competition_level}` each 1–5 |
| `_validated` | bool | Added by the output validator |

**Example:**
```bash
curl -X POST http://localhost:5000/api/rfp_bid_evaluator \
  -H "Content-Type: application/json" \
  -d '{"scope_summary": "Managed cloud migration for a federal agency"}'
```


---

### `rfp_competitor_analyst`

Runs two web searches (incumbent/award context and scope-based contract awards), then asks the LLM to map the competitive landscape for an RFP: known incumbents, likely bidders, per-competitor strengths and weaknesses, differentiation angles, and ghosting opportunities. Identified incumbents and bidders are also upserted into the living `CompetitorGraph` (when available) with the RFP appearance recorded. Falls back to an all-empty structured result if the LLM output is not parseable.

**Dependencies:** `ai_engine`, `search_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `rfp_title` | str | yes | — | RFP title |
| `scope_summary` | str | no | `''` | Scope summary |
| `issuer` | str | no | `''` | Issuing organization |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `known_incumbents` | list | Companies holding relate
### `demo_capture`

Codex-Capture-class demo recording: shot-list plan, Playwright screenshots (incl. matched before/after pairs), video recording via the Cirro CLI when installed (Playwright fallback for web targets), screenplay edit (validate/render via Cirro, ffmpeg re-encode fallback), and share-to-project/PR text. Native-window recording without Cirro reports honestly instead of faking success — Cirro is an optional external binary (presence checked at runtime), never required.

**Dependencies:** `ai_engine` (optional), playwright/chromium for web capture, ffmpeg for fallback edits

**Parameters (record):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `target` | str | yes | — | http(s) URL, or native window/app when Cirro is installed |
| `duration_s` | number | no | `8` | Recording length (web fallback), clamped 1–30s playback |

**Output schema:** `plan` → `{status, steps, plan_markdown, cirro}`; `screenshot` → `{status, dir, files, manifest}`; `record` → `{status, dir, file, manifest}`; `edit` → `{status, backend, file}`; `share` → `{status, artifact_id, pr_text, manifest}`.

d contracts |
| `likely_bidders` | list | Companies likely to bid |
| `competitor_strengths` | dict | Competitor → list of strengths |
| `competitor_weaknesses` | dict | Competitor → list of weaknesses |
| `differentiation_angles` | list | How our offering stands apart |
| `ghosting_opportunities` | list | Competitor weaknesses to address implicitly |

**Example:**
```bash
curl -X POST http://localhost:5000/api/rfp_competitor_analyst \
  -H "Content-Type: application/json" \
  -d '{"rfp_title": "Enterprise Cloud Migration Services", "issuer": "GSA"}'
```


---

### `rfp_compliance_matrix_builder`

Turns parsed RFP requirements into a compliance matrix mapping every requirement to the proposal section and response location that will address it, tagging each item with its requirement type, keywords, status, and notes. It also reports counts of "shall" and "should" requirements. Uses `validated_llm_call` (required key `matrix`) and, on parse failure, returns an empty matrix with an `error` field.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `requirements` | str | yes | — | Requirement objects (JSON) or raw requirements text |
| `rfp_title` | str | no | `''` | RFP title for context |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `matrix` | list | `{req_id, text, type, section, response_location, keywords, status, notes}` |
| `total_shall` | int | Count of "shall" requirements |
| `total_should` | int | Count of "should" requirements |
| `error` | str | Present only when parsing failed |
| `_validated` | bool | Added by the output validator |

**Example:**
```bash
curl -X POST http://localhost:5000/api/rfp_compliance_matrix_builder \
  -H "Content-Type: application/json" \
  -d '{"requirements": "[{\"req_id\": \"L-1\", \"text\": \"Offeror shall provide 24/7 support\", \"type\": \"shall\"}]"}'
```


---

### `rfp_consistency_checker`

Red-team pass over a finished proposal: cross-references every written section against the compliance matrix to flag coverage gaps, inconsistencies, weak arguments, and missing proof. Returns the issue list with severity and recommendations, an estimated coverage percentage of "shall" requirements, uncovered requirement ids, an overall red-team quality score, strengths, and the top improvement priorities. Falls back to a zeroed result (with the raw response as the first priority) if the LLM emits no JSON.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `sections` | str | no | `''` | Written sections (dict-as-text or prose) |
| `compliance_matrix` | str | no | `''` | Compliance matrix (JSON list or text) |
| `rfp_title` | str | no | `''` | RFP title |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `issues` | list | `{section, type, description, severity, recommendation}` |
| `coverage_pct` | int | % of "shall" requirements addressed |
| `uncovered_requirements` | list | Requirement ids not addressed |
| `red_team_score` | int | Overall proposal quality 0–100 |
| `strengths` | list | Strong points |
| `improvement_priorities` | list | Top fixes before submission |

**Example:**
```bash
curl -X POST http://localhost:5000/api/rfp_consistency_checker \
  -H "Content-Type: application/json" \
  -d '{}'
```


---

### `rfp_customer_researcher`

Researches the RFP issuer to inform win strategy: runs web searches on the organization's strategic priorities and recent procurement news, injects live market signals when a `market_signal_provider` is available, and surfaces known CRM contacts at the issuer ahead of scraped web context. The LLM returns strategic priorities, pain points, recent news, leadership focus, budget environment, implied intent, and ghost-worthy intel. When market signals or CRM contacts exist they are added to the result as `market_signals` / `known_contacts`.

**Dependencies:** `ai_engine`, `search_engine`, `market_signal_provider`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `issuer` | str | yes | — | Issuing organization |
| `scope_summary` | str | no | `''` | RFP scope |
| `naics` | str | no | `''` | NAICS code |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `strategic_priorities` | list | Documented organizational priorities |
| `pain_points` | list | Inferred problems |
| `recent_news` | list | Relevant recent announcements |
| `leadership_focus` | str | Current leadership themes |
| `budget_environment` | str | Growing / flat / constrained |
| `implied_intent` | str | What they really want beyond the RFP |
| `ghost_worthy_intel` | str | Intel for ghosting incumbents/competitors |
| `market_signals` | dict | Present when live signals were injected |
| `known_contacts` | list | `{name, role, email}` from the CRM, when found |

**Example:**
```bash
curl -X POST http://localhost:5000/api/rfp_customer_researcher \
  -H "Content-Type: application/json" \
  -d '{"issuer": "Department of Veterans Affairs"}'
```


---

### `rfp_ingester`

Parses an RFP from a URL, a local file path (`.pdf`/`.docx`/`.txt`), or pasted text into structured JSON. URLs are fetched with trafilatura (falling back to requests + BeautifulSoup), PDFs are read with pypdf and low-text pages fall back to vision OCR via pdf2image, and docx files are read with python-docx. The LLM then extracts title, issuer, deadline, scope, evaluation criteria, requirements, page limits, budget, and required attachments; the raw text is truncated to 5,000 characters and echoed back alongside the source. It also exposes `analyze_visual_elements()` for chart/table extraction from a PDF.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `rfp_source` | str | yes | — | URL, absolute file path, or raw RFP text |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `title` | str | RFP title |
| `issuer` | str | Issuing organization |
| `deadline` | str | Submission deadline |
| `scope_summary` | str | 3–5 sentence scope summary |
| `evaluation_criteria` | list | `{criterion, weight_pct, description}` |
| `requirements` | list | `{req_id, text, type, section}` |
| `page_limits` | dict | `{total, technical, management, past_performance, pricing, notes}` |
| `budget` | str | Stated budget or `Not disclosed` |
| `attachments_required` | list | Required forms and attachments |
| `raw_text` | str | First 5,000 chars of extracted text |
| `source` | str | Echo of `rfp_source` |

**Example:**
```bash
curl -X POST http://localhost:5000/api/rfp_ingester \
  -H "Content-Type: application/json" \
  -d '{"rfp_source": "https://example.gov/solicitations/RFP-2026-001.pdf"}'
```


---

### `rfp_section_writer`

Writes one proposal section at a time (executive summary, technical approach, management plan, past performance, personnel, pricing narrative, corporate capabilities), applying section-specific writing instructions and weaving in win themes and company context. It retrieves relevant past sections and past winning sections from the memory store to improve consistency, and logs each written section back to memory. The LLM returns markdown content with a word count, addressed requirements, `[PLACEHOLDER]` markers, and reviewer notes; unparseable output is returned as raw text.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `section_name` | str | yes | — | Section to write (e.g. `executive_summary`, `technical_approach`) |
| `requirements` | str | no | `''` | Relevant requirements |
| `win_themes` | str | no | `''` | Win themes to weave in |
| `company_context` | str | no | `''` | Company KB context (past performance, capabilities, personnel) |
| `sow_excerpt` | str | no | `''` | Relevant SOW text |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `section_name` | str | Echo of the section |
| `content` | str | Full section in Markdown |
| `word_count` | int | Approximate word count |
| `requirements_addressed` | list | Req ids or brief descriptions addressed |
| `placeholders` | list | Items marked `[PLACEHOLDER]` needing human input |
| `notes` | str | Reviewer notes or flagged gaps |

**Example:**
```bash
curl -X POST http://localhost:5000/api/rfp_section_writer \
  -H "Content-Type: application/json" \
  -d '{"section_name": "executive_summary"}'
```


---

### `rfp_win_strategy_builder`

Synthesizes evaluation criteria, customer research, and competitor analysis into a win strategy: 3–5 win themes (each with headline, proof points, ghosting angle, and criteria addressed), a solution outline, an executive-summary blueprint, discriminators, and a pricing-strategy hint. Historically winning themes from `FeedbackStore` for the NAICS are injected into the prompt and used to stably re-rank the generated themes upward. Uses `validated_llm_call` (required key `win_themes`) with a structured fallback; always returns `historical_win_themes_considered`.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `evaluation_criteria` | str | no | `''` | Evaluation criteria (text or JSON list) |
| `customer_research` | str | no | `''` | Output of `rfp_customer_researcher` |
| `competitor_analysis` | str | no | `''` | Output of `rfp_competitor_analyst` |
| `rfp_title` | str | no | `''` | RFP title |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `win_themes` | list | `{theme, headline, proof_points, ghosting_angle, evaluation_criteria_addressed}` |
| `solution_outline` | dict | `{approach_summary, key_phases, staffing_strategy, risk_mitigation_highlights}` |
| `executive_summary_blueprint` | str | 3–4 sentence outline |
| `discriminators` | list | Top 3 unique qualifications |
| `pricing_strategy_hint` | str | Price positioning guidance |
| `historical_win_themes_considered` | list | Winning themes pulled from history |
| `_validated` | bool | Added by the output validator |

**Example:**
```bash
curl -X POST http://localhost:5000/api/rfp_win_strategy_builder \
  -H "Content-Type: application/json" \
  -d '{}'
```


---

### `sec_edgar_tool`

Searches SEC EDGAR's full-text search index for a company's filings by form type and returns structured filing records (company name, CIK, form type, date, filing index URL, description). Uses a configurable User-Agent from settings and never raises: HTTP or missing-dependency errors come back as `{status: error, error: ...}`.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `company` | str | yes | — | Company name to search for |
| `form_type` | str | no | `10-K` | SEC form type (e.g. `10-K`, `10-Q`, `8-K`) |
| `max_results` | int | no | 5 | Maximum filings to return |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `status` | str | `success` or `error` |
| `company` | str | Echo of the queried company |
| `form_type` | str | Form type queried |
| `filings` | list | `{company, cik, form_type, date, url, description}` |
| `count` | int | Number of filings returned |
| `error` | str | Present when `status` is `error` |

**Example:**
```bash
curl -X POST http://localhost:5000/api/sec_edgar_tool \
  -H "Content-Type: application/json" \
  -d '{"company": "Apple Inc"}'
```


---

### `security_auditor`

Read-only fleet security audit over SSH. On each host it runs a script that detects known cryptominer process names, counts failed SSH attempts in the last 2,000 auth-log lines, counts `authorized_keys` entries, lists listening ports, shows recent logins, and dumps cron entries. Cryptominers and >100 failed SSH attempts become critical findings; when `include_ai_analysis` is set, the LLM summarizes posture into critical issues, warnings, and immediate actions.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `hosts` | str | no | `all` | `all`, a hostname, `role:X`, or `tag:X` |
| `include_ai_analysis` | bool | no | `true` | Whether to generate the LLM posture summary |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `servers` | list | Per host: `{hostname, ip, reachable, miners_found, failed_ssh_24h, auth_key_count, listening_ports, last_logins, cron_entries}` (or `error`) |
| `critical_findings` | list | `{hostname, ip, issue, detail}` for `CRYPTOMINER` / `HIGH_FAILED_SSH` |
| `analysis` | str | LLM security-posture summary (may be empty) |
| `hosts_audited` | int | Number of hosts reported |
| `error` | str | Present with an empty `servers` list when no host matches |

**Example:**
```bash
curl -X POST http://localhost:5000/api/security_auditor \
  -H "Content-Type: application/json" \
  -d '{}'
```

---

### `service_manager`

Runs a `systemctl` action against one or more fleet hosts over SSH. Every mutating action defaults to `dry_run=True`, which returns the planned command and target hostnames without executing anything; read-only actions (`status`, `is-active`, `is-enabled`, `journal`) always execute. Host selectors may be a hostname, IP, `role:X`, `tag:X`, or a list, and are resolved through the fleet inventory.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `action` | str | yes | — | `start\|stop\|restart\|reload\|enable\|disable\|status\|journal` (also accepts `is-active`, `is-enabled`) |
| `service` | str | yes | — | systemd unit name |
| `host` | str | no | `''` | Hostname, IP, `role:X`, `tag:X`, or list; empty → all hosts |
| `dry_run` | bool | no | `True` | When true, return the command instead of running it (mutating actions only) |
| `journal_lines` | int | no | `50` | Journal lines fetched for the `journal` action |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `action` | str | Normalised action that ran |
| `service` | str | Unit name |
| `dry_run` | bool | Whether anything was actually executed |
| `planned_command` | str | Command that would run (dry-run only) |
| `target_hosts` | list | Resolved hostnames (dry-run only) |
| `results` | list | Per-host command results (empty on dry-run) |
| `success_count` | int | Hosts where the command succeeded (executed only) |
| `fail_count` | int | Hosts where it failed (executed only) |
| `error` | str | Present instead of the above when the action or host match is invalid |

**Example:**
```bash
curl -X POST http://localhost:5000/api/service_manager \
  -H "Content-Type: application/json" \
  -d '{"action": "restart", "service": "caddy", "dry_run": false}'
```


---

### `service_status_checker`

Queries `systemctl show` for one unit across the fleet and aggregates the results into running/failed/not-found/inactive counts with per-host detail. Unreachable hosts are reported as `reachable=false` rather than aborting the sweep.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `service` | str | yes | — | systemd unit name (e.g. `caddy`, `postgresql`) |
| `hosts` | str | no | `'all'` | Host selector or list; `all` sweeps the whole fleet |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `service` | str | Unit checked |
| `statuses` | list | Per-host objects (`hostname`, `ip`, `active_state`, `sub_state`, `load_state`, `reachable`, `error`, `raw_output`) |
| `running_count` | int | Hosts with `ActiveState=active` |
| `failed_count` | int | Hosts with `ActiveState=failed` |
| `not_found_count` | int | Hosts where the unit is not installed |
| `inactive_count` | int | Hosts with `ActiveState=inactive` |
| `error` | str | Present when no hosts matched |

**Example:**
```bash
curl -X POST http://localhost:5000/api/service_status_checker \
  -H "Content-Type: application/json" \
  -d '{"service": "postgresql", "hosts": "all"}'
```


---

### `agent_terminal`

Manage coding-agent terminal sessions on a tmux substrate (isolated `thoun-agents` socket): spawn shell/Claude/Codex/OpenCode/Kimi/Pi/Qwen/Gemini/Copilot/Crush/Aider/Goose sessions — optionally in a fresh git worktree + branch — prompt them, tail bounded persistent scrollback (5,000 lines / 8 MiB), interrupt (Ctrl-C), resize, kill, and resume with the harness's own resume command where one exists. Structured harness events (e.g. Claude Code hooks POSTed to `/api/agent-terminals/<id>/events`) drive session state (Stop → idle, PermissionRequest → waiting). Worktrees isolate edits; they are not a sandbox.

**Autopilot watcher:** every session's output is piped (`pipe-pane`) to a per-session log file (downloadable at `GET /api/agent-terminals/<id>/log`). A background watcher classifies the last screen lines every 2 s: a pending-decision prompt (or hook) marks the session `waiting` — red border/banner in the UI plus a notification; a `goal paused` / `/goal resume` signal auto-enters `/goal resume` when enabled (once per distinct paused text, 20 s cooldown); an idle coder session receives the configured continue text after `idle_seconds` when auto-continue is on (shells excluded). Per-session settings live at `POST /api/agent-terminals/<id>/settings` and in the page's Autopilot bar.

**Supervised delivery pipeline:** intent (structured AI interview or form, including target customers) → domain research → competitive research → specification → plan → implementation. Domain research runs first, before any drafting: Thuon's own `deep_researcher` (cached, written to `docs/specs/<slug>-domain-research.md`) investigates the workers' first-principles problem and constraints, evidenced pain points, what was tried and what was not tried, the theoretical underpinnings, and the customer definition — so the PRD grounds its claims in evidence instead of invention. Competitive research follows, likewise cached and written to `docs/specs/`. The PRD loop then iterates the agent's specification to completeness — research foundation first, then philosophy, a feature-parity matrix against the best-in-class leaders (every material feature Adopt/Exceed/Waive), jobs-to-be-done, evidenced pain points, TRIZ analysis, innovation, and a deep moat that cannot be bridged with just code (data/network effects, distribution, regulation, exclusive access, trust/embedding) — enforced by a deterministic section/citation gate plus supervisor review that cross-checks the PRD against both research reports, with every draft and critique written to `docs/specs/`. Only a complete PRD unlocks the plan loop (plans/critiques in `docs/plans/`), and only an approved plan is tasked for implementation. When an agent pauses, the AI supervisor (per-session model/threshold/dry-run) reads the pane, decides with a confidence score, submits safe answers including list-choice selections, and logs every choice and reason to `supervisor_log`. Both research levels are per-session (`domain_research_level` / `competitive_research_level`, shallow/medium/deep/comprehensive) and can be re-run on demand via `POST /api/agent-terminals/<id>/spec/domain-research` and `.../competitive-research`.

**Mission-control surface:** the Terminals page adds waiting-first attention badges, session search/filter/pin/archive/trash (soft delete with restore/purge), inline rename, Restart/Clear actions, an inspector ("why this state" + event timeline), output search, follow-tail/font/wrap/fullscreen reading controls, clickable paths (Finder/editor reveal), a key bar plus direct-typing mode, prompt history/drafts/snippets/attachments, quick-answer chips, a compare tray with broadcast prompt and chat verdict export, launch templates and spawn matrix, and maintenance tooling (doctor/reconcile against tmux, adoption of existing default-socket tmux sessions, worktree cleanup, ZIP session-bundle export, attach-summary-to-project). The watcher also detects `done`/`error`/`stalled`/`looping` states, supports user rules (regex → notify/mark/send text) and follow-ups (when idle/done/waiting/contains/after delay → prompt or spawn a template), a watchdog that resumes unexpectedly dead panes, an hourly autopilot action cap, and a global autopilot pause (`POST /api/agent-terminals/autopilot-pause`).

**Dependencies:** `ai_engine`, `search_engine` (wrapper; tmux binary required at runtime)

**Parameters (spawn_session):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `label` | str | no | `''` | Session label |
| `kind` | str | no | `'shell'` | shell / claude / codex / opencode / kimi / pi / qwen / gemini / copilot / crush / aider / goose preset |
| `command` | str | no | `''` | Custom command override (shlex-parsed) |
| `cwd` | str | no | home | Working directory |
| `worktree` | bool | no | `false` | Create a dedicated git worktree + branch |
| `project_id` | str | no | `''` | Optional Thuon project tag |
| `auto_continue` | bool | no | `false` | Send `auto_continue_text` when a coder session sits idle |
| `auto_continue_text` | str | no | `'continue'` | Text sent by auto-continue |
| `auto_resume_goal` | bool | no | `true` | Enter `/goal resume` when a goal shows paused |
| `competitive_research_level` | str | no | `'deep'` | Deep-research level for competitive analysis |
| `domain_research_level` | str | no | `'deep'` | Deep-research level for first-principles domain research (runs before competitive) |
| `idle_seconds` | number | no | `20` | Seconds of no output before auto-continue fires |
| `auto_resume_dead` | bool | no | `false` | Watchdog: resume automatically if the pane dies unexpectedly |
| `initial_prompt` | str (textarea) | no | `''` | Prompt sent a few seconds after spawn (via follow-up) |
| `template_id` | str | no | `''` | Launch template to spawn from (`/api/agent-terminals/templates`) |

**Output schema:** `spawn_session` → `{status, session}`; `list_sessions` → `{status, count, sessions, tmux_available}`; `send_prompt`/`tail_session` → scrollback tail + session summary; `kill_session` → `{status, session_id, state}`.

**Example:**
```bash
curl -X POST http://localhost:5000/api/agent_terminal \
  -H "Content-Type: application/json" \
  -d '{"kind": "claude", "cwd": "~/src/myrepo", "worktree": true}'
```

---

### `capability_builder`

New Capability Builder: describe a capability you need and it first searches the existing catalog for a close analog — if one covers the need it says so (with the gaps worth noting); otherwise it designs the new capability: validated Python code in house style, a wrapping SKILL.md, a test skeleton, and deterministic registry snippets for both registries. With `write_files` it writes the capability module and skill into the repo (never overwriting, never writing unparseable code).

**Dependencies:** `ai_engine`, `search_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `capability_name` | str | no | `''` | Optional snake_case name; otherwise proposed by the builder |
| `description` | textarea | yes | — | What the new capability should do, in plain words (multiple lines welcome) |
| `write_files` | bool | no | `false` | When true, also writes `capabilities/<name>.py` and `skills/<name>/SKILL.md` into the repo (never overwrites). Leave off to just preview the design |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `analog` | dict | `{found, name, similarity, gaps, candidates_searched}` — closest existing capabilities for the request |
| `recommendation` | str | `use_existing` or `build_new` |
| `capability` | dict | `{name, description, method, class, params}` for the proposed capability |
| `code` / `skill_md` / `test_code` | str | Generated Python class, wrapping SKILL.md, pytest skeleton (`code_valid` flag included) |
| `registry_snippets` | dict | Paste-ready registration blocks for `web_app.py` and `thuon.py` |
| `written_files` | list | Paths written when `write_files` is true |
| `status` | str | `success` or `degraded` (invalid generated code is never written) |

**Example:**
```bash
curl -X POST http://localhost:5000/api/capability_builder \
  -H "Content-Type: application/json" \
  -d '{"description": "Score inbound leads against our ICP"}'
```

---


### `singer_tap`

Runs a Singer tap (Meltano SDK ecosystem) as a subprocess: `discover` emits the stream catalog; `sync` parses SCHEMA/RECORD/STATE lines, persists records as per-stream JSONL + new state under `connector_syncs/`, and optionally saves a project artifact. Tap config files are assembled by the caller from environment credentials — contents are never logged or echoed. See the connectors catalog (`/connectors`) and `docs/research/connectors-and-codex-capture/`.

**Dependencies:** none (tap executable resolved from PATH by the caller)

**Parameters (sync):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `tap_command` | str | yes | — | e.g. `tap-ms-graph` or a venv tap path |
| `config_path` | str | no | `''` | Tap config JSON (credentials from env) |
| `catalog_path` | str | no | `''` | Catalog from `discover` |
| `state_path` | str | no | `''` | Previous state for incremental resume |

**Output schema:** `discover` → `{status, streams, stream_count}`; `sync` → `{status, records, by_stream, schemas, state_path, artifact_id, elapsed_s}`.

### `situation_picture`

Fused situation picture + advisory learning: aggregates approvals, failed runs, due schedules, overdue tasks, unconfigured connectors and waiting terminals into prioritised advisories (deduped, acceptance-tracked).

**Dependencies:** none

**Parameters (build):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `window_hours` | int | no | `24` | Schedule lookahead window in hours |
| `suggestion_id` | str | no | `` | For decide method: suggestion id |
| `accepted` | str | no | `true` | For decide method: true/false |
| `status` | str | no | `proposed` | For list_suggestions: proposed/accepted/dismissed/all |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `skills_list`

Lists the actual SKILL.md corpus (`thuon_platform/skills/*/SKILL.md` and `~/.thuon/skills/`) by parsing the files directly, optionally filtered by category or query. Each entry reports its kind (`python`, `pipeline`, or `prompt`), any capability alias it merges into, model tier, params, and body size.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `category` | str | no | `''` | Exact category filter |
| `query` | str | no | `''` | When set, ranks skills via `SkillRegistry.search` (top 50) |

**Output schema:**

The result is a `list` of objects, each with:

| Key | Type | Description |
|---|---|---|
| `name` | str | Skill name |
| `category` | str | Skill category |
| `description` | str | One-line description |
| `type` | str | Always `markdown_skill` |
| `has_body` | bool | Whether the skill carries runnable instructions |

**Example:**
```bash
curl -X POST http://localhost:5000/api/skills_list \
  -H "Content-Type: application/json" \
  -d '{"category": "research"}'
```


---

### `skills_run`

Runs an installed markdown skill by name. With no instruction/query text it returns the skill's body and metadata (`status: ready`); with text it dispatches by kind — Python-backed skills to their class, pipeline skills to the pipeline runner, prompt skills (including alias-merged bodies) to the model via `SkillRunner` with `$ARGUMENTS` substitution. Unknown skills return an error object.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `skill` | str | yes | — | Skill name to run |
| `instruction` | str | no | `''` | Instruction text; takes precedence over `query` |
| `query` | str | no | `''` | Fallback instruction text |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `status` | str | `ready` (no instruction), `error` (unknown skill), or the runner's status |
| `name` / `skill` | str | Skill name |
| `body` | str | Skill instructions (inspect mode) |
| `category` | str | Category (inspect mode) |
| `description` | str | Description (inspect mode) |
| `error` | str | Present on unknown skill |

When an instruction is supplied, the remaining payload is the `SkillRunner` result (free-form LLM output keyed by the runner).

**Example:**
```bash
curl -X POST http://localhost:5000/api/skills_run \
  -H "Content-Type: application/json" \
  -d '{"skill": "humanizer", "instruction": "Tighten this paragraph: ..."}'
```


---

### `slack_api`

Slack read connector with a bot token (`THUON_SLACK_BOT_TOKEN`): list
conversations and read channel history (texts truncated to 500 chars).
Sending stays with the builtin Slack webhook tool.

**Dependencies:** none (requests)

**Parameters (channels_list):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `types` | str | no | `'public_channel,private_channel'` | Conversation types |
| `limit` | int | no | `100` | 1-1000, clamped |

**Output schema:** `{status, channels: [{id, name, is_private, num_members}]}`; history → `{status, messages: [{user, text, ts}]}`.

### `slack_tool`

Posts a message to a Slack channel through an incoming webhook. The webhook comes from the `webhook_url` parameter or `tools.slack.webhook_url` in config; when neither is set it returns an error instead of raising. Success requires HTTP 200 with body `ok`.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `channel` | str | yes | — | Target channel (e.g. `#general`) |
| `message` | str | yes | — | Message text |
| `webhook_url` | str | no | `''` | Overrides the configured webhook |
| `username` | str | no | `'Thuon'` | Bot display name |
| `icon_emoji` | str | no | `':robot_face:'` | Bot icon emoji |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `status` | str | `success` or `error` |
| `channel` | str | Channel posted to (success) |
| `message` | str | First 200 chars of the sent text (success) |
| `webhook_used` | bool | Whether a webhook was supplied (success) |
| `error` | str | Failure reason (error) |

**Example:**
```bash
curl -X POST http://localhost:5000/api/slack_tool \
  -H "Content-Type: application/json" \
  -d '{"channel": "#general", "message": "Nightly deploy finished"}'
```


---

### `social_post_writer`

Generates a platform-specific social post from an idea, applying per-platform rules (LinkedIn long-form, Twitter/X 280-char threads, Instagram captions) and returning structured JSON. Falls back to a plain-text post if the model doesn't emit parseable JSON.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `idea` | str | yes | — | Topic of the post |
| `platform` | str | no | `'linkedin'` | `linkedin`, `twitter`, or `instagram` |
| `context` | str | no | `''` | Trending context (first 800 chars used) |
| `tone` | str | no | `''` | Overrides the platform default tone |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `post_text` | str | Complete post ready to publish |
| `hashtags` | list | Hashtags included |
| `character_count` | int | Length of `post_text` |
| `suggested_media_prompt` | str | Image/graphic idea to pair with the post |
| `platform` | str | Platform targeted |
| `thread_tweets` | list | Individual tweets (Twitter threads only) |

**Example:**
```bash
curl -X POST http://localhost:5000/api/social_post_writer \
  -H "Content-Type: application/json" \
  -d '{"idea": "Why small teams ship faster with boring tech", "platform": "linkedin"}'
```


---

### `social_trend_researcher`

Searches recent news around an idea, then asks the model for platform-aware trending angles, hashtag suggestions, audience insights, and content angles. Always returns a dict even when the model emits no JSON (fields degrade to empty defaults).

**Dependencies:** `ai_engine`, `search_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `idea` | str | yes | — | Post idea to research |
| `platforms` | list | no | `['linkedin', 'twitter']` | Target platforms |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `context_summary` | str | 2-3 sentence landscape summary |
| `trends` | list | Per-platform objects with `platform`, `trending_angle`, `hashtags`, `best_post_time`, `engagement_type` |
| `hashtag_suggestions` | dict | `{linkedin: [...], twitter: [...]}` |
| `audience_insights` | str | Who cares about the topic and why |
| `content_angles` | list | 3-5 distinct angles |

**Example:**
```bash
curl -X POST http://localhost:5000/api/social_trend_researcher \
  -H "Content-Type: application/json" \
  -d '{"idea": "AI agents in customer support"}'
```


---

### `sql_executor`

Executes SQL against the configured PostgreSQL database via `psycopg2`, with parameterised queries, optional readonly enforcement (only `SELECT`, `WITH`, `EXPLAIN`), and row limiting. Readonly mode is on by default; a row cap sets `truncated=True` when more rows exist.

**Dependencies:** `db_handler`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `sql` | str | yes | — | SQL query to execute |
| `params` | dict | no | `{}` | Query parameters for parameterised execution |
| `readonly` | bool | no | `True` | Reject queries not starting with `SELECT`, `WITH`, or `EXPLAIN` |
| `max_rows` | int | no | `1000` | Maximum rows returned; excess sets `truncated=True` |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `status` | str | `success` or `error` |
| `sql` | str | First 200 chars of the query (success) |
| `columns` | list | Result column names |
| `rows` | list | Row dicts |
| `count` | int | Number of rows returned |
| `truncated` | bool | Whether the row cap was hit |
| `execution_time_ms` | int | Wall-clock execution time |
| `error` | str | Failure reason (error) |

**Example:**
```bash
curl -X POST http://localhost:5000/api/sql_executor \
  -H "Content-Type: application/json" \
  -d '{"sql": "SELECT id, title FROM rfps ORDER BY created_at DESC LIMIT 5"}'
```


---

### `strategic_planning`

Turns an agreed strategy into a cascaded plan using a named framework from the strategy catalog (Hoshin Kanri, Balanced Scorecard, 4DX, EOS/Traction). Objectives are normalised with measurable KPIs (targets clamped), the review cadence is whitelisted, and duplicates are dropped with warnings. Other methods: `forecast_objectives` (deterministic pace forecast per objective/KPI, decreasing targets handled; spec `Name|start|current|target|start_date|due_date;…`).

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `strategy_context` | str | yes | — | Agreed strategy and situation to plan from |
| `framework` | str | no | `'hoshin-kanri'` | Catalog framework id or short name |
| `horizon_months` | int | no | `12` | Planning horizon in months (1-60) |
| `objectives` | list | no | `[]` | Pre-agreed objectives to cascade |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `framework` | str | Resolved catalog framework id |
| `vision` | str | Vision statement |
| `horizon_months` | int | Clamped horizon actually used |
| `objectives` | list | `{objective, level, parent_objective, owner, kpis [{name, target, unit, baseline}], initiatives}` |
| `objective_count` | int | Number of objectives |
| `review_cadence` | str | `weekly|monthly|quarterly|annual` |
| `catchball_notes` | list | Alignment-loop notes |
| `risks` | list | Planning risks |
| `status` | str | `success` or `degraded` |

**Example:**
```bash
curl -X POST http://localhost:5000/api/strategic_planning \
  -H "Content-Type: application/json" \
  -d '{"strategy_context": "Expand into East Africa over 2 years", "framework": "balanced-scorecard"}'
```

---

### `sub_workflow`

Run another saved pipeline as a single step (inputs as JSON object). Nesting up to 5 deep; the runner intercepts this capability in pipelines.

**Dependencies:** none

**Parameters (run):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `pipeline` | str | yes | `` | Saved pipeline name (data/pipelines/<name>.yaml) |
| `inputs` | str | no | `` | JSON object of workflow inputs for the sub-pipeline |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `subscription_radar`

Detect subscriptions/renewals/price changes from Gmail and report vendor, amount and date cues.

**Dependencies:** none

**Parameters (scan):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `max_messages` | int | no | `10` | Max messages to scan (1-25) |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `system_optimize`

Cross-platform laptop audit (memory, disk, battery, top processes, cache sizes) and safe optimization planning; purge_caches is dry-run by default and allowlist-scoped to regenerable cache dirs.

**Dependencies:** none

**Parameters (audit):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|


**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `telegram_notify`

Telegram bot notifications: send messages and approval requests with Approve/Reject inline buttons (decisions land via /api/telegram/webhook). Env: THUON_TELEGRAM_BOT_TOKEN, THUON_TELEGRAM_CHAT_ID.

**Dependencies:** none

**Parameters (notify):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `message` | str | yes | `` | Message text |
| `chat_id` | str | no | `` | Target chat id (defaults to THUON_TELEGRAM_CHAT_ID) |
| `approval_id` | str | no | `` | For approval method: approval id to render buttons for |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `transform`

Utility transforms (Zapier Formatter-style): text ops (trim/upper/lower/split/join/replace/extract), date ops (format/add_days/weekday/epoch), list ops (sort/reverse/unique/pluck/filter_eq/take).

**Dependencies:** none

**Parameters (text):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `value` | str | no | `` | Input value (or {steps.x.<key>}) |
| `op` | str | no | `trim` | Operation for the chosen method |
| `pattern` | str | no | `` | Regex (extract), strftime format (dates), or key-field value (filter_eq/take count) |
| `replacement` | str | no | `` | Replacement text for replace |
| `sep` | str | no | `,` | Separator for split/join |
| `key` | str | no | `` | Field name for lists sort/pluck/filter_eq |
| `days` | int | no | `0` | Days to add for dates.add_days |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `travel_brief`

Gather a live travel brief for a destination (weather forecast, currency/capital/population, sights, Wikipedia overview, passport visa note) from keyless public APIs; the compile method formats caller-supplied calendar events instead.

**Dependencies:** open-meteo, countriesnow, nominatim, wikipedia

**Parameters (brief):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `place` | str | yes | `` | Destination place (city/region/country) |
| `days` | int | no | `3` | Forecast days (1-7) |
| `passport` | str | no | `` | Passport country alpha-3 (KEN), alpha-2 (KE) or name, for the visa note |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker. The `compile` method (title/events/notes) formats caller-supplied calendar events into a day-grouped itinerary and is available via the Workflow Builder method picker.

### `usage_stats`

Per-capability usage rollups (count, errors, avg elapsed) over persisted capability runs.

**Dependencies:** none

**Parameters (summary):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `window_days` | int | no | `30` | Lookback window in days |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `vault_export`

Export decisions and recent runs into an Obsidian vault as Obsidian-flavoured markdown with wikilinks.

**Dependencies:** none

**Parameters (export):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `vault_path` | str | no | `` | Vault root (defaults to ~/src/pjs/work_docs if present) |
| `include_decisions` | str | no | `true` | true/false |
| `limit` | int | no | `100` | Max decisions exported |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `vector_search`

Semantic vector search over a collection, backed by an injected RAG engine or a local `chromadb` store. Returns ranked documents with text, score, metadata, and id; scores are normalised so higher is better (chroma L2 distances are inverted).

**Dependencies:** `rag_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `query` | str | yes | — | Search query text |
| `collection` | str | no | `'default'` | Collection to search |
| `max_results` | int | no | `10` | Maximum results |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `status` | str | `success` or `error` |
| `query` | str | Echo of the query |
| `collection` | str | Collection searched |
| `results` | list | Objects with `text`, `score`, `metadata`, `id` |
| `count` | int | Number of results |
| `error` | str | Failure reason (error) |

**Example:**
```bash
curl -X POST http://localhost:5000/api/vector_search \
  -H "Content-Type: application/json" \
  -d '{"query": "retention clauses in SaaS contracts", "max_results": 5}'
```


---

### `voice`

Unified voice: speak text with the pluggable TTS engines (core.tts auto-detect) and transcribe audio files locally-first (Cohere Nano via core.transcribe, openai-whisper fallback).

**Dependencies:** none

**Parameters (speak):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `text` | str | yes | `` | Text to speak (max 2000 chars) |
| `engine` | str | no | `` | TTS engine: edge-tts/gtts/pyttsx3/say/espeak-ng/espeak (auto-detects) |
| `voice` | str | no | `` | TTS voice name (engine-dependent) |
| `rate` | int | no | `0` | Speech rate offset (engine-dependent) |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `wait_node`

Timed wait step: pauses the pipeline for the given seconds (0-86400), then continues.

**Dependencies:** none

**Parameters (pause):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `seconds` | number | no | `0` | Seconds to wait |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `wearable_events`

Wearable micro-interaction events (watch/phone companions POST to /api/wearables/events): list/clear stored events and combined status. Event actions (capture/approve/dictate) execute at ingest.

**Dependencies:** none

**Parameters (list_events):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `limit` | int | no | `20` | Max events to return (1-200) |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `web_crawler`

Breadth-first crawler starting from a seed URL: fetches pages up to a limit, extracts title and visible text, and enqueues same-domain links (unless `same_domain=False`). Unreachable pages are skipped without aborting the crawl.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `seed_url` | str | yes | — | Starting URL |
| `max_pages` | int | no | `5` | Maximum pages fetched |
| `same_domain` | bool | no | `True` | Restrict to the seed domain |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `status` | str | `success` or `error` |
| `seed_url` | str | Starting URL |
| `pages` | list | Objects with `url`, `title`, `text`, `word_count` |
| `total_pages` | int | Pages fetched |
| `links_found` | int | Links discovered |
| `error` | str | Failure reason (error) |

**Example:**
```bash
curl -X POST http://localhost:5000/api/web_crawler \
  -H "Content-Type: application/json" \
  -d '{"seed_url": "https://example.com", "max_pages": 3}'
```


---

### `web_fetcher`

Fetches a URL and returns clean extracted text (via trafilatura), the page title, word count, and outbound links. A CSS `selector` narrows extraction to matching elements; raw HTML is returned when `extract_text` is false.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `url` | str | yes | — | URL to fetch |
| `extract_text` | bool | no | `True` | Clean article text (ignored when `selector` is set) |
| `selector` | str | no | `''` | CSS selector for focused extraction |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `status` | str | `success` or `error` |
| `url` | str | URL fetched |
| `title` | str | Page title |
| `text` | str | Extracted content |
| `word_count` | int | Words in `text` |
| `links` | list | Absolute outbound URLs |
| `error` | str | Failure reason (error) |

**Example:**
```bash
curl -X POST http://localhost:5000/api/web_fetcher \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com/blog/post"}'
```


---

### `webhook_trigger`

Webhook trigger node: in a pipeline the runner injects the incoming payload (workflow inputs, populated by POST /api/webhooks/<pipeline>) as this step result. Params: secret (optional X-Thuon-Webhook-Secret header check), respond (result|immediate).

**Dependencies:** none

**Parameters (receive):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `secret` | str | no | `` | Optional shared secret required in X-Thuon-Webhook-Secret header |
| `respond` | str | no | `result` | result = respond with run output; immediate = 202 ack, run in background |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `website_change_assembler`

Writes finalized page content (markdown with optional title/meta frontmatter) into the static site repo, or into `thuon_platform/data/website_output` when no repo is configured. It never commits or pushes — it returns the suggested commit message for a human to review and run.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `page_path` | str | no | `'/'` | URL path (`/`, `/about`, ...) |
| `optimized_content` | str | no | `''` | Markdown content for the page |
| `title_tag` | str | no | `''` | SEO title (frontmatter) |
| `meta_description` | str | no | `''` | SEO description (frontmatter) |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `files_written` | list | Absolute paths written |
| `change_summary` | str | Pages updated plus any per-page errors |
| `git_commit_message` | str | Suggested commit message |
| `repo_path` | str | Target repo path (or configured path) |

**Example:**
```bash
curl -X POST http://localhost:5000/api/website_change_assembler \
  -H "Content-Type: application/json" \
  -d '{"page_path": "/about", "optimized_content": "# About us\nWe build ...", "title_tag": "About | Acme", "meta_description": "Who we are."}'
```


---

### `website_content_auditor`

Fetches a page (trafilatura, falling back to requests + BeautifulSoup) and asks the model to critique content quality and SEO. Returns a structured audit with tone, keywords, readability/SEO issues, estimated freshness, and a 0-100 quality score; falls back to a minimal dict when the model emits no JSON.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `url` | str | yes | — | Page URL to audit |
| `page_path` | str | no | `'/'` | Path label passed to the model |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `current_content` | str | Cleaned readable page text |
| `word_count` | int | Word count |
| `tone` | str | `formal\|conversational\|technical\|marketing` |
| `top_keywords` | list | Top 5 keywords |
| `readability_issues` | list | Jargon, passive voice, long sentences, ... |
| `seo_issues` | list | Missing keywords, thin content, ... |
| `last_updated_est` | str | Best guess at last update |
| `content_gaps` | list | Topics that should be present |
| `overall_quality_score` | int | 0-100 |

**Example:**
```bash
curl -X POST http://localhost:5000/api/website_content_auditor \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com/services"}'
```


---

### `website_gap_analyzer`

Compares a page's current content against search-derived industry context and the company's capabilities, producing a prioritized list of missing topics, stale claims, SEO gaps, and competitor advantages. Uses `validated_llm_call`; on parse failure it returns empty lists with the raw text in `improvement_priority`.

**Dependencies:** `ai_engine`, `search_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `current_content` | str | yes | — | Existing page text |
| `target_audience` | str | no | `''` | Audience (defaults to business decision makers) |
| `page_path` | str | no | `'/'` | Page path, used in the competitor search query |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `missing_topics` | list | Important topics absent from the page |
| `outdated_claims` | list | Statements that may be stale |
| `seo_gaps` | list | Keywords/topics to target |
| `competitor_advantages` | list | Things competitors cover that you don't |
| `improvement_priority` | list | Top 5 changes ordered by impact |
| `recommended_structure` | list | Suggested section order |
| `value_propositions_to_add` | list | Strengths not yet highlighted |

**Example:**
```bash
curl -X POST http://localhost:5000/api/website_gap_analyzer \
  -H "Content-Type: application/json" \
  -d '{"current_content": "# Consulting\nWe help teams ...", "target_audience": "CTOs"}'
```


---

### `website_section_writer`

Rewrites or creates conversion-focused copy for a page or section, incorporating improvement notes, company context, audience, and tone. Returns structured JSON with the new markdown, a change summary, keywords, and headline suggestions; falls back to raw model text if JSON parsing fails.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `section_name` | str | yes | — | Page or section to write |
| `current_content` | str | no | `''` | Existing copy to improve |
| `improvements` | list | no | `[]` | Improvement notes to apply |
| `target_audience` | str | no | `''` | Audience (defaults to business decision makers) |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `new_content` | str | Rewritten markdown |
| `change_summary` | str | What changed and why |
| `seo_keywords` | list | Keywords naturally incorporated |
| `word_count` | int | Length of the new copy |
| `headline` | str | Proposed H1 |
| `subheadline` | str | Supporting H2/tagline |

**Example:**
```bash
curl -X POST http://localhost:5000/api/website_section_writer \
  -H "Content-Type: application/json" \
  -d '{"section_name": "pricing hero", "current_content": "Our plans ...", "target_audience": "startup founders"}'
```


---

### `website_seo_optimizer`

Rewrites page content with SEO improvements and generates metadata: title tag, meta description, heading structure, schema suggestion, canonical URL, and Open Graph fields. Falls back to the original content with empty metadata if the model doesn't return JSON.

**Dependencies:** `ai_engine`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `content` | str | yes | — | Page content to optimize |
| `page_path` | str | no | `'/'` | Page path |
| `target_keywords` | list | no | `[]` | Keywords to target |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `optimized_content` | str | SEO-improved markdown |
| `title_tag` | str | 50-60 char title with primary keyword |
| `meta_description` | str | 150-160 char description |
| `heading_structure` | list | `[{level, text}]` |
| `schema_markup_suggestion` | str | Recommended schema type |
| `canonical_url` | str | Canonical URL path |
| `og_title` | str | Open Graph title |
| `og_description` | str | Open Graph description |

**Example:**
```bash
curl -X POST http://localhost:5000/api/website_seo_optimizer \
  -H "Content-Type: application/json" \
  -d '{"content": "# Cloud security\nWe protect ...", "page_path": "/cloud-security", "target_keywords": ["cloud security", "SOC 2"]}'
```


---

### `weekly_review_generator`

Builds an executive weekly review by pulling context from the RFP tracker, task store, calendar, memory store, decisions/obligations, life commitments (habits, meeting follow-ups, bills, latest proactive scan), and company profile, then having the model synthesize a structured JSON report. No input is required; `week_ending` defaults to the most recent Friday. Every data source is best-effort, so missing stores simply drop out of the context.

**Dependencies:** `ai_engine`, `company_profile`

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `week_ending` | string | no | `''` | ISO date; empty → last Friday |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `week_ending` | str | Week-ending date |
| `headline` | str | One-sentence characterization of the week |
| `wins` | list | Notable achievements |
| `pipeline` | dict | `summary`, `active_rfps`, `upcoming_deadlines`, `opportunities_added`, `opportunities_advanced` |
| `tasks` | dict | `completed_this_week`, `overdue`, `due_next_week`, `top_priorities` |
| `upcoming_key_dates` | list | `{date, event, action_required}` |
| `risks_and_blockers` | list | `{risk, severity, mitigation}` |
| `focus_next_week` | list | Top 3 priorities |
| `metrics_snapshot` | dict | `rfps_active`, `tasks_pending`, `tasks_overdue`, `days_until_next_deadline` |
| `notes` | str | Additional observations |

If JSON parsing fails, only `headline` and `notes` are returned.

**Example:**
```bash
curl -X POST http://localhost:5000/api/weekly_review_generator \
  -H "Content-Type: application/json" \
  -d '{}'
```


---

### `whatsapp`

WhatsApp messaging via the official Meta Cloud API: send text messages to phone numbers (THUON_WHATSAPP_TOKEN, THUON_WHATSAPP_PHONE_ID). Inbound events arrive at /api/whatsapp/webhook (HMAC-verified, fail-closed without THUON_WHATSAPP_APP_SECRET).

**Dependencies:** none

**Parameters (send_text):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `to` | str | yes | `` | Recipient phone number (E.164, + optional) |
| `message` | str | yes | `` | Message text (max 4096 chars) |

**Output schema:** structured dict result (see capability method); connector caps expose further methods in the Workflow Builder method picker.

### `whisper_transcriber`

Transcribes an audio or video file with OpenAI Whisper, returning the full transcript, detected language, timestamped segments, and duration. Language can be forced; model size trades speed for accuracy. Missing dependency or file path returns an error object rather than raising.

**Dependencies:** none

**Parameters:**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `file_path` | str | yes | — | Path to the audio/video file |
| `language` | str | no | `''` | BCP-47 code to force; empty → auto-detect |
| `model_size` | str | no | `'base'` | `tiny`, `base`, `small`, `medium`, `large` |

**Output schema:**

| Key | Type | Description |
|---|---|---|
| `status` | str | `success` or `error` |
| `file_path` | str | File transcribed |
| `text` | str | Full transcript |
| `language` | str | Detected/forced language |
| `segments` | list | `{start, end, text}` per segment |
| `duration_seconds` | float | Derived from the last segment's end |
| `model_size` | str | Model used |
| `error` | str | Failure reason (error) |

**Example:**
```bash
curl -X POST http://localhost:5000/api/whisper_transcriber \
  -H "Content-Type: application/json" \
  -d '{"file_path": "/data/calls/discovery-call.mp3", "model_size": "small"}'
```

### `zoom_meetings`

Two-way Zoom connector over server-to-server OAuth
(`THUON_ZOOM_ACCOUNT_ID/CLIENT_ID/CLIENT_SECRET`, or a preset
`THUON_ZOOM_ACCESS_TOKEN`): list/get/create/delete meetings (create returns
`join_url`) and list cloud recordings. Google Meet lives on
`google_workspace.calendar_create_meeting/list_meetings` (Calendar
conferenceData); Teams online meetings on `microsoft_graph`
(OnlineMeetings.ReadWrite).

**Dependencies:** none (requests)

**Parameters (list_meetings):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `user_id` | str | no | `'me'` | Zoom user id |
| `type` | str | no | `'scheduled'` | scheduled \| live \| upcoming |
| `page_size` | int | no | `30` | 1-300, clamped |

**Output schema:** pass-through Zoom payloads on success (`meetings`, `join_url`, `id`); `{status: error, error, retry_after?}` on failure.


### `expiry_radar`

Expiry radar over the shared deadlines store: track passports, licences, insurance, warranties and other dated documents; `radar` surfaces overdue and due-soon items.

**Dependencies:** none

**Parameters (radar):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `days` | str | no | `30` | Window in days (overdue always included) |

**Output schema:** `{status, days, count, overdue_count, items}`; other methods: `add_expiry`, `list_expiries`, `mark_done`, `delete_expiry` (Workflow Builder method picker).

### `spaced_repetition`

SM-2 spaced repetition over notebook flashcards: import cards (CSV from notebook.flashcards or JSON), due queue, again/hard/good/easy grading with easiness/interval adaptation, retention stats.

**Dependencies:** none

**Parameters (due):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `limit` | str | no | `20` | Max due cards to return |

**Output schema:** `{status, count, cards}`; other methods: `import_cards`, `review`, `list_cards`, `stats`.

### `price_watch`

Price watch: watch product pages by URL with an optional target price; checks record price history and alert on target reached or >=10% drops. Fetches go through the SSRF-checked requester.

**Dependencies:** none

**Parameters (watch_product):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `name` | str | yes | `` | Product/display name |
| `url` | str | yes | `` | Product page URL (http/https) |
| `target_price` | str | no | `` | Optional alert threshold price |

**Output schema:** watched row on create; `check_prices` returns `{checked, results, alerts}`; also `list_watches`, `price_history`, `delete_watch`.

### `watch`

Standing watch responsibilities: a mandate over KB sources or a scoped Gmail filter (`source_kind=gmail` + `gmail_query` — only matching mail is ever retrieved; source failures never advance the baseline), checked on demand, alerting only when source state changes (diff vs last run, hash-compared). Read-only discovery; alerts publish to the notification bus.

**Dependencies:** ai_engine (optional; extractive fallback)

**Parameters (list_watches):** none

**Output schema:** `{status, count, watches}`; other methods: `create_watch`, `run_watch`, `delete_watch`.


### `personal_crm`

Personal CRM over the shared people graph: people, relations, birthdays, last-contact tracking, gift ideas + given/received gift journal, occasion radar (also in proactive scan + daily brief), commitments/open loops and overdue-contact surfacing.

**Dependencies:** none

**Parameters (occasions):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `days` | str | no | `30` | Occasion window in days |

**Output schema:** `{status, days, count, people}`; other methods: `add_person`, `list_people`, `log_interaction`, `add_gift_idea`, `log_gift`, `gift_history`, `add_commitment`, `list_commitments`, `complete_commitment`, `communication_digest`, `overdue_contacts`.

### `household`

Household entity: members, profile facts (dietary/allergy, address, preferences) and assets (vehicles, pets, policies, appliances) other life capabilities key off.

**Dependencies:** none

**Parameters (summary):** none (full picture returned)

**Output schema:** `{status, facts, members, assets}`; other methods: `set_fact`, `add_member`, `add_asset`, `list_assets`.

### `agent_notes`

Per-scope agent notes: living notes per watch/capability/global scope (decisions, preferences, run summaries), searchable and individually deletable.

**Dependencies:** none

**Parameters (list_notes):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `scope` | str | no | `` | Scope filter (empty for all) |
| `limit` | str | no | `20` | Max notes |

**Output schema:** `{status, count, notes}`; other methods: `add_note`, `search_notes`, `delete_note`.


### `skill_bundle`

Shareable skill bundles: export sets of skills (SKILL.md + manifest) as one zip under data/exports/skill-bundles/, import bundles back into data/skills/ with traversal guards, list exported bundles.

**Dependencies:** none

**Parameters (export_bundle):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `names` | str | no | `` | Comma-separated skill names; empty exports all |

**Output schema:** `{status, path, skills, count}`; other methods: `import_bundle`, `list_bundles`.


### `finance_ledger`

Persisted finance ledger: import CSV/M-Pesa statements (deduped), manual + natural-language entry, receipt capture, budgets with variance alerts, debt payoff projection, savings goals, cashflow forecast.

**Dependencies:** none

**Parameters (summary):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `month` | str | no | `` | Month YYYY-MM (default current) |

**Output schema:** `{status, month, totals, balance, budgets, goals, debt_total, forecast}`; other methods: `import_csv`, `import_mpesa`, `capture_receipt`, `add_transaction`, `natural_entry`, `list_transactions`, `set_budget`, `budget_status`, `add_debt`, `debt_plan`, `add_goal`, `contribute_goal`, `forecast`.


### `github`

GitHub via REST (env token THUON_GITHUB_TOKEN only): notifications, issues, pull requests, Actions workflow runs, and an activity digest for inbox triage.

**Dependencies:** none (requests)

**Parameters (activity_digest):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `limit` | str | no | `20` | Max items per leg |

**Output schema:** `{status, legs, errors, total_items}`; other methods: `notifications`, `list_issues`, `list_prs`, `workflow_runs`.


### `journal`

Journal: morning/evening/free reflection entries with mood; week review rollups (counts by kind/mood, days covered).

**Dependencies:** none

**Parameters (week_review):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `days` | str | no | `7` | Review window in days |

**Output schema:** `{status, entries, count, by_kind, by_mood, days_covered}`; other methods: `add_entry`, `recent`.

### `skill_tree`

Skill tree over the registry: skills grouped by category with counts, and learning paths (related skills toward a goal skill).

**Dependencies:** none

**Parameters (tree):** none

**Output schema:** `{status, total, categories}`; other method: `learning_path`.


### `knowledge_graph`

Knowledge graph over the KB: deterministic entity extraction (names, acronyms, contacts, sources), mentions per chunk, co-occurrence relatedness, and cross-source duplicate groups.

**Dependencies:** none

**Parameters (stats):** none

**Output schema:** `{status, entities, mentions, by_type}`; other methods: `build_graph`, `entity`, `related`, `list_entities`, `duplicate_groups`.

### `federated_search`

Federated search: one query across the KB (hybrid BM25+vector) and the web, RRF-merged with kb/web provenance tags.

**Dependencies:** search_engine

**Parameters (search):**

| Name | Type | Required | Default | Notes |
|---|---|---|---|---|
| `query` | str | no | `` | Query |
| `limit` | str | no | `10` | Max merged results |
| `include_web` | str | no | `true` | Include web leg |

**Output schema:** `{status, query, count, results, errors}` with per-result `source` tags.


### `health`

Health stack: medication schedule + dose adherence, symptom diary/timeline, appointment prep packs (incl. lab flags + due screenings), workout and meal logging, weekly coach summary. Local-first.

**Dependencies:** none

**Parameters (health_summary):** none

**Output schema:** `{status, doses_due_today, medications_due, adherence_7d, symptoms_7d, workout_minutes_7d, next_appointments}`; other methods: `add_medication`, `list_medications`, `log_dose`, `adherence`, `log_symptom`, `symptom_timeline`, `add_appointment`, `appointment_prep`, `log_workout`, `log_meal`, `weekly_coach`.


### `ontology`

Ontology services over the KB: typed relation extraction (is-a, works-at, located-in, acquired, founded-by, ceo-of), conflict detection, and knowledge packs (named entity sets).

**Dependencies:** none

**Parameters (types):** none

**Output schema:** `{status, entity_types, predicates, relations}`; other methods: `build_ontology`, `entity_relations`, `conflicts`, `create_pack`, `list_packs`, `pack_chunks`, `stats`.


### `accounting`

Comprehensive double-entry accounting: chart of accounts, balanced journal entries, trial balance, income statement, balance sheet and cashflow statement, bridged idempotently from the finance ledger. `position()` answers "what is my current financial position?" (cash, assets, liabilities, net worth, debts, goals, forecast).

**Dependencies:** none

**Parameters (types):** month/sync_ledger/as_of for `position`

**Output schema:** `{status, cash_balance, debt_total, balance_sheet, income_statement, cashflow, forecast}`; other methods: `seed_chart`, `add_account`, `post_entry`, `trial_balance`, `income_statement`, `balance_sheet`, `cashflow_statement`, `post_ledger_transactions`, `account_balances`.


### `recommend_framework`

Recommend strategic frameworks for a decision (deterministic scoring over the 110-framework catalog triggers/tags/archetypes), and run deterministic frameworks (BCG, Porter Five Forces, Ansoff, VRIO, SWOT, EFE/IFE/GE weighted matrices) from typed JSON inputs.

**Dependencies:** none

**Parameters (types):** context/decision_type/reversibility/limit for `recommend`

**Output schema:** `{status, count, frameworks}`; `run` returns `{status, framework_id, mode, result|text, missing_inputs}`.


### `big_decision`

Frame a consequential decision: recommend frameworks, run deterministic ones (BCG/Porter/Ansoff/VRIO/SWOT/weighted matrices) from typed inputs, optionally add an AI pre-mortem, record the decision with forecast + review date + framework ids, and spawn tracked obligations.

**Dependencies:** none

**Parameters (types):** decision/deadline/reversibility/decision_type/options/inputs/forecast_pct/expected_outcome/obligations for `frame`

**Output schema:** `{status, decision_id, decision, recommendations, framework_runs, narrative, obligations_created, missing_inputs, review_at}`.

### `meal_planner`

Meal planner: recipe vault (ingredients as `name:qty:unit; ...`), deterministic week-plan suggestions by tag/slot, and a pantry-aware grocery list — planned servings scale ingredients, duplicates merge, pantry stock (same name+unit) is subtracted, free-text meals are reported unresolved.

**Dependencies:** none

**Parameters (summary):** `add_recipe(name, ingredients, servings, tags, meals, instructions)`, `plan_meal(date, meal, recipe_id|free_text, servings)`, `suggest_week(start_date, tags, servings)`, `week_plan(start_date, days)`, `grocery_list(start_date, days)`, `set_pantry(name, qty, unit)`, `list_pantry()`.

**Output schema:** `{status, items:[{name, unit, qty, pantry_qty, to_buy, used_in}], unresolved_meals, fully_stocked}` for `grocery_list`.

### `habit_tracker`

Habit tracker: habits with weekly targets, dated check-ins (backfill allowed, future dates refused), current/best streaks and 7/28-day adherence; due-today list feeds daily_brief's habits section.

**Dependencies:** none

**Parameters (summary):** `create_habit(name, target_per_week, unit)`, `check_in(habit, date, value, note)`, `list_habits()`, `habit_stats(habit, days)`, `due_today()`.

**Output schema:** `{status, habits:[{name, target_per_week, current_streak, best_streak, checked_today, adherence_7d, adherence_28d}], due_today}`.

### `recipe_vault`

Recipe vault: save recipes from URLs (schema.org JSON-LD preferred; pages without JSON-LD are vaulted raw, never fabricated) or pasted Ingredients/Instructions text. Normalized recipes land in meal_planner with source provenance kept in the vault.

**Dependencies:** none

**Parameters (summary):** `save_url(url)`, `save_text(title, text)`, `list_saved(limit)`, `get_saved(saved_id)`.

**Output schema:** `{status, saved_id, title, recipe_id, normalized}`.

### `fridge_expiry`

Fridge/pantry/freezer stock expiry: physical food items with quantities, locations (fridge/freezer/pantry/counter) and opened/expiry dates; radar buckets expired/expiring-soon/unknown with use-first ordering, plus use/dispose accounting. Distinct from `expiry_radar` (documents/deadlines).

**Dependencies:** none

**Parameters (summary):** `add_item(name, expires_on, location, qty, unit, opened_on, notes)`, `list_items(location, soon_days)`, `radar(days)`, `use_item(item_id, qty)`, `dispose_item(item_id)`.

**Output schema:** `{status, expired_count, expiring_count, unknown_count, expired, expiring_soon, use_first, unknown}` for `radar`.

### `workout_planner`

Workout planner: exercise library (muscle/equipment) and deterministic weekly plans by goal (strength/hypertrophy/endurance/general), equipment and time budget — muscle-group rotation, set counts fitted to ~4 min/set, bodyweight always eligible. Done-tracking with week summary; ad-hoc logging remains in `health`.

**Dependencies:** none

**Parameters (summary):** `add_exercise(name, muscle, equipment, kind)`, `list_exercises(muscle, equipment)`, `generate_week(start_date, goal, days_per_week, minutes, equipment, focus)`, `week_plan(start_date, days)`, `mark_done(entry_id, done)`, `week_summary(start_date, days)`.

**Output schema:** `{status, count, entries}` / summary `{entries, done_entries, completion, total_sets, done_sets, estimated_minutes}`.

### `nutrition_log`

Nutrition log: macro-structured meal diary (calories/protein/carbs/fat per entry, unknown stays unknown), daily targets with remaining/pct-of-target, day and week summaries, and photo entries via vision caption (caption stored verbatim; macros only when user-supplied, never inferred).

**Dependencies:** none

**Parameters (summary):** `log_meal(text, meal_type, date, calories, protein, carbs, fat, photo_path)`, `estimate_from_photo(photo_path, meal_type, date, calories, protein, carbs, fat)`, `day_summary(date)`, `week_summary(end_date, days)`, `set_targets(calories, protein)`, `list_entries(date)`.

**Output schema:** `{status, date, entry_count, calories, protein, carbs, fat, vs_targets}` for `day_summary`.

### `home_maintenance`

Home maintenance schedules: recurring service jobs per appliance/system (boiler, HVAC filter, alarms) with interval-based next-due tracking, overdue/due-today/due-soon radar, completion history with costs and spend totals.

**Dependencies:** none

**Parameters (summary):** `add_schedule(name, interval_days, category, last_done, next_due, notes)`, `log_completion(name, date, cost, notes)`, `list_schedules(category)`, `radar(days)`, `history(name, limit)`, `spend(days)`.

**Output schema:** `{status, overdue_count, due_today_count, due_soon_count, overdue, due_today, due_soon}` for `radar`.

### `insurance_vault`

Insurance vault: policies by kind (health/auto/home/life/travel/device/income) with insurer, premium and renewal date; claims log (filed/approved/denied/paid); renewal radar (lapsed/renewing-soon/unknown), annualized premium summary and coverage-gap check. No credential fields by design.

**Dependencies:** none

**Parameters (summary):** `add_policy(name, kind, insurer, policy_no, premium, premium_period, renewal_date, coverage_notes, document_path)`, `log_claim(policy, date, amount, status, description)`, `list_policies(kind)`, `list_claims(policy, limit)`, `renewal_radar(days)`, `premium_summary()`, `coverage_gaps(required)`.

**Output schema:** `{status, lapsed_count, renewing_soon_count, unknown_count, lapsed, renewing_soon, unknown_renewal}` for `renewal_radar`.

### `pet_care`

Pet care: pet profiles (species/breed/birth/vet), health-event timeline (vet visits, vaccinations, medication, weight), recurring care tasks (flea treatment, grooming) with overdue/due-soon radar and stale-vet flags (>12 months since last vet visit).

**Dependencies:** none

**Parameters (summary):** `add_pet(name, species, breed, birth_date, vet, notes)`, `log_event(pet, kind, date, weight, notes)`, `pet_history(pet, limit)`, `add_task(pet, task, interval_days, last_done, next_due)`, `complete_task(pet, task, date)`, `list_pets()`, `radar(days)`.

**Output schema:** `{status, overdue_count, due_soon_count, stale_vet_count, overdue_tasks, due_soon_tasks, stale_vet}` for `radar`.

### `school_radar`

School radar: explicit term date ranges (with overlap refusal and in-term/holiday status incl. days to next term), per-child key dates (exams, meetings, form deadlines, trips, sports) with completion flags, and an upcoming/overdue radar.

**Dependencies:** none

**Parameters (summary):** `add_event(title, date, child_name, category, location, notes)`, `list_events(child_name, category, include_done)`, `complete_event(event_id, done)`, `add_term(name, start_date, end_date)`, `term_status()`, `radar(days)`.

**Output schema:** `{status, in_term, term, next_term, upcoming, overdue}` for `radar`.

### `language_tutor`

Language tutor: target-language vocabulary (term/translation/pronunciation/example) with mastery progression (new→learning→known→mastered, demoted on wrong answers), deterministic seeded multiple-choice quizzes, due-word practice lists and goal/progress tracking. Complements the generic SM-2 `spaced_repetition` cap.

**Dependencies:** none

**Parameters (summary):** `add_word(language, term, translation, pronunciation, example, level)`, `list_words(language, mastery)`, `due_words(language, limit)`, `quiz(language, n, seed)`, `submit_answers(answers)` (`word_id=chosen_id,...`), `set_goal(language, daily_goal, level)`, `progress(language)`.

**Output schema:** `{status, count, questions:[{word_id, term, options, option_texts}]}` for `quiz`; `{score, correct_count, results}` for `submit_answers`.

### `teach_back`

Teach-back (Feynman technique): grades a spoken/typed explanation of a topic against source material (provided, or retrieved from the KB by topic) using deterministic scoring — concept coverage, undefined-jargon detection, structure (intro/example/closing) — with explicit gaps, optional injected-AI critique, persisted attempts and per-topic progress trends.

**Dependencies:** none

**Parameters (summary):** `grade(topic, explanation, source_text, save)`, `list_attempts(topic, limit)`, `progress(topic)`.

**Output schema:** `{status, coverage, jargon_score, structure, overall, verdict, covered_concepts, missing_concepts, undefined_jargon, gaps[, ai_feedback, attempt_id]}`.

### `reading_queue`

Reading queue: read-later triage over saved links — manual add (URL-deduped) or bulk Chrome-bookmark import via `bookmark_import` parsing, priority-ordered next-up list (reading before queue, priority, then age), queue→reading→done/archived lifecycle with timestamps, and aging/completion stats.

**Dependencies:** none

**Parameters (summary):** `add_item(url, title, tags, priority, est_minutes)`, `import_bookmarks(file_path, limit)`, `next_up(limit)`, `list_items(status, limit)`, `set_status(item_id, status)`, `stats()`.

**Output schema:** `{status, total, by_status, oldest_queued_days, done_last_7d}` for `stats`.

### `bill_calendar`

Bill calendar: recurring bills (rent, utilities, subscriptions) with amounts/currency, autopay flags, day-anchored monthly/quarterly/annual schedules (month-end clamped), a payment ledger that advances from the schedule anchor, an overdue/due-soon radar with known-amount window totals (unknown amounts reported, never estimated), and email harvesting (`ingest_email`: From/Subject headers, largest amount, due-marker-anchored due date; no due date → refused, never guessed; duplicate names deduped).

**Dependencies:** none

**Parameters (summary):** `add_bill(name, amount, currency, category, day_of_month, recurrence, autopay, next_due, notes)`, `ingest_email(email_text, name, category, recurrence, autopay)`, `sync_reminders(days)` (creates deduped deadline reminders for bills due within the window), `mark_paid(name, date, amount, method, notes)`, `list_bills()`, `payment_history(name, limit)`, `radar(days)`.

**Output schema:** `{status, overdue_count, due_today_count, due_soon_count, window_total_known, window_unknown_amount, overdue, due_today, due_soon}` for `radar`.

### `receipt_vault`

Receipt vault: purchase receipts (manual entry, photo OCR, or email ingestion with From/Subject/Date header parsing and order-reference extraction — unknown stays unknown) with computed warranty-expiry and return-window deadlines, an expiring/closing radar, and per-currency/vendor spend summaries.

**Dependencies:** none

**Parameters (summary):** `add_receipt(vendor, date, total, currency, items_text, photo_path, warranty_days, return_days, notes)`, `scan_photo(photo_path, vendor, warranty_days, return_days)`, `ingest_email(email_text, vendor, warranty_days, return_days)`, `list_receipts(vendor, limit)`, `radar(days)`, `spend_summary(days)`.

**Output schema:** `{status, counts, warranty_expiring, return_closing_soon, ...}` for `radar`.

### `pantry_scan`

Pantry scan: fridge/pantry photo (vision caption) or pasted shelf text → lexicon-detected grocery items with adjacent quantities, merged into `fridge_expiry` stock (same name/location/unit/expiry sums quantities). Raw caption is kept for audit; zero detections reported honestly.

**Dependencies:** none

**Parameters (summary):** `scan_photo(photo_path, location, expiry_days)`, `scan_text(text, location, expiry_days)`.

**Output schema:** `{status, detected, added:[{name, qty, unit, merged, id}], raw_caption}`.

### `meeting_followthrough`

Meeting follow-through: meetings with owned, dated action items; overdue/due-soon/unowned radar; deterministic nudge composition with per-action reminder counts, optionally published to the notification bus with `nudge(action_id, notify=true)`; overdue actions escalate into `situation_picture`.

**Dependencies:** none

**Parameters (summary):** `add_meeting(title, date, notes)`, `add_action(text, meeting, owner, due_date)`, `list_actions(status, owner)`, `radar(days)`, `nudge(action_id, notify)`, `complete_action(action_id, status)`.

**Output schema:** `{status, open_count, overdue_count, due_soon_count, unowned_count, overdue, due_soon, unowned}` for `radar`.

### `scheduler_assistant`

Scheduler assistant: proposes meeting times across the shared calendar (timed events block 60 min, all-day events block the day) plus manually added external busy blocks. Slots rank by timezone fairness — participant-hours outside 08:00–20:00 local — then earliest.

**Dependencies:** none

**Parameters (summary):** `add_busy(start_at, end_at, label)`, `list_busy()`, `find_slots(start_date, days, duration_minutes, participants, limit, include_weekends)` with participants as `Name:+HH:MM,...`.

**Output schema:** `{status, count, participants, slots:[{start_utc, end_utc, fairness_penalty, local_times}]}`.

### `flight_price_watch`

Flight price watch: route+date fare watches sharing the `price_watch` substrate, with injected-fetcher polling (errors recorded per watch — no fares invented when no fetcher is configured), manual fare recording, last/best price tracking and below-target alerts.

**Dependencies:** none

**Parameters (summary):** `add_watch(origin, destination, depart_date, return_date, currency, target_price, cabin)`, `record_price(watch_id, price, airline)`, `check_watches()`, `list_watches()`, `price_history(watch_id, limit)`, `delete_watch(watch_id)`.

**Output schema:** `{status, checked, results, alerts}` for `check_watches`.

### `recording_to_notes`

Recording to notes: one-shot glue — local Cohere Transcribe 2 Nano transcription → action_extract (LLM when available, deterministic heuristics offline) → follow-ups filed into `meeting_followthrough` with relative due phrases resolved to dates; transcripts archived with extraction counts.

**Dependencies:** none

**Parameters (summary):** `process_recording(audio_path, title, create_tasks)`, `process_text(transcript, title, create_tasks)`, `list_recordings(limit)`, `get_recording(recording_id)`.

**Output schema:** `{status, recording_id, meeting_id, actions, decisions, commitments, tasks_filed}`.

### `hosting_planner`

Hosting planner: gatherings with guest lists and RSVP tracking (invited/accepted/declined/maybe, plus-ones, confirmed headcount), deterministic invite-text composition, and menu items linkable to `meal_planner` recipes.

**Dependencies:** none

**Parameters (summary):** `create_event(title, date, location, expected_guests, notes)`, `add_guest(event_id, name, contact, plus_ones)`, `set_rsvp(guest_id, status, plus_ones)`, `guest_list(event_id)`, `invite_text(guest_id)`, `add_menu_item(event_id, text, kind, recipe_id)`, `menu(event_id)`, `list_events(limit)`.

**Output schema:** `{status, guest_count, by_status, confirmed_headcount, expected_guests, menu}` for `guest_list`.

### `inbox_triage`

Inbox triage: deterministic priority scoring over ingested mail (urgency language, direct questions, VIP senders, newsletter/promotion markers, waiting age) with high/medium/low/newsletter buckets and stored reasons; template draft replies per bucket; new→triaged→done/archived lifecycle. Sending stays with connectors caps.

**Dependencies:** none

**Parameters (summary):** `ingest_inbox(limit, vip_senders)`, `add_message(subject, sender, snippet, message_id, vip_senders)`, `list_items(bucket, status, limit)`, `draft_reply(item_id)`, `set_status(item_id, status)`, `stats()`.

**Output schema:** `{status, added, skipped_duplicates}` / items `[{msg_key, subject, sender, score, bucket, reasons, draft}]`.

### `focus_blocks`

Focus blocks: calendar timeboxing from task estimates — tasks (explicit `Title|estimate_min|due|priority` specs or pulled from the task store) are split into focus blocks and placed into free gaps inside a work window, never past their due dates; unscheduled remainder reported, blocks tracked planned/done/skipped.

**Dependencies:** none

**Parameters (summary):** `plan_day(tasks, date, block_minutes, work_start, work_end, horizon_days)`, `plan_from_tasks(date, estimate_minutes, block_minutes)`, `list_blocks(date)`, `mark_block(block_id, status)`, `day_summary(date)`.

**Output schema:** `{status, planned, blocks, unscheduled}` for planning methods.

### `trip_expenses`

Trip expenses: shared trip costs recorded by payer and split among travellers (optionally linked to `receipt_vault` receipts), with per-currency totals and deterministic greedy settlement transfers.

**Dependencies:** none

**Parameters (summary):** `add_expense(trip, amount, paid_by, title, currency, split_among, date, category, receipt_id)`, `list_expenses(trip, limit)`, `list_trips()`, `summary(trip)`.

**Output schema:** `{status, expense_count, by_currency, by_category, by_payer, settlements}`.

### `local_services`

Local services directory: vetted tradespeople by trade/area with contact details, job history (costs, 1–5 ratings) and deterministic recommendations (vetted first, then average rating, then jobs done; unrated providers show no invented rating).

**Dependencies:** none

**Parameters (summary):** `add_provider(name, trade, contact, area, vetted, notes)`, `log_job(provider, description, date, cost, rating)`, `list_providers(trade)`, `recommend(trade, area, limit)`, `provider_history(name)`.

**Output schema:** `{status, count, providers:[{name, trade, vetted, jobs, total_spent, avg_rating}]}`.

### `energy_dashboard`

Energy dashboard: utility readings (electricity/water/gas/solar) with usage and cost, period-over-period trends, cost-per-unit, and spike flags (>30% above the trailing three-reading mean). Missing costs stay unknown.

**Dependencies:** none

**Parameters (summary):** `add_reading(utility, date, usage, unit, cost, currency, notes)`, `trend(utility)`, `list_readings(utility)`, `summary()`.

**Output schema:** `{status, readings, points:[{usage, delta, delta_pct, cost_per_unit, spike}], total_cost_known, spike_count}` for `trend`.

### `assets_register`

Assets register: owned items with purchase price/date, warranty deadlines (from months or explicit date), linked `receipt_vault` receipts, service history with costs, ownership status, and a warranty radar (expiring/expired/unknown) with purchase-value totals per currency.

**Dependencies:** none

**Parameters (summary):** `add_asset(name, category, serial, purchase_date, purchase_price, currency, warranty_months, warranty_until, receipt_id, location, notes)`, `list_assets(status)`, `set_status(asset_id, status)`, `log_service(asset_id, description, date, cost)`, `service_history(asset_id)`, `radar(days)`.

**Output schema:** `{status, owned_count, warranty_expiring, warranty_expired, unknown_warranty, purchase_value_by_currency}` for `radar`.

### `screening_radar`

Screening radar: per-person vaccinations and health screenings (flu, dental, checks) with interval-based due dates, completion logging that advances the next due date, and an overdue/due-soon/unknown radar. Items without dates stay unknown.

**Dependencies:** none

**Parameters (summary):** `add_screening(person, name, interval_days, last_done, next_due, provider, notes)`, `log_done(screening_id, date, provider, notes)`, `list_screenings(person)`, `history(screening_id)`, `radar(days)`.

**Output schema:** `{status, counts:{overdue, due_soon, unknown}, overdue, due_soon, unknown}` for `radar`.

### `lab_trends`

Lab trends: longitudinal lab results per person/test (value, unit, reference range as recorded) with first→latest deltas, min/max/average, latest-flag (low/in_range/high/unknown — never invented without a recorded range), and an out-of-range view.

**Dependencies:** none

**Parameters (summary):** `add_result(person, test_name, value, date, unit, ref_low, ref_high, source, notes)`, `trend(person, test_name)`, `list_tests(person)`, `out_of_range(person)`.

**Output schema:** `{status, readings, first, latest, delta_first_to_latest, latest_flag, points}` for `trend`.

### `review_evidence`

Review evidence: performance-review packs by period from manually recorded evidence items plus deduped imports from `decision_log` (rationale/outcome/actual carried into the pack), grouped by category with a deterministic text rendering that only restates recorded items.

**Dependencies:** none

**Parameters (summary):** `add_item(period, title, category, detail, date)`, `import_decisions(period, limit)`, `list_items(period, limit)`, `list_periods()`, `pack(period)`.

**Output schema:** `{status, period, item_count, by_category, items, pack_text}` for `pack`.

### `proactive_scan`

Proactive scan: scheduled read-only sweep across every life radar (fridge expiry, bills, meeting follow-through, insurance lapses, school dates, pet tasks/vet staleness, home maintenance, screenings, inbox priority, asset warranties, lab flags, habit due-today, energy spikes, stale grocery items, deadlines, stale reading queue, budget alerts + negative balance, flight fare drops, receipt warranties, hosting RSVPs, missed workouts, nutrition over target, unsettled trip balances, unplanned meals today, due watches) producing severity-ranked findings, with per-source failure isolation and recorded scan runs.

**Dependencies:** none

**Parameters (summary):** `run_scan()`, `list_scans(limit)`, `latest_scan()`.

**Output schema:** `{status, scan_id, findings_count, by_severity, findings:[{kind, severity, message, source}]}`.

### `grocery_list`

Grocery list: persistent shopping lists (deduped by name+unit while pending) importable from `meal_planner` computed lists (pantry-covered items excluded), with check-off that can transfer bought items straight into `fridge_expiry` stock.

**Dependencies:** none

**Parameters (summary):** `add_item(name, qty, unit, list_name)`, `add_from_mealplan(start_date, days, list_name)`, `list_items(list_name, status)`, `check_off(item_id, transfer_to_pantry, location, expiry_days)`, `skip_item(item_id)`, `remove_item(item_id)`, `clear_bought(list_name)`, `stats(list_name)`.

**Output schema:** `{status, count, items}` / `{status, item, transferred}` for `check_off`.

### `wish_list`

Wish list: buy-later items with target prices, currency and priorities, optionally linked to a `price_watch` watch — listings enrich wanted items with the watch's latest observed price and a target-hit flag. Bought items record the actual price paid.

**Dependencies:** none

**Parameters (summary):** `list_items(status)`, `add_item(name, url, target_price, currency, priority, watch_id, notes)`, `set_status(item_id, status, bought_price)`, `delete_item(item_id)`.

**Output schema:** `{status, count, items, total, by_status, wanted_target_total}`.

### `vehicle_log`

Vehicle log: vehicles with fuel/service/inspection/insurance entries. Fuel entries (litres + odometer + cost) yield consumption (distance per litre between fill-ups), average cost per litre and cost per distance unit; service/inspection/insurance entries carry next-due dates feeding the radar (also in the proactive scan).

**Dependencies:** none

**Parameters (summary):** `list_vehicles()`, `add_vehicle(name, plate, fuel_type, notes)`, `log_entry(vehicle, kind, at_date, odometer, litres, cost, currency, description, next_due)`, `fuel_stats(vehicle)`, `history(vehicle, kind, limit)`, `radar(days)`.

**Output schema:** `{status, vehicles}` / `{status, fillups, distance, consumption_per_unit, total_cost, avg_cost_per_litre, cost_per_distance_unit}` / `{status, overdue, due_soon, overdue_count, due_soon_count}`.

### `sleep_log`

Sleep log: nightly entries with duration (given directly or computed from bedtime/wake datetimes) and quality 1-5. Window summaries report averages, short nights and sleep debt against a nightly target; persistently short weeks surface in the proactive scan.

**Dependencies:** none

**Parameters (summary):** `summary(days, target_hours)`, `log_sleep(sleep_date, bedtime, wake, hours, quality, notes)`, `recent(days)`, `delete_entry(entry_id)`.

**Output schema:** `{status, days, nights_logged, avg_hours, avg_quality, short_nights, sleep_debt_hours}`.

### `contracts_register`

Contracts register: contracts you are party to (counterparty, kind, value, term, notice period) with a radar for expired contracts, notice deadlines (end date minus notice days) and upcoming expiries. Distinct from `subscription_radar` (consumer subscriptions harvested from email); findings also surface in the proactive scan.

**Dependencies:** none

**Parameters (summary):** `radar(days)`, `add_contract(name, counterparty, kind, value_amount, currency, start_date, end_date, notice_days, notes)`, `list_contracts(status)`, `end_contract(contract_id, status)`.

**Output schema:** `{status, days, expired, notice_due, expiring, expired_count, notice_due_count, expiring_count}`.

### `places_memory`

Places memory: visited places (kind, city, visit date, rating 1-5, would-return verdict, price level, notes, tags) with recommendations ranked by would-return then rating — the persistent layer under trip planning.

**Dependencies:** none

**Parameters (summary):** `recommend(city, kind, min_rating)`, `add_place(name, kind, city, visited_date, rating, would_return, price_level, notes, tags)`, `list_places(search, kind)`.

**Output schema:** `{status, count, places}` / `{status, count, places, total, by_kind, avg_rating, would_return_yes}`.

### `donations_log`

Donations log: giving record (recipient, amount, currency, date, method, category, tax-deductible flag, receipt reference) with yearly summaries grouped by currency — totals, deductible totals, category counts and top recipients.

**Dependencies:** none

**Parameters (summary):** `yearly_summary(year)`, `log_donation(recipient, amount, currency, at_date, method, category, tax_deductible, receipt_ref, notes)`, `list_donations(year, category)`, `delete_donation(donation_id)`.

**Output schema:** `{status, year, count, by_currency, by_category, top_recipients}`.

### `domain_radar`

Domain radar: register of domains (registrar, registration/expiry dates, auto-renew state) with a radar for expired and expiring domains, also surfaced in the proactive scan.

**Dependencies:** none

**Parameters (summary):** `radar(days)`, `add_domain(domain, registrar, registered_date, expiry_date, auto_renew, notes)`, `list_domains(status)`, `retire_domain(domain_id)`, `delete_domain(domain_id)`.

**Output schema:** `{status, days, expired, expiring, no_expiry_date, expired_count, expiring_count, no_expiry_count}`.

### `garden_log`

Garden log: plants (kind, planted date, bed/location, status) with care events (watering, feeding, pruning, harvests with yields, pest notes) and a thirst radar flagging growing plants not watered within the threshold — also surfaced in the proactive scan.

**Dependencies:** none

**Parameters (summary):** `list_plants(status, kind)`, `add_plant(name, kind, planted_date, location, notes)`, `log_care(plant, kind, at_date, details, yield_amount)`, `set_status(plant_id, status)`, `history(plant, limit)`, `radar(thirsty_days)`.

**Output schema:** `{status, count, plants}` / `{status, thirsty, thirsty_count, total_growing}`.

### `watchlist`

Watchlist: films/shows/documentaries/courses with a wanted/watching/finished/dropped lifecycle, ratings, watched dates, notes and tags. Distinct from `reading_queue` (web reading triage).

**Dependencies:** none

**Parameters (summary):** `list_items(status, kind, search)`, `add_item(title, kind, notes, tags)`, `set_status(item_id, status, rating, watched_date)`, `delete_item(item_id)`.

**Output schema:** `{status, count, items, total, by_status, by_kind, avg_rating, finished_this_year}`.

### `book_log`

Book log: books (title, author) with a want_to_read/reading/finished/abandoned lifecycle, started/finished dates, ratings, notes and tags. Distinct from `reading_queue` (URL read-later triage).

**Dependencies:** none

**Parameters (summary):** `list_books(status, search)`, `add_book(title, author, status, started_date, finished_date, rating, notes, tags)`, `set_status(book_id, status, rating, finished_date, started_date)`, `delete_book(book_id)`.

**Output schema:** `{status, count, books, total, by_status, avg_rating, finished_this_year, currently_reading}`.
