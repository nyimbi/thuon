# Q3 — Knovum deep dive (madebyzan/knovum)

Boundary: Knovum only, primary sources only. Fetched 2026-12-14T07:06:59Z.
Source kind (PFCT DEEP-RESEARCH §4): `repo` (README/API) — base credibility 0.30,
never a ranking source on its own; `oss` adjustment (+0.10) applies only if
commits are recent — `pushed_at` below is same-day, so coordinator may score
0.70 for repo-state facts, 0.30–0.60 for feature claims. All feature claims
here are vendor-authored README claims, not independently verified behaviour.

## Identity

From `docs/research/sources/raw/gh-knovum-api.json` (GitHub API, exact fields):

| Field | Value |
|---|---|
| `full_name` | `madebyzan/knovum` |
| `stargazers_count` | 209 |
| `forks_count` | 17 |
| `pushed_at` | `2026-12-14T07:03:57Z` |
| `created_at` | `2026-09-09T08:37:54Z` |
| `updated_at` | `2026-12-14T02:41:01Z` |
| `default_branch` | `main` |
| `license` | `{"key": "mit", "name": "MIT License", "spdx_id": "MIT", "url": "https://api.github.com/licenses/mit", "node_id": "MDc6TGljZW5zZTEz"}` |
| `language` | `Rust` |
| `description` | `A local-first AI knowledge workspace that turns scattered notes, PDFs and recordings into connected knowledge, cited answers and finished work.` |
| `homepage` | `https://knovum.app` |
| `open_issues_count` | 10 |
| `watchers_count` | 209 |
| `size` | 53000 |
| `archived` | `false` |
| `topics` | `ai-knowledge-base, ai-notes, desktop-app, heptabase-alternative, infinite-canvas, knowledge-graph, knowledge-management, local-ai, local-first, local-llm, mcp, note-taking, notebooklm-alternative, notion-alternative, obsidian-alternative, offline-first, pkm, research, tauri, transcription` |

README corroborates license: "Knovum is released under the [MIT License](LICENSE). Third-party components retain their own licenses." (`gh-knovum-readme.md:320`)

## Feature claims

All quotes verbatim from `docs/research/sources/raw/gh-knovum-readme.md`.
Locator = line(s) in that file.

### Ingestion

> "Bring your notes, saved webpages and videos, meeting recordings, PDFs, Office documents, images, and code into one visual space."
> — `gh-knovum-readme.md:36`
> Interpretation: multi-type ingest (notes/web/video/audio/PDF/Office/image/code) into one workspace.

> "Paste a link to save a webpage or a YouTube, Bilibili, TikTok, or Vimeo video. Add recordings, PDFs, Office files, images, code, and notes. Recordings can be transcribed locally with timestamps and speaker labels."
> — `gh-knovum-readme.md:59`
> Interpretation: URL capture for webpages + four named video platforms; file ingest for the rest.

> "Rich notes, Markdown, webpages, PDFs, Office documents, images, audio, video, code, and ordinary files share one [infinite spatial canvas](https://knovum.app/spatial-canvas)."
> — `gh-knovum-readme.md:68`
> Interpretation: all types share one infinite canvas ("Space"); "ordinary files" widens scope beyond the named types.

> "Import Markdown, documents, and media files directly. Import and export canvases through the open JSON Canvas format (`.canvas`). A complete Space can also be exported as a portable `.knovumspace` package."
> — `gh-knovum-readme.md:244`
> Interpretation: JSON Canvas (.canvas) interop + proprietary .knovumspace whole-Space export.

### Knowledge graph

> "Use six built-in knowledge object types — **Concept, Question, Claim, Evidence, Experiment, and Decision** — or create your own. Connect them with relationships such as _supports_, _contradicts_, _answers_, _depends on_, _supersedes_, and _derives from_."
> — `gh-knovum-readme.md:84`
> Interpretation: typed objects + typed edges; extensible with custom types.

> "Knowledge checks can surface unsupported or contested claims, evidence without grounding, answered questions, and notes whose sources have changed."
> — `gh-knovum-readme.md:86`
> Interpretation: graph linting over claims/evidence grounding and source drift.

> "connect claims with evidence, and keep related questions and decisions close to their sources"
> — `gh-knovum-readme.md:47` (in "- **See how ideas connect.** …")
> Interpretation: claim→evidence linking is a first-class canvas relation, not just tags/links.

INFERRED: "knowledge graph" is implemented as canvas knowledge objects + relations
(Concept/Question/Claim/Evidence/Experiment/Decision), not a separate graph-DB
product surface — no graph query language is named anywhere in the README.

### Transcription

> "Recordings can be transcribed locally with timestamps and speaker labels."
> — `gh-knovum-readme.md:59` (see Ingestion above)
> Interpretation: local ASR output carries timestamps + speaker labels (diarization).

> "| Speech transcription                     | Whisper (default) / Qwen3-ASR 1.7B + Silero VAD              | whisper.cpp / audio.cpp |"
> — `gh-knovum-readme.md:261`
> Interpretation: two ASR backends named — Whisper (default) and Qwen3-ASR 1.7B + Silero VAD.

> "| Speaker diarization                      | Pyannote 3.0 + ERes2Net                                      | sherpa-onnx             |"
> — `gh-knovum-readme.md:262`
> Interpretation: diarization is a separate sherpa-onnx pipeline (Pyannote 3.0 + ERes2Net).

> "- **System-wide dictation:** Hold a global shortcut, speak, and release. Whisper transcribes locally and inserts the text into the app currently in front."
> — `gh-knovum-readme.md:98`
> Interpretation: OS-global dictation via Whisper, not only in-app recording transcription.

### Citations

> "Ask questions about your own material with a connected model. [Verifiable AI answers](https://knovum.app/verifiable-ai) cite the passages they rely on, and each citation keeps its location in the source: a page in a PDF, a time range in a recording, or a heading in a note."
> — `gh-knovum-readme.md:74`
> Interpretation: citations are passage-level with typed locators (PDF page / recording time-range / note heading).

> "Citations are tied to the source revision they quote. When a source changes, a citation can become detached instead of silently pointing to content that has moved. A PDF citation opens the original in the built-in reader at the relevant page, with the passage highlighted."
> — `gh-knovum-readme.md:76`
> Interpretation: citations bind to source revision; drift marks them detached rather than silently retargeting.

> "Each run records the engine, model, inputs, and input revisions, so you can trace a result back to the material used to create it."
> — `gh-knovum-readme.md:90` (Create-from-selection section)
> Interpretation: provenance ledger for generation runs (engine/model/input revisions).

### Search / rerank

> "Hybrid keyword and vector search runs on your machine using Qwen3 embeddings and LanceDB. Search within one Space or across all Spaces, and find related material by meaning as well as exact terms."
> — `gh-knovum-readme.md:80`
> Interpretation: hybrid keyword+vector search on-device; Qwen3 embeddings, LanceDB index; scope = one Space or all Spaces.

> "Search one Space or your whole library by keyword or meaning."
> — `gh-knovum-readme.md:61`
> Interpretation: same hybrid search restated in the workflow steps (no reranker named).

No rerank claim found: the README names no reranker model/stage. INFERRED:
if reranking exists it is undocumented in the README; search as described is
keyword+vector over Qwen3 embeddings in LanceDB. Do not credit a rerank stage
from this source.

### Local-first guarantees

> "Your library lives on your machine. There is no Knovum account or Knovum cloud. Search, transcription, OCR, and other supported AI capabilities can run locally; when you choose a cloud model for an answer or generation task, Knovum sends only the context needed for that task to the provider you selected."
> — `gh-knovum-readme.md:40`
> Interpretation: no account/cloud; cloud send is scoped to task context only.

> "Your knowledge library is stored on your device: Spaces, files, extracted text, search indexes, and backups stay in local application data. Knovum does not require an account and does not run a Knovum cloud service."
> — `gh-knovum-readme.md:137`
> Interpretation: Spaces/files/extracted text/indexes/backups all in local app data.

> "- **Local by default for supported capabilities.** Editing, keyword and semantic search, transcription, speaker recognition, OCR, speech synthesis, and the listed image tools run on your machine after their models are downloaded."
> — `gh-knovum-readme.md:141`
> Interpretation: enumerated on-device capability list (search/transcription/diarization/OCR/TTS/image tools).

> "Content is not uploaded to a Knovum cloud. When you ask a cloud model to perform an action, only the context needed for that action is sent to the provider you selected."
> — `gh-knovum-readme.md:190` (FAQ, "Where is my data stored?")
> Interpretation: explicit non-upload guarantee; sole egress is user-chosen cloud model context.

Boundary (quoted): "Provider-side handling is governed by that provider's terms and settings." (`gh-knovum-readme.md:143`, bullet "- **Only the task context is sent to a cloud provider.** …")
Interpretation: local-first guarantee ends at the provider boundary the user selects.

## Architecture

> "A Rust core owns data, inference, and OS integration; a Vue 3 renderer owns interaction; generated contracts connect the two. Local models run in a separate inference worker, and the Builtin Agent runs in a bundled Python runtime."
> — `gh-knovum-readme.md:304`
> Interpretation: three-process split — Rust core (data/inference/OS), Vue 3 renderer (interaction), separate inference worker, bundled-Python Builtin Agent.

> "**Tauri 2 · Rust · Vue 3 · TypeScript · SQLite (sqlx) · LanceDB · Candle · ONNX Runtime · whisper.cpp · Konva · Tailwind CSS v4**"
> — `gh-knovum-readme.md:306`
> Interpretation: named stack: Tauri 2 shell, Rust core, Vue 3 + TypeScript frontend, Konva canvas, Tailwind CSS v4.

Storage (quoted):

> "Your library is stored in local application data: SQLite keeps the structure, LanceDB stores the semantic index, and managed files store assets. A separate local database stores secrets."
> — `gh-knovum-readme.md:190`
> Interpretation: SQLite (sqlx) = structure, LanceDB = semantic index, managed files = assets, separate local DB = secrets.

> "Keys are stored in a dedicated local secrets database and are never written to logs."
> — `gh-knovum-readme.md:155`
> Interpretation: provider keys never logged; dedicated secrets store.

Model backends named (on-device table, `gh-knovum-readme.md:259-272`):

| Capability | Model(s) | Runtime |
|---|---|---|
| Speech transcription | Whisper (default) / Qwen3-ASR 1.7B + Silero VAD | whisper.cpp / audio.cpp |
| Speaker diarization | Pyannote 3.0 + ERes2Net | sherpa-onnx |
| Vocal/accompaniment separation | HTDemucs | audio.cpp |
| Speech synthesis / voice cloning & design | MOSS-TTS-Nano, VoxCPM2, IndexTTS2, Qwen3-TTS, Fun-CosyVoice3 | audio.cpp |
| Word-level transcript alignment | Qwen3 Forced Aligner | audio.cpp |
| Semantic-search embeddings | Qwen3-Embedding-0.6B | Candle |
| Background removal | BiRefNet, BEN2, IS-Net Anime | ONNX Runtime |
| Image upscaling | Real-ESRGAN | ONNX Runtime |
| Inpainting / repair | Big LaMa | ONNX Runtime |
| Smart selection | MobileSAM, SAM 2.1 Hiera-Tiny | ONNX Runtime |
| Relative depth | Depth Anything V2 | ONNX Runtime |
| Text recognition (OCR) | PP-OCRv6 small | ONNX Runtime |

> "The following capabilities run locally. Models are downloaded on first use, verified against pinned SHA-256 digests, and can be removed from Settings."
> — `gh-knovum-readme.md:257`
> Interpretation: on-device models are fetch-on-first-use, SHA-256-pinned, removable.

Cloud/local LLM backends (quoted provider list, `gh-knovum-readme.md:153`):

> "**OpenAI · Anthropic · Google Gemini · DeepSeek · Qwen · Zhipu · Moonshot · Doubao · MiniMax · StepFun · SiliconFlow · Mistral · Groq · Grok · Together · OpenRouter · Kling · Ollama · any OpenAI-compatible endpoint**"
> Interpretation: BYO-key cloud providers + Ollama/OpenAI-compatible local endpoints; plus ACP desktop Agents and loopback MCP server (`127.0.0.1:47821/mcp`, `gh-knovum-readme.md:106`).

DESIGN.md corroboration (design-token file, not product architecture):
"Local-first macOS-native desktop AI knowledge workbench design tokens and UI contracts backed by src/styles/tokens.css." (`gh-knovum-design.md`, frontmatter `description`)
INFERRED: DESIGN.md is a UI token contract; architecture evidence rests on README §Architecture + FAQ storage lines, not DESIGN.md.

INFERRED (platform): macOS 14+ (Apple Silicon + Intel) and Windows 10 2004+ x64 only; "Linux and Windows on ARM are not supported yet" and builds "not yet notarized"/Authenticode-signed (`gh-knovum-readme.md:161-174` table + download paragraph). INFERRED from quoted text, not tested.

## Download log

| # | URL | HTTP | Bytes | SHA-256 | Local path |
|---|---|---|---|---|---|
| 1 | `https://raw.githubusercontent.com/madebyzan/knovum/main/README.md` | 200 | 21808 | `5d4970902b09f2bc30802c170d74458f49753153d1be644058999dda88afa30e` | `docs/research/sources/raw/gh-knovum-readme.md` |
| 2 | `https://api.github.com/repos/madebyzan/knovum` | 200 | 5535 | `000dbdf08608c05b049e4314bd4a1aea3c182ebb9f841fde8ae91f3f26e1f6cb` | `docs/research/sources/raw/gh-knovum-api.json` |
| 3 | `https://raw.githubusercontent.com/madebyzan/knovum/main/DESIGN.md` | 200 | 13350 | `c3335da52307d69ccc0045d4a4c8957cc7df085b36019f36a66b5b9ef35d8cbe` | `docs/research/sources/raw/gh-knovum-design.md` |

Branch recorded: `main` succeeded for README on first try (HTTP 200) — `master`
fallback not needed. `default_branch=main` in API JSON confirms.

Third-file choice: README links no `docs/` file (only `AGENTS.md`,
`.dependency-cruiser.cjs`, `src/styles/tokens.css`,
`src-tauri/src/architecture_tests.rs` at `gh-knovum-readme.md:308`; repo `docs/`
contains only `assets/` per contents API). Per packet fallback, `DESIGN.md`
(at repo root, HTTP 200) was fetched as `gh-knovum-design.md`.

Failures/negatives (probe only, not archived as sources):
- `https://raw.githubusercontent.com/madebyzan/knovum/main/docs/architecture.md` → HTTP 404, 14 bytes ("404: Not Found"). No `docs/architecture.md` exists.
- No other failures. All three archived downloads HTTP 200 via `curl -sL -A "Mozilla/5.0"`.

Fetch date: 2026-12-14 (`date -u` at download: `2026-12-14T07:06:59Z`).
Hashes computed with `shasum -a 256` over the archived raw files.

## INFERRED summary (not directly quoted — do not cite as established)

- Knowledge graph = canvas objects/relations, no graph query language named.
- No rerank stage documented; search = hybrid keyword+vector (Qwen3/LanceDB).
- DESIGN.md is UI tokens only; architecture rests on README.
- Platform limits (no Linux/ARM, unsigned builds) inferred from quoted download text.
- Activity signal: same-day `pushed_at` (2026-12-14T07:03:57Z) + 209 stars/17 forks
  at ~3 months post-creation (2026-09-09) — momentum is real but small-base;
  INFERRED, not a velocity measurement.
