# Strategic thinking as Thuon's decision core

Framing: the user is a **One Person Company** (`one-person-company.md`) —
one decision-maker wearing every executive hat, so decision ceremony
must scale with reversibility, and every framework obligation must
collapse to artifacts one person can triage in a glance.

Goal: every consequential business/life decision Thuon touches —
evaluated, recommended, analysed, suggested, implemented, tracked,
executed — passes through three Thuon-native mechanisms:

1. **A named framework** from the 110-framework catalog (not free-form LLM opinion),
2. **A recorded decision** with forecast, expected outcome and review date (`decision_log`),
3. **Obligations** derived from the decision, tracked to acceptance criteria and reviewed on cadence.

Today Thuon has the fragments: catalog *metadata* grounding 3 caps,
`decision_log` forecasts/Brier, `strategic_planning` cascades,
`situation_picture` advisories. What's missing is the connective
tissue — the framework *application* data, a runner/recommender, and
the decision→obligation→review lifecycle. This doc designs it.

## Lifecycle mapping (today → target)

| Stage | Today | Target |
|---|---|---|
| **Evaluate** | `corporate_strategy`/`market_entry`/`strategic_planning` inject catalog metadata into prompts (principles+limitations only) | `strategy_engine` runner: collect the framework's `dataRequirements`, walk its `stepByStepProcess`, score deterministically where the framework is arithmetic |
| **Recommend** | LLM free-form advice; `negotiation_strategy_builder`, `niche_finder` etc. unguided by catalog | `recommend_framework` (tag/archetype/`whenToRecommend` scoring) + `big_decision` workflow composing recommendation → analysis → options |
| **Analyse** | Prompt-grounded narrative | Structured runs persisted (`strategy_runs` table + markdown artifact into KB): inputs, step outputs, scores, `successCriteria` checklist |
| **Suggest** | situation_picture advisories (internal signals only) | Decision advisories as a first-class signal source: decisions approaching review date, obligations lapsing, framework-refresh due (driver moved) |
| **Implement** | Manual: user creates tasks/calendar from advice | Decision approval spawns obligations → tasks (`task_store`), calendar blocks, watches on trigger metrics, pipeline templates for execution steps |
| **Track** | `decision_log.resolve` + Brier (manual, whenever remembered) | Review-date-driven: due-review signals in inbox/situation_picture; cadence compliance % in weekly review; outcome grading append-only (ACHIEVED/MISSED/INCONCLUSIVE — SEP decision-ledger pattern) |
| **Execute** | Effects gate on irreversible caps; approvals | Same gate, plus: implementing a recorded decision's obligations is the pre-authorized path (standing approval scoped to the decision), deviating requires fresh approval |

## Layer 1 — Framework application data (extraction)

SEP definitions (`lib/frameworks/definitions/*.ts`, 113 files) are
serialisable objects carrying the application layer Thuon didn't import:
`stepByStepProcess`, `keyQuestions`, `dataRequirements`,
`outputDeliverables`, `successCriteria`, `commonMistakes`,
`whenToRecommend`/`questionsTrigger`, archetype, difficulty, duration.

- Committed extraction script `scripts/extract_strategy_frameworks.ts`
  (run with the SEP repo's own `tsx`): imports every definition,
  strips functions/Zod schemas, emits `thuon_platform/data/strategy_frameworks.json` v2
  with provenance header (source repo + date). Reproducible, not hand-edited.
- Loader (`capabilities/_strategy_catalog.py`) extended, not replaced:
  `framework_steps(entry)`, `framework_requirements(entry)`,
  `when_to_recommend(entry)` accessors; existing `framework_context`
  unchanged for the 3 current consumers.

## Layer 2 — Strategy engine (`core/strategy_engine.py`)

- **`FrameworkRunner.run(framework_id, subject, inputs, ai_engine)`**
  1. Resolve entry; validate `dataRequirements` against inputs
     (missing → returned as structured `missing_inputs`, never hallucinated).
  2. Deterministic scorers for arithmetic frameworks, driven by typed inputs:
     BCG (growth×share quadrants), GE-McKinsey & EFE/IFE (weighted-factor
     matrices), Porter's Five Forces (1–5 rated forces → intensity),
     VRIO (checklist → sustained/transient), Ansoff (existing/new × product/market),
     SWOT (quadrant assembly from requirement lists). Generic weighted-matrix
     helper serves EFE/IFE/GE; the rest are small pure functions — unit-tested math.
  3. LLM narrative per step only where the framework is judgemental
     (Blue Ocean ERRC grid, scenario narratives), constrained by
     `successCriteria`/`commonMistakes` from the definition.
  4. Persist run: `strategy_runs(id, framework_id, subject, inputs_json,
     scores_json, artifact_path, decision_id?, created_at)` + markdown
     artifact ingested to KB (notebook-visible, cited later).
- **`recommend_frameworks(context_text, decision_type, reversibility)`**:
  deterministic scoring over tags/category/archetype/`whenToRecommend`
  triggers (keyword overlap with trigger questions), optional LLM tie-break.
  Returns ranked frameworks with reasons — this is the "which lens?" surface.
- **`scenario_stress(subject, strategy_text)`**: SEP scenario-planning steps
  as executable workflow — drivers → impact×uncertainty scoring (deterministic
  matrix from LLM-elicited driver lists) → 2×2 narratives → robustness verdict
  per option. (Monte Carlo engine intentionally not ported.)

## Layer 3 — Decision lifecycle (`big_decision` cap + extensions)

`big_decision` composes existing parts into the evaluate→record spine:

```
frame(decision, deadline, reversibility, options?)
  → recommend_frameworks
  → run 1–3 frameworks (evidence: KB notebook sources + web via deep research links)
  → scenario_stress + pre-mortem/devil's-advocate pass (critic pattern, cf. supervisor critic)
  → weighted criteria scoring per option (deterministic weights × LLM-assessed scores, shown work)
  → recommendation {option, forecast_pct, expected_outcome, kill_criteria}
  → record: decision_log.log(...) + obligations spawn (below)   [effects: write; execute-irreversible steps gate separately]
```

- **`decision_log` extensions** (migration-safe ALTERs like chat_store's):
  `expected_outcome`, `review_at`, `framework_ids` (JSON), `status`
  (open/reviewed), append-only grading via existing `resolve` +
  ACHIEVED/MISSED/INCONCLUSIVE outcome vocabulary.
- **Obligations** (`core/obligations.py`, SEP Guardian pattern):
  `obligations(id, decision_id, title, acceptance_criteria, due_date,
  cadence, grace_until, status open/done/lapsed)`. Lapse = due+grace passed
  without done; surfaced in situation_picture + weekly compliance.
  Implemented as tasks where natural (`task_store` link field), tracked
  in the obligations table regardless so cadence compliance is computable.
- **Execution wiring**: on decision approval, spawn: tasks for obligations,
  calendar blocks for reviews (calendar_store), `watch` entries on trigger
  metrics named in kill_criteria, and optionally a pipeline template
  (`data/pipelines/decision_execution.yaml`) whose steps are already
  effects-gated — irreversible execution steps re-enter approval unless a
  standing rule scoped to the decision exists.

## Surfacing map (where a user actually meets this)

| Surface | What appears |
|---|---|
| **`/strategy` page (new)** | Framework catalog browser (110 frameworks, category/archetype filters, "when to use" from definitions); run-a-framework form generated from `dataRequirements`; decisions board (open decisions, review dates, calibration); obligation compliance |
| **Home / situation_picture** | New signal source: "decision X review due", "obligation lapsed", "framework refresh due (driver moved)" as advisories with EMA-learned priority like existing sources |
| **Inbox** | Due reviews + lapsed obligations as actionable items |
| **Chat dispatch** | "Should we enter market X?" already routes via capability descriptions; `big_decision`'s description makes it the canonical landing spot, with `recommend_framework` as the light version |
| **Notebook** | Every framework run lands as a KB source (cited in later chat/reports); `source_guide` works on analyses |
| **Weekly review** | Cadence compliance section: obligations kept/lapsed, decisions reviewed on time, Brier trend |
| **Notifications** | Review-due/lapsed events via bus (urgent class for lapses, quiet-window aware) → Telegram handler |
| **MCP / pipelines** | All of it is manifest-declared caps — automatically MCP tools and pipeline steps; `big_decision` as a pipeline step gates irreversible execution steps downstream |
| **Capability pages** | Generic manifest-rendered forms remain the long-tail surface; `/strategy` is the domain page (principle 7 pattern) |

## Build order

1. **Data**: extraction script + catalog v2 + loader accessors. (S)
2. **Engine**: `core/strategy_engine.py` runner + deterministic scorers + recommender. (M)
3. **`big_decision` cap** + `decision_log` schema extension + obligations store. (M)
4. **Surfacing**: `/strategy` page, situation_picture decision signals, weekly-review compliance. (M)
5. **Execution wiring**: spawn tasks/calendar/watches from decisions; pipeline template. (S–M)

## Non-goals

Porting SEP's platform (multi-tenant UI, 8 agent daemons, collaboration,
billing), its Monte Carlo simulation engine (Prisma-coupled; adapt the
concept only if a numeric decision ever needs seeded sampling), or
cross-framework coherence/drift analysis (phase 2, after single-framework
runs are trusted). Framework *content* transfers; SEP *code* does not —
same rule as the PersonalOS adoptions.
