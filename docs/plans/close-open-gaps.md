# Close open gaps — notebook/KB review residuals

Source: independent code review (REQUEST CHANGES) + architecture review
(BLOCK) over the notebook/KB stack; tranche 1 landed in `7ac4a2a`.
Residuals explicitly deferred there, now closed:

1. **Filter starvation (scale):** collection/source filtering is
   post-retrieval over a capped global window → small collections can
   return nothing. Fix: vec0 SQL-side `source LIKE` pushdown in
   `VectorStore.search`; kb_query requests an oversized BM25 pool when
   a filter is set (BM25 already sorts all positive scores).
2. **First-class notebooks:** named membership registry persisted with
   the profile (`notebooks.json`: name → source substrings).
   `_retrieve` resolves a notebook name to its member needles;
   name ≠ path, overlapping memberships allowed. CRUD via NotebookCap.
3. **Batched ingest:** pipeline `batch()` context suppresses per-file
   full-store saves/index invalidation; `_load_all` and
   `directory_import` use it (bulk vault import was O(N·store)).
4. **Per-citation support:** for each `[n]` in a chat answer, extract
   the sentence(s) carrying it and compute content-token coverage
   against *that cited chunk*; report per-citation `supported` +
   coverage. `grounded` requires a supported claim or verified quote.
   Refusal-shaped answers ("sources do not contain…") are not grounded.
5. **Revision-tied citations:** `text_sha` carried BM25 → fusion →
   citation; chat reports drift (`stale_citations`) by comparing each
   cited chunk's sha against the current KB.
6. **Flashcard player UI** on `/notebook` (flip/next/prev/progress).
7. **Script re-render / join-in:** `audio_overview(script_path=…)`
   parses an edited podcast-script markdown artifact and synthesizes
   it without the LLM — the human-in-the-loop editing path.
8. **YouTube import:** `import_youtube` via yt-dlp (optional import,
   URL validation, errors enumerated), transcripts ingested as KB
   sources under a label.
9. **Video overview:** `video_overview` renders one PIL slide per
   script line + per-line TTS audio joined and muxed to MP4 via
   ffmpeg; script artifact saved first (same contract as audio).

Verification: regression tests per item in `tests/ci/test_expansion.py`
(+ pipeline/vector tests), full suite, ruff, pyrefly, live probes on
5111 (restart, `/notebook`, method dispatch, SSRF), commit + push.
