# UX affordance audit — every screen, ≥20 affordances each

Date: 2026-12-12. Method: read every template, inventory what a user can
actually do, then add the missing conveniences. Tags: **[x]** existing,
**[now]** shipped in this tranche, **[next]** agreed roadmap.

## Shared layer (`base.html` — every page inherits these)

1. **[now]** Skip-to-content link (first Tab stop, keyboard users).
2. **[now]** ⌘K / Ctrl+K command palette: jump to any page or capability, fuzzy filter, ↑↓ + Enter, Esc closes.
3. **[now]** Palette shows recently visited pages first (localStorage).
4. **[now]** Palette actions: copy page link, scroll top/bottom, cycle interface scale, open shortcuts help.
5. **[now]** `?` opens the keyboard-shortcuts reference modal.
6. **[now]** Interface scale 90/100/110% persisted (`thuon_ui_scale`), applied app-wide.
7. **[now]** `aria-current="page"` set on the sidebar link matching the route.
8. **[now]** `:focus-visible` outlines everywhere (keyboard wayfinding).
9. **[now]** `prefers-reduced-motion` disables card/panel animations.
10. **[now]** Global toast helper (`showToast`) for confirmations on every page.
11. **[x]** Collapsible sidebar; docked-collapsed on small screens.
12. **[x]** Sidebar capability search; pinned capabilities (localStorage).
13. **[x]** Topbar model pill: live health dot, switch model, cloud marker, usage tooltip.
14. **[x]** Share menu: copy link / copy markdown / download .json / .md / email.
15. **[x]** Notification bell + SSE strip + dropdown, mark-all-read.
16. **[x]** Floating scroll-to-top / scroll-to-latest + "↓ Scroll to latest" pill.
17. **[x]** Dark mode via `color-scheme` + OS preference; theme tokens everywhere.
18. **[x]** Breadcrumbs with clickable ancestors.
19. **[x]** Account menu: Settings, language, guide, feedback.
20. **[x]** `ThuonUI` readable-result renderer (no raw JSON by default), Raw/Copy/Chat per result.
21. **[next]** Palette: jump into page sections (headings) and run page primary actions.
22. **[next]** Per-page density (comfortable/compact) beyond global scale.

## Home / chat (`index.html`)

User job: ask anything, get tool-backed answers, resume work.
1. **[x]** Tool-calling chat (`/api/chat/stream`) with activity animation.
2. **[x]** Projects, conversations, attachments, artifacts, schedules in-page.
3. **[x]** Model tool-calling dispatch + `thuon_search_tools/docs` meta-tools.
4. **[x]** Stacked capability runs, restore on load, export-all.
5. **[x]** Per-item ✦ Ask, bottom chat bar, RAG context from Thuon itself.
6. **[x]** Sidebar capability search + pinning.
7. **[x]** Drafts/snippets quick insert in terminal-adjacent composers.
8. **[now]** ⌘K palette reaches any conversation surface/capability without opening menus.
9. **[now]** `?` shortcuts + interface scale make long sessions comfortable.
10. **[next]** Conversation search across titles/messages (⌘K does pages+caps today).
11. **[next]** Drag-and-drop attachments anywhere on the page (files panel exists).
12. **[next]** Voice input affordance on the composer (TTS endpoint exists).
13. **[next]** Duplicate conversation; fork from a message.
14. **[next]** Export conversation as .md from the conversation menu.
15. **[next]** Unread/activity summary ("since you were away") on load.
16. **[next]** Inline artifact preview instead of navigation.
17. **[next]** Rename conversation inline (double-click title).
18. **[next]** Pin conversations; archive finished ones.
19. **[next]** Schedule quick-add from any artifact/run ("remind me / re-run daily").
20. **[next]** Keyboard: ↑ in empty composer recalls last prompt.
21. **[next]** Focus composer on `/` when not typing.

## Capability page (`capability.html`)

User job: run one capability well, read the result, iterate.
1. **[x]** Typed form fields per parameter (date, select, textarea, numbers).
2. **[x]** Stacked runs with Raw/Copy/Chat per run; export all.
3. **[x]** Per-item ✦ Ask on result sections.
4. **[x]** Live streaming where supported; activity states.
5. **[x]** Run history restore via `?run=` deep links.
6. **[x]** Share menu (link/md/json) from the topbar.
7. **[x]** Skill guidance/examples per capability.
8. **[now]** ⌘K to jump between capabilities mid-task; `?` help; scale for dense forms.
9. **[next]** "Run again with same params" one-click on history entries.
10. **[next]** Param presets: save named parameter sets (localStorage).
11. **[next]** Form validation inline (required/type) before submit, not after a round-trip.
12. **[next]** Estimate-before-run hint (model tier, slow/fast) from skill frontmatter.
13. **[next]** Recent params autocomplete on text inputs.
14. **[next]** Compare two runs side-by-side (diff view).
15. **[next]** Schedule this capability from the run toolbar.
16. **[next]** Copy-as-curl / copy-as-Python snippet of the exact call.
17. **[next]** Keyboard: ⌘Enter submits the form.
18. **[next]** Output copy buttons never lose formatting (markdown preserved).
19. **[next]** Error panel with retry + "ask chat why this failed".
20. **[next]** Full-length result panel mode for long outputs.
21. **[next]** Related capabilities strip ("often used with").

## Capabilities catalog (`capabilities.html`)

User job: find the right tool fast.
1. **[x]** Live text search over name+description+use-when.
2. **[x]** `?q=` deep link from sidebar search.
3. **[x]** `?cat=` deep link shows one category with "show all" escape.
4. **[x]** Category sections with counts; ★ Pinned section mirrors pins.
5. **[x]** Pin/unpin per card (synced with sidebar).
6. **[x]** Param-count badge; description + "Use when" on every card.
7. **[now]** Live result count while filtering ("N of M capabilities").
8. **[now]** Clear-search button + Esc clears; `/` focuses search.
9. **[now]** Empty state with one-click clear when nothing matches.
10. **[now]** ⌘K palette searches the same catalog from any page.
11. **[next]** Sort: name / most-used (from run history) / pinned-first.
12. **[next]** Filter chips: pinned only, run-in-last-30d.
13. **[next]** Recently used row at top.
14. **[next]** Keyboard grid navigation (arrows + Enter opens).
15. **[next]** "Ask chat to pick" — natural-language capability finder on the page.
16. **[next]** Category jump-chips sticky under the header.
17. **[next]** Compact/list density toggle.
18. **[next]** Show skill model-tier badge (fast/standard/deep).
19. **[next]** New-capability CTA card (capability_builder) at the end of the grid.
20. **[next]** Result count announced to screen readers (`aria-live`).

## Workflow IDE (`/workflow`)

User job: compose and run multi-capability pipelines visually.
1. **[x]** Drag capabilities from sidebar onto canvas; Bézier edges.
2. **[x]** Pan/zoom; form-based node inspector; dry-run.
3. **[x]** Save/load YAML pipelines; `{steps.<label>.<key>}` templating.
4. **[x]** Topological execution with per-node status.
5. **[now]** ⌘K jumps to pipelines/capabilities; scale helps dense canvases.
6. **[next]** Auto-layout button for messy graphs.
7. **[next]** Mini-map for large canvases.
8. **[next]** Undo/redo (Ctrl+Z) for node edits.
9. **[next]** Duplicate node; copy/paste subgraph.
10. **[next]** Validation panel listing unwired inputs before run.
11. **[next]** Saved templates gallery with preview.
12. **[next]** Run-from-node (execute downstream only).
13. **[next]** Export canvas as PNG and YAML from the toolbar.
14. **[next]** Keyboard: Delete removes selected node; arrows nudge.
15. **[next]** Sample starter workflows (blog, RFP) one-click load.
16. **[next]** Per-node run history sparkline.
17. **[next]** Shareable `?workflow=` deep link encodes the graph.
18. **[next]** Comments/notes pinned on the canvas.
19. **[next]** Execution timeline scrubber.
20. **[next]** "Explain this workflow" button → chat summary.
21. **[next]** Autosave draft with restore banner.

## Pipelines (`pipelines.html`)

User job: pick a ready-made multi-step flow and run it.
1. **[x]** Cards with step-chain preview chips and arrows.
2. **[x]** One-click Run Pipeline → pipeline page.
3. **[x]** Empty state pointing at the YAML directory.
4. **[now]** Live search filter over name/description/steps.
5. **[now]** Step-count pill + total count header.
6. **[now]** "Build your own in the Workflow IDE →" escape hatch.
7. **[now]** No-match empty state with clear-filter action.
8. **[now]** `/` focuses search (shared shortcut pattern).
9. **[next]** Sort by steps/name; recently run first (from history).
10. **[next]** Favorite/star pipelines (localStorage like caps).
11. **[next]** Clone-to-workflow-IDE from the card.
12. **[next]** Last-run status/time badge per pipeline.
13. **[next]** Schedule a pipeline (cron) from the card menu.
14. **[next]** Estimated duration/step-cost hint.
15. **[next]** Category tags (content/research/ops).
16. **[next]** Keyboard grid navigation.
17. **[next]** Preview pane: parameters modal before navigating away.
18. **[next]** Copy pipeline YAML button.
19. **[next]** "New pipeline" CTA explaining YAML file location + builder.
20. **[next]** Step chips link to each capability page.

## Pipeline run (`pipeline_run.html`)

User job: supply inputs, watch steps, resume failures.
1. **[x]** Parameter form; step-by-step run with statuses.
2. **[x]** Resume endpoint for failed runs.
3. **[now]** Shared: ⌘K, scale, toasts, skip link, reduced motion.
4. **[next]** ⌘Enter to start run.
5. **[next]** Per-step expand/collapse output; copy step output.
6. **[next]** Retry-from-step button on failure.
7. **[next]** Progress persistence note ("safe to close; resume below").
8. **[next]** Download full run bundle (.zip/.md).
9. **[next]** Ask-chat-about-this-step on each output.
10. **[next]** Estimated remaining time per step.
11. **[next]** Cancel run with confirm; partial results kept.
12. **[next]** Parameter presets / reuse last inputs (localStorage).
13. **[next]** Inline validation before run.
14. **[next]** Step output rendered readably, raw JSON behind toggle.
15. **[next]** Share deep link to this exact run state.
16. **[next]** Notification when a long pipeline finishes (bell exists).
17. **[next]** Restart with edited inputs prefilled.
18. **[next]** Step timing breakdown (slowest step highlighted).
19. **[next]** Print-friendly run report.
20. **[next]** Link each step name to its capability page.

## Agent terminals (`terminals.html`)

User job: supervise many coding agents at once.
1. **[x]** Waiting-first badges; red border/banner on critical decisions.
2. **[x]** Search/filter, pin/archive/trash(restore/purge), rename/retag.
3. **[x]** Inspector: why-state + timeline; output search.
4. **[x]** Follow-tail/font/wrap/fullscreen; ANSI rendered as HTML.
5. **[x]** Clickable paths → Finder/editor/reveal.
6. **[x]** Key bar + direct typing; prompt history/drafts/snippets/attachments/queue/broadcast.
7. **[x]** Quick-answer chips; option lists with validated selection.
8. **[x]** Compare tray + chat verdict export.
9. **[x]** Launch templates + spawn matrix + initial prompt.
10. **[x]** Doctor/reconcile; adopt default-socket tmux sessions.
11. **[x]** Git status; safe worktree cleanup; ZIP bundle export.
12. **[x]** Intent panel + AI interview; autopilot bar (continue, resume-goal, caps/h pause).
13. **[x]** AI supervisor with persistent decision log; dry-run mode.
14. **[x]** Spec loop (domain→competitive→PRD) and plan loop, drafts in docs/.
15. **[x]** Folder selector anchored dropdown (`~/sr` prefix), harness presets incl. zsh/bash.
16. **[x]** Output log download (`pipe-pane`); mobile selector; aria-live status.
17. **[x]** Read-only share view per session.
18. **[now]** ⌘K palette jumps sessions/capabilities; global scale for dense panes.
19. **[next]** Keyboard session cycling (Alt+↑/↓) without leaving the pane.
20. **[next]** "All waiting" one-click focus mode (dims idle panes).
21. **[next]** Broadcast templates saved as named snippets.
22. **[next]** Silence a noisy session (mute watcher alerts per session).

## Projects (`projects.html`)

User job: organize work into standing contexts.
1. **[x]** Card per project: instructions preview, chats/files/artifacts counts.
2. **[x]** Open in chat; inline editor (name + standing instructions).
3. **[x]** Create (auto-opens editor, focuses name); delete with confirm.
4. **[now]** Live search filter over name+instructions with result count.
5. **[now]** Sort by recent activity / name.
6. **[now]** Enter saves / Esc cancels in the inline editor; editor focus on open.
7. **[now]** ⌘K lists projects as jump targets.
8. **[next]** Duplicate project (instructions only; empty workspace).
9. **[next]** Last-active relative time ("2h ago") on the card.
10. **[next]** Pin favourite project to the top.
11. **[next]** Show latest artifact/chat snippet on the card.
12. **[next]** Archive instead of delete for finished projects.
13. **[next]** Instructions templates (research/client/ops presets).
14. **[next]** Export project (conversations+artifacts) as .zip.
15. **[next]** Attach-terminal summary button (exists per-session; surface here).
16. **[next]** Color/tag projects; filter by tag.
17. **[next]** Keyboard: `n` new project when list focused.
18. **[next]** Empty state with "create from template" choices.
19. **[next]** Bulk select → archive/delete.
20. **[next]** Project health line: KB completeness from company settings.

## Interactions (`interactions.html`)

User job: find and resume anything I've ever run or written.
1. **[x]** Capability runs table (when/capability/status/params, Open/JSON/Delete).
2. **[x]** Conversations table (Resume deep link).
3. **[x]** Artifacts table (Open/.md download).
4. **[x]** Empty states per section.
5. **[now]** One global filter box filters all three tables live.
6. **[now]** Per-section counts in headings.
7. **[now]** Refresh button; load failures show a retry state instead of eternal "Loading…".
8. **[now]** Status filter chips for runs (All / Success / Error).
9. **[now]** Empty-state CTAs (start a chat / browse capabilities).
10. **[now]** Relative timestamps ("3h ago", title = exact time).
11. **[next]** Group runs by capability with collapsibles.
12. **[next]** Copy deep-link per row.
13. **[next]** Bulk delete runs (multi-select).
14. **[next]** Export filtered set as .md/.json.
15. **[next]** Date-range filter (Today / This week / All).
16. **[next]** Full-text search inside run params/results.
17. **[next]** Sort columns (when/capability).
18. **[next]** "Re-run" button that deep-links with params prefilled.
19. **[next]** Show-more pagination instead of hard slice(0,50) with no affordance.
20. **[next]** Keyboard: `/` focuses filter (pattern shipped on catalog pages).
21. **[next]** Recent-filters persisted in URL (`?q=`) for shareability.

## Tasks (`tasks.html`)

User job: capture and work a personal task list.
1. **[x]** Add task (title/due/priority/project); start/pause/done/reopen; delete.
2. **[x]** "+ Add Task" focuses the title input.
3. **[now]** Shared ⌘K/`?`/scale/skip-link.
4. **[next]** Filter by status/priority/project; search box.
5. **[next]** Overdue highlighting + "due today" section.
6. **[next]** Enter submits the add form; Esc clears.
7. **[next]** Drag between status columns (or keyboard move).
8. **[next]** Edit title/due inline.
9. **[next]** Comment/notes per task.
10. **[next]** Convert task → chat intent / terminal session.
11. **[next]** Recurring tasks (daily/weekly).
12. **[next]** Sort by due/priority/created.
13. **[next]** Counts header (open/overdue/done this week).
14. **[next]** Attach task to a project (picker, not free text).
15. **[next]** Undo delete toast.
16. **[next]** "Focus mode": only today's tasks.
17. **[next]** Reminder via notifications at due time.
18. **[next]** Keyboard: arrows move between tasks, Space toggles done.
19. **[next]** Export tasks as .md checklist.
20. **[next]** Completed tasks collapse into a "Done" archive.

## Calendar (`calendar.html`)

User job: see time commitments and deadlines at a glance.
1. **[x]** Month grid with prev/next; add event; sync RFP deadlines.
2. **[now]** Shared layer (⌘K to tasks/RFPs, scale, focus outlines).
3. **[next]** Click a day → add-event prefilled with that date.
4. **[next]** Today button + `t` key; keyboard month navigation.
5. **[next]** Week agenda view toggle.
6. **[next]** Event edit/delete inline (API exists).
7. **[next]** Overdue/deadline color coding; RFP deadlines distinct.
8. **[next]** Mini upcoming-list sidebar (next 7 days).
9. **[next]** Search events by title.
10. **[next]** Event → open linked RFP/task in one click.
11. **[next]** Drag events between days.
12. **[next]** Print month view.
13. **[next]** "No events" encouraging empty state with add CTA.
14. **[next]** Time-of-day blocks in day popover.
15. **[next]** Export .ics.
16. **[next]** Recurring events support.
17. **[next]** Keyboard grid navigation with Enter to open day.
18. **[next]** Sync status line ("RFP deadlines synced just now").
19. **[next]** Filter chips: mine / RFP / all.
20. **[next]** Relative "in 3 days" labels on upcoming list.

## CRM (`crm.html`)

User job: keep contacts straight and log touches.
1. **[x]** Contact search (live filter); add-contact modal; save/cancel.
2. **[now]** Shared layer (⌘K, `?`, scale, focus-visible in modal).
3. **[next]** Sort by name/org/recently touched.
4. **[next]** Click contact → detail drawer with interactions timeline.
5. **[next]** Log interaction (call/email/meeting) from the drawer.
6. **[next]** Edit contact inline; required-field hints.
7. **[next]** Dedupe hint when email already exists.
8. **[next]** Org grouping/filter; org page rollup.
9. **[next]** "No touches in 30 days" follow-up list.
10. **[next]** Export contacts CSV.
11. **[next]** Copy email/phone buttons on the card.
12. **[next]** mailto: from the card.
13. **[next]** Keyboard: `/` search, `n` new contact.
14. **[next]** Empty state with "add your first contact" + import hint.
15. **[next]** Recently added section.
16. **[next]** Attach contact to a project.
17. **[next]** Notes field visible on card preview.
18. **[next]** Bulk actions (tag, export selection).
19. **[next]** Search also matches org/role, not just name.
20. **[next]** Last-touch relative time.

## Memory (`memory.html`)

User job: inspect and curate what Thuon remembers.
1. **[x]** User facts + memory facts: add fact, save all.
2. **[x]** Episode search; one-click consolidation run.
3. **[now]** Shared layer.
4. **[next]** Delete/forget a single fact (not just overwrite).
5. **[next]** Edit fact inline with save/cancel.
6. **[next]** Fact source/date shown ("learned 3d ago from chat").
7. **[next]** Search across facts too, not only episodes.
8. **[next]** Group episodes by day with counts.
9. **[next]** Consolidation preview: what will merge/disappear, confirm step.
10. **[next]** Undo last consolidation (snapshot restore).
11. **[next]** Export memory as .md/printable.
12. **[next]** Pin "core facts" that consolidation must never drop.
13. **[next]** Empty states with examples ("try: 'Prefers metric units'").
14. **[next]** Keyboard: Enter adds fact in the fact inputs.
15. **[next]** Duplicate detection hint on add.
16. **[next]** Character/token budget meter per memory type.
17. **[next]** "Ask memory" quick box: what does Thuon know about X?
18. **[next]** Link episode → conversation it came from.
19. **[next]** Sort facts alphabetically / recency toggle.
20. **[next]** aria-live confirmation when a fact is saved.

## RFPs (`rfps.html` + `rfp_detail.html`)

User job: track pursuits from intake to submission.
1. **[x]** Ingest & parse from URL/path + note; add form scroll-in.
2. **[x]** Detail page per RFP with approve/advance actions.
3. **[now]** Shared layer (⌘K jump list↔detail↔calendar).
4. **[next]** Search/filter by status, due-soon sorting.
5. **[next]** Deadline countdown badges ("due in 4d", red when overdue).
6. **[next]** Kanban-ish status columns option.
7. **[next]** One-click "add deadline to calendar" (sync endpoint exists).
8. **[next]** Attach pursuit team/notes; activity timeline.
9. **[next]** Win/loss outcome capture feeding learned gates.
10. **[next]** Parse-failure panel with retry + raw-source view.
11. **[next]** Export pursuit pack (.zip/.md).
12. **[next]** Duplicate detection on ingest (same URL twice).
13. **[next]** Checklist of submission requirements with checkboxes.
14. **[next]** Progress bar: parsed → qualified → drafting → submitted.
15. **[next]** "Draft response" deep-link to the right capability.
16. **[next]** Empty state explaining ingest options (URL/file/note).
17. **[next]** Recent-first ordering with relative times.
18. **[next]** Bulk archive dead pursuits.
19. **[next]** Print-friendly pursuit summary.
20. **[next]** Keyboard: Enter in URL field starts ingest.

## Content hub + studios (`content_*.html`)

User job: plan and produce blog/social/website content.
1. **[x]** Hub cards with hover lift; recent posts list with Pipeline links.
2. **[x]** Blog: research/outline/write/SEO flow with generate button.
3. **[x]** Social: idea → LinkedIn/Twitter drafts.
4. **[x]** Website: audit/gaps/rewrite/push flow.
5. **[now]** Hub: quick-create row (New blog post / New social / Refresh site).
6. **[now]** Hub: recent-posts filter + count; no-match state.
7. **[now]** Shared layer everywhere (`?`, ⌘K, scale).
8. **[next]** Hub shows recent social/website runs too, not only blog.
9. **[next]** Draft autosave with "saved just now" line.
10. **[next]** Copy-post / download-.md per draft.
11. **[next]** Tone/brand picker wired to company KB status dot.
12. **[next]** Word-count + reading-time on blog drafts.
13. **[next]** Publish checklist (title/meta/CTA) with live ticks.
14. **[next]** Regenerate-section buttons (intro/body/conclusion).
15. **[next]** History of generations per post (undo last rewrite).
16. **[next]** Ideas inbox → promote to draft (ideas API exists).
17. **[next]** Social: character counts + preview card per platform.
18. **[next]** Social: schedule-time hint per platform.
19. **[next]** Website: diff preview before push.
20. **[next]** Keyboard: ⌘S saves draft (preventDefault).

## Company settings + wizard + KB contribute

User job: teach Thuon about the company, correctly.
1. **[x]** Wizard interview with per-file guidance, examples, status dots.
2. **[x]** Website import with fetch fallbacks; answers persist (localStorage).
3. **[x]** Clickable-to-edit answers; per-file save to KB.
4. **[x]** KB contribute form (propose facts/snippets).
5. **[now]** Shared layer: ⌘K to KB from anywhere, `?` shortcuts, scale for long forms.
6. **[next]** Progress ring: "7 of 9 files complete" with next-file shortcut.
7. **[next]** Per-file "why we ask" hint + example answer inline (guidance exists; surface first).
8. **[next]** Import-URL prefill from wizard with fetch-status per source tried.
9. **[next]** "Skip for now" per section with explicit incomplete badge (not silent gaps).
10. **[next]** Review screen diffs vs current KB before generating/saving.
11. **[next]** Undo last save per file (previous value restore).
12. **[next]** Attach example docs (upload) alongside typed answers.
13. **[next]** Chat-interview resume: "continue where you left off" banner.
14. **[next]** Tone picker previews a sample paragraph in the chosen voice.
15. **[next]** Export KB bundle (.zip) for backup/migration.
16. **[next]** Freshness stamps: "updated 12d ago" per file, stale-file nudge.
17. **[next]** Keyboard: Ctrl+S saves section without leaving the page.
18. **[next]** Validation: empty required sections listed before generate.
19. **[next]** Contribute form: success state with "what happens next" + queue position.
20. **[next]** KB usage line: which capabilities consumed which files recently.

## Settings (`settings.html`)

User job: configure model, see cost, get access, give feedback.
1. **[x]** Active-model switcher with status line; applies immediately.
2. **[x]** Usage + billing cards and per-model Ollama token table.
3. **[x]** Mobile app download section; user guide; feedback form.
4. **[x]** Account & sign-in status; sign-out when auth is on.
5. **[now]** Section anchor chips (Model / Usage / Mobile / Guide / Feedback / Account) with scroll-margin.
6. **[now]** Shared ⌘K/`?`/scale reach Settings deep sections (`/settings#usage` from Health).
7. **[next]** Usage range toggle (7d/30d/all) and CSV export.
8. **[next]** "This model is cloud — bills apply" cost warning inline before switching.
9. **[next]** Copy-feedback-prompt: prefilled bug template (steps/expected/actual).
10. **[next]** Feedback success state with reference id.
11. **[next]** Guide table-of-contents with scroll-spy highlight.
12. **[next]** Mobile section: detect phone UA → big tap target + add-to-homescreen steps.
13. **[next]** Language picker also covers deeper pages (currently chrome-only note).
14. **[next]** Theme override (system/light/dark) persisted per device.
15. **[next]** Interface-scale control duplicated here for discoverability.
16. **[next]** Danger zone: clear local drafts/history with confirm + consequence text.
17. **[next]** Session info card (device, landed-from, version).
18. **[next]** "Test current model" ping button with latency readout.
19. **[next]** Keyboard: ⌘Enter submits feedback.
20. **[next]** Unsaved-feedback guard on navigate-away.

## System health (`health.html`)

User job: answer "is Thuon OK, and what's broken?" in five seconds.
1. **[x]** Status cards: overall, Ollama, model, PostgreSQL, Weaviate, capability count.
2. **[x]** JSON twin at `GET /health` for scripts; status dots.
3. **[now]** Refresh now button.
4. **[now]** Auto-refresh every 15s (persisted toggle).
5. **[now]** "Checked HH:MM:SS" timestamp, aria-live.
6. **[now]** Copy JSON button (fetches live `/health`, copies pretty JSON).
7. **[now]** Open raw `/health` JSON in a new tab.
8. **[now]** Deep links: Usage (`#usage`) and Switch model (`#model`).
9. **[now]** Dot semantics exposed to assistive tech (`role=img`).
10. **[next]** Overall rollup banner: "All core services OK" / "2 optional services down".
11. **[next]** "What this affects" hint per card (capabilities that need Postgres/Weaviate).
12. **[next]** Last-failure time when a service is down.
13. **[next]** Uptime/last-restart line.
14. **[next]** Copy support bundle (health + version + model) in one click.
15. **[next]** Link each failing service to its likely fix doc section.
16. **[next]** Sparklines for ollama latency if history is recorded.
17. **[next]** Cloud/local badge and period usage on the model card.
18. **[next]** "Notify me when Ollama recovers" (bell subscription).
19. **[next]** Print-friendly status page.
20. **[next]** Keyboard: `r` refreshes when page focused.

## Login (`login.html`)

User job: get in securely without friction or typos.
1. **[x]** Token form, autofocus, required field, error display.
2. **[now]** Show-token checkbox (visibility toggle, refocuses field).
3. **[now]** Caps Lock warning via `getModifierState`.
4. **[now]** `autocomplete="current-password"`, proper `<label>`, error `role=alert`.
5. **[now]** `:focus-visible` ring on input/button.
6. **[next]** SSO/OIDC button when configured (instance-dependent).
7. **[next]** "Show token" also via holding Space on a press-and-hold button.
8. **[next]** Paste-from-clipboard hint when clipboard holds a token-shaped string.
9. **[next]** Failed-attempt backoff message with countdown (server-side).
10. **[next]** Remember-device option (long-lived cookie) where policy allows.
11. **[next]** Help link: "where is my token?" → settings docs.
12. **[next]** Reduced-motion-safe entrance; no layout shift on error.
13. **[next]** Large tap targets (44px) for touch sign-in.
14. **[next]** `aria-describedby` wired error text to the input.
15. **[next]** After unlock, return-to deep link preserved (`next=` param).
16. **[next]** Session-expiry warning page variant ("signed out — your draft is kept").
17. **[next]** Passkey button when WebAuthn is configured.
18. **[next]** Locale-aware copy from the same i18n table as Settings.
19. **[next]** Dark/light follows `prefers-color-scheme` (currently forced dark).
20. **[next]** Security note line: token never leaves this device except as the auth header.