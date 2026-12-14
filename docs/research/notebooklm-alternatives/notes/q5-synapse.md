# Q5 — Synapse deep dive (focus: is podcast generation real code?)

Scope: Synapse (`Malaybhai11/synapse`) only. Primary sources: GitHub README, repo API JSON, recursive tree JSON, and the podcast command source (see Download log). Line locators refer to archived raw files in `docs/research/sources/raw/` unless an upstream path is given. Additional upstream files inspected via `curl` to stdout (not archived, per packet's single-podcast-file rule) are cited by upstream path + function.

## Identity (from API JSON)

Source: `gh-synapse-api.json:1` (single-line JSON; fields quoted exactly).

- `full_name`: `Malaybhai11/synapse`; `name`: `synapse`; `id`: `1162762691`
- `html_url`: `https://github.com/Malaybhai11/synapse`; `clone_url`: `https://github.com/Malaybhai11/synapse.git`
- `description`: "Self-hosted AI research notebooks for PDFs, web pages, audio, and video. Search sources, chat with your documents, and generate notes or podcasts."
- `private`: `false`; `fork`: `false`; `archived`: `false`; `disabled`: `false`; `visibility`: `public`
- `homepage`: `null`
- `created_at`: `2026-02-20T17:01:18Z`; `updated_at`: `2026-12-06T05:39:52Z`; `pushed_at`: `2026-12-06T05:42:29Z`
- `default_branch`: `main`; `language`: `TypeScript`; `size`: `2814`
- `stargazers_count`: `73`; `watchers_count`: `73`; `forks_count`: `1`; `open_issues_count`: `0`; `subscribers_count`: `0`
- `license`: `{"key":"mit","name":"MIT License","spdx_id":"MIT","url":"https://api.github.com/licenses/mit","node_id":"MDc6TGljZW5zZTEz"}`
- `topics`: `["document-chat","fastapi","nextjs","notebooklm-alternative","podcast-generation","rag","research-assistant","self-hosted","semantic-search","surrealdb"]`

README identity (`gh-synapse-readme.md:1-8`):

> # Synapse
>
> Self-hosted AI research notebooks for searching, chatting with, and taking notes on your sources.
>
> - Import PDFs, web pages, audio, and video into a notebook.
> - Ask questions about your sources, search by meaning, and turn findings into notes.
> - Generate podcast episodes from your research.
> - Connect a hosted AI provider or run models locally with Ollama.

README provenance/license note (`gh-synapse-readme.md:34`, final line):

> Synapse is based on [Open Notebook](https://github.com/lfnovo/open-notebook) and distributed under the [MIT License](LICENSE).

INFERRED: Repo is ~10 months old at packet date (created 2026-02-20, last push 2026-12-06), small but non-trivial adoption signal (73 stars, 1 fork, 0 open issues). "Based on Open Notebook" + `open_notebook/` package paths throughout the tree make this a fork/derivative lineage, not a from-scratch implementation — the podcast code below lives in that inherited `open_notebook` + `commands/` layout.

Tree census (`gh-synapse-tree.json`, 573 paths, `truncated:false`): 125 `.py` files; top level includes `api/`, `commands/`, `frontend/`, `open_notebook/`, `prompts/`, `schemas/`, `tests/`, `pyproject.toml`, `docker-compose.yml`, `Dockerfile`, `Dockerfile.single`, `LICENSE`. Podcast-relevant paths in tree: `api/podcast_service.py`, `api/podcast_api_service.py`, `api/routers/podcasts.py`, `api/routers/episode_profiles.py`, `api/routers/speaker_profiles.py`, `api/episode_profiles_service.py`, `commands/podcast_commands.py`, `open_notebook/podcasts/models.py`, `open_notebook/podcasts/migration.py`, `prompts/podcast/outline.jinja`, `prompts/podcast/transcript.jinja`, plus frontend `frontend/src/app/(dashboard)/podcasts/page.tsx` and `frontend/src/components/podcasts/*` (EpisodeCard, GeneratePodcastDialog, SpeakerProfilesPanel, EpisodeProfilesPanel, EpisodesTab, TemplatesTab).

## Podcast-generation verdict: REAL CODE — delegated generation via `podcast-creator`, own orchestration/plumbing

**Verdict (established): Yes, real end-to-end code path, not a stub or README-only claim.** The chain is: FastAPI router → service validates profiles and submits a `surreal-commands` job → `commands/podcast_commands.py:generate_podcast_command` loads Episode/Speaker profiles from SurrealDB, resolves outline/transcript/TTS model configs from the model registry, configures the external `podcast-creator` library, and `await`s `create_podcast(...)` → episode record persisted with `audio_file`, `transcript`, `outline` → router serves/stream audio file. The actual outline/transcript/TTS synthesis is inside the external `podcast-creator` dependency (pinned in `pyproject.toml`), not implemented in this repo; Synapse owns profile management, model resolution, job submission, and persistence/serving.

### Verbatim — README claim

`gh-synapse-readme.md:7`:

> - Generate podcast episodes from your research.

API description repeats it (`gh-synapse-api.json:1`): "generate notes or podcasts" (see Identity).

### Verbatim — archived podcast code (`commands/podcast_commands.py`, archived as `gh-synapse-podcast.py.txt`)

Library import is hard-fail if missing (`gh-synapse-podcast.py.txt:18-22`):

> try:
>     from podcast_creator import configure, create_podcast
> except ImportError as e:
>     logger.error(f"Failed to import podcast_creator: {e}")
>     raise ValueError("podcast_creator library not available")

Command entry point (`gh-synapse-podcast.py.txt:52-60` approx; `@command` decorator + function):

> @command("generate_podcast", app="open_notebook", retry={"max_attempts": 1})
> async def generate_podcast_command(
>     input_data: PodcastGenerationInput,
> ) -> PodcastGenerationOutput:
>     """
>     Real podcast generation using podcast-creator library with Episode Profiles
>     """

Profile loading from DB (`generate_podcast_command`, `gh-synapse-podcast.py.txt:64-82` approx):

> # 1. Load Episode and Speaker profiles from SurrealDB
> episode_profile = await EpisodeProfile.get_by_name(input_data.episode_profile)
> ...
> speaker_profile = await SpeakerProfile.get_by_name(
>     episode_profile.speaker_config
> )

TTS/model resolution (`generate_podcast_command`, `gh-synapse-podcast.py.txt:104-119`):

> # 3. Resolve model configs with credentials
> outline_provider, outline_model_name, outline_config = (
>     await episode_profile.resolve_outline_config()
> )
> transcript_provider, transcript_model_name, transcript_config = (
>     await episode_profile.resolve_transcript_config()
> )
> tts_provider, tts_model_name, tts_config = (
>     await speaker_profile.resolve_tts_config()
> )

Per-speaker TTS override injection (`generate_podcast_command`, `gh-synapse-podcast.py.txt:180-189`):

> # Per-speaker TTS overrides
> for speaker in sp_dict.get("speakers", []):
>     if speaker.get("voice_model"):
>         try:
>             prov, model, conf = await _resolve_model_config(
>                 str(speaker["voice_model"])
>             )
>             speaker["tts_provider"] = prov
>             speaker["tts_model"] = model
>             speaker["tts_config"] = conf

Library configuration + actual generation call (`generate_podcast_command`, `gh-synapse-podcast.py.txt:216-239`):

> configure("speakers_config", {"profiles": speaker_profiles_dict})
> configure("episode_config", {"profiles": episode_profiles_dict})
> ...
> # 8. Generate podcast using podcast-creator
> result = await create_podcast(
>     content=input_data.content,
>     briefing=briefing,
>     episode_name=input_data.episode_name,
>     output_dir=str(output_dir),
>     speaker_config=speaker_profile.name,
>     episode_profile=episode_profile.name,
> )

Persistence of outputs (`generate_podcast_command`, `gh-synapse-podcast.py.txt:241-248`):

> episode.audio_file = (
>     str(result.get("final_output_file_path")) if result else None
> )
> episode.transcript = {
>     "transcript": full_model_dump(result["transcript"]) if result else None
> }
> episode.outline = full_model_dump(result["outline"]) if result else None
> await episode.save()

Dependency pin (upstream `pyproject.toml:39`, inspected via curl stdout, not archived): `"podcast-creator>=0.11.2,<1"`, alongside `"surrealdb>=1.0.4"` (:38) and `"surreal-commands>=1.3.1,<2"` (:40).

### Verbatim/locator — submission layer (`api/podcast_service.py`, upstream, inspected via curl stdout)

`PodcastService.submit_generation_job` validates both profiles then submits the command (upstream `api/podcast_service.py:47-55, 96`):

> # Validate episode profile exists
> episode_profile = await EpisodeProfile.get_by_name(episode_profile_name)
> ...
> # Validate speaker profile exists
> speaker_profile = await SpeakerProfile.get_by_name(speaker_profile_name)
>
> job_id = submit_command("open_notebook", "generate_podcast", command_args)

Router (`api/routers/podcasts.py`, upstream): `POST /podcasts/generate` → `PodcastService.submit_generation_job(...)` returning `status="submitted"`; `GET /podcasts/jobs/{job_id}`; `GET /podcasts/episodes`; `GET /podcasts/episodes/{episode_id}`; `GET /podcasts/episodes/{episode_id}/audio` ("Stream the audio file associated with a podcast episode"). Episode/speaker profile routers expose full CRUD + duplicate: `api/routers/episode_profiles.py` (`/episode-profiles` GET/POST/PUT/DELETE, get-by-name, duplicate) and `api/routers/speaker_profiles.py` (`/speaker-profiles`, same shape).

### Models (`open_notebook/podcasts/models.py`, upstream inspected)

- `EpisodeProfile` (`table_name = "episode_profile"`): `speaker_config` (ref to speaker profile name), `outline_llm`, `transcript_llm` (model-registry references), `default_briefing`, `num_segments` validated `3 <= v <= 20`.
- `SpeakerProfile` (`table_name = "speaker_profile"`): `voice_model` ("Model record ID for TTS"), `speakers` validated `1 <= len(v) <= 4`, each speaker requiring `["name", "voice_id", "backstory", "personality"]`; legacy field description names providers: `"[Legacy] TTS provider (openai, elevenlabs, etc.)"`.
- `PodcastEpisode` (`table_name = "episode"`): `audio_file` ("Path to generated audio file"), `transcript`, `outline`, `command` ("Link to surreal-commands job").
- `_resolve_model_config(model_id)` → `(provider, model_name, config)` via `Model.get(...)` + credential `to_esperanto_config()` — this is how outline/transcript/TTS provider+model+credentials are handed to `podcast-creator`.

INFERRED (TTS engine): Synapse itself does not call a TTS API directly in the inspected files; it resolves a provider/model/credential triple per speaker profile (Esperanto-style config) and injects `tts_provider`/`tts_model`/`tts_config` into the dicts passed to `podcast_creator.configure(...)`. Which concrete TTS backend executes (provider-dependent, e.g. OpenAI/ElevenLabs per the legacy-field description) is determined at runtime by the configured model, inside `podcast-creator` — not verifiable from Synapse code alone. INFERRED: because `_resolve_model_config` failures drop that profile from the dict ("removing from config to prevent validation errors"), generation can silently proceed with a reduced profile set — a robustness caveat, visible in `gh-synapse-podcast.py.txt:153-193`.

## Other features

### Stack (Next.js / FastAPI / SurrealDB) — confirmed

- Frontend: `frontend/package.json` (upstream) `"next": "^16.1.5"`, `"react": "^19.2.3"`, `"typescript": "^5"`. Architecture doc (upstream `docs/7-DEVELOPMENT/architecture.md`): "Next.js 15 with React 19", Zustand + TanStack Query, Tailwind + Shadcn/ui; frontend on port 8502 proxies `/api/*`.
- Backend: FastAPI on port 5055, Python 3.11+, Pydantic v2 (architecture doc; `pyproject.toml:16` `"fastapi>=0.104.0"`).
- Database: SurrealDB (architecture doc Layer 3: "Graph database with built-in vector embeddings, semantic search"; migrations as `.surrealql` files under `open_notebook/database/migrations/1..14`, visible in tree). `docker-compose.yml` (upstream): service `surrealdb` image `surrealdb/surrealdb:v2`, port 8000, volume `./surreal_data:/mydata`; app service builds `.`, ports `8502:8502` (Web UI) and `5055:5055` (REST API), env `SURREAL_URL=ws://surrealdb:8000/rpc`, `SURREAL_NAMESPACE=open_notebook`, `SURREAL_DATABASE=open_notebook`, volume `./notebook_data:/app/data`.
- Jobs: `surreal-commands` (background command queue; podcast + embedding + source/research commands under `commands/`).
- AI workflows: LangGraph graphs under `open_notebook/graphs/` (`chat.py`, `source_chat.py`, `source.py`, `ask.py`, `transformation.py`), LangChain models via provider provisioning; content extraction delegated to external `content_core` (`from content_core import extract_content` in `open_notebook/graphs/source.py`).

### Ingestion types

README (`gh-synapse-readme.md:5`): "Import PDFs, web pages, audio, and video into a notebook."

Code (upstream `api/routers/sources.py`): source `type` is one of `link`, `upload`, `text` — verbatim: `"Invalid source type. Must be link, upload, or text"`; upload branch saves via `save_uploaded_file(...)`, link branch requires URL, text branch requires content. Processing (`open_notebook/graphs/source.py:content_process`): `extract_content(content_state)` from `content_core`, with `document_engine`/`url_engine` = `"auto"`, `output_format = "markdown"`, optional speech-to-text model injected as `audio_provider`/`audio_model`, and YouTube handling ("Could not extract content from this YouTube video..." fallback to STT).

INFERRED: PDF/audio/video/YouTube capability is real but delegated to `content_core` + configured STT provider; Synapse's own code branches on link/upload/text and file upload.

### Semantic search — split verdict: domain vector search real, `/api/search` service is a stub

Real vector search exists in domain layer (upstream `open_notebook/domain/notebook.py:651-676`, `vector_search`): embeds query via `generate_embedding`, then SurrealQL `SELECT * FROM fn::vector_search($embed, $results, $source, $note, $minimum_score);`. Architecture doc claims "Embeddings stored natively in SurrealDB", "Cosine similarity search on embedding vectors", table `source_embedding` ("Vector embeddings for semantic search", fields `source, embedding, chunk_text, chunk_index`). Embedding machinery present in tree: `open_notebook/utils/embedding.py`, `api/embedding_service.py`, `commands/embedding_commands.py`, `open_notebook/utils/chunking.py`.

Caveat (upstream `api/search_service.py`, inspected): the REST search service behind `api/routers/search.py` (`POST /api/search/`) is a stub —

> async def _execute_search(self, query: str, notebook_id: Optional[str], limit: int, filters: Optional[dict]) -> List[dict]:
>     return []

— with only in-memory history logging. INFERRED: the user-facing `/api/search` endpoint as wired returns `[]`; semantic retrieval demonstrably exists at domain/citation layer (`vector_search`, `fn::vector_search`), but whether the search UI route reaches it could not be established from the inspected service/router pair. This is the weakest point of the "search by meaning" README claim and should be flagged at synthesis.

### Document chat + citations

- Chat: LangGraph `open_notebook/graphs/chat.py` — `StateGraph(ThreadState)` with single `agent` node `call_model_with_messages`, `SqliteSaver` checkpointer (`LANGGRAPH_CHECKPOINT_FILE`), model via `provision_langchain_model(..., "chat", max_tokens=8192)`, thinking-content cleaned. Router `api/routers/chat.py`: sessions CRUD (`GET /chat/sessions?notebook_id=`), `ExecuteChatRequest{session_id, message, context{sources,notes}, model_override}`, plus per-source chat (`api/routers/source_chat.py`, `open_notebook/graphs/source_chat.py`, `prompts/source_chat/system.jinja`).
- Citations/grounding: `open_notebook/ai/citation_enforcer.py` (upstream): `GROUNDING_THRESHOLD = 0.55`; grounding score formula `"Formula: (avg_sim * 0.6) + (retrieval_score * 0.25) + (min(num_chunks / 3, 1.0) * 0.15)"`; tiers `"strongly grounded"` / `"weakly grounded"` / `"ungrounded"`; `find_supporting_chunks` does two-step vector search over `source_embedding` (report-linked sources first, then global `vector_search` fallback) with cosine similarity over chunk embeddings. Sibling modules in tree: `claim_extractor.py`, `confidence_estimator.py`, `query_decomposer.py`, `research_orchestrator.py`.
- INFERRED: citation enforcement is a post-hoc grounding scorer over retrieved chunks (similarity-based), implementation present; whether every chat answer path invokes it was not traced end-to-end in this packet.

### Notes

README (`gh-synapse-readme.md:6`): "Ask questions about your sources, search by meaning, and turn findings into notes." Tree/architecture: `note` table (`id, title, content, note_type (human/ai)`), `api/routers/notes.py` (paginated list via `NotesService`), `api/notes_service.py` NotesService with full CRUD (`create_note(content, title, note_type="human", notebook_id)`, update, delete via `api_client`), frontend `NotesColumn.tsx`/`NoteEditorDialog.tsx`, transformations (`open_notebook/domain/transformation.py`, `graphs/transformation.py`) producing `source_insight` outputs. Note: `api/notes_service.py` talks through an internal `api_client` ("Service layer for notes operations using API") — INFERRED layering quirk inherited from upstream Open Notebook, not a missing feature; `tests/test_notes_api.py` exists in tree.

### Storage/self-hosting

Docker Compose (above): SurrealDB volume `./surreal_data`, app data `./notebook_data:/app/data` (podcast episodes written under `DATA_FOLDER/podcasts/episodes/{episode_name}`, `gh-synapse-podcast.py.txt:224`). README runbook (`gh-synapse-readme.md:19-26`): set secret in `docker-compose.yml` ("Replace `change-me-to-a-secret-string` ... with a unique encryption key for your provider credentials"), `docker compose up -d --build`, UI at `http://localhost:8502`, "The [API docs](http://localhost:5055/docs) are available on port 5055", provider configured under **Settings → API Keys**, or local Ollama (`gh-synapse-readme.md:8`: "Connect a hosted AI provider or run models locally with Ollama").

## Limitations

- Podcast TTS/outline/transcript synthesis lives in external `podcast-creator>=0.11.2,<1`; its internals were out of scope (Synapse boundary). Verdict "real code" covers Synapse's complete orchestration + library invocation + persistence/serving, not the library's innards.
- Only `commands/podcast_commands.py` was archived as raw (packet rule); `podcast_service.py`, routers, models, search/chat/source files were inspected via curl-to-stdout and cited by upstream path + line/function — re-fetchable from `main` but not sha-pinned in the archive.
- Semantic-search UI wiring unresolved (stub service vs domain `vector_search`); no runtime execution performed.
- No independent (non-repo) source inspected per packet boundary; credibility class for all claims here is `repo`/`oss` (self-authored README + code). Code-level verification raises podcast claim above brochure level, but search/chat claims rest partly on unarchived upstream inspection.

## Download log

- `https://raw.githubusercontent.com/Malaybhai11/synapse/main/README.md` → `docs/research/sources/raw/gh-synapse-readme.md` — 1429 bytes — sha256 `c7a1358808a10f9e9e27ff01594add3fb015f6059d603e59de9a7d26503f1461`
- `https://api.github.com/repos/Malaybhai11/synapse` → `docs/research/sources/raw/gh-synapse-api.json` — 5509 bytes — sha256 `f513e9705413e44fb6faf27f34c86e0ab194dbeeaaf7f284b2b7de0742f30497`
- `https://api.github.com/repos/Malaybhai11/synapse/git/trees/main?recursive=1` → `docs/research/sources/raw/gh-synapse-tree.json` — 139643 bytes — sha256 `28c4b69b51324eb4373382a823e3b6ccd4b60e92ff9b56681256789016e49f00`
- `https://raw.githubusercontent.com/Malaybhai11/synapse/main/commands/podcast_commands.py` → `docs/research/sources/raw/gh-synapse-podcast.py.txt` — 11278 bytes, 285 lines — sha256 `98d3c7d3d96c9258d5f24b7ae381fb37652811fe5400afcdd2e17f8ec5fb980e` (most relevant podcast file: contains `generate_podcast_command`, profile/TTS resolution, `configure(...)` + `create_podcast(...)`)
- Failures: none. `main` branch resolved for all URLs (no master fallback needed). Upstream files inspected via curl stdout only (not written): `api/podcast_service.py`, `api/routers/podcasts.py`, `api/routers/episode_profiles.py`, `api/routers/speaker_profiles.py`, `open_notebook/podcasts/models.py`, `pyproject.toml`, `frontend/package.json`, `docker-compose.yml`, `docs/7-DEVELOPMENT/architecture.md`, `api/routers/sources.py`, `api/search_service.py`, `api/routers/search.py`, `open_notebook/domain/notebook.py`, `open_notebook/ai/citation_enforcer.py`, `open_notebook/graphs/chat.py`, `open_notebook/graphs/source.py`, `api/routers/notes.py`, `api/notes_service.py`, `LICENSE`.
