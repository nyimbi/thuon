# Q7 — Obsidian-Lilbee (tobocop2/obsidian-lilbee): vault-native design + reranking role

Boundary: Obsidian-Lilbee only. Evidence: raw README + GitHub API JSON fetched this run, plus the
architecture doc the README links for reranking/search (in the separate `tobocop2/lilbee` engine repo — see Download log).
Locators: `gh-lilbee-readme.md:<line>` = obsidian-lilbee README (main); `gh-lilbee-arch.md:<line>` = lilbee engine `docs/architecture.md` (main).

## 1. Identity (API JSON)

From `gh-lilbee-api.json`:

| Field | Value |
|---|---|
| full_name | `tobocop2/obsidian-lilbee` |
| description | "Obsidian community plugin: your vault as a private, self-hosted NotebookLM alternative. A built-in manager downloads and runs local AI models in one click, or use your Ollama and LM Studio. Cited answers from notes, PDFs, and code. Crawl websites into your library." |
| homepage | `https://obsidian.lilbee.sh` |
| html_url | `https://github.com/tobocop2/obsidian-lilbee` |
| created_at | `2026-03-15T08:36:02Z` |
| pushed_at | `2026-12-10T22:36:22Z` |
| updated_at | `2026-11-22T02:30:03Z` |
| stargazers_count / forks_count / open_issues_count / watchers_count | 13 / 2 / 12 / 13 |
| size (API, KB) | 1521669 |
| language | TypeScript |
| default_branch | `main` |
| private / fork | false / false |
| license | MIT License (`spdx_id: MIT`, key `mit`) |
| topics | chat-with-documents, chat-with-pdf, knowledge-base, knowledge-management, lm-studio, local-ai, local-llm, note-taking, notebooklm, notebooklm-alternative, obsidian, obsidian-community-plugin, obsidian-md, obsidian-plugin, ollama, private-ai, rag, second-brain, self-hosted, semantic-search |

README corroborates license/activity surface: badge line "License: MIT" (`gh-lilbee-readme.md:31`) and "Now in the Obsidian community plugin store" / "lilbee is an official community plugin" (`:44-46`).

INFERRED / caution: `pushed_at` (2026-12-10) is later than `updated_at` (2026-11-22) in the same API payload; activity claim should cite `pushed_at` as last code push, not `updated_at`. Star count (13) is tiny relative to Q7's "actually does" question — established mechanism, not established adoption. [INFERRED: low adoption]

## 2. Plugin + engine split

Claim: Obsidian plugin is a thin UI/manager; the separate lilbee engine does indexing/retrieval/generation/wiki; plugin downloads, verifies, starts/stops the engine server (managed mode) or can point at an externally-run server (external mode).

- > "This plugin runs **[lilbee](https://lilbee.sh/)** against your vault, inside Obsidian:" — `gh-lilbee-readme.md:16`
- > "The plugin downloads and manages the server and the models. Nothing else to install. No Ollama required, but lilbee uses your Ollama, LM Studio, or cloud models if you have them." — `:23`
- > "The plugin runs lilbee in the background. On first launch it downloads the right version for your platform, starts it, and shuts it down when you close Obsidian." — `:354`
- > "Your vault is what it searches. lilbee handles indexing, retrieval, generation, and the wiki. The plugin is the interface on top." — `:356`
- > "Vaults on the same computer share one lilbee install and one model cache. Downloaded models are reused instead of fetched again, and each vault keeps its own isolated index." — `:358`
- > "One vault at a time." / "lilbee follows whichever vault you have open, and re-targets automatically when you switch. Each vault's index is saved and restored when you reopen it." — `:360`
- Managed vs external: > "In managed mode (the default) Obsidian runs the server for you" and in external mode "the plugin downloads no executable" — `:442`; external setup: "run `lilbee serve` yourself and point the plugin at its URL in Settings → Server mode → External" — `:412`
- Verification on download: > "Every server download is checked against the SHA256 digest GitHub publishes for the release. A corrupted or tampered download is discarded instead of executed" — `:382`
- Engine-side process boundary (arch doc): > "The engine qualifies. VRAM is per-process and a C++ inference crash must not take the app down, so llama-server runs externally behind llama-swap over localhost HTTP." — `gh-lilbee-arch.md:72-74`
- > "The retrieval index does not. LanceDB is an embedded mmap'd store: queries read index pages in-process" — `:76-77`
- One executable, many surfaces: > "lilbee is one executable that runs your models and searches your files with them." — `:3`; > "The same process drives the CLI, the TUI, the REST API, the MCP server and the Python library. No sidecar services run beside it." — `:5`

INFERRED: "plugin+engine split" is explicitly documented as managed-server download vs external server; it is NOT a pure in-process Obsidian plugin. [evidence-above]

## 3. Vault ingestion (notes / PDFs / code / web crawl into vault)

### 3a. Vault sync

- > "Point lilbee at your vault. It builds a searchable library from every note, PDF, ebook, and code file." — `gh-lilbee-readme.md:115`
- > "Add a single file from the right-click menu or the command palette. Run Sync vault to index everything at once. Background jobs run in a Task Center: sync, crawl, wiki build, and model downloads. Chat and search keep working while they run." — `:125`
- > "The Task Center runs two jobs at a time, so anything you start beyond that waits in the queue for a free slot." — `:125`
- > "The plugin lists your vault's files to know what to index, and to keep the index in sync as you edit." — `:453`

### 3b. Formats beyond markdown

- > "Reads more than markdown. PDFs, Office files, ebooks, CSV / TSV / JSON / YAML, 150+ programming languages, plus OCR for scans and photographed pages." — `:75`
- > "Prose and structured files. PDFs, Word / Excel / PowerPoint, ebooks, CSV / JSON / YAML. Each chunk keeps its section context." — `:295`
- > "Code, 150+ languages. Split along real functions and classes, not arbitrary line ranges." — `:296`
- > "Scanned PDFs and photographed pages. Read with OCR, including a local vision model that keeps tables and layout intact." — `:297`
- FAQ: > "Over 150 file types, with answers that cite the source." — `:465`
- Engine ingest (arch): > "Discovery hashes each file, so lilbee indexes only what changed. Xberg reads 120+ file types and splits them at headings. tree-sitter splits code by function and class. Scans go through Tesseract or a vision model. crawlberg saves web pages as markdown under `documents/_web/`." — `gh-lilbee-arch.md:96`
- > "The embedder runs on every GPU, and lilbee sizes each batch to keep them busy." — `:96`

Note count discrepancy: README says "150+" languages/file types (`:75`, `:296`, `:465`); engine arch says "120+ file types" (`gh-lilbee-arch.md:96`). Both claims preserved verbatim; do not merge. [INFERRED: marketing vs engine-doc counts differ]

### 3c. Web crawl into the vault (vault-native, offline thereafter)

- > "Save websites into your vault. Crawl a single page or a whole docs site and the pages land in your vault as markdown notes. You search, chat with, and cite them offline, even after the site changes or goes down." — `gh-lilbee-readme.md:74`
- > "Crawl a docs site, a wiki, or a vendor's API reference. The pages land in your vault as ordinary markdown notes." — `:135`
- > "Grab a single page or a whole site. Whole-site crawls follow internal links, with depth and page caps when you want them." — `:137`
- > "From then on you search or chat with that copy offline. The citations click back to the saved page, even after the site changes or goes down." — `:139`
- > "It works for crawled web pages too, where citations link back to the saved copy in your vault." — `:179`

## 4. Cited chat with click-to-source

- > "Chat with click-to-source citations" — `:18`
- > "Ask a question in plain English. lilbee answers from your vault, and every citation clicks straight back to the source line." — `:38`
- > "Ask your vault in plain English. Type a question and get an answer with citations that click straight back to the source line." — `:72`
- > "Verify in one click. Every citation opens a Source Preview scrolled to the exact spot. Surrounding paragraphs stay visible, and the cited lines are highlighted." — `:73`
- > "Every citation in a chat reply or wiki page is a live link. Click it and a Source Preview opens, scrolled to the exact spot. Surrounding paragraphs stay visible and the cited lines are highlighted. From there you open the full document or copy a deep link back." — `:177`
- Search vs Chat toggle: > "Search (the default) answers from your vault. It retrieves the most relevant passages and replies with citations you click straight back to the source." — `:341`; > "Chat turns retrieval off and talks to the model directly… No vault lookup and no citations" — `:342`; > "It's the same model either way. The toggle only decides whether your library is searched first." — `:344`
- Engine mechanism: > "every chunk goes to the model with a header that names its source." — `gh-lilbee-arch.md:110`; > "Every answer cites the source chunk." — `:3`
- Relevance floor: > "If no result passes the relevance floor, lilbee says it cannot answer." — `:110`

Comparison-table claim (README's own positioning, not independent verification): > "Search your own files, with citations | ✓ full RAG pipeline, inline per-line citations" — `gh-lilbee-readme.md:102`

## 5. Reranking role — what it is, when it runs, latency — and which model (NOT named)

### 5a. What / when

README (plugin doc):

- > "Reranking is an optional role. It re-reads the retrieved passages against your actual question before the model answers, and promotes the ones that really answer it." — `gh-lilbee-readme.md:235`
- > "Plain vector search is fast but literal. When the note that holds your answer is worded around the cause rather than your question's keywords, it can rank just below the cut. The model then answers from the wrong note." — `:237`
- > "Turn reranking on in Settings when answers keep citing almost-right notes. It costs a moment of extra latency per question." — `:239`

Engine arch doc:

- > "An optional cross-encoder reranks the results, a cap keeps one source from filling the context, and every chunk goes to the model with a header that names its source." — `gh-lilbee-arch.md:110`
- Pipeline placement in same sentence: > "A topic search runs keyword and vector search together and merges them with reciprocal-rank fusion. Query expansion runs only when the first keyword probe is not confident. An optional cross-encoder reranks the results" — `:110`
- i.e. order established: keyword+vector (+RRF merge, conditional query expansion) → optional cross-encoder rerank → source-cap → cited generation. No rerank before first retrieval; no rerank in plain "Chat" (retrieval-off) mode per `:342` above. [INFERRED from `:110` + `:341-342`]

### 5b. Which model? — NOT established from fetched files

- Neither fetched file names a specific reranker model (no BGE/Jina/Cohere/etc. name in `gh-lilbee-readme.md` or `gh-lilbee-arch.md`; grep for bge/cross-encoder/specific-model returned only the generic quotes above).
- README establishes only that rerank is a selectable catalog role: > "Chat, embedding, vision, and reranking are separate roles. Each one has its own model." — `:217`; catalog demo comment: "browse the model catalog inside Obsidian: Chat, Embed, Vision, Rerank tabs, search Hugging Face Hub" — `:223`
- Arch doc establishes type only: "optional cross-encoder" — `gh-lilbee-arch.md:110`.

[INFERRED — flagged, not asserted]: reranker is a cross-encoder, locally assignable per role, optional/off by default implied by "optional role" (`:235`) and "Turn reranking on in Settings" (`:239`). Default model identity, size, and provider remain UNRESOLVED from this packet's fetched evidence. Do not cite a model name for Lilbee reranking from this note.

### 5c. Latency tradeoff (as documented, no numbers)

- > "It costs a moment of extra latency per question." — `gh-lilbee-readme.md:239`
- No millisecond/second figure, candidate count (top-k reranked), or hardware condition is given in either fetched file. [INFERRED: latency cost is qualitative only in this evidence set]

## 6. Model fleet management (chat / embed / vision / rerank, GPU placement)

- Roles: > "Chat, embedding, vision, and reranking are separate roles. Each one has its own model." — `gh-lilbee-readme.md:217`
- Catalog: > "Open the Model Catalog from the command palette or the chat toolbar. It browses featured picks or searches Hugging Face Hub. It shows each model's size and memory before you pull, and flags the ones that won't run on your hardware." — `:219`
- Downloads are local/on-demand: > "On first launch the plugin fetches the lilbee server, a few hundred MB. It fetches each model you pick from the catalog when you pick it, a few hundred MB up to several GB each." — `:50`
- Fleet process model: > "lilbee runs its models as a fleet. Chat, embedding, reranking, and vision each run in their own process, and lilbee decides where they go." — `:261`
- Automatic placement: > "On a single GPU or a Mac's unified memory there's nothing to decide, so it runs everything together. With two or more GPUs it packs the roles across your cards automatically, and splits a model that's too big for one card across several." — `:263`
- > "Spreads models across your GPUs. Chat, embedding, reranking, and vision run as a fleet. lilbee places them for you, and splits a model too big for one card across several. A GPU placement view lets you assign roles to cards by hand on a multi-GPU box." — `:77`
- Manual placement: > "Switch to manual. Pin each role to the cards you choose, preview the fit before anything loads, then apply it live." — `:253`; > "Switch to manual, toggle which cards each role runs on, and set how many embedding or vision workers run in parallel. Preview the fit, then apply. lilbee rebuilds the fleet on the spot, and flags any role that won't fit before you commit." — `:267`
- Placement view: > "The plugin's GPU placement view shows it all live: every card's utilization and memory, and which role runs where." — `:245`
- Big-model example (vendor demo claim): > "A 235B model answers from an indexed codebase while every file embeds across all three cards." — `:247` (three-A100 box, `:247`)
- Engine planner (arch): > "The local provider is a fleet of `llama-server` processes, one for each role. A planner sizes each model with gguf-parser and places all roles together across the GPUs. If a chat model is too big for one card, the planner splits it across the fewest cards that fit. A supervisor starts each server on first use, checks its health, restarts it after a crash and removes orphans. A router sends each call to the least busy healthy server." — `gh-lilbee-arch.md:104`
- > "Chat, embedding, vision and rerank are four model roles. Each role resolves to a provider at call time, so local and cloud models mix freely." — `:102`
- External managers: > "lilbee has its own model manager and multi-GPU fleet, built on llama.cpp." — `gh-lilbee-readme.md:273`; > "If your models already live in Ollama or LM Studio, point lilbee at the running server. They show up in the same Chat / Embed / Vision / Rerank pickers, next to lilbee's own models and any cloud models." — `:275`; > "Pick whichever fits how you already work, and mix all three freely." — `:277`
- Cloud opt-in per role: > "Cloud models are opt-in, per role. By default chat, embedding, vision, and reranking all run locally. You can point a single role at your own API endpoint (Settings → Advanced). Only that role's requests leave your machine, and a persistent indicator shows whenever a cloud model is active." — `:444`

## 7. Wiki generation

- > "An auto-generated wiki (off by default): linked markdown pages written from what you've indexed. Every page is citation-checked before publish, and lands in your vault as ordinary notes, in your graph alongside your own." — `gh-lilbee-readme.md:82`
- > "lilbee reads everything you have indexed and writes a wiki about it. Pages compound across sources rather than one per document: a concept or a name that recurs gets its own page, cited from every source that mentions it." — `:161`
- > "The pages are ordinary markdown in a vault folder (default `lilbee-wiki/`), with `[[wiki links]]` between them." — `:163`
- > "Every section is citation-verified and scored for faithfulness before publish. Low-confidence pages land in a drafts queue you can accept, reject, or edit." — `:167`
- > "Off by default, because building a wiki is real GPU work." — `:169`
- Engine arch: > "The wiki has one page for each concept or entity, not one for each document. lilbee checks every citation against the source text before a page publishes. Pages below the quality score wait in `drafts/` for review. Wiki pages are searchable with your documents." — `gh-lilbee-arch.md:116`

INCONSISTENCY flagged (do not resolve silently): default wiki folder is `lilbee-wiki/` at `:163` but "default `lilbee/`" at `:446` ("> If you enable the wiki, it writes generated pages into a vault folder you choose (default `lilbee/`)."). Both are in the same fetched README. [INFERRED: one is stale; fetched evidence cannot decide which]

## 8. Download log

Shell `curl -sL -A Mozilla/5.0 …` + `sha256sum` only (per packet). All three fetches HTTP-success (curl exit 0); no master/fallback retries needed.

| File (local) | Source URL | Bytes | SHA-256 |
|---|---|---|---|
| `docs/research/sources/raw/gh-lilbee-readme.md` | `https://raw.githubusercontent.com/tobocop2/obsidian-lilbee/main/README.md` | 42501 | `f80ce8677e6e15e3b98b7915610dc98f2f233f94cb83932df79a2aba1854a36e` |
| `docs/research/sources/raw/gh-lilbee-api.json` | `https://api.github.com/repos/tobocop2/obsidian-lilbee` | 6006 | `23e10fe7014d2190ff983fffb9a8a56e13e5ee6c0060c7cfe635e1e43c52e036` |
| `docs/research/sources/raw/gh-lilbee-arch.md` | `https://raw.githubusercontent.com/tobocop2/lilbee/main/docs/architecture.md` | 6927 | `9dfd8362e68b4c6b5d09c4a93aa178d4fc74f88f9544ec7e2e0186a6079888b0` |

Arch-file provenance / fallback note: README links the reranking/search-pipeline and local-inference-engine sections to `tobocop2/lilbee` docs, not to a file inside `obsidian-lilbee` — "full RAG pipeline … architecture.md#search-pipeline" (`gh-lilbee-readme.md:102`), "all four, coordinated … architecture.md#local-inference-engine" (`:103`), "The lilbee architecture notes cover how placement decides what goes where" with link to `tobocop2/lilbee/blob/main/docs/architecture.md` (`:247`). Per packet instruction ("One docs file on reranking/architecture if linked from README… discover path from README links"), that linked file was fetched raw as `gh-lilbee-arch.md`. The CHANGELOG.md fallback was therefore NOT used; no CHANGELOG was fetched.

Failures: none. No URL 404s in this run. [INFERRED flags are marked inline above; unresolved items: specific reranker model identity (§5b), quantified rerank latency (§5c), wiki default-folder name (§7), 150+ vs 120+ file-type count (§3b)]

## 9. Bottom line for Q7 synthesis

Vault-native mechanism is documented end-to-end in README+arch: plugin downloads/verifies a separate lilbee engine server, points it at one vault at a time, syncs notes/PDFs/code/OCR + crawled-web markdown into a per-vault LanceDB index, answers in Search mode with per-line click-to-Source-Preview citations, and can write a citation-checked concept wiki back into the vault as ordinary notes. Reranking is an optional, off-until-enabled cross-encoder re-read of retrieved passages against the question, placed after keyword+vector RRF and before generation, costing "a moment of extra latency per question" — with no specific model named in the fetched evidence. The fleet (chat/embed/vision/rerank as separate processes, planner-placed across GPUs, swappable to Ollama/LM Studio/cloud per role) is the differentiator vs single-model Obsidian chat plugins, per README's own comparison table (`:102-104`).
