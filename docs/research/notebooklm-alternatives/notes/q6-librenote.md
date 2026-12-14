# Q6 — LibreNote-AI deep dive (breadth vs polish)

Scope: `devyanshyadav/librenote-ai` only. All quotes verbatim; locators are
repo-relative paths + line numbers in the fetched files. Files fetched to
stdout only (not saved as raw) are marked `[stdout]` — their line numbers are
from the fetched copy at fetch time.

## Identity (GitHub API)

Source: `gh-librenote-api.json`.

> `"full_name": "devyanshyadav/librenote-ai"`, `"description": "The open-source, self-hosted alternative to NotebookLM."`, `"created_at": "2026-07-31T14:54:43Z"`, `"pushed_at": "2026-12-02T19:05:39Z"`, `"updated_at": "2026-12-11T16:56:42Z"`, `"size": 7208`, `"stargazers_count": 21`, `"forks_count": 6`, `"open_issues_count": 0`, `"default_branch": "main"`, `"language": "TypeScript"`, topics: `notebooklm, notebooklm-alternative, open-source, rag, rag-pipeline, vector-database, vector-embeddings, vector-search`.

> `"license": {"key": "mit", "name": "MIT License", "spdx_id": "MIT"}`

Owner: `devyanshyadav` (id 139138920). Activity read: created 2026-07-31,
last push 2026-12-02, 21 stars / 6 forks at fetch time — a young, small,
single-author project, ~4 months old at last push. [INFERRED: momentum is
early-stage; star/fork counts are a snapshot, not a trend.]

README identity line (`gh-librenote-readme.md`):

> `<strong>The open-source, self-hosted alternative to NotebookLM.</strong>`

> "Upload your sources, chat with grounded citations, and generate studio artifacts — flashcards, quizzes, mind maps, diagrams, audio overviews, and more — fully on your machine or server."

## Download log

| File | URL | Bytes | sha256 | Status |
|---|---|---|---|---|
| `docs/research/sources/raw/gh-librenote-readme.md` | `https://raw.githubusercontent.com/devyanshyadav/librenote-ai/main/README.md` | 7674 | `09c445c3fa6326771d8c6a38b76a2f35e1afd291e3b274e04ee01322327ba510` | OK (200) |
| `docs/research/sources/raw/gh-librenote-api.json` | `https://api.github.com/repos/devyanshyadav/librenote-ai` | 5753 | `83b938054bb4f825309fe9b2218b3dc0e03901db1d9518de6a2780b3c3b8d0bc` | OK (200) |
| `docs/research/sources/raw/gh-librenote-tree.json` | `https://api.github.com/repos/devyanshyadav/librenote-ai/git/trees/main?recursive=1` | 112623 | `47dc7431fd83961c78ae2eb0dfc0fd663c39e8aea4aa8d61dc331c21bd852e79` | OK (200), `truncated: false`, 450 entries |
| `docs/research/sources/raw/gh-librenote-studio.txt` | `https://raw.githubusercontent.com/devyanshyadav/librenote-ai/main/src/lib/studio/artifact-registry.ts` | 18490 | `66eacaf1dce29e021d9a48575454fa2364e4f6ab8203ada1255418083db0d364` | OK (200) — the ONE studio implementation file saved per packet |

Additional files inspected via `curl` to stdout only (not saved):
`package.json`, `.env.example`, `drizzle.config.ts`,
`src/lib/ai/openrouter.ts`, `src/lib/ai/speech.ts`,
`src/lib/constants/ai.constants.ts`, `src/lib/constants/kokoro.constants.ts`,
`src/db/schema.ts`, `src/lib/chunks/rag-search.service.ts`,
`src/lib/chunks/citation-annotations.ts`,
`src/lib/studio/audio-overview.service.ts`, `src/lib/studio/audio-overview-sync.ts`,
`src/lib/studio/studio.service.ts`, `src/lib/studio/generate-artifact-content.server.ts`,
`src/lib/studio/studio-tool-registry.ts`,
`src/components/studio/viewers/{flashcards,quiz,mind-map,visual-flow,audio-overview}-viewer.tsx` (heads),
`src/types/studio.type.ts` (head),
`src/lib/sources/source-ingest/ingest-uploaded-file.ts`,
`src/utils/sources/fetch-youtube-transcript.ts`, `src/utils/sources/transcribe-audio.ts`.

Failures: none. No `master` fallback needed (`main` resolved for README, API `default_branch: main`).

## Stack / storage / model backend

README claim (`gh-librenote-readme.md`, "Tech stack (summary)"):

> "Next.js · Supabase · PostgreSQL + pgvector · Drizzle · OpenRouter"

Comparison table verbatim:

> "| **AI models**        | Google Gemini only                | Any model on OpenRouter (Claude, GPT, Gemini, Llama, …)      |"

> "| **Data privacy**     | Processed in Google's cloud       | Your Postgres, your Supabase, your API keys                  |"

`package.json` [stdout] — confirms and pins versions:

> `"name": "librenoteai"`, `"version": "0.1.0"`, `"license": "MIT"`
> `"setup": "bun run scripts/setup.ts"`, `"db:push": "drizzle-kit push"`
> `"next": "16.5.0"`, `"react": "19.3.1"`, `"drizzle-orm": "^0.45.4"`, `"drizzle-kit": "^0.31.11"`, `"@supabase/supabase-js": "^2.120.0"`, `"@openrouter/ai-sdk-provider": "^3.1.0"`, `"ai": "^7.0.187"`, `"mermaid": "^12.4.1"`, `"@xyflow/react": "^13.0.3"`, `"@dagrejs/dagre": "^3.1.4"`, `"pdf-parse": "2.4.5"`, `"mammoth": "^1.13.0"`, `"xlsx": "^0.18.5"`, `"youtube-transcript-api-js": "^4.0.0"`

So: **Next.js 16.5 / React 19 / Bun scripts, Drizzle ORM over Postgres
(Supabase-hosted or local), Supabase Auth+Storage, Vercel AI SDK via
OpenRouter.** The README badge says `Next.js-16.3` — stale vs `16.5.0` pinned
in `package.json`. [INFERRED: badge drift, cosmetic.]

`drizzle.config.ts` [stdout]:

> `schema: "./src/db/schema.ts"`, `dialect: "postgresql"`, `url: process.env.DATABASE_URL!`

`.env.example` [stdout] — the only three required env groups:

> "# Optional — powers chat, embeddings, and studio. Get one at https://openrouter.ai/keys"
> "# OPENROUTER_API_KEY="
> "NEXT_PUBLIC_SUPABASE_URL=" / "NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=" / "DATABASE_URL="

Model backend — single OpenRouter provider, hardcoded default model IDs
(`src/lib/ai/openrouter.ts` [stdout] + `src/lib/constants/ai.constants.ts`):

> `baseURL: "https://openrouter.ai/api/v1"` (`openrouter.ts:16`)
> `export function getEmbeddingModel() { return getProvider().embedding(EMBEDDING_MODEL_ID); }` (`openrouter.ts:23-25`)
> `export function getSpeechModel() { return getProvider().speech(TTS_MODEL_ID); }` (`openrouter.ts:35-37`)
> `export const CHAT_MODEL_ID = "mistralai/ministral-8b-2512";` (`ai.constants.ts:1`)
> `export const EMBEDDING_MODEL_ID = "mistralai/mistral-embed-2312";` (`ai.constants.ts:3`)
> `export const RERANK_MODEL_ID = "cohere/rerank-v3.5";` (`ai.constants.ts:4`)
> `export const TRANSCRIPTION_MODEL_ID = "mistralai/voxtral-mini-transcribe";` (`ai.constants.ts:5`)
> `export const IMAGE_MODEL_ID = "google/gemini-2.5-flash-image";` (`ai.constants.ts:6`)
> `export const TTS_MODEL_ID = "hexgrad/kokoro-82m";` (`ai.constants.ts:7`)

INFERRED: "any model on OpenRouter" is provider-choice,not runtime-choice —
IDs are constants in code, not env/user settings in the files inspected.
Chat/embedding/TTS/transcription/image all route through OpenRouter;
there is no local-model path in these files. The Kokoro "82M" TTS is
hosted by OpenRouter (`hexgrad/kokoro-82m`), not run locally.

## Ingestion

README (`gh-librenote-readme.md`):

> "- **Documents** — PDF, Word, spreadsheets, plain text, Markdown"
> "- **Web** — paste a URL or import links in bulk"
> "- **YouTube** — transcripts from video links"
> "- **Audio** — mp3, wav, m4a, and more"
> "- **Notes** — paste text directly"
> "Your files are chunked, embedded, and searched with citations."

Code corroboration [stdout]:

- Upload router `src/lib/sources/source-ingest/ingest-uploaded-file.ts:22-36`:
  > `if (isDocumentSourceFile(input.file)) { … return await ingestDocumentFile(input); }`
  > `if (isAudioSourceFile(input.file)) { … return await ingestAudioFile(input); }`
- YouTube: `src/utils/sources/fetch-youtube-transcript.ts:11` imports
  `YouTubeTranscriptApi` from `youtube-transcript-api-js`; `:17`
  `const PREFERRED_LANGUAGES = ["en", "en-US", "en-GB"] as const;`
- Audio transcription: `src/utils/sources/transcribe-audio.ts:7-10`:
  > `const { text } = await transcribe({ model: getTranscriptionModel(), audio: Buffer.from(await file.arrayBuffer()) });`
  i.e. Voxtral via OpenRouter (above), not local Whisper.
- Tree also has dedicated ingest modules: `ingest-link.ts`, `ingest-text.ts`,
  `fetch-web-content.ts` (Readability in deps: `@mozilla/readability`),
  `fetch-pdf-content.ts` (`pdf-parse`), plus `source-ingest-queue.ts` and
  `use-resume-source-ingest.ts` — ingestion is queued/resumable. [INFERRED
  from filenames + hook name; bodies not read.]

## Vector search + citations

Schema (`src/db/schema.ts` [stdout]):

> `// 5. DOCUMENT CHUNKS (For RAG / Vector search)` (`:231`)
> `// The vector embedding. 1024 is standard for Mistral's mistral-embed-2312.` (`:249`)
> `embedding: vector("embedding", { dimensions: 1024 }).notNull(),` (`:250`)
> `// HNSW (Hierarchical Navigable Small World) index for fast vector similarity search in Supabase` (`:257`)
> `index("embedding_index").using("hnsw", table.embedding.op("vector_cosine_ops"), …)` (`:258-261`)

Retrieval (`src/lib/chunks/rag-search.service.ts` [stdout]): imports
`embed, rerank` from `ai` (`:3`), `cosineDistance` from `drizzle-orm` (`:4`),
embeds the query, fetches cosine-distance candidates, dedupes
(`dedupeRetrievedChunks`, `:85`), caps context chars
(`selectChunksForContext`, `:52`), then reranks via OpenRouter:

> `const OPENROUTER_RERANK_URL = "https://openrouter.ai/api/v1/rerank";` (`:26`)
> `` `OpenRouter rerank failed with status ${response.status}` `` (`:128`)

Citations: `src/lib/chunks/citation-annotations.ts` [stdout] extracts
`data-annotation` message parts into `CitationSource[]` keyed by both
`source.id` and `chunkDbId` (`:36-44`), and the chat UI has
`inline-citation.tsx` / `inline-citation-response.tsx` (tree). README:

> "Ask questions and get answers **grounded in your uploads**, with inline citations that jump back to the exact passage."

Verdict: real RAG — pgvector HNSW + cosine + Cohere-via-OpenRouter rerank +
chunk-level citation annotations. Not a stub.

## Studio artifacts — per-artifact verdicts (REAL vs STUB)

README claims (`gh-librenote-readme.md`):

> "| **Studio artifacts** | Limited set, closed product       | 8 types: mind maps, flashcards, quizzes, reports, data tables, diagrams, audio, notes |"

Studio table verbatim:

> "| **Mind map**       | Visual map of concepts and connections                         |"
> "| **Flashcards**     | Study cards from your material                                 |"
> "| **Quiz**           | Test yourself on what you read                                 |"
> "| **Report**         | Structured write-up with charts                                |"
> "| **Data table**     | Comparisons, timelines, metrics                                |"
> "| **Diagrams**       | Mermaid flowcharts, sequence, ER, Gantt, and 20+ diagram types |"
> "| **Audio overview** | Podcast-style summary you can listen to                        |"
> "| **Note**           | Rich notes pinned to your notebook                             |"

The saved studio file is the artifact registry itself —
`src/lib/studio/artifact-registry.ts` (`gh-librenote-studio.txt`):

> `const ARTIFACT_REGISTRY: Record<StudioGeneratedArtifactType, ArtifactConfig> = {` (`:121`)

with exactly seven generated keys: `flashcards` (`:122`), `quiz` (`:156`),
`report` (`:189`), `data_table` (`:214`), `mind_map` (`:255`),
`audio_overview` (`:293`), `visual_flow` (`:320`). Generation is structured
output: `src/lib/studio/generate-artifact-content.server.ts` [stdout]
`generateStructuredOutput({ schema: params.config.schema, … })` (`:48-57`),
and `studio.service.ts:6-7` [stdout] wires
`synthesizeAudioOverviewFile` + `generateArtifactContent` into the service.
All seven below are **REAL code** (registry schema+prompt, a generate-form,
a viewer of hundreds of lines, and a persisted `studio_artifacts` row —
`src/db/schema.ts:322` [stdout] `export const studioArtifacts = pgTable("studio_artifacts", …)`).

### 1. Flashcards — REAL

README: "| **Flashcards**     | Study cards from your material |"

Registry (`gh-librenote-studio.txt:122-141`):

> `flashcards: {`
> `schemaDescription: "Study flashcard deck: title plus cards array. Each card has front, back, optional hint/topic/sourceId/difficulty.",`
> `const base = \`You create study flashcards from research notebook content.`
> `Each card must include a short hint: a helpful nudge that guides recall without revealing the answer.`

Viewer proof [stdout] `src/components/studio/viewers/flashcards-viewer.tsx`
(22032 bytes, 829 lines per tree/stdout):
imports `buildStudyQueue, createDeck, scheduleReview, loadFlashcardProgress, saveFlashcardProgress, shuffleIndices` from `@/lib/studio/flashcard-study` (`:36-55`) — i.e. spaced-repetition-style study sessions with persisted progress, not a static list. Generate form exists: `flashcards-generate-form.tsx` (2499 bytes, tree).

### 2. Quiz — REAL

README: "| **Quiz**           | Test yourself on what you read |"

Registry (`:156-174`):

> `quiz: {`
> `schemaDescription: "Quiz: title plus questions array. Each question has question, exactly 4 options, correctIndex (0–3), explanation, optional sourceId/citationQuote.",`
> `Each question must have exactly 4 options and one correctly correct answer.` [sic]
> `Add citationQuote: a short verbatim excerpt (under 300 chars) from that source supporting the correct answer.`

Viewer proof [stdout] `quiz-viewer.tsx` (26650 bytes, 860 lines):
`type QuizGameState = "welcome" | "playing" | "summary";` (`:51`), imports
`buildQuizQueue, createQuizDeck, shuffleQuestionIndices` from
`@/lib/studio/quiz-study` (`:30-39`) and `getQuizAccuracy, getQuizRank` from
`quiz-utils` (`:40-45`) — a scored, timed game loop. Generate form:
`quiz-generate-form.tsx` (2483 bytes, tree).

### 3. Mind map — REAL

README: "| **Mind map**       | Visual map of concepts and connections |"

Registry (`:255-277`):

> `mind_map: {`
> `schemaDescription: 'Mind map tree: title, nodes[{ id, data: { label, summary, sourceId? } }], edges[{ id, source, target }]. Root id must be "root".',`
> `Build one tree: edge source is the parent, target is the child. Root id "root".`
> `- Limit fan-out: 2–4 children per parent; never put more than 5 siblings on one level.`

Viewer proof [stdout] `mind-map-viewer.tsx` (12144 bytes, 417 lines):
imports `ReactFlow, Background, Controls, Handle` from `@xyflow/react`
(`:3-12`) and `buildMindMapElements, layoutMindMap, getDefaultCollapsedIds`
from `@/lib/studio/mind-map-utils` (`:25-34`) — interactive graph with
collapsible branches (`@dagrejs/dagre` layout in deps). Generate form:
`mind-map-generate-form.tsx` (2379 bytes, tree).

### 4. Diagrams (visual_flow) — REAL, broadest surface

README: "| **Diagrams**       | Mermaid flowcharts, sequence, ER, Gantt, and 20+ diagram types |"

Registry (`:320-361`):

> `visual_flow: {`
> `title: "Diagrams & Visual Models",`
> `schemaDescription: "Universal Mermaid diagram mapping: title, description, diagramType (flowchart, sequence, class, er, c4, packet, state, journey, git, requirement, kanban, eventmodeling, gantt, timeline, pie, xychart, mindmap, sankey, quadrant, radar, treemap, venn, ishikawa), code (Mermaid syntax).",`
> `1. DIAGRAM QUERIES & SYNTAX RULES: You MUST generate a diagram of type "${selectedType}". First, call the 'getDiagramExample' tool with diagramType: "${selectedType}" to retrieve the syntax rules and multiple valid examples.`
> `tools: { getDiagramExample: getDiagramExampleTool, },` (`:358-360`)
> `stopWhen: isStepCount(6),` (`:361`)

Plus a validation/retry loop no other artifact has
(`generate-artifact-content.server.ts` [stdout] `:14-22`):
> `visual_flow: async (output) => { const result = await validateMermaidCode(content.code, content.diagramType); return result.valid ? null : result.error; }`
with `const MAX_OUTPUT_VALIDATION_ATTEMPTS = 5;` (`:8`). Viewer [stdout]
`visual-flow-viewer.tsx` (9218 bytes): `import mermaid from "mermaid";`
(`:11`) renders to SVG with zoom/pan (`useZoomPan`, `:17`). Backing options
file is huge: `visual-flow-options.ts` 65194 bytes (tree) — per-type syntax
rules/examples. This is the most engineered artifact.

### 5. Audio overview — REAL (script + hosted TTS + synced playback)

README: "| **Audio overview** | Podcast-style summary you can listen to                        |"

Registry (`:293-317`):

> `audio_overview: {`
> `schemaDescription: 'Audio script: title, optional description, optional hosts (podcast), lines[{ speaker: "narrator"|"host"|"cohost", text }]. No format or playback fields.',`
> `const isPodcast = ctx?.options?.audioOverviewFormat === "podcast";` (`:299`)
> `'Return hosts { host, cohost } with display names. Alternate speaker "host" and "cohost" on every line.` (`:308`)

Two system prompts defined at top of file (`:41`, `:49`):
> `const AUDIO_NARRATOR_SYSTEM = \`You write a spoken summary script from research notebook content.`
> `const AUDIO_PODCAST_SYSTEM = \`You write a discussion script for two presenters (Host and Co-host) based on research notebook content.`

Synthesis is real server code (`src/lib/studio/audio-overview.service.ts`
[stdout], 1880 bytes):

> `import { synthesizeSpeech } from "@/lib/ai/speech";` (`:1`)
> `const requests = buildTtsRequests(content);` (`:24`)
> `const speech = await synthesizeSpeech(request.text, getKokoroVoice(language, request.speaker as KokoroScriptSpeaker));` (`:32-35`)
> `const path = \`${userId}/studio/${artifactId}/audio-overview.wav\`;` (`:48`)
> `const { data, error } = await supabase.storage.from(BUCKET).upload(path, wav, { … contentType: "audio/wav" });` (`:51-57`)

`src/lib/ai/speech.ts` [stdout] calls `generateSpeech({ model: getSpeechModel(), text: input, voice, outputFormat: "pcm", maxRetries: 2 })`
(`:21-27`) → OpenRouter `hexgrad/kokoro-82m` (above). Voices are Kokoro
voice IDs (`kokoro.constants.ts` [stdout] `:1`:
`/** Kokoro 82M voices — one female + one male per language. @see VOICES.md */`,
e.g. `af_aoede`/`am_liam` for en-US, 9 languages `:2-57`). Playback has
word-level sync: `audio-overview-sync.ts` [stdout]
`buildWordTimings(text, segmentStartMs, durationMs)` (`:10-14`) estimates
per-word timings by character proportion (`:28-31`), and
`audio-overview-viewer.tsx` (13872 bytes, tree) imports
`findActiveSegment, getActiveWordIndex` (`:23-27` [stdout]) for karaoke
highlighting. INFERRED: word timings are proportional estimates, not
forced alignment.

### 6. Report + Data table + Note — REAL (for completeness vs README's 8)

README rows: "| **Report**         | Structured write-up with charts |",
"| **Data table**     | Comparisons, timelines, metrics |",
"| **Note**           | Rich notes pinned to your notebook |".

Registry `report` (`:189-193`):
> `schemaDescription: "Research report: title, summary, tags, optional banner, sections array. Sections use type key_takeaways, text_section, or chart.",`

⚠️ **Polish caveat:** the report's tool wiring is commented out in the
registry (`:207-212`):
> `// tools: (ctx) =>`
> `//   pickStudioTools(createStudioTools(ctx), [`
> `//     "getChartPayloadSpec",`
> `//     "generateImage",`
> `//   ]),`
> `// stopWhen: stepCountIs(REPORT_MAX_STEPS),`

The tools themselves exist (`studio-tool-registry.ts` [stdout]:
`generateImage` `:56-91` calls `generateImageModel` + uploads to Supabase
`gallery` bucket; `getChartPayloadSpec` `:92-103`), and `studio.service.ts:33-52`
[stdout] has `applyReportBanner` consuming a `generateImage` tool result —
but with the registry wiring commented out, banner/chart tool calls appear
disabled in the current registry path. [INFERRED: report generation works
as structured text/sections; image-banner + chart-spec tools are built but
not connected — the clearest breadth-vs-polish seam found.]

`data_table` (`:214-229`): schema with `columns (≥2)`, cell objects with
`format`/`badgeTone`/`sourceId`/`citationQuote`; viewer
`data-table-viewer.tsx` 10500 bytes (tree). `note` is the 8th type
(`StudioGeneratedArtifactType = Exclude<StudioArtifactType, "note">`,
`studio.type.ts` [stdout] `:18`) — user-authored (TipTap in deps), with
`note-viewer.tsx`/`note-editor.tsx` in tree. Not LLM-generated, correctly
excluded from the generated registry.

### 7. Enum-only placeholders — NOT implemented (breadth the README doesn't claim)

DB enum (`src/db/schema.ts` [stdout] `:39-51`) lists 11 types, including:

> `"slide_deck",` (`:41`)
> `"video_overview",` (`:42`)
> `"infographic",` (`:47`)

But (a) the Zod artifact enum has only 8 —
`src/types/studio.type.ts` [stdout] `:5-14`:
> `export const studioArtifactTypeSchema = z.enum([ "mind_map", "report", "flashcards", "quiz", "data_table", "audio_overview", "visual_flow", "note", ]);`
(b) the registry has no such keys, and (c) the tree (450 entries,
`truncated: false`) contains no slide/video/infographic viewer, form, or
service file. Verdict: **DB-enum residue / future placeholders, zero
implementation.** Credit: the README does not claim them — its "8 types"
matches the Zod enum exactly.

## Deployment

README:

> "You need two things installed: **Docker Desktop** (running) and **Bun**."
> `git clone https://github.com/devyanshyadav/librenote-ai.git` / `bun run setup`
> "Setup installs everything, starts the local database, builds the app, and opens **http://localhost:3000**. Sign up with email and password — you're in."
> "Yes. Run LibreNote AI on a VPS or your own server with a cloud Supabase project instead of local Docker."
> "| **Setup**            | Sign in with Google               | One command: `bun run setup`                                  |"
> "| **Multi-user**       | Tied to Google account            | Self-hosted auth with per-user data isolation                 |"

Tree corroborates: `scripts/setup.ts` (18971 bytes), no `Dockerfile` /
`docker-compose` / `vercel.json` in the 450-entry tree [stdout search] —
local Supabase runs via the `supabase` CLI devDependency (`"supabase": "^3.5.0"`,
`package.json`), and "cloud" deployment = same Next app + hosted Supabase
project + your `DATABASE_URL`. Auth is Supabase email/password; per-user
isolation is enforced in Postgres RLS policies visible in `schema.ts`
(e.g. `:262-283` chunk policies keyed on `auth.uid()` / collaborator role).
Auth + collaborators are first-class schema (`profiles`, `notebooks`,
`notebookCollaborators` with `collaborator_role` enum `:31` [stdout]) —
more than a single-user toy. [INFERRED: production hardening — backups,
TLS termination, process supervision — is operator's job, undocumented in
README beyond "VPS or your own server".]

## License

MIT, consistently: API `license.key: mit` (above); README:

> "LibreNote AI is released under the MIT License. You may use, modify, and deploy it freely."
> "**Attribution:** If you fork, redistribute, or build on this project, please credit the original source — see ATTRIBUTION.md for suggested wording and trademark notes."

`LICENSE` file present in tree (1071 bytes); `package.json` `"license": "MIT"`.

## Breadth vs polish — assessment

- **Breadth is real, not vapor:** 7 generated artifact types (+ note), each
  with Zod schema → structured-output prompt → generate-form → dedicated
  viewer (829–860 lines for flashcards/quiz) → persisted row. Ingestion
  (PDF/Office/web/YouTube/audio/text), pgvector HNSW + rerank, chunk
  citations, Supabase Auth/RLS/collaborators — all present as code.
- **Polish concentrates in diagrams + study loops:** Mermaid validation
  with 5 retry attempts and a 65KB per-type syntax-rules file; flashcard
  spaced scheduling + persisted progress; scored/timed quiz game; Kokoro
  multi-voice TTS with assembled WAV in object storage + word-synced player.
- **Polish gaps found:** (1) report banner/chart tools built but commented
  out in the registry (`:207-212`); (2) DB enum advertises
  slide_deck/video_overview/infographic with no implementation (README
  honestly omits them); (3) README badge `Next.js-16.3` vs pinned `16.5.0`;
  (4) TTS/transcription/embedding/chat all depend on one OpenRouter key —
  "self-hosted" applies to data/app, not inference; (5) version `0.1.0`,
  21 stars, last push 2026-12-02 — very young.
- [INFERRED overall:] LibreNote-AI is best read as a *broad, competently
  wired v0.1* — the artifact breadth NotebookLM comparisons usually only
  claim on paper is genuinely implemented here, with diagram generation and
  study-mode viewers the most finished surfaces, and report media
  generation the visible unfinished seam.

## INFERRED flags (summary)

1. Early-stage momentum from snapshot counts/dates (API JSON is fact; trend is inference).
2. Model IDs are code constants; user-selectable models not evidenced in files read.
3. Ingest queue/resume inferred from filenames + hook names, bodies unread.
4. Audio word timings are character-proportional estimates (`audio-overview-sync.ts:28-31`), not acoustic alignment.
5. Report tools disabled inferred from commented registry block; runtime flag could re-enable elsewhere unread.
6. Production-ops burden (backups/TLS/supervision) inferred from absence in README/tree.
