# Q4 — Bowerbird deep dive (focus: quote/citation verification)

Scope: Bowerbird only. Primary sources: GitHub README, ARCHITECTURE.md, and repo API JSON (see Download log). Line locators refer to the archived raw files in `docs/research/sources/raw/`.

## Identity (from API JSON)

Source: `gh-bowerbird-api.json:1` (single-line JSON; fields quoted exactly).

- `full_name`: `jolovicdev/bowerbird`; `name`: `bowerbird`; `id`: `1441317032`
- `html_url`: `https://github.com/jolovicdev/bowerbird`; `clone_url`: `https://github.com/jolovicdev/bowerbird.git`
- `description`: "Open-source NotebookLM alternative. Local-first research notebook: ask questions about your PDFs, books, web pages, YouTube videos and recordings, and get answers with every quote checked against its source. Any model, plain-file notebooks, local OCR, search and speech. Linux, Windows, Android, web."
- `private`: `false`; `fork`: `false`; `archived`: `false`; `disabled`: `false`; `visibility`: `public`
- `created_at`: `2026-10-31T22:51:34Z`; `updated_at`: `2026-12-11T16:56:43Z`; `pushed_at`: `2026-12-12T13:49:33Z`
- `default_branch`: `main`; `language`: `Rust`; `size`: `3292`
- `stargazers_count`: `23`; `watchers_count`: `23`; `forks_count`: `3`; `open_issues_count`: `7`; `subscribers_count`: `0`
- `license`: `{"key":"mit","name":"MIT License","spdx_id":"MIT","url":"https://api.github.com/licenses/mit","node_id":"MDc6TGljZW5zZTEz"}`
- `homepage`: `""` (empty)
- `topics`: `["android","citations","desktop-app","knowledge-management","llm","local-first","notebooklm-alternative","ocr","pdf","rag","research-notebook","rust","self-hosted","semantic-search","study-tools","svelte","sveltekit","tauri","tts","whisper"]`

README tagline (`gh-bowerbird-readme.md:5-12`):

> An open-source NotebookLM alternative where your files stay yours and every
> quote is checked.
>
> Add PDFs, books, web pages, YouTube videos and recordings, then ask
> questions. Answers cite the passages they draw on, and each quoted phrase is
> looked up in the source it cites. Notebooks are plain folders on your disk,
> search, OCR and speech run on your machine, and answers come from any model
> you choose.

INFERRED: At the packet date (2026-12-14) the repo is ~6 weeks old (created 2026-10-31, last push 2026-12-12), small (23 stars, 3 forks, 7 open issues). Maturity beyond "recently created, actively pushed" is not established by these sources.

## Quote-verification mechanism (core finding)

### Verbatim — README

`gh-bowerbird-readme.md:16-28`:

> ## Every quote is checked
>
> Each citation in an answer carries the words it quotes. Bowerbird looks those
> words up in the source the citation names: in the cited passage, or in
> another passage of the same source, since a quote can run across a
> passage boundary. A quote that isn't there, or that the answer attributes to
> the wrong source, is marked unverified, and the footer counts how many were
> found. A quote shortened with an ellipsis counts only when each of its
> pieces is long enough to stand on its own and the pieces sit close together.
>
> The check shows that the quoted words are in the source, not that the answer
> reads them correctly. Click a citation to open the passage with the quoted
> words highlighted, or, for a PDF, the printed page, and judge for yourself.

### Verbatim — ARCHITECTURE (prompt format + verify pipeline)

`gh-bowerbird-arch.md:64-73`:

> 3. `ask::prompt` labels each passage with its source letter and position
>    (`B12`) and asks the model, through `genai`, to cite as
>    `[[B12|exact words]]`. Any provider genai supports works; nothing in the
>    prompt or the checks depends on one.
> 4. The answer streams to the browser over server-sent events. `cite::Parser`
>    pulls citation markers out of the stream, and `ask::resolve` checks each
>    quote with `cite::verify` against the cited passage, then the rest of the
>    same source. The check compares letters and digits only, since PDF text
>    layers split words unpredictably, and limits how much an ellipsis may
>    skip.

`gh-bowerbird-arch.md:75-79` (same check reused beyond answers):

> Flashcards, quizzes, mind maps, tables, slides, infographics and audio
> overview scripts (`study`) are written the same way: passages in, JSON out,
> with each quote checked before the set is saved. Reports (`report`) become
> notes, whose citations are checked like an answer's.

### Algorithm, explained

INFERRED synthesis (combined from the two verbatim blocks above; module/behaviour names are as documented, implementation code was not in scope):

1. **Citations carry the quote text.** Passages are labelled `<source-letter><position>` (e.g. `B12`); the prompt instructs the model to emit `[[B12|exact words]]` — i.e. the quoted words travel inside the citation marker, not just a passage pointer (`gh-bowerbird-arch.md:64-66`; README step 5 likewise: `gh-bowerbird-readme.md:162-163`: "The model answers with citations to passage labels such as `B12`, and each quoted span is matched against that passage's text.").
2. **Stream parsing.** `cite::Parser` extracts citation markers from the streamed answer; `ask::resolve` then verifies each (`gh-bowerbird-arch.md:68-70`).
3. **Passage lookup, then same-source fallback.** `cite::verify` first checks the cited passage; if not found there, it checks the rest of the *same source* — explicitly because a quote can run across a passage boundary (`gh-bowerbird-readme.md:18-21`; `gh-bowerbird-arch.md:69-71`). INFERRED consequence: a quote found in a different passage of the same source still passes; only absence from that source (or attribution to a different source than the one containing it) fails.
4. **Normalisation: letters and digits only.** Comparison strips everything except letters and digits, because "PDF text layers split words unpredictably" (`gh-bowerbird-arch.md:71-72`). INFERRED: punctuation, whitespace and case differences therefore do not affect the match (the source says letters/digits only; case handling is not stated).
5. **Ellipsis rules.** Two conditions, both required (`gh-bowerbird-readme.md:23-24`): (a) each piece of an ellipsis-shortened quote must be "long enough to stand on its own"; (b) "the pieces sit close together" in the source — ARCHITECTURE restates this as "limits how much an ellipsis may skip" (`gh-bowerbird-arch.md:72-73`). Negative result: **neither downloaded document gives numeric thresholds** (minimum piece length, maximum skip distance) — those constants are not in README/ARCHITECTURE.
6. **Wrong-source marking.** "A quote that isn't there, or that the answer attributes to the wrong source, is marked unverified" (`gh-bowerbird-readme.md:21-23`). INFERRED: "wrong source" means the words are not found in the source named by the citation (per step 3's same-source fallback, they need not be in the exact cited passage).
7. **Footer counts.** The answer footer "counts how many were found" (`gh-bowerbird-readme.md:22-23`). Wording is ambiguous in the source (found vs. verified count); no further detail in either document.
8. **Stated limit of the guarantee.** "The check shows that the quoted words are in the source, not that the answer reads them correctly" (`gh-bowerbird-readme.md:26-28`) — verification is verbatim-presence, not semantic/entailment checking. Clicking a citation opens the passage with quoted words highlighted, or the printed PDF page (`gh-bowerbird-readme.md:27-28`).
9. **Provider independence.** "nothing in the prompt or the checks depends on one [provider]" (`gh-bowerbird-arch.md:66-67`).

## Other features

### Ingestion

`gh-bowerbird-readme.md:55-63`:

> - **Sources:** PDF, Word (.docx), EPUB, Markdown, plain text, web pages,
>   YouTube captions, and audio or video recordings (MP3, M4A, WAV, MP4, MOV,
>   MKV and more), which are transcribed on your machine with Whisper. Add
>   them one at a time, as a folder, as a `.zip` archive, or as a YouTube
>   playlist link, which adds up to 50 of its videos. Scanned PDFs are read
>   with OCR on your machine (PP-OCRv5). The script is chosen in Settings:
>   Latin, Cyrillic, Chinese and Japanese, Korean, Arabic, Devanagari, Greek,
>   Thai, Tamil or Telugu. Pictures in web pages, Word documents and EPUBs
>   are kept beside their captions.

Pipeline (`gh-bowerbird-arch.md:35-50`): file/link checked (`notebook::check_file`) and stored in `sources/`; links fetched once by `web::fetch`, YouTube link → caption track, PDF link → PDF; `Notebook::extract` → `Doc` (text + page boundaries + heading tree; PDFs via PDFium, Word/EPUB via zip packages, web via readability pass); `chunk` splits into passages never crossing a section boundary; `index` stores in SQLite FTS5; background jobs fill vectors, OCR, transcripts; OCR text/transcripts written beside the source in `sources/` so they survive index rebuild, vectors do not.

### OCR

Scanned PDFs read on-machine with PP-OCRv5 (`gh-bowerbird-readme.md:59-60`); scripts listed L60-62 (above). Local model sizes/licensing ref: `gh-bowerbird-readme.md:200-206` — "the OCR models (12 MB for Latin script, 8 to 16 MB more for each other script) for the first scanned PDF"; run via ONNX Runtime (`gh-bowerbird-arch.md:110-113`).

### Speech

Whisper transcription on-machine for recordings (`gh-bowerbird-readme.md:56-58`); Kokoro read-aloud: `gh-bowerbird-arch.md:11` — "crates/speech    speech on this machine: Kokoro read-aloud, Whisper transcription"; audio overviews "voiced on your machine with Kokoro" (`gh-bowerbird-readme.md:75-77`). Whisper runs via whisper.cpp (`gh-bowerbird-arch.md:112`).

### Search / embeddings stack

`gh-bowerbird-readme.md:64-70`:

> - **Search by keyword and by meaning:** passages are found with SQLite FTS5
>   (BM25) and with EmbeddingGemma vectors, fused by weighted reciprocal rank,
>   so a question worded differently from the source still finds it.
>   Questions can be asked in a different language from the sources. The same
>   search is there to use directly, with no model call: inside a notebook
>   (Ctrl+K) over its passages, notes and conversations, and from the library
>   page across every notebook.

`gh-bowerbird-readme.md:151-163` (How it works, steps 1-5): extract to text with heading tree → split into passages, indexed in SQLite FTS5, searchable immediately → background EmbeddingGemma vectors (keyword-only until a passage has one) → keyword + nearest-vector fusion, neighbours in same section added, a ranked source keeps its best passage even outside top 8; **Deep search** lets the model pick whole sections from the outline → model answers with `B12` citations, quoted spans matched.

`gh-bowerbird-arch.md:54-63`: `retrieve::rank` = FTS5/BM25 + EmbeddingGemma "scored against every stored vector", fused by weighted reciprocal rank; `retrieve::gather` picks passages within a character budget (hits, then same-section neighbours; no keyword match → source overviews fill the room); Deep search via `ask::pick_sections`. INFERRED: "scored against every stored vector" describes brute-force scoring over stored vectors (no ANN index named in either document).

### Notebooks-as-folders storage

`gh-bowerbird-readme.md:210-223`:

> Each notebook is a folder in `~/Bowerbird`, or in `$BOWERBIRD_HOME`:
>
> ```text
> <notebook>/
>   notebook.toml            title, answer style, sources (order, letters)
>   sources/                 originals as added, plus OCR text and transcripts
>   notes/<id>.md            Markdown notes
>   chats/<id>.jsonl         one conversation: questions, answers, citations
>   studio/<id>.json         flashcards, quizzes and other study material
>   guide.json               overview and suggested questions
>   .bowerbird/index.sqlite  search index and vectors, rebuilt when missing
> ```
>
> Copying the folder backs up or moves the notebook.

`gh-bowerbird-arch.md:18-31`: `notebook.toml` lists sources with letters; `.bowerbird/index.sqlite` is a rebuildable cache (versioned via `index::VERSION`); `Notebook::open` refuses ids/filenames escaping the folder; source ids = first 12 hex digits of stored file's SHA-256 (duplicates added once); letters never reused so saved citations keep naming the same source.

### Model backends

`gh-bowerbird-readme.md:167-176`:

> The default model is `deepseek-flash`. Any provider that
> [genai](https://github.com/jeremychone/rust-genai) supports works, including
> OpenAI, Anthropic, Gemini, DeepSeek, Mistral, Groq, xAI, OpenRouter and
> Ollama. In Settings, enter the model name (prefix it with the provider, as in
> `groq::model-name`, to choose the provider yourself) and paste the provider's
> API key. A name in Ollama's `model:tag` form, such as `qwen3.8:27b`, stays
> with Ollama.

Also: "Thinking" level control, model profiles, optional helper model for small calls (`gh-bowerbird-readme.md:178-184`); own-server (Ollama/LM Studio/llama.cpp) via OpenAI-compatible `/v1` (`gh-bowerbird-readme.md:186-193`); keys in `settings.toml` (`~/.config/bowerbird/` Linux/macOS) or env vars (`gh-bowerbird-readme.md:195-198`). Local models (EmbeddingGemma 4-bit 200 MB, OCR, speech) download on first use, checked against recorded SHA-256 (`gh-bowerbird-readme.md:46,200-206`).

### Privacy posture (what leaves the machine)

`gh-bowerbird-readme.md:32-36`: "Notebooks, the search index, OCR, transcription and the voices of audio overviews stay on your machine. Bowerbird sends no analytics and doesn't check for updates." Data-egress table at L38-47: question + conversation turns + retrieved passages → chosen model provider (DeepSeek by default); added links → that website; YouTube → captions; web search → configured service (SearXNG/DuckDuckGo/Brave/Tavily/Exa); local-model downloads → Hugging Face/GitHub with SHA-256 check.

### Other documented capabilities

Notes/reports/study/export/platforms: `gh-bowerbird-readme.md:71-84` (notes addable as sources; study guide/briefing/timeline/FAQ/custom reports; flashcards with Anki export, quizzes, mind maps SVG, tables CSV, decks PPTX, infographics SVG/PNG, audio overviews in four formats via Kokoro; web source search; export conversation Markdown with citations as footnotes, sources as BibTeX, whole notebook as .zip of plain files; web/desktop Linux/macOS/Windows/Android). Architecture crate layout: `gh-bowerbird-arch.md:3-14` (Rust workspace + SvelteKit; `crates/core|server|cli|speech|desktop`, `ui/`).

### License

API JSON: MIT (`gh-bowerbird-api.json:1`, fields above). README: `gh-bowerbird-readme.md:348-352` — "[MIT](LICENSE). The software by others in the releases, and the models the app downloads, are listed with their licenses in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)." INFERRED: MIT applies to Bowerbird itself; downloaded models carry separate terms (e.g. Gemma Terms of Use for EmbeddingGemma, `gh-bowerbird-readme.md:204-206`).

## Download log

All via `curl -sL -A Mozilla/5.0`; hashes via `sha256sum`.

| File | URL | Bytes | SHA-256 | Result |
|---|---|---|---|---|
| `docs/research/sources/raw/gh-bowerbird-readme.md` | `https://raw.githubusercontent.com/jolovicdev/bowerbird/main/README.md` | 16974 | `d01229af343654ba5e9b878631bdfe7d96a3f2ab88503fd82abaf8f8e4b03139` | OK (200) |
| `docs/research/sources/raw/gh-bowerbird-arch.md` | `https://raw.githubusercontent.com/jolovicdev/bowerbird/main/ARCHITECTURE.md` | 6090 | `b4a5186bf33390b574716a046501d1f0df97c9b00ad1e1f95d767c8ac247c6e1` | OK (200 on `main`; no master fallback needed) |
| `docs/research/sources/raw/gh-bowerbird-api.json` | `https://api.github.com/repos/jolovicdev/bowerbird` | 5776 | `0ef37317929c5bf723a8f8a6ddf71216cb7890c1a2adfeafdf4804db8b746f47` | OK |

Failures: none. Negative results within sources: (1) no numeric ellipsis thresholds in README/ARCHITECTURE; (2) footer-count wording does not specify exact counting semantics; (3) API `homepage` empty.
