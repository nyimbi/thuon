# Stage-9 depth review — `notebooklm-alternatives` (fresh-context, hostile)

**Reviewer stance:** fresh context, evidence only. I read `SYNTHESIS.md`,
`README.md` (candidate table + capability matrix), `findings.yaml`
(F-NLMALT-Q1..Q10), the extracts in `docs/research/sources/gh-*.md` /
`gemininotebook-*.md`, the full converted texts in
`docs/research/sources/md/<id>.md` (the location the brief names), and —
only to locate where non-archived evidence lives — `notes/q3-knovum.md`,
`q5-synapse.md`, `q6-librenote.md`, `q7-lilbee.md`.

**Two-layer archival defect found before any entailment verdict:**
the short extracts (`sources/<id>.md`) routinely stop before the passage
that carries the claim, while their own `## Claim` section asserts the
claim anyway — in direct tension with their own `## Stop` ("Covers only
what the passages above state"). Verdicts below are scored against
`md/<id>.md` as briefed; where the short extract alone would fail, I say
so. That is an archiving failure, not (except claim 4) a fabrication:
in most cases the full `md/` text does contain the passage. But a
reader who trusts the extract layer — the layer `findings.yaml`
effectively points at — cannot discharge these claims from it.

## 1. Entailment spot-check (8 claims)

### C1. SurfSense: blend w=0.65, no reranker — **SUPPORTED**

F-NLMALT-Q2-01; SYNTHESIS.md:29-30, 106-109; README matrix "Hybrid …
top20+top20 blend w=0.65" / "Reranker ✗ explicitly none" (README.md:143-144).

`md/gh-surfsense-arch.md`: "**Blend.** `w × semantic + (1 − w) × keyword`
over the union, where `w` is the active spec's `semantic_weight`, 0.65
for bge-small" and, verbatim, "There is no reranker." Top-20 legs are in
the same passage ("the best 20 by BM25 are kept"; "takes the 20 closest
chunks"). The short extract (`gh-surfsense-arch.md` Passages 1+3) also
carries both. This is the cleanest claim in the topic. Caveat: 0.65 is
*bge-small's spec weight*, not a universal SurfSense constant —
SYNTHESIS.md:106 says "w=0.65 for its embedder", which is accurate; the
matrix cell drops the qualifier.

### C2. Bowerbird: quote verification incl. ellipsis rule — **SUPPORTED** (core); formalisation slightly overstated

F-NLMALT-Q4-01/Q4-02; SYNTHESIS.md:118-129.

`md/gh-bowerbird-readme.md`: "Each citation in an answer carries the
words it quotes. Bowerbird looks those words up in the source the
citation names: in the cited passage, or in another passage of the same
source… A quote that isn't there, or that the answer attributes to the
wrong source, is marked unverified, and the footer counts how many were
found. A quote shortened with an ellipsis counts only when each of its
pieces is long enough to stand on its own and the pieces sit close
together. The check shows that the quoted words are in the source, not
that the answer reads them correctly."
`md/gh-bowerbird-arch.md`: "The check compares letters and digits only,
since PDF text layers split words unpredictably, and limits how much an
ellipsis may skip."

Everything load-bearing is verbatim there, including the presence-only
bound and the missing numeric thresholds (correctly flagged
undocumented at SYNTHESIS.md:124-125, README.md:299-301). Two
overstatements at the margin: (a) SYNTHESIS.md:120-122 formalises this
as substring inclusion under normalisation — the sources say
"looks up"/"compares letters and digits only", not a stated substring
algorithm, so `normalize(q) ⊆ normalize(text(s))` is the reviewer's
reconstruction, presented as formalisation; (b) SYNTHESIS.md:126-127
"bounds hallucinated-quote rate to zero by construction for the
verified subset" is true only conditional on the checker's
implementation matching the docs — no code was inspected for
`cite::verify` itself. The short extract carries the README passage but
truncates "not that the answer reads them correctly", so the
presence≠entailment bound is extract-unsupported, md-supported.

### C3. Synapse podcast: real code, delegated synthesis — **SUPPORTED in md; OVERSTATED in short extract**

F-NLMALT-Q5-01/Q5-02; SYNTHESIS.md:20-22, 163-167.

`md/gh-synapse-podcast.md` (full `podcast_commands.py`): "try: from
podcast_creator import configure, create_podcast except ImportError…
raise ValueError("podcast_creator library not available")"; "configure("speakers_config",
{"profiles": speaker_profiles_dict})"; "# 8. Generate podcast using
podcast-creator … result = await create_podcast(content=…,
speaker_config=…, episode_profile=…)"; `_resolve_model_config` applied
per outline/transcript/voice profile; profile-missing `raise ValueError`
lines match F-NLMALT-Q5-02. Verdict "real orchestration, synthesis owned
by external podcast-creator" is exactly right — and the synthesis does
not oversell it (README.md:127, SYNTHESIS.md:166).

But the short extract `gh-synapse-podcast.md` contains only three
passages ending at "episode = PodcastEpisode(… audio_file=None,
transcript=None, outline=None,) await episode.save()" — **no**
`podcast_creator` import, **no** `create_podcast` call, **no** model
resolution in its passages, while its `## Claim` asserts all three.
Anyone auditing from the extract layer must mark this UNSUPPORTED;
only the md/raw layer rescues it. The claim's sources list in
findings.yaml cites the extract id, so the discharge chain is broken
as archived even though the underlying fact checks out.

### C4. LibreNote: slide_deck/video_overview/infographic enums unimplemented — **UNSUPPORTED in archived sources**

F-NLMALT-Q6-03; SYNTHESIS.md:82-84, 173-176; README.md:152, 209-212, 230.

Zero hits for `slide_deck|video_overview|infographic` in
`md/gh-librenote-studio.md`, `md/gh-librenote-readme.md`, and
`md/gh-librenote-tree.md` (verified by grep; the archived studio file is
`artifact-registry.ts`, which contains the seven implemented keys —
flashcards, quiz, report, data_table, mind_map, audio_overview,
visual_flow — and no such types). The short extract's `## Claim`
("enumerates … including unimplemented slide_deck/video/infographic
entries") asserts precisely what none of its three passages contain;
its passages show mind-map, audio and quiz registry entries only.

The actual evidence lives in `notes/q6-librenote.md:339-354`, quoting
`src/db/schema.ts:39-51` and `src/types/studio.type.ts:5-14` fetched
"[stdout]" — explicitly **not archived, not sha-pinned**
(q6-librenote.md:36-48). The researcher may well be right; as archived,
this is note-only. Worse, the synthesis misattributes twice:
README.md:210 says "README/registry enumerate slide_deck…" — the note
itself says the README does **not** claim them ("Credit: the README
does not claim them — its '8 types' matches the Zod enum exactly",
q6-librenote.md:352-354) and the enumeration is the *DB* enum in
`schema.ts`, not the artifact *registry* that `gh-librenote-studio`
actually archives. SYNTHESIS.md:174 "enum/UI promises beyond
implementation" inherits the misattribution: there is no archived UI
promise for these types at all. **This claim should be downgraded to
`reported (researcher note, unarchived)` or the schema file archived.**

### C5. Lilbee: rerank after RRF, optional cross-encoder, no model named, "a moment of extra latency" — **SUPPORTED in md; OVERSTATED in short extracts**

F-NLMALT-Q7-01; SYNTHESIS.md:19, 27-28, 183-184; README.md:144, 302-303.

`md/gh-lilbee-arch.md`: "A topic search runs keyword and vector search
together and merges them with reciprocal-rank fusion. Query expansion
runs only when the first keyword probe is not confident. An optional
cross-encoder reranks the results, a cap keeps one source from filling
the context…" — placement after fusion, before generation, verbatim.
`md/gh-lilbee-readme.md`: "Turn reranking on in Settings when answers
keep citing almost-right notes. It costs a moment of extra latency per
question." No-model-named: grep of both md files finds no specific
reranker model (`bge-reranker|jina|cohere` rerank names: 0 hits), and
the claim is honestly scoped to "in the fetched docs" — as a negative
it can never be stronger than that, and the synthesis keeps the scope.

Short extracts fail this claim almost completely:
`gh-lilbee-arch.md` Passages 1-3 are three Mermaid subgraph fragments
with **no rerank sentence at all**, yet its `## Claim` asserts
"places reranking after hybrid retrieval"; `gh-lilbee-readme.md`
Passage 1/2 mention reranking only as a fleet role. The placement,
conditional-expansion and latency evidence exists only in md/raw and
in `notes/q7-lilbee.md:98-119`. Same archival defect as C3.

### C6. Knovum: six typed objects + revision-tied citations — **SUPPORTED in md; typed objects OVERSTATED in short extract**

F-NLMALT-Q3-01/Q3-02; SYNTHESIS.md:78, 147-148; README.md:125, 145-146.

`md/gh-knovum-readme.md`: "Use six built-in knowledge object types —
**Concept, Question, Claim, Evidence, Experiment, and Decision** — or
create your own. Connect them with relationships such as _supports_,
_contradicts_, _answers_…" and "cite the passages they rely on, and
each citation keeps its location in the source: a page in a PDF, a time
range in a recording, or a heading in a note… Citations are tied to
the source revision they quote. When a source changes, a citation can
become detached instead of silently pointing to content that has
moved." Both halves verbatim-supported in md. In the short extract,
only the revision sentence survives (Passage 1); the six types and the
recording/heading locators asserted in F-NLMALT-Q3-01/Q3-02 appear
nowhere in its passages. Note also that both are README claims with no
code corroboration — F-NLMALT-Q3-01/02 are correctly `reported`, but
the candidate-table USP ("Typed objects (Claim/Evidence/Decision),
revision-tied citations", README.md:125) reads as established fact.

### C7. SurfSense citations addressed by (chunk_id, start_line, end_line) — **SUPPORTED in md; OVERSTATED in short extract**

F-NLMALT-Q2-02; SYNTHESIS.md:141-142, 217-219.

`md/gh-surfsense-arch.md` Interface section: "A `Hit` carries
`chunk_id`, `document_id`, the document's `title`, the passage
`content`, `start_line`, `end_line` and `score`"; Index section:
"Because both indexes key on chunk ids, a hit is a chunk row, and the
citation panel can load that chunk's neighbours by position."
Grounded — with one semantic step the synthesis elides: the md says
*hits* carry these fields and the *citation panel loads neighbours by
position*; "citations are addressed by chunk id plus lines"
(F-NLMALT-Q2-02) is a fair but not verbatim inference from those two
sentences. The short extract contains neither sentence (its passages
cover ranking and known gaps only), so extract-level: unsupported.

### C8. LibreNote implemented artifacts + Cohere rerank / hardcoded OpenRouter inference — **OVERSTATED (half-supported)**

F-NLMALT-Q6-01 (and the matrix cells that depend on it:
README.md:144 reranker ✓, 151 audio "Kokoro via OpenRouter", 155
local-only ✗, 204-208).

`md/gh-librenote-studio.md` does contain registry entries with schemas
and prompts for flashcards, quiz, mind_map, audio_overview (and per
grep also report/data_table/visual_flow keys) — so "registry entries
exist" is supported. Everything stronger is not in any archived md:
grep of all `*librenote*` md files finds **0 hits** for
`cohere/rerank-v3.5`, `ministral-8b-2512` and `hexgrad/kokoro-82m`.
The hardcoded-model, Cohere-rerank, viewer/progress and RLS evidence
is exclusively `notes/q6-librenote.md` quoting stdout-only files
(`ai.constants.ts`:85-102, `rag-search.service.ts`:142-159,
viewers:205-243, schema RLS:371-378). SYNTHESIS.md:31-32 promotes this
to "hardcoded OpenRouter models per Q6 code inspection" without the
`reported`/unarchived qualifier that README.md:253-256 does carry —
internal inconsistency in hedging between the two documents. The
archived `gh-librenote-readme.md` itself openly says "Any model on
OpenRouter", which supports "inference is OpenRouter-hosted if you use
it" but not "hardcoded" and not "Cohere rerank-v3.5".

**Spot-check (not counted):** `gemininotebook-audio.md` fully supports
the Gemini baseline used at SYNTHESIS.md:151 — "Deep Dive (default)…
The Brief… The Critique… The Debate" and Interactive mode ("select
**Join**… The hosts will respond with a personalized answer"). Clean.

**Tally against md/:** SUPPORTED ×5 (C1, C2-core, C3, C5, C6), SUPPORTED
with inference step ×1 (C7), OVERSTATED ×1 (C8), UNSUPPORTED ×1 (C4).
Against the short-extract layer: SUPPORTED ×2 only (C1, C2-partial).
The research is mostly *right*; its archive layer is not proof of it.

## 2. Matrix audit (README.md:136-156)

The matrix's legend ("✓ shipped (primary evidence)") conflicts with the
method's own rule (README.md:88-90: README-only claims are "recorded
`reported`, never matrix-checked ✓"). Findings are almost all
`strength: reported` — single-source, self-authored. Flagged cells,
stronger than their F-claims warrant:

1. **Entire Ingest block (138-142):** ✓ for PDF/web/YouTube/audio across
   all six competitors rests on README feature lists (e.g. Knovum
   ✓ YouTube from "Paste a link to save… a YouTube… video"). No F-claim
   per cell; no code inspected for most ingest paths. By the topic's own
   rule these are ◐ at best.
2. **Gemini "Hybrid BM25+vector ✓ (undisclosed)" (143):** self-
   contradictory cell — a ✓ whose parenthetical admits no evidence.
   Should be "—".
3. **Reranker row (144):** LibreNote "✓ Cohere rerank-v3.5 (per Q6 note)"
   — researcher-note-only, stdout files, see C8. Lilbee "✓ optional
   cross-encoder role" — README/arch claim, no model, no code, no
   runtime; ✓ upgrades a documented intention to "shipped".
4. **Cited chat row (145):** Synapse "✓ citation_enforcer (Q5 note)" —
   no archived source contains `citation_enforcer` code (md grep: only
   a tree filename); `notes/q5-synapse.md:190` itself warns "whether
   every chat answer path invokes it was not traced end-to-end".
   LibreNote "✓ chunk citations" — note-only (C8).
5. **Quote verification row (146):** Synapse "◐ enforcer (Q5 note)" and
   Lilbee "◐ wiki verified pre-publish" both promote note/README claims
   into a verification-adjacent symbol; neither is presence-checking in
   Bowerbird's sense, and the row's own bold ✓ for Bowerbird is the only
   cell here with md-level algorithmic evidence.
6. **Flashcards/Quiz (149):** LibreNote "✓ real code, progress" —
   viewers/progress are q6-note stdout only (C8); SurfSense "✓
   flashcards (topics)" is a README table cell (`gh-surfsense-readme`
   Passage 1) promoted to ✓.
7. **Mind map (150):** LibreNote "✓ React Flow" — note-only viewer
   imports (q6-librenote.md:238-243); archived studio md shows a schema,
   not React Flow.
8. **Audio overview (151):** LibreNote "✓ Kokoro via OpenRouter" —
   model id note-only (C8). SurfSense "✓ podcast w/ transcript" —
   README create-column claim only; F-NLMALT-Q2-03 honestly hedges
   "(README create-column claim)" and the matrix drops the hedge.
   Synapse ✓ is the one podcast cell with code behind it (C3).
9. **Sharing (154):** LibreNote "✓ RLS/collaborators (Q6)" — note-only
   schema quotes. SurfSense "◐ self-host multiuser?" — a question mark
   inside a matrix cell is an unsupported cell wearing a ◐.
10. **Local-only inference (155):** Knovum "✓ on-device" overstates —
    its own README (md:40, 197) says answers/generation go to a
    provider-selected cloud model unless a local endpoint is chosen;
    search/OCR/ASR are local, inference is not unconditionally so.
    Bowerbird "✓ local search/OCR/speech" is correctly scoped in-cell
    but sits under a row labelled "Local-only inference" while answers
    come from "any model you choose" (md readme:11). LibreNote "✗
    OpenRouter hardcoded" — directionally supported by its README's
    OpenRouter framing, but "hardcoded" specifically is note-only (C8).

Cells that are *honest*: Reranker ✗ for Bowerbird/Knovum-adjacent
absence claims are scoped as "none named" in findings; the
Video/slides LibreNote "◐ enums only, unimplemented" cell has the right
symbol but, per C4, its evidentiary basis is unarchived.

## 3. Depth scores (0–3)

*Judge-bias disclosure: I am a fresh-context reviewer but from the same
model family as the researchers/coordinator — fresh context removes
anchoring on their notes, not correlated blind spots (e.g. shared
priors that RRF/blend descriptions mean what they say, or that a README
table is evidence of shipped behaviour). Scores below should be read as
upper bounds for that reason; agreement between me and the authors is
weak evidence.*

- **Specificity: 2** — Load-bearing mechanisms are pinned to constants
  and rules (w=0.65 for bge-small, letters+digits comparison, ellipsis
  stand-alone-and-close rule, rerank-after-RRF placement), but the
  18×7 matrix mostly trades in unparameterised ✓s.
- **Independence: 1** — Every competitor claim rests on that project's
  own README/docs/code; the only measured/independent layer is GitHub
  API metadata (identity, licence, stars), and Gemini is vendor docs —
  no user reports, benchmarks, or third-party inspection anywhere.
- **Corroboration: 2** — SurfSense, Bowerbird and Synapse claims are
  triangulated across README + architecture + code (md layer), but
  LibreNote's hardest claims and Synapse's citation enforcer rest on
  unarchived stdout inspection, and nothing was executed.
- **Contradiction: 2** — Real contradictions are surfaced and adjudicated
  (SurfSense no-reranker vs expectation, LibreNote local-vs-cloud,
  Bowerbird presence-vs-entailment), but the review missed its own
  extract-vs-md truncation and misattributed the LibreNote DB enum to
  "README/registry".
- **Completeness: 1** — Six candidates + baseline across 18 capabilities
  looks complete, but most matrix cells trace to no F-claim at all,
  SurfSense chunking is an admitted gap, Gemini's newest formats are
  surface-only, and several "complete" rows (ingest, sharing) are
  README-list completeness, not evidence completeness.
- **Actionability: 3** — Decisions D1–D5 each name the mechanism, the
  source claim, acceptance criteria and a reversal trigger
  (README.md:272-278; SYNTHESIS.md:204-233); this is the dimension the
  run was actually optimised for, and it shows.

## 4. Weakest claim

**F-NLMALT-Q8-01** — "No verified project (or Gemini Notebook per its
docs) combines quote-level citation verification, a reranker, and local
podcast generation in one surface" (findings.yaml; SYNTHESIS.md:16-25,
the executive thesis and Thuon's stated opening).

It is an `inferred` universal negative over six projects whose matrix
rows contain admitted "—" (not established) cells in exactly the
relevant rows (Gemini reranker "—", Synapse reranker "—",
LibreNote quote-verification ✗ on note-evidence). "No *verified*
project combines…" is hedged, but the hedge does the work: absence of
evidence in two fetched files per project is not evidence of absence in
the codebase, and a single undiscovered rerank stage in Bowerbird or a
quote check in Lilbee's successor surface would falsify the strong
reading that the synthesis then builds D1+D2+A4 separability on.

**Evidence that would change it:** a per-project, archived, code-level
negative search — for each of the six repos, a tree-wide grep (rerank/
cross-encoder symbols, quote-verify/presence-check modules, TTS/podcast
pipeline) with the search itself archived as a source — or one runtime
demonstration of any single project doing two of the three. Until then
Q8-01 should read "no project *in the fetched docs* combines all three".

Runner-up (weakest *archived-evidence* claim, §C4): F-NLMALT-Q6-03,
unsupported in every archived md file; archiving `src/db/schema.ts`
(and `studio.type.ts`) would either support it in one step or kill it —
cheapest fix available in this topic.

## Required repairs before this depth review can pass

1. Archive `librenote-ai/src/db/schema.ts` + `src/types/studio.type.ts`
   (+ `ai.constants.ts` / `rag-search.service.ts` if C8 claims are to
   stand), or downgrade F-NLMALT-Q6-01/Q6-03 and the dependent matrix
   cells to `reported (note-only)`.
2. Re-extract the short extracts so each `## Claim` is entailed by its
   own passages (Synapse `create_podcast`, Lilbee arch rerank sentence,
   Knovum six-types sentence, SurfSense Hit-interface sentence are all
   in md/ and merely need quoting).
3. Downgrade matrix cells per §2 (esp. 143 Gemini hybrid → "—", 144
   LibreNote/Lilbee reranker ✓ → ◐, 145 Synapse/LibreNote cited-chat ✓
   → ◐) or add the F-claims with archived sources to earn the ✓s.
4. Fix the LibreNote enum attribution (DB enum in `schema.ts`, not
   README/registry; README does not claim those types).
