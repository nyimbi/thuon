# NotebookLM alternatives — synthesis

**Date:** 2026-12-14 · **Topic:** `notebooklm-alternatives` ·
**Audit trail:** `README.md` beside this note · **Decisions informed:**
adoption tranche for Thuon's `notebook` capability (citation
verification, optional reranking, heading-aware chunking, audio import)

## Executive synthesis

**Established.** All six named candidates are real, MIT/Apache-2.0,
and actively pushed at fetch time, but they span a 1000× adoption
range: SurfSense (17,501 stars [gh-surfsense-api](https://api.github.com/repos/MODSetter/SurfSense))
versus Lilbee (13 stars [gh-lilbee-api](https://api.github.com/repos/tobocop2/obsidian-lilbee)).
Every one of them — and Gemini Notebook itself — now ships the same
core loop: ingest sources → hybrid BM25+vector retrieval → grounded
chat with citations → generated artifacts. **No verified project
combines the three sharpest mechanisms at once**: Bowerbird's
quote-level citation verification [gh-bowerbird-readme](https://raw.githubusercontent.com/jolovicdev/bowerbird/main/README.md),
Lilbee's optional cross-encoder rerank role [gh-lilbee-readme](https://raw.githubusercontent.com/tobocop2/obsidian-lilbee/main/README.md),
and local podcast generation (Synapse's delegated pipeline
[gh-synapse-podcast](https://raw.githubusercontent.com/Malaybhai11/synapse/main/commands/podcast_commands.py),
SurfSense's transcript-accompanied podcast [gh-surfsense-readme](https://raw.githubusercontent.com/MODSetter/SurfSense/main/README.md))
each live in a different codebase. That gap is precisely Thuon's
opening: its substrate (local KB + vec0 + pluggable TTS/LLM) can host
all three mechanisms coherently.

**Contested.** Whether reranking earns its latency (Lilbee: yes,
optional, "a moment of extra latency" [gh-lilbee-readme](https://raw.githubusercontent.com/tobocop2/obsidian-lilbee/main/README.md);
SurfSense: deliberately none, fusion-only at w=0.65
[gh-surfsense-arch](https://raw.githubusercontent.com/MODSetter/SurfSense/main/docs/architecture/search.md));
whether "self-hosted" LibreNote-AI is local-first at the inference
layer (it is not — hardcoded OpenRouter models per Q6 code inspection);
whether quote presence-checking meaningfully raises trust over
chunk-addressed citations (Bowerbird says presence; entailment
remains unchecked everywhere).

**What it changes.** Thuon adopts: (A1) Bowerbird-style citation
verification in `notebook.chat`; (A2) optional cross-encoder
reranking after fusion, off by default; (A3) heading-aware chunking;
(A4) audio-file→transcript→KB import. It rejects wholesale SurfSense
integration (substrate mismatch) and notes LibreNote's
breadth-without-depth artifact enums as an anti-pattern to avoid.
Confidence: high on identity/activity/licence facts (API-measured),
medium on feature-depth verdicts (docs+code inspection, no runtime
benchmarks), low on any quality ranking (none attempted).

## Problem framing

The question: given a user-supplied list of six claimed
open-source NotebookLM alternatives, which claims survive contact
with the projects' own primary artifacts, and what should Thuon —
which just shipped a `notebook` capability duplicating Gemini
Notebook's surface — learn from each?

Rejected framings (see audit README): listicle feature-checklist
comparison (unverified by construction) and wholesale fork adoption
(SurfSense's stack is a desktop+Docker product, not a library Thuon
can embed without discarding its connector/KB substrate). The chosen
framing — verified-feature adoption — treats each candidate as a
source of *mechanisms* to reimplement against Thuon contracts:
citation addressing, blend fusion, quote checking, rerank placement,
profile-driven podcast orchestration, vault-native write-back.

Hidden assumptions made explicit: single-user local-first deployment
is the target (sharing/collaboration features therefore score low
value regardless of candidate support); "works" means code/docs
evidence in-repo, not marketing copy; star counts are adoption
signals with a fetch date, never quality proofs.

## Historical context and evolution

| Date | Development | Why it mattered |
|---|---|---|
| 2023 | Google launches NotebookLM (source-grounded notebook + citations) | Defines the product pattern: your documents as the model's context, answers with provenance |
| 2024 | Audio Overviews (two-host podcast) | The viral differentiator; hardest feature to replicate locally (pacing, voice quality) |
| 2024-07 | SurfSense created (api `created_at` 2024-07-30 [gh-surfsense-api](https://api.github.com/repos/MODSetter/SurfSense)) | Early OSS response; grows to 17.5k stars by Dec 2026 |
| 2025 | Gemini Notebook rebrand; Video Overviews, mind maps, study aids mature | Artifact breadth becomes the competitive axis |
| 2026-02..03 | Synapse (Feb), Lilbee (Mar), LibreNote-AI (Jul), Knovum (Sep), Bowerbird (Oct) created | A wave of small, focused clones — each picks ONE sharp mechanism (Bowerbird: quote checking; Lilbee: model fleet + rerank; Knovum: typed knowledge graph) |
| 2026-07..09 | Google retires Qwen cloud flagships (qwen3-coder Jul, qwen3.5 Sep — observed during Thuon model migration) | Local-model stacks (Ollama-first candidates) gain relative value as cloud catalogs churn |
| 2026-12 | This research: all six active, pushed within 12 days of fetch | The ecosystem is real but long-tailed: one incumbent-scale project, five mechanism-specialists |

Dead ends worth not re-proposing: README-only artifact claims
(LibreNote's slide_deck/video/infographic enums with no
implementation, F-NLMALT-Q6-03); "self-hosted" as a data-layer-only
claim while inference is hardcoded cloud (LibreNote); fork-of-fork
lineage presented as from-scratch (Synapse is based on Open Notebook
per its own README attribution).

Forcing functions: local-model quality crossing usability
(qwen2.5vl-class VL, MiniLM embeddings — both used by Thuon today),
sqlite-vec maturing to 0.1.9 (SurfSense's vector leg rides it
[gh-surfsense-arch](https://raw.githubusercontent.com/MODSetter/SurfSense/main/docs/architecture/search.md)),
and Google's artifact breadth (comics/sites/slides by late 2026)
raising the bar listicles chase.

## Theoretical underpinnings

Four formalisms govern this design space; each is stated with its
invariants and one worked instance.

**1. Rank fusion (RRF and score blending).** Two families appear:
reciprocal-rank fusion, `score(d) = Σ_leg 1/(k + rank_leg(d))` with
Thuon's k=60 (Bowerbird: weighted RRF per its docs
[gh-bowerbird-arch](https://raw.githubusercontent.com/jolovicdev/bowerbird/main/ARCHITECTURE.md);
Thuon `hybrid_search` uses the same form), and SurfSense's weighted
score blend, `score = w·semantic + (1−w)·keyword`, w=0.65 for its
embedder, where each leg is normalized to a commensurate scale and
"a leg with nothing to say adds nothing"
[gh-surfsense-arch](https://raw.githubusercontent.com/MODSetter/SurfSense/main/docs/architecture/search.md).
Worked instance: chunk X ranks #1 in BM25 and #3 in vectors →
RRF = 1/61 + 1/63 = 0.0323; chunk Y ranks #2/#1 → 1/62 + 1/61 =
0.0325 — Y wins despite losing BM25, which is the desired
consensus behaviour and scale-free across corpora. Boundary: RRF
cannot express "this leg is confident" — a leg returning noise
still contributes rank mass; score blending can, at the cost of
calibration burden (SurfSense's ADR-backed answer).

**2. Citation verification as presence checking.** Formalise a
citation as a pair (source s, quote q). Verification =
`normalize(q) ⊆ normalize(text(s))` under a normalization that
strips delimiter-class characters (Bowerbird compares on
letters+digits only [gh-bowerbird-readme](https://raw.githubusercontent.com/jolovicdev/bowerbird/main/README.md)).
Ellipsis quotes `q = p₁ … p₂` verify iff both pieces verify and
their occurrences are near (distance bound undocumented —
F-NLMALT-Q4-02). This is a *recall* check on quotations only:
it bounds hallucinated-quote rate to zero by construction for the
verified subset, while saying nothing about entailment
(presence ≠ support). The footer-count UX ("N of M quotes found")
exploits exactly this asymmetry.

**3. Exact scan vs ANN cost.** Exact KNN over N vectors of dim d is
O(N·d) per query (vec0/sqlite-vec, Thuon today; ~68 chunks/s embed
and ~10 ms scan measured at KB scale in-repo). IVFADC (Vec1,
evaluated last turn) trades a training pass + quantization error
for sublinear probe cost; scalar-quantized scans (LibreNote INT8
via pgvector HNSW in its stack) trade recall for ~10× constant
factors. Boundary condition: at N ≤ 10⁵, exact scan latency is
dominated by memory bandwidth, not asymptotics — ANN machinery
buys nothing measurable for a personal KB.

**4. Chunk addressing.** SurfSense addresses citations by
(chunk_id, start_line, end_line) [gh-surfsense-arch](https://raw.githubusercontent.com/MODSetter/SurfSense/main/docs/architecture/search.md);
Bowerbird by passage inside a per-source ordered chunk list
[gh-bowerbird-arch](https://raw.githubusercontent.com/jolovicdev/bowerbird/main/ARCHITECTURE.md).
Both make citations *stable under re-ingest of other documents*
and navigable — the invariant Thuon's (source, excerpt) citations
only partially satisfy (excerpts drift when files change; Knovum
detaches citations on revision drift [gh-knovum-readme](https://raw.githubusercontent.com/madebyzan/knovum/main/README.md)).

## SOTA synthesis

Patterns across the verified field:

- **Convergence on the loop**: ingest → chunk → hybrid retrieve →
  grounded chat with citations → artifacts. Every candidate ships
  it; differentiation moved to (a) verification depth, (b) artifact
  breadth, (c) deployment shape.
- **Fusion without rerank is the incumbent choice**: SurfSense
  (explicitly none, w=0.65 blend), Knovum (none named), Bowerbird
  (weighted RRF, no rerank) — only Lilbee gives reranking a named
  architectural role, and LibreNote outsources it to Cohere
  (per Q6 code inspection, `reported`).
- **Podcast generation decomposes identically everywhere**:
  LLM script (outline→transcript or direct dialogue) → per-speaker
  TTS → stitch. Synapse proves the orchestration shape with
  profile-driven model resolution [gh-synapse-podcast](https://raw.githubusercontent.com/Malaybhai11/synapse/main/commands/podcast_commands.py);
  Thuon's implementation already matches this shape.
- **Local-first is a spectrum, not a bit**: Bowerbird/Knovum/Lilbee
  run search+OCR+speech on-device; LibreNote self-hosts data but
  hardcodes cloud inference; Synapse is Ollama-capable but
  provider-agnostic. Marketing collapses this spectrum; the matrix
  in the audit README restores it.
- **Artifact breadth is where claims inflate**: two of seven
  surfaces reviewed carry enum/UI promises beyond implementation
  (LibreNote slide/video/infographic; Gemini's newest formats were
  documented but not depth-verified here).

Capability matrix: see audit README (18 capabilities × 8 surfaces,
each cell traceable to F-NLMALT-Q1..Q10 claims).

## Contested and open questions

1. **Does reranking earn its latency?** Lilbee: optional, on when
   "answers keep citing almost-right notes" [gh-lilbee-readme](https://raw.githubusercontent.com/tobocop2/obsidian-lilbee/main/README.md).
   SurfSense: deliberately none, with measured retrieval quality
   documented instead [gh-surfsense-arch](https://raw.githubusercontent.com/MODSetter/SurfSense/main/docs/architecture/search.md).
   Settling evidence: Thuon A/B on its own KB (adopted as D2 with an
   env gate and a latency trigger) — this research cannot settle it
   from docs.
2. **Presence vs entailment for citations.** Bowerbird's check is
   presence-only by design (F-NLMALT-Q4-02). Whether users
   over-trust verified quotes is unmeasured anywhere in the corpus.
3. **Podcast naturalness gap.** The supplied evaluation claimed this
   "remains the hardest part" — archived evidence supports the
   mechanism (script→TTS→stitch everywhere) but contains no quality
   comparison vs Gemini's hosted voices. Unresolved by design here:
   no audio-quality benchmark was run.
4. **SurfSense chunking parameters** — not established by fetched
   docs (researcher-flagged). Would settle via its unfetched
   `documents.md`; re-review trigger below.
5. **Lilbee rerank model identity** — unnamed in fetched docs.
   Adoption (D2) must choose and measure its own.

## Implications for design

1. **Verify quotes, count them in the footer** — adopt Bowerbird's
   presence check in `notebook.chat` (answers carry quote text;
   each citation checked against its source chunks; unverified
   flagged). Derives from F-NLMALT-Q4-01, Q4-02. Acceptance: live
   chat on the real KB reports verified/total; fabricated-quote
   injection test flags unverified.
2. **Rerank as an opt-in stage after fusion, never a replacement**
   — Lilbee placement (F-NLMALT-Q7-01) with SurfSense's fusion-only
   default as the baseline (F-NLMALT-Q2-01). Acceptance: env-gated
   cross-encoder in `kb_query`/`hybrid_search`; latency measured
   at 100-candidate scale before any default-on discussion.
3. **Chunk on structure, address by line ranges** — heading-aware
   chunking + (source, start_line, end_line) citation addressing
   (F-NLMALT-Q2-02; SurfSense tokenizer discipline). Acceptance:
   chunk sources carry line spans; retrieval regression check on
   the live KB.
4. **Profile-driven audio generation** — Synapse's episode/speaker
   profile separation (F-NLMALT-Q5-02) maps to Thuon voices/format
   params rather than new machinery; already the shape of
   `notebook.audio_overview`.
5. **Revision-tied citations** — Knovum's detach-on-drift
   (F-NLMALT-Q3-02) is the correct long-term semantics for a KB
   whose sources are re-imported; recorded as design direction,
   not this tranche.
6. **Anti-patterns**: enum-first artifact claims (F-NLMALT-Q6-03);
   "self-hosted" data with hardcoded cloud inference
   (F-NLMALT-Q6-01 context); rerank-by-default without latency
   evidence (contra F-NLMALT-Q7-01's own caveat).

## Gaps and next research

- **SurfSense chunking/embedder details** (`documents.md`, retrieval
  proposal): fetch when D3's heading-aware chunking lands, to
  compare splitter choices against measured behaviour.
  Re-review trigger: adoption tranche A3 implementation.
- **Runtime quality**: no candidate was executed. A bake-off
  (same 20 questions over the same corpus: answer citation
  precision, podcast MOS-style listening) would settle contested
  question 3 — expensive, deferred until Thuon has a user-visible
  gap that justifies it.
- **Gemini Notebook newest formats** (Infographic, Slide Decks,
  Sites, Comics): documented surfaces only; re-review when/if
  Thuon scopes a generative-artifact tranche.
- **Clip-level behaviour of Lilbee rerank model**: unnamed in docs;
  check the engine repo (`tobocop2/lilbee`) if D2 measurement
  suggests a specific candidate.
- **Re-review condition for this synthesis:** any candidate ships a
  release changing its matrix row materially (watch `pushed_at`),
  or Thuon's adoption metrics (D1 verification rate, D2 latency)
  cross their recorded triggers.
