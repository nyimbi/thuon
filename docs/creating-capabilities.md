# Creating new capabilities

There are four ways to extend Thuon, from least to most code. Pick by how
durable and structured the new capability needs to be.

| Path | Code | Shows in UI/MCP/chat | Best for |
|---|---|---|---|
| A. Prompt skill (`SKILL.md`) | none | chat + MCP (`thuon__<name>`) | instructions, house style, workflows over existing tools |
| B. Pipeline skill (`SKILL.md` → YAML) | none | chat + MCP | chaining existing capabilities |
| C. Python capability | one class | everywhere (sidebar, form page, catalog, chat, MCP, workflow builder) | new business logic, deterministic processing |
| D. Runtime function (`@t.capability`) | one function | Python facade only, this process only | quick scripts and experiments |

Paths A/B need **zero Python**; path C is the durable, first-class route
and what this guide details. Scaffold C with:

```bash
uv run python thuon_platform/scripts/scaffold_capability.py lead_scorer "Score inbound leads" --method score
```

It writes `thuon_platform/capabilities/lead_scorer.py` and prints the exact
registration snippets below.

---

## A/B. Prompt and pipeline skills (no code)

Copy the template and restart Thuon — the skill registry auto-discovers
`skills/*/SKILL.md` on startup (project skills in `thuon_platform/skills/`,
personal ones in `~/.thuon/skills/`):

```bash
cp -r thuon_platform/skills/_example_new_skill thuon_platform/skills/my_skill
```

Edit `SKILL.md`: frontmatter `name`, a one-line `description` under ~120
chars written as trigger phrases ("Use when: …"), `keywords`, and the
`thuon:` block. Three flavours:

- **Prompt-only** — omit `module`/`pipeline`; the body becomes the
  instructions injected when the skill is selected (body supports
  `$ARGUMENTS`, replaced with the user's instruction).
- **Wraps a Python capability** — set `module`, `class`, `method`, `deps`,
  `category`, and `params` (name/type/required/default/choices).
- **YAML pipeline** — set `pipeline: data/pipelines/my_pipeline.yaml`
  instead of module/class; see `thuon_platform/data/pipelines/` for specs.

`model_tier` in the `thuon:` block (`standard` / `fast` / `strong` /
`frontier` / `vision`) picks which configured model serves the skill.

Prompt/pipeline skills are invocable from chat (`t.do("…")`,
`POST /api/do`, and as MCP tools `thuon__<name>`), but they do **not** get
a form page in the web UI — for that, use path C.

## C. Python capability (full productisation)

### 1. Write the class — `thuon_platform/capabilities/<name>.py`

Conventions (enforced by review, mirrored by the scaffold):

- **Tabs** for indentation; modern typing (`str | None`, `list[str]`).
- Constructor takes only the dependencies it needs, named by the DI keys:
  `ai_engine`, `search_engine`, `db_handler` (renamed to `data_handler`),
  `rag_engine`, `template_manager`, `company_profile`,
  `market_signal_provider`.
- Entry method returns a plain `dict`. Validate inputs first with
  `core.capability_support` (`require_text`, `require_list`,
  `require_date`), generate with `structured_call` /
  `validated_llm_call` / `text_engine`, normalise with `string_list` /
  `clamp`, and persist with `persist_record` where relevant.
- **Honest degraded labelling**: `structured_call` never raises on bad
  model output — it returns `status="degraded"` with `raw_response`
  preserved. Propagate that; never fabricate a success shape.
- No network/filesystem side effects beyond what the capability is for;
  use the shared validators in `core.capability_support` for any
  shell/SQL/URL input (injection guards live there).

Reference implementations: `capabilities/lead_discovery.py` (search +
structured extraction + deterministic scoring),
`capabilities/corporate_strategy.py` (framework-grounded),
`capabilities/daily_brief.py` (multi-source aggregation).

### 2. Register it — two registries, both required

`thuon_platform/interfaces/web_app.py` (`CAPABILITY_REGISTRY` + `_CATEGORY_MAP`)
drives the web UI form, `POST /api/<name>`, the sidebar, the catalog page
cards, and MCP tool schemas:

```python
'lead_scorer': {
    'description': 'Score inbound leads against the company ICP',
    'method': 'score',
    'params': [
        {'name': 'topic', 'type': 'str', 'required': True, 'description': 'Lead or account to score'},
    ],
    'deps': ['ai_engine'],
    'module': 'capabilities.lead_scorer',
    'class': 'LeadScorer',
},
```

`thuon_platform/thuon.py` (`_REGISTRY`) drives the Python facade
(`t.lead_scorer(...)`), NL-dispatch keywords, and the catalog's
“use when” lines:

```python
'lead_scorer': {
    'module': 'capabilities.lead_scorer',
    'class': 'LeadScorer',
    'deps': ['ai_engine'],
    'method': 'score',
    'description': 'Score inbound leads against the company ICP',
    'keywords': ['lead scoring', 'qualify leads'],
    'example': 't.lead_scorer(topic="Acme Clinics")',
},
```

The unified `SkillRegistry` bootstraps from both, so registration in both
places is what makes the capability appear *everywhere* consistently.

### 3. Document it — tests will fail until you do

`tests/ci/test_catalog_coverage.py` enforces, and CI will go red unless:

- `docs/CAPABILITY_CATALOG.md` has a full entry: heading
  `` ### `<name>` ``, description, dependencies, parameter table, output
  schema, example. Bump the capability count in the catalog header **and**
  category table.
- `README.md` counts match (intro line and architecture diagram).

### 4. Test it — `tests/ci/test_<name>.py`

Fake the AI engine (and search engine) with objects returning canned JSON;
never mock the capability itself. Pattern: `tests/ci/test_lead_discovery.py`.
Cover: happy path, degraded/unparseable output, empty-input rejection,
and one domain rule (scoring gate, clamping, dedupe…).

```bash
uv run pytest tests/ci/test_<name>.py -q
timeout 300 uv run pytest tests/ci thuon_platform/tests/ci -q   # full suite + catalog coverage
uvx pyrefly check                                                # types, if you touch shared code
```

### 5. Ship it

Restart Thuon (`uv run python thuon_platform/main.py web`). The capability
now appears in: the sidebar groups, `/capabilities` cards (pinnable),
its own form page with stacked/persisted runs and bottom chat, home-chat
tool-calling, MCP (`thuon__<name>`), the workflow builder palette
(drag from sidebar), schedules, and pipeline YAML
(`capability: <name>`). No further wiring needed.

## D. Runtime function (experiments)

Inside a Python session, custom functions become capabilities for that
process only — handy for one-offs, not durable:

```python
from thuon import Thuon

t = Thuon()

@t.capability(deps=['ai_engine', 'search_engine'], description='Score a tender fit')
def tender_fit(ai_engine, search_engine, tender: str) -> dict:
    ...

t.tender_fit(tender="…")   # callable immediately, incl. t.do routing by keywords
```

## Checklist

- [ ] Class in `capabilities/<name>.py`, tabs, `capability_support` helpers
- [ ] `CAPABILITY_REGISTRY` + `_CATEGORY_MAP` entries (web_app.py)
- [ ] `_REGISTRY` entry with keywords + example (thuon.py)
- [ ] Catalog entry + counts (catalog header/table, README)
- [ ] Tests in `tests/ci/`, full suite green, `pyrefly` clean
- [ ] Restarted; verified in sidebar, catalog, chat (`t.do`), and MCP `tools/list`
