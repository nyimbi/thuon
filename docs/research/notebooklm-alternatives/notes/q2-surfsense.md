# Q2 — SurfSense deep dive (MODSetter/SurfSense)

Primary sources only: GitHub API JSON + repo `README.md` (branch `main`) + one in-repo
architecture doc, `docs/architecture/search.md`, stored as
`docs/research/sources/raw/gh-surfsense-arch.md`. Verbatim quotes are copied from those
files; anything not directly quoted is marked **INFERRED** / not established. No other
project was examined for this note.

## Identity

From `docs/research/sources/raw/gh-surfsense-api.json` (GitHub REST `GET /repos/MODSetter/SurfSense`), exact fields:

- `full_name`: `"MODSetter/SurfSense"`
- `stargazers_count`: `17501`
- `forks_count`: `1736`
- `pushed_at`: `"2026-12-11T07:05:13Z"`
- `created_at`: `"2024-07-30T23:00:09Z"`
- `updated_at`: `"2026-12-14T05:57:09Z"`
- `default_branch`: `"main"`
- `license.spdx_id`: `"Apache-2.0"`; `license.name`: `"Apache License 2.0"`; `license.key`: `"apache-2.0"`
- `language`: `"Python"`; `size`: `474028`; `open_issues_count`: `85`
- `description`: `"Air-gapped, private AI for confidential documents. Open-source NotebookLM alternative that runs on your computer. Join our Discord: https://discord.gg/ejRNvftDp9"`
- `homepage`: `"https://www.surfsense.com"`
- `archived`: `false`; `disabled`: `false`
- `topics`: `["air-gapped", "document-ai", "electron", "flashcards", "legal-ai", "local-ai", "local-first", "local-llm", "mcp", "mcp-server", "notebooklm", "notebooklm-alternative", "notebooklm-mcp", "offline", "ollama", "privacy", "private-ai", "rag", "self-hosted", "self-hosted-ai"]`

Activity signal (interpretation, not a quote): `pushed_at` three days before
`updated_at`/fetch date (2026-12-14) and 17.5k stars / 1,736 forks indicate an actively
maintained, popular repo at fetch time. Commit-level activity was not fetched (out of scope).

README corroborates licence and identity:

> "SurfSense is a free, open-source desktop app for confidential documents. A private, NotebookLM-style AI agent that researches, transforms and edits your documents, on your machine. The index stays on your disk, you pick the model, local or remote, and there is no account."
> — README, intro paragraph after the demo videos

> "Apache-2.0. See [LICENSE](LICENSE)."
> — README, "License" heading

## Feature claims

### 1. Ingest / source types & connectors

- > "2. Drop your files or folders in your sources."
  > — README, "Quick start" (step 2)

  Interpretation: primary ingest in the README story is local files/folders dropped into sources; no cloud-drive connector list is given in the downloaded files.

- > "| **PDF** | ✓ scanned pages too³ | ✓ | Fill and flatten forms; stamp watermarks, page numbers, headers, footers | Merge, split, extract, rotate, reorder pages |"
  >
  > "| **Books** EPUB, MOBI, AZW3 | ✓ without DRM | — | — | — |"
  >
  > "| **Recordings** WAV, MP3, FLAC, Ogg Vorbis | ✓ transcribed on your machine | — | — | — |"
  > — README, "What it does with each format" table

  Interpretation: source types are enumerated per-format in that table: PDF (incl. scanned/OCR), Word `.docx`, Excel `.xlsx`, PowerPoint `.pptx`, CSV, images (PNG/JPEG/TIFF/BMP/WebP), Markdown/plain text, HTML, books (EPUB/MOBI/AZW3, no DRM), and recordings (WAV/MP3/FLAC/Ogg Vorbis). Full cell set is in the table at lines 80–91 of the downloaded README.

- > "**Built in, free:** the agent and **Add from the web**, in Sources, search the web through a SearXNG server you add in Settings › Network, and read pages and YouTube transcripts on your own connection, with no plugin and no license."
  > — README, "Plugins"

  Interpretation: web ingest = user-supplied SearXNG for search plus page/YouTube-transcript reading on the user's own connection; this is built in, not a plugin.

- > "Connect them in **Settings › Plugins**: MCP servers from the [plugin registry](backend/plugins/registry), such as DeepWiki and Notion, or any you add by URL. They stay off until you allow them."
  > — README, "Plugins"

  Interpretation: the connector extensibility story is MCP/plugin-based (DeepWiki, Notion named; arbitrary MCP by URL), off by default. **INFERRED:** no first-party Google Drive / OneDrive / Slack-style connector list is stated in the downloaded files; do not claim one exists from these sources.

### 2. Chunking strategy

- > "The workspace is the scope; chunks are what is searched."
  > — `gh-surfsense-arch.md` (`docs/architecture/search.md`), "Interface"

- > "Because both indexes key on chunk ids, a hit is a chunk row, and the citation panel can load that chunk's neighbours by position."
  > — `gh-surfsense-arch.md`, "Index"

- > "`chunks_fts` is an FTS5 table with external content over `chunks`, declared with the tokenizer `shared/tokenizer.py` names, and `chunk_vectors` a vec0 table keyed by chunk id. Triggers on `chunks` keep the keyword index in step, including on cascade, and ingest writes the vectors ([`data-model.md`](data-model.md), [`documents.md`](documents.md))."
  > — `gh-surfsense-arch.md`, "Index"

  Interpretation: the downloaded files establish *that* content is chunked and indexed (FTS5 + vec0, keyed by chunk id, ingest writes vectors, hits carry `start_line`/`end_line`), but **chunk size, overlap, splitter/recursive strategy, and per-format chunking are NOT stated** in `README.md` or `search.md`. The arch doc defers ingest detail to `documents.md` / `data-model.md`, which were not fetched (one-docs-file limit for this packet). **INFERRED (low confidence):** chunking likely lives in the ingest pipeline referenced from `search.md`; any specific size/strategy claim would be speculation from these two sources.

### 3. Hybrid search + reranking (models)

- > "`retrieve()` finds the passages in a workspace that best answer a query. Two legs widen recall, a keyword match and a nearest-neighbour search over embeddings, and a weighted blend of the two decides the order, meaning counting for rather more than words. It runs in the calling process against the same SQLite file as everything else. Chat calls it, and so does Studio's grounding ([`studio.md`](studio.md), Grounding)."
  > — `gh-surfsense-arch.md`, intro paragraph

  Interpretation: hybrid retrieval = BM25 keyword leg + embedding nearest-neighbour leg, blended; runs in-process against SQLite.

- > "2. **Keyword leg.** The query is split into terms by the index's own tokenizer, each quoted against FTS5's query grammar and joined with `OR` to keep recall wide. `chunks_fts` is matched, joined to `chunks` and `documents` for the workspace and document filters, and the best 20 by BM25 are kept."
  > — `gh-surfsense-arch.md`, "How it ranks", step 2

- > "3. **Vector leg.** A sqlite-vec nearest-neighbour search over the active index's vector table, `chunk_vectors`, takes the 20 closest chunks of the workspace or the scope."
  > — `gh-surfsense-arch.md`, "How it ranks", step 3

- > "4. **Blend.** `w × semantic + (1 − w) × keyword` over the union, where `w` is the active spec's `semantic_weight`, 0.65 for bge-small, cut to `top_k` with cosine breaking a tie."
  > — `gh-surfsense-arch.md`, "How it ranks", step 4

- > "A paraphrase that shares no words with its passage still arrives through the vector leg. There is no reranker."
  > — `gh-surfsense-arch.md`, paragraph after "How it ranks"

  Interpretation: **there is no cross-encoder/reranker stage** in the documented design — ordering is the weighted blend (default `semantic_weight` 0.65 for the named `bge-small` spec) over the union of the top-20 BM25 and top-20 vector candidates, with each candidate's own cosine measured for the blend. This directly contradicts any "hybrid + rerank" template assumption for SurfSense.

- > "1. **Embed the query** with the active embedding index's model, the one ingest wrote with, adding the spec's query prefix if it has one (bge-small has none). The import is lazy, so onnxruntime and the model load on the first query rather than when the API starts."
  > — `gh-surfsense-arch.md`, "How it ranks", step 1

- > "A question in one language does not find its answer in another. Cosine alone puts the answering passage in the top 5 for 1 of 8 such queries, and the blend for 2 of 8: bge-small is English-only, so no ranking recovers it."
  > — `gh-surfsense-arch.md`, "Known gaps"

  Interpretation: `bge-small` is the only embedding model actually named in the downloaded files (via onnxruntime, lazy-loaded); the doc frames it as the active/English-only spec and flags cross-lingual retrieval as a known gap, with a multilingual embedder described as future work in a proposal. Other embedders are implied by "the active embedding index's model" / spec weights but not enumerated here. **INFERRED:** do not claim a specific model zoo (e.g. Ollama-hosted models) from these files alone; the API `topics` include `ollama`/`local-llm`, which is a weaker signal than the arch doc.

### 4. Citation mechanism

- > "| Format | Research (cited answers) | Create | Edit (as a copy) | Transform |"
  > — README, "What it does with each format" table header

- > "- A `Hit` carries `chunk_id`, `document_id`, the document's `title`, the passage `content`, `start_line`, `end_line` and `score`, which is 1 minus the cosine distance. Hits come back best first."
  > — `gh-surfsense-arch.md`, "Interface"

- > "Because both indexes key on chunk ids, a hit is a chunk row, and the citation panel can load that chunk's neighbours by position."
  > — `gh-surfsense-arch.md`, "Index"

  Interpretation: citations are chunk-addressed: a hit carries document id/title plus `start_line`/`end_line` provenance, and a citation panel resolves a chunk id to neighbouring chunks by position. The exact UI rendering (footnote numbers, hover cards) is **not** described in the downloaded files — **INFERRED** only that provenance is line/chunk-based, not page-image-based.

### 5. Podcast / audio generation

- > "| **Podcast** (audio) | — | ✓ with a transcript, voiced on your machine by default | — | — |"
  > — README, "What it does with each format" table

- > "| **Recordings** WAV, MP3, FLAC, Ogg Vorbis | ✓ transcribed on your machine | — | — | — |"
  > — README, same table

  Interpretation: podcast is a *Create* output (audio + transcript), voiced locally on-machine by default; this is distinct from recording *ingest*, which is transcribed on-machine. Voice/TTS model, speaker count, and script-generation details are **not** named in the downloaded files — **INFERRED:** NotebookLM-style multi-host dialogue is plausible given the product positioning ("Open-source NotebookLM alternative that runs on your computer", README header), but is not quoted/established here.

### 6. Report generation

The word "report" does not appear in either downloaded text file (verified by grep; see Download log). The closest primary-source evidence is the README "Create" column and the search doc's mention of Studio grounding:

- > "**Add sources from the web, then turn them into a web page**"
  > — README, bold caption above the second demo video

- > "| **Excel** `.xlsx` | ✓ the agent also reads formulas | ✓ with formulas and native charts | ✓ cell values and formulas | Analyse with pandas, chart the results |"
  > — README, "What it does with each format" table

- > "Chat calls it, and so does Studio's grounding ([`studio.md`](studio.md), Grounding)."
  > — `gh-surfsense-arch.md`, intro paragraph

  Interpretation: **INFERRED:** "report generation" in SurfSense terms appears to be the *Create* column (create Word/Excel/PowerPoint/Markdown/HTML/web-page/image outputs from sources, with Studio grounding answers via the same `retrieve()`), not a named "report" feature in these sources. Any claim about templated/long-form report generation, report types, or export formats beyond the table cells would need `studio.md`/`documents.md`, not fetched under this packet's one-file limit.

## Architecture notes

From the downloaded files only:

- **Form factor / deployment:** desktop app (Windows/macOS/Linux installers in README download table) plus Docker self-hosting: "> Docker self-hosts it on a server you open from any device on your network. Run the same command again to update." (README, note under the download table). Positioning: "> **Air-gapped, private AI for confidential documents.**" / "Open-source NotebookLM alternative that runs on your computer." (README header). "> | Runs offline / air-gapped | No | **Yes** |" and "> | Your documents leave your machine | Yes | **No**, unless you pick a remote model |" (README, "How it compares"). "> | Models | Gemini only | Any OpenAI-compatible API, or a local one |" (README, "How it compares").
- **Backend language:** API `language` = `"Python"` (see Identity). **INFERRED:** an Electron shell is suggested only by the `electron` topic tag; not quoted in README/arch text fetched.
- **Storage / index:** SQLite single file — "> It runs in the calling process against the same SQLite file as everything else." (`search.md`, intro). Keyword index: FTS5 external-content table `chunks_fts` over `chunks`, BM25 top-20. Vector index: sqlite-vec `vec0` table `chunk_vectors` keyed by chunk id; version pinned in prose: "> sqlite-vec 0.1.9 applies that filter before it takes `k`" (`search.md`, "How it ranks" step 3).
- **Embedding model named:** `bge-small` — `semantic_weight` 0.65, no query prefix, English-only (known gap), loaded via onnxruntime lazily on first query. The embedder is per-index: "> Embed the query with the active embedding index's model, the one ingest wrote with" (`search.md`, step 1), i.e. query embedding must match the index that ingest wrote.
- **Reranker:** none — "> There is no reranker." (`search.md`, after "How it ranks"). Ranking is the absolute-score blend (ADRs 0031/0033 linked from `search.md`), each candidate rescored by its own cosine.
- **Tokenizer:** one shared rule for index and query (`shared/tokenizer.py`), combining marks kept inside words (Devanagari example); known gap for Japanese/Chinese clause-as-token in FTS5 (`search.md`, "Known gaps").
- **Plugins/MCP:** MCP servers via plugin registry or arbitrary URL, off until allowed (README, "Plugins"); built-in web search via user-configured SearXNG.
- **Evaluation:** ranking measured by `scripts/run_retrieval_eval.py` over a fixed corpus through the real ingest pipeline (`search.md`, "Tests"); not a product benchmark claim.

Not established from these files: LLM provider list beyond "Any OpenAI-compatible API, or a local one", frontend framework, chunking parameters, TTS/podcast voices, and any hosted/cloud deployment. The README download/pricing links point to surfsense.com, but no cloud-hosting terms are quoted in the downloaded text — **INFERRED:** treat deployment as local desktop + Docker self-host per these sources.

## Download log

All fetches via `curl -sL -A "Mozilla/5.0"` from repo root `/Users/nyimbiodero/src/pjs/Thuon`.

| File (stored) | URL fetched | HTTP | Bytes | sha256 |
|---|---|---|---|---|
| `docs/research/sources/raw/gh-surfsense-readme.md` | `https://raw.githubusercontent.com/MODSetter/SurfSense/main/README.md` | 200 | 7493 | `b3792303c4a63491187389f44408f1f6b92856579efbdeeca88335a31234c67c` |
| `docs/research/sources/raw/gh-surfsense-api.json` | `https://api.github.com/repos/MODSetter/SurfSense` | 200 | 11402 | `09f154e540650f27731a3469410382607b498e89804fc2a2d94500528b0e3973` |
| `docs/research/sources/raw/gh-surfsense-arch.md` | `https://raw.githubusercontent.com/MODSetter/SurfSense/main/docs/architecture/search.md` | 200 | 7943 | `f3789580781457b53d79aa4986a95de2020805858f963bdf0690c6d2c943270a` |

Branch resolution: `main` worked on first try for both README and `docs/architecture/search.md` — no fallback to `master`/`dev` was needed (negative result: fallback URLs were not fetched).

Selection of the one arch file: README line 116 links "How it works is in [`docs/`](docs/README.md)"; the docs index points to `architecture/overview.md` as the start, but `search.md` was chosen as the single stored docs file because it directly documents hybrid search, blending, the (absent) reranker, embedding model, and the citation-panel/chunk-id mechanism. A GitHub contents listing of `docs/architecture/` during selection showed `docs/architecture/README.md` does not exist (404 from the contents API) — transient exploration only, not a stored download, and not relied on for any claim above.

Negative results within the stored files (grep-verified): the string `report` appears in neither `gh-surfsense-readme.md` nor `gh-surfsense-arch.md`; no chunk size/overlap/splitter is stated in either; no reranker model exists in the documented design ("There is no reranker."); no first-party cloud-drive connector list is stated.

## Speculation flags (consolidated)

- **INFERRED:** Electron frontend (only the `electron` API topic hints at it).
- **INFERRED:** podcast dialogue format/voices/TTS model (README says only "with a transcript, voiced on your machine by default").
- **INFERRED:** "reports" = README *Create* outputs + Studio grounding (the word "report" is absent from both downloaded files).
- **INFERRED:** citation UI rendering beyond chunk-id + line-range provenance and neighbour-by-position panel loading.
- **INFERRED:** embedder zoo beyond named `bge-small` (per-index spec is documented; the catalogue is not in these files).
- **NOT ESTABLISHED in downloaded files:** chunking size/overlap/strategy; per-format parsers; Google Drive/OneDrive/Slack connectors; cloud-hosted deployment terms; LLM provider catalogue.
