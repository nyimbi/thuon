# Duplicating Gemini Notebook (NotebookLM) capabilities on the Thuon KB

Date: 2026-12-14 · Sources: Google Support articles for Gemini Notebook
(chat 16179559, sources/discover 16215270, mind maps 12283, audio
overview 16212820, flashcards/quizzes 16958963, reports 18323649,
feature index from the help centre). NotebookLM was rebranded
"Gemini Notebook" in 2026 and gained Infographics, Slide Decks,
Sites, and Comics.

## Feature inventory → Thuon mapping

| Gemini Notebook feature | Thuon today | Plan |
|---|---|---|
| Notebook = named source collection (≤50 sources, 500k words each) | Collections exist implicitly as source prefixes (`imports/<label>/`, `bookmarks/`) via directory/bookmark import + `kb_query` source filter | `notebook` cap takes `collection` = source substring; labels already created at import time |
| Source types: PDF/docx/txt/md/csv/pptx, web URLs, YouTube, audio, images, pasted text, Google Docs/Sheets/Slides, Play Books/ePub | directory_import: md/txt/docx/pdf/xlsx/pptx + images (OCR/CLIP); bookmark_import: web pages; clip/import endpoints; audio-to-text via `voice.transcribe` but no audio-file→KB importer | Audio-file import → transcribe → ingest (add to `notebook.import_urls`/media path via existing transcriber); YouTube/ePub/Google-native deferred (transcript fetch possible later). |
| Chat with inline citations, source selection, styles (Default/Learning Guide/Custom), save answer as note, convert note to source | `hybrid_search` retrieves; home chat answers ungrounded-ish; notes ingest exists via clip/import | `notebook.chat`: hybrid retrieval → grounded answer with numbered citations + excerpt list; styles map to prompt instructions; `save_note` ingests the Q&A as a KB source |
| Source Guide (auto summary, key topics, suggested questions per source) | Nothing | `notebook.source_guide`, LLM with extractive fallback |
| Discover sources (Fast Research web search + import; Deep Research agentic) | `deep_researcher` cap (report-first), DuckDuckGo search_engine | `notebook.discover` (web results with relevance snippets) + `import_urls` into a labelled collection |
| Audio Overview (Deep Dive 2-host, The Brief, Critique, Debate; focus prompt; interactive voice mode; download/share) | TTS (edge-tts multi-voice), narration_edit mastering | `notebook.audio_overview`: LLM dialogue script per format → per-line TTS (alternating voices) → joined MP3/WAV + script note. Interactive mode deferred (needs live voice loop) |
| Video Overview (narrated slides) | `app_demo` (narrated screen recordings, custom scenes) | Deferred: reuse app_demo scene JSON from a report outline (follow-up) |
| Mind Maps (interactive branching, click node → chat, download) | `diagram_generator.generate_mindmap` (topic-only, ungrounded) | `notebook.mindmap`: grounded JSON tree (collection→documents→terms fallback / LLM), saved JSON + outline note |
| Flashcards & Quizzes (difficulty/count/focus, explain/hint, progress tracking, missed-only review, CSV download) | Nothing | `notebook.flashcards` / `notebook.quiz`: LLM or cloze-fallback generation, CSV + note artifacts. Interactive player UI deferred (artifacts are the capability; player can be a later template) |
| Reports (Briefing Doc, Study Guide, FAQ, Timeline, TOC, custom; Interactive Learning Overview with embeddable artifacts) | `ai_report_writer`, `document_generator`, `daily_brief` (unstructured, not KB-grounded collections) | `notebook.report(kind)`: grounded templates incl. custom prompt, saved as KB note + export file |
| Data tables (structured extraction from sources) | `extract_to_table` ✓ (built previously) | Reuse as-is |
| Infographic / Slide Decks / Sites / Comics generators | `diagram_generator`, `app_demo`, presentation skills exist piecemeal | Deferred — generative image/deck pipelines are separate tranches |
| Public/private sharing, collaboration, mobile app | Single-user personal by design | Non-goal (recorded) |

## Design principles (inherited)

- Grounding first: answers/reports are composed only from retrieved
  chunks, every claim path carrying source excerpts as citations.
- Extractive fallbacks everywhere: with no LLM engine the capability
  still returns useful structured output (cloze cards, extractive
  answers, source-grouped mind maps) instead of errors.
- Artifacts are KB citizens: every generated note/report/script is
  ingested back under `imports/notes/` (or the target collection), so
  generated material becomes searchable and can itself be a source —
  mirroring NotebookLM's note→source conversion.
- Local-first: retrieval is the local BM25+vec0 hybrid store; LLM via
  the configured engine (cloud default or local Qwen), TTS via the
  pluggable engine chain. No data leaves the machine except through
  the configured model/TTS endpoints the user already chose.
