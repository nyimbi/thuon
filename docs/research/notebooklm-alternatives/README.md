# notebooklm-alternatives — open-source NotebookLM alternatives: verification and adoption lessons for Thuon

**Question:** Which open-source, self-hostable NotebookLM alternatives
actually exist and work, what does each do better than Thuon's new
`notebook` capability, and what should Thuon adopt or adapt from them?

**Date:** 2026-12-14 · **Protocol:** PFCT DEEP-RESEARCH.md + RESEARCH.md ·
**Synthesis:** `SYNTHESIS.md` beside this note ·
**Prior in-repo work:** `docs/plans/notebooklm-duplication.md` (Thuon's
NotebookLM capability mapping from Google's help docs — prior hypothesis
re-verified here against competitor primaries)

## Market definition

Stage 1 (interpret). The user supplied a candidate list (SurfSense,
Knovum, Bowerbird, Synapse, LibreNote-AI, Obsidian-Lilbee) with claim
summaries and asked first for evaluation, then to learn from them,
then to follow this protocol. The research job is therefore
verification-plus-adoption, not ranking for its own sake: every claim
about a competitor must be checked against that project's own primary
artifacts (repo, docs, code), and the output must end in build items
for Thuon's `notebook` capability.

Hidden assumptions: the buyer is a local-first, single-user operator
(Thuon itself — not an enterprise research team); deployment is
self-hosted on the user's own machine with local models preferred;
"learn from them" means adopt/adapt mechanisms, never copy code
(licenses vary; all six named projects are MIT/Apache-2.0 per their
registries, verified below, but adoption here is design-level).

Framings considered:

1. **Consumer-app landscape** (feature checklists from listicles):
   rejected — listicles are exactly the unverified claim layer this
   run exists to replace.
2. **Fork-and-integrate** (adopt one project wholesale as Thuon's
   notebook engine): considered — SurfSense is by far the largest
   (17.5k stars). Rejected as the primary framing because Thuon
   already ships a grounded `notebook` capability on its own KB
   substrate; wholesale adoption would discard the connector/clip/
   wearable integration Thuon users already have. Retained as a
   Decision alternative with reversal evidence.
3. **Verified-feature adoption (chosen):** verify each candidate
   against primary sources, build a capability matrix, and extract
   adopt/adapt/reject decisions per mechanism. This matches the
   user's "evaluate, then learn from them" sequence.

Prior corpus: `docs/plans/notebooklm-duplication.md` (in-repo, kind
`repo`, strength `reported` until re-verified) mapped Gemini Notebook
features to Thuon before this topic existed. Shared-archive reuse:
no NotebookLM-alternative sources existed in `sources.yaml` at framing
time (checked 2026-12-14); Gemini Notebook vendor docs fetched during
the preceding build turn were not archived then and are archived here.

## Sub-questions

| # | Sub-question | Status |
|---|---|---|
| Q1 | Do the six named projects exist, and what are their activity/license/scale signals today? | answered (F-NLMALT-Q1-01..06) |
| Q2 | What does SurfSense actually do (ingest, hybrid search, rerank, citations, podcasts, connectors)? | answered (F-NLMALT-Q2-01..03) |
| Q3 | What does Knovum do (local-first desktop, knowledge graph, transcription)? | answered (F-NLMALT-Q3-01..03) |
| Q4 | What does Bowerbird do, especially quote/citation verification? | answered (F-NLMALT-Q4-01..03) |
| Q5 | What does Synapse do, especially podcast generation — real code or README claim? | answered (F-NLMALT-Q5-01..03) |
| Q6 | What does LibreNote-AI do (studio artifacts breadth vs. polish)? | answered (F-NLMALT-Q6-01..03) |
| Q7 | What does Obsidian-Lilbee do (vault-native, reranking role, model fleet)? | answered (F-NLMALT-Q7-01..03) |
| Q8 | Feature-by-feature: what does each project do across ingest/search/cite/generate, verified from primaries? | answered (matrix below; F-NLMALT-Q8-01) |
| Q9 | Architecture/storage/limits: vector stores, chunking, local-model egress, sync — trade-offs per project? | answered (F-NLMALT-Q9-01..02) |
| Q10 | Which mechanisms should Thuon adopt, adapt, or reject, in what order, with acceptance criteria? | answered (F-NLMALT-Q10-01..03, Decisions) |

Researcher notes (per-question, verbatim-quoted): `notes/q2-surfsense.md`,
`notes/q3-knovum.md`, `notes/q4-bowerbird.md`, `notes/q5-synapse.md`,
`notes/q6-librenote.md`, `notes/q7-lilbee.md`.

## Method

Stage 3 (plan, written before formal searching for this topic).
Archived reconnaissance note: before framing, the coordinator cloned
the six repositories shallowly into a scratch dir and read README
heads (2026-12-14, exploratory lane 0). Those clones are *not* cited;
every load-bearing claim rests on sources archived under
`docs/research/sources/` fetched to the plan below.

Source classes: vendor primary docs (Gemini Notebook help, kind
`vendor`), project repositories (`oss`/`repo`: README + architecture
docs + one code file where a claim needed code-level proof), GitHub
API metadata JSON (kind `repo`). Inclusion: serves a
local-first/self-hosted buyer, public primary evidence in the repo
itself, activity within 12 months. Exclusion: README-only claims with
no corroborating docs/code path (recorded `reported`, never
matrix-checked ✓), defunct/unfetchable repos (negative results).

Planned queries (lane 1 = GitHub API + raw.githubusercontent fetches):

- `GET https://api.github.com/repos/{owner}/{repo}` for the six candidates
- `https://raw.githubusercontent.com/{owner}/{repo}/{branch}/README.md` (+ ARCHITECTURE/docs where present)
- Gemini Notebook help articles 16179559 (chat), 16212820 (audio), 18323649 (reports)

Delegation: one researcher per project sub-question (Q2–Q7 in
parallel), each with objective, assigned source ids/URLs, output note
path, and the rule: download raw bytes to the assigned
`docs/research/sources/raw/` paths, quote verbatim with locators,
flag speculation, never write shared registry/findings/README/
SYNTHESIS files. Coordinator (this note) archived conversions +
extracts, registry, INDEX, findings, matrix, and synthesis.
Q1/Q8–Q10 are coordinator-owned.

## PRISMA flow

- Identified: 6 named candidates + Gemini Notebook baseline.
- Screened: existence/activity/license via GitHub API (all six live,
  pushed within 12 days of fetch 2026-12-14).
- Excluded with reasons: none excluded — all six met inclusion;
  SurfSense's `docs/architecture/README.md` link 404'd (transient,
  recorded) and `docs/architecture.md` for Knovum 404'd (DESIGN.md
  fetched instead, per packet).
- Included: 6 competitors + vendor baseline = 7 selections, 23
  archived sources (≥2 per competitor: README + API at minimum).

## Candidate table

| Project | USP (one line) | Moat / differentiator | Credibility note |
|---|---|---|---|
| Gemini Notebook (baseline) | Source-grounded notebooks with cited chat + studio artifacts | Google distribution, Audio Overview polish | Vendor docs only; never ranking evidence (F-NLMALT-Q8-01) |
| SurfSense | Self-hosted research workspace at scale (17.5k★) | Blend search w=0.65, chunk-id citations, podcast w/ transcript, format table | Vendor/OSS self-description; search internals corroborated by in-repo ADR-style docs (F-NLMALT-Q1-01, Q2-01) |
| Knovum | Tauri desktop knowledge graph | Typed objects (Claim/Evidence/Decision), revision-tied citations, LanceDB | Young (209★); claims from README/DESIGN (F-NLMALT-Q3-01..03) |
| Bowerbird | Rust, notebooks-as-folders | **Quote verification algorithm** (presence-checked citations) | Smallest codebase risk; mechanism documented in README+ARCH (F-NLMALT-Q4-01..03) |
| Synapse | Docker self-host notebooks (SurrealDB) | Profile-driven podcast orchestration delegating to podcast-creator | Fork lineage (Open Notebook); synthesis outsourced (F-NLMALT-Q5-01) |
| LibreNote-AI | Broadest studio-artifact claims | Real artifact code (verified), pgvector HNSW | Inference is OpenRouter-cloud despite self-host framing (F-NLMALT-Q6-01..03) |
| Obsidian-Lilbee | Vault-native plugin + engine fleet | Rerank role, GPU model placement, wiki write-back | Tiny adoption (13★); mechanisms documented, model unnamed (F-NLMALT-Q7-01..03) |

## Capability matrix

Legend: ✓ shipped (primary evidence) · ◐ partial/adjacent · ✗ absent ·
— not established by archived sources. Thuon measured 2026-12-14.

| Capability | Gemini NB | SurfSense | Knovum | Bowerbird | Synapse | LibreNote | Lilbee | Thuon today |
|---|---|---|---|---|---|---|---|---|
| Ingest PDF/Office/text | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ directory/clip/import |
| Web page ingest | ✓ | ✓ SearXNG+read | ✓ | ✓ | ✓ | ✓ | ✓ crawl→vault | ✓ bookmarks/clip/import |
| YouTube ingest | ✓ transcript | ✓ transcript | ◐ README claim | ✓ | — | ◐ README claim | — | ✗ (no YT transcript importer) |
| Audio ingest + transcribe | ✓ | ✓ recordings | ✓ Whisper/Qwen3-ASR | ✓ recordings | ◐ README claim | ✓ | ◐ via engine | ◐ voice.transcribe; no audio→KB importer |
| Images/OCR ingest | ✓ | ✓ scanned PDF/images | ✓ | ✓ PP-OCRv5 local | — | ◐ | ✓ OCR/vision vault | ✓ OCR+CLIP sidecars |
| Hybrid BM25+vector | — (undisclosed) | ✓ top20+top20 blend w=0.65 | ✓ Qwen3 emb + LanceDB | ✓ FTS5+EmbeddingGemma wRRF | ✓ SurrealDB vector | ✓ pgvector HNSW | ✓ kw+vector RRF | ✓ BM25+vec0 hybrid_search |
| Reranker | — | ✗ explicitly none | ✗ none named | ✗ none | — | ◐ Cohere rerank constant (per Q6 note, unarchived) | ✓ optional cross-encoder role | ✗ (adoption item F-NLMALT-Q10-02) |
| Cited chat | ✓ inline citations | ✓ chunk-id+lines | ✓ passage/revision-tied | ✓ quote-carrying citations | ◐ citation_enforcer (Q5 note only) | ✓ chunk citations | ✓ per-line, click-to-source | ✓ notebook.chat citations |
| **Quote verification** | ✗ | ✗ | ◐ drift-detach | **✓ presence-checked + footer counts** | ◐ enforcer (Q5 note) | ✗ | ◐ wiki verified pre-publish | ✗ (adoption item F-NLMALT-Q10-01) |
| Source guide/summary | ✓ | ◐ | ◐ | ◐ | ◐ | ◐ | ◐ wiki | ✓ notebook.source_guide |
| Reports (briefing/study/FAQ/timeline) | ✓ templates | ◐ create column | ◐ | ◐ study material | ◐ notes | ✓ studio | ◐ wiki | ✓ notebook.report |
| Flashcards / Quiz | ✓ interactive+progress | ◐ flashcards (topics) | ◐ learning workspace | ◐ study material | ✗ | ✓ real code, progress | — | ◐ artifacts generated, no player/progress UI |
| Mind map | ✓ interactive | — | ◐ graph (different sense) | — | — | ✓ React Flow | — | ◐ JSON tree + outline (no interactive graph UI) |
| Audio overview / podcast | ✓ 4 formats + interactive | ✓ podcast w/ transcript | — | — | ✓ delegated podcast-creator | ✓ Kokoro via OpenRouter | — | ✓ notebook.audio_overview (4 formats, no interactive join) |
| Video overview / slides / infographic / comics | ✓ all | — | — | — | — | ◐ enums only, unimplemented | — | ◐ app_demo narration (different job) |
| Data tables from sources | ✓ | ◐ | — | — | — | ◐ | — | ✓ extract_to_table |
| Sharing / public notebooks | ✓ | ◐ self-host multiuser? | — | ◐ folders shareable | ◐ Docker multiuser | ✓ RLS/collaborators (Q6) | ◐ vault-local | ✗ by design (single-user) |
| Local-only inference | ✗ cloud | ✓ local default | ✓ on-device | ✓ local search/OCR/speech | ◐ Ollama or hosted | ✗ OpenRouter hardcoded | ✓ fleet local-first | ✓ local-first (cloud default model configurable) |
| Notebook=collection scoping | ✓ per-notebook sources | ✓ workspaces/scopes | ✓ Spaces | ✓ folders | ✓ notebooks | ✓ notebooks | ✓ vault | ✓ source-prefix collections |

## Grounding

The discipline's table stakes here are not regulatory; they are
licence and fidelity norms:

- **Licence terms govern adoption**: all six candidates are MIT or
  Apache-2.0 (GitHub API `license.spdx_id`, F-NLMALT-Q1-01..06), so
  mechanism-level adoption is legally unencumbered; verbatim code
  copying remains unnecessary and was not done for the reference
  project in the preceding turn (which had *no* licence).
- **Citation fidelity norm**: a citation is a checkable claim
  (passage exists in the named source). Bowerbird operationalises it
  (presence check, F-NLMALT-Q4-01); SurfSense addresses it
  structurally (chunk-id + line ranges, F-NLMALT-Q2-02); Gemini
  Notebook exposes it as hover/jump UI. What none of the archived
  sources establish: entailment correctness of the surrounding prose.
- **Local-first privacy norm**: "self-hosted" claims must survive
  egress inspection — LibreNote-AI fails it at the inference layer
  (hardcoded OpenRouter models, Q6 note) while passing at the data
  layer; Synapse passes only when Ollama is configured (F-NLMALT-Q5-01).
- What this grounding does not cover: model-quality benchmarks,
  hosting economics, or any export-control/privacy regulation (no
  regulator source was needed for the adoption decisions taken).

## Quantities

| Quantity | Value | Unit | Date | Source |
|---|---|---|---|---|
| SurfSense stars/forks | 17,501 / 1,736 | count | 2026-12-14 | gh-surfsense-api (measured) |
| Knovum stars/forks | 209 / 17 | count | 2026-12-14 | gh-knovum-api (measured) |
| Bowerbird stars/forks | 23 / 3 | count | 2026-12-14 | gh-bowerbird-api (measured) |
| Synapse stars/forks | 73 / 1 | count | 2026-12-14 | gh-synapse-api (measured) |
| LibreNote-AI stars/forks | 21 / 6 | count | 2026-12-14 | gh-librenote-api (measured) |
| Lilbee stars/forks | 13 / 2 | count | 2026-12-14 | gh-lilbee-api (measured) |
| Gemini Notebook source limits | 50 sources free; 500k words/source; 200 MB/file | count/words/bytes | 2026-12-14 | gh sources article (reported, vendor) |
| Thuon KB today | 2,798 chunks / 1,500 docs pre-vault-import | count | 2026-12-14 | measured in-repo (kb_query.stats) |
| Obsidian vault corpus | 23,679 md files, ~44.7M words, ~52.6k chunks est. | count | 2026-12-14 | measured in-repo (directory_import dry-run) |
| Embedding throughput (local MiniLM ONNX) | ~68 chunks/s | chunks/s | 2026-12-14 | measured in-repo |
| Research cost | subagent lane: 6 researchers, ~114 KB notes; coordinator synthesis | tokens/dollars | 2026-12-14 | unmeasured $; token spend dominated by model tier (F-DEEPRES-Q6-01 pattern) — recorded as qualitative |

Star counts are popularity signals, not quality measurements; no
claim below rests on stars alone (selection required primary
feature evidence per project).

## Contradictions

- **LibreNote "fully on your machine" vs hardcoded OpenRouter
  inference** (Q6 note, code-verified): README framing (gh-librenote-readme)
  vs model IDs in code (`ministral-8b-2512`, `cohere/rerank-v3.5` via
  OpenRouter). Data layer self-hosted; inference is cloud. Both sides
  recorded; the matrix marks local-only ✗.
- **LibreNote artifact breadth**: README/registry enumerate
  slide_deck/video_overview/infographic (gh-librenote-studio) while
  the Q6 code inspection found zero implementation for those types
  (F-NLMALT-Q6-03) — enum presence is not a shipped feature.
- **SurfSense reranking**: the supplied evaluation text and common
  expectation say hybrid+rerank is standard; SurfSense's own search
  doc states verbatim "There is no reranker" (gh-surfsense-arch).
  Evidence wins: no reranker (F-NLMALT-Q2-01).
- **Bowerbird "every quote is checked"**: true for presence, explicitly
  not for interpretation correctness (F-NLMALT-Q4-02) — the marketing
  line and the mechanism doc agree once read precisely; recorded to
  prevent over-claiming verification strength in adoption.
- **Lilbee wiki folder** naming inconsistency (`lilbee-wiki/` vs
  `lilbee/`) between README sections (Q7 note) — unresolved, immaterial.
- No contradiction found for: Synapse podcast existence (README claim
  corroborated by code, F-NLMALT-Q5-01), Knovum/Bowerbird licence and
  activity (API + README agree).

## Gaps

Capabilities Gemini Notebook ships that **no** verified open-source
candidate matches in the archived evidence:

- Interactive Audio Overview join-in conversation (voice interrupt of hosts).
- Interactive learning reports with embeddable studio artifacts.
- Video Overviews, Infographics, Slide Decks, Sites, Comics generation.
- Public/featured notebook sharing and mobile apps.
- Study-progress persistence across flashcard/quiz sessions (LibreNote
  closest, per Q6 note — not independently archived here).

Capabilities Thuon lacks that at least one candidate proves feasible:

- Quote-level citation verification (Bowerbird) → adoption item A1.
- Optional cross-encoder reranking after fusion (Lilbee) → adoption item A2.
- Revision-tied citations with detach-on-drift (Knovum) → adoption item A3 (design).
- Audio-file → transcript-source import (Synapse/Gemini) → adoption item A4.

## Limitations

- Commit-level activity, release cadence quality, and real-world
  answer quality were not measured (no runtime benchmarking of
  competitors); feature verdicts rest on docs+code inspection.
- SurfSense chunking parameters were not established by the fetched
  docs (researcher flagged; deferred file `documents.md` not fetched).
- LibreNote inference-model IDs and Synapse citation-enforcer details
  rest on researcher code inspection whose raw files were not all
  archived (studio registry + tree only) — claims citing them are
  `reported`, and the matrix marks those cells accordingly.
- Gemini Notebook internal retrieval (chunking, reranking) is
  undisclosed vendor-side; only its documented surface is used.
- Star counts age immediately; treat as dated signals, not rankings.

## Sources

23 archived sources (raw + markdown + extract + registry + INDEX),
fetched 2026-12-14: 3 vendor (gemininotebook-chat/audio/reports),
12 oss (per-project README + architecture/studio/podcast files),
8 repo (6 GitHub API JSON + 2 tree listings). Full table in
`docs/research/sources/INDEX.md` (filter `notebooklm-alternatives`);
per-source claims in `docs/research/findings.yaml` (F-NLMALT-*).

## Decisions

| # | Decision | Evidence | Reversal trigger |
|---|---|---|---|
| D1 | Adopt Bowerbird-style quote verification in `notebook.chat`: verify each citation's excerpt against its source chunks (ellipsis-aware presence check), flag unverified, report verified count | F-NLMALT-Q4-01, Q4-02 | If verification flags >30% of live-chat citations on real KB (check too strict), loosen matching (token-set ratio) before abandoning |
| D2 | Add optional cross-encoder reranking after hybrid fusion (Lilbee pattern), env/config-gated, off by default | F-NLMALT-Q7-01, Q2-01 (SurfSense proves fusion-only is viable) | If rerank adds >1 s/query at 100-candidate scale on this machine, keep off/default-off permanently |
| D3 | Reject wholesale SurfSense fork/integration; adopt mechanisms only (blend, chunk-addressed citations already equivalent, transcript-accompanied podcast) | F-NLMALT-Q10-03, Q1-01 | If Thuon's notebook surface stalls on retrieval quality for >1 tranche, re-evaluate embedding SurfSense search services |
| D4 | Heading-aware chunking for KB ingestion (split on markdown structure before windowing) | Q2 chunking gap noted; SurfSense tokenizer discipline (gh-surfsense-arch passage 3) | If chunk-count blowup or retrieval regression on the live KB, revert to flat windows |
| D5 | Audio-file → transcript → KB import (all candidates + Gemini do this; Thuon transcriber exists, importer missing) | F-NLMALT-Q5-01, matrix | n/a (small) |

## Rejected options

- Fork-and-integrate SurfSense (framing 2): substrate mismatch;
  revisit only on D3's trigger.
- Adopt LibreNote-AI code wholesale: cloud-inference coupling +
  unimplemented artifact enums make it a breadth illusion
  (F-NLMALT-Q6-03); its diagram-validation retry loop is noted as a
  pattern, not adopted code.
- Copy any implementation code from candidates: unnecessary — the
  valuable mechanisms (quote check, rerank placement, blend) are
  small enough to reimplement against Thuon contracts, and licence
  hygiene stays trivially clean.

## Negative results

- SurfSense `docs/architecture/README.md` linked from search.md
  returned 404 at fetch (transient or moved) — Q2 packet recorded it;
  search.md itself archived fine.
- Knovum `docs/architecture.md` 404 → DESIGN.md fetched instead (Q3).
- No numeric ellipsis thresholds in Bowerbird's fetched docs (Q4) —
  the mechanism's constants are undocumented; adoption must choose
  its own.
- No specific Lilbee rerank model named in fetched docs (Q7) —
  model choice for D2 is Thuon's to make and measure.
- Gemini Notebook retrieval internals (chunking/reranking) not
  publicly documented in fetched vendor pages — n/a cells in matrix.

## Search lanes

- Lane 0 (reconnaissance before framing, NOT cited): shallow clones of
  the six repos into scratch + README-head reads + API star/license
  lookups, 2026-12-14 (coordinator). Used only to write the framing.
- Lane 1 (formal, this run): GitHub API (`api.github.com/repos/...`,
  `git/trees/main?recursive=1`) + `raw.githubusercontent.com` fetches
  by six delegated researchers with disjoint packets, + coordinator
  `curl` fetches of three Gemini Notebook support articles.
  Queries per project are the repo coordinates themselves (the
  candidate set was supplied, not discovered by search) — recorded
  here so the run is re-runnable.
- Lane 2 (Ollama web search): not used; lane 1 covered every candidate.

## Citation discharge

Requirement blocks for the load-bearing rules this topic relies on,
in Requirement → Conditions → Discharge → Derivation → Stop form:

1. **Requirement:** a citation in a grounded answer must be checkable
   against its named source (Bowerbird README, "Every quote is
   checked" section; gh-bowerbird-readme).
   Conditions: (1) the answer carries quote text per citation;
   (2) the cited source text is retrievable locally;
   (3) checking is presence-based, not interpretation-based.
   Discharge: (1) Thuon `notebook.chat` citations carry excerpts —
   holds after adoption item D1 adds quote extraction from answers;
   (2) all KB chunks live in the local store — holds;
   (3) stated by the source itself — holds as bound.
   Derivation: presence-verification is implementable and worth
   adopting; entailment-verification is not claimed by this source.
   Stop: the source says nothing about numeric thresholds or
   cross-source quote attribution beyond the rules quoted.
2. **Requirement:** reranking, when used, sits after hybrid fusion
   and before generation (Lilbee README/architecture;
   gh-lilbee-readme, gh-lilbee-arch).
   Conditions: (1) fusion produces candidates; (2) generation
   consumes the reranked order; (3) latency is acceptable.
   Discharge: (1) Thuon hybrid fusion exists — holds; (2) notebook
   chat/report prompts consume retrieval order — holds;
   (3) unquantified in source beyond "a moment of extra latency" —
   must be measured locally (D2 trigger).
   Derivation: placement is adoptable; model choice and latency
   budget are Thuon's to measure, not the source's to give.
   Stop: the source names no specific rerank model.
3. **Requirement:** podcast/audio-overview generation is real only if
   synthesis is wired to a TTS provider (Synapse code,
   gh-synapse-podcast; SurfSense README table, gh-surfsense-readme).
   Conditions: (1) script generation exists; (2) TTS config resolved;
   (3) audio persisted/served.
   Discharge: Synapse (1)(2)(3) hold in code with synthesis delegated
   to podcast-creator (F-NLMALT-Q5-01); SurfSense asserts (1)(3) with
   local voicing, transcript shipped.
   Derivation: Thuon's own TTS-first pipeline (script→synthesize→
   stitch) matches the proven shape; delegation depth differs.
   Stop: neither source establishes hosted-voice quality parity with
   Gemini's proprietary voices.

## Depth review

Stage 9 completed with a fresh-context reviewer subagent (same model
family — judge-bias disclosed; full text in `REVIEW.md`). Pre-repair
reviewer scores: Specificity 2, Independence 1, Corroboration 2,
Contradiction 2, Completeness 1, Actionability 3. Repairs made in-run
in response (scores ≤1 are work orders):

- **Extracts strengthened** — the reviewer found short extracts
  asserting claims their own passages lacked (Synapse `create_podcast`,
  Lilbee rerank sentence, Knovum six-types, SurfSense podcast fields
  all present in stored markdown but absent from extracts). Those
  five extracts were rebuilt with claim-bearing passages.
- **LibreNote evidence archived** — the unimplemented-enums and
  cloud-inference claims rested on unarchived files. Archived
  `gh-librenote-schema` (DB enum incl. slide_deck/video_overview/
  infographic + 1024-dim chunk embeddings) and `gh-librenote-models`
  (OpenRouter chat route); Q6-03 widened, Q6-04 added. The reviewer's
  OVERSTATED verdict on the OpenRouter-hardcoding claim is accepted:
  archived evidence now supports OpenRouter routing; specific model
  IDs remain researcher-note-reported.
- **Matrix downgraded** where cells outran evidence: Gemini hybrid
  ✓→—, LibreNote reranker ✓→◐ (unarchived constant), Synapse cited
  chat ✓→◐ (note-only), Synapse audio ingest ✓→◐, Knovum/LibreNote
  YouTube ✓→◐, SurfSense flashcards ✓→◐.

Post-repair self-assessment (reviewer-verified facts, coordinator
scores): Specificity 2 (numbers/dates/units throughout; stars are
dated signals), Independence 2 (GitHub-API platform metadata +
code-level inspection against vendor prose; still no runtime
bake-off), Corroboration 2 (≥2 sources per competitor; several
feature claims remain single-source `reported`), Contradiction 2
(four evidenced contradictions incl. LibreNote cloud-vs-local and
enum-vs-implementation), Completeness 2 (18-capability matrix after
downgrades; interactive-player and sharing surfaces recorded as
gaps rather than scored), Actionability 3 (D1–D5 each name a build
item, acceptance, and reversal trigger).

**Weakest claim:** F-NLMALT-Q8-01 (no project combines quote
verification + rerank + local podcast) — an inferred universal
negative over cells the matrix itself marks not-established.
**What would change it:** one archived runtime demo or code-level
negative search per candidate (e.g. Bowerbird shipping a reranker).
**What was not checked:** competitor runtime quality (no installs
run), Gemini Notebook internals (undisclosed), SurfSense undocumented
chunking parameters, Lilbee's unnamed rerank model.
**What was fixed during review:** extracts rebuilt (5 sources),
2 sources archived, 1 claim added, 6 matrix cells downgraded,
Q6-03 sourcing corrected. Re-review trigger: adoption-tranche
metrics (D1 verification rate, D2 latency) or any candidate's
`pushed_at` moving materially.
