# Research note: managing coding/agent terminals from Thuon (multi-harness operators)

Date opened: 2026-12-12
Slug: `agent-terminal-management`
Question owner interest: Thuon should be able to manage the user's coding/agent terminals — spawn, watch, drive, interrupt and resume third-party agent CLIs (Claude Code, Codex, OpenCode, Aider, …) from the Thuon web UI — learning from pingdotgg/T3 and comparable multi-harness operators.

## Market definition

**Question (one sentence):** How do T3 and other multi-harness operators let a user manage many coding-agent sessions/terminals from one interface, and which of their mechanisms should Thuon adopt to manage agent terminals itself?

**Hidden assumptions made explicit:**

- "Manage terminals" could mean (a) operating raw shells, (b) operating agent CLIs as subprocesses in PTYs, or (c) controlling agents through their SDK/API surfaces. The buyer here is a single local user (Thuon is local-first, single-user by design), on macOS primarily, Linux secondarily — not an enterprise fleet.
- The agents are *external* harnesses Thuon does not own (Claude Code, Codex, OpenCode, …); Thuon's own model calls via Ollama are a separate axis.
- "Adopt" means mechanisms Thuon can implement in its Python/Flask stack behind its existing auth/same-origin guards — not a rewrite to another stack.

**Framings considered:**

1. **Terminal-first operator (chosen).** A PTY-owning session manager: Thuon spawns agent CLIs in real terminals (tmux/PTY), captures pane output, injects prompts, and presents sessions in its UI; structured harness APIs (OpenCode server, Claude Code hooks) are adapters layered on top where they exist. Chosen because it covers *every* agent CLI uniformly (the user's actual install base), matches T3's apparent model, and degrades gracefully to "watch a shell".
2. **API-first orchestrator (rejected as the core, kept as adapters).** Control agents only through SDKs/headless APIs (no terminal). Rejected as the core because coverage is patchy (each harness differs; some have no stable API), UX parity with running the CLI by hand is lost (interactive prompts, TUIs), and it cannot manage a plain shell. Kept where available (OpenCode server) as richer adapters.
3. **tmux-as-a-service wrapper (rejected as framing, kept as substrate).** Expose tmux sessions over the web with no agent awareness. Rejected as the *framing* because it solves transport, not management (no prompt injection semantics, no completion detection, no per-agent state); tmux remains a candidate substrate under framing 1 (Q4).

**Chosen framing:** (1) with (2) as adapters and (3) as substrate candidates. Decision this research informs: whether Thuon builds an `agent_terminal` subsystem (capability + UI), on which substrate (tmux vs PTY library vs both), and with which harness adapters first.

## Sub-questions

Each is independently answerable; researchers are assigned disjoint sets.

| # | Sub-question | What it settles | Status |
|---|---|---|---|
| Q1 | What is pingdotgg/T3 — repository, maintenance state, licence, stack — and how does it technically manage terminals/agents (process model, PTY handling, session persistence, attach/detach)? | the reference implementation's architecture | open |
| Q2 | What is T3's user interaction model: parallel sessions, prompt driving, approvals/permissions, diffs/review, resume after restart? | the UX to replicate or beat | open |
| Q3 | Who are the other multi-harness operators (e.g. Conductor, Vibe Kanban, cmux, Crystal, Superset, ccmanager, OpenCode-centric tools, Warp/Zed terminals)? Candidate set, maturity, differentiators. | the landscape | open |
| Q4 | Terminal substrate options researched from primary sources: tmux (control mode, pipe-pane, detach), screen/zellij, node-pty, ConPTY/Windows, xterm.js rendering — capabilities, limits, macOS/Linux fit. | what to build on | open |
| Q5 | Harness control surfaces: how do Claude Code (hooks, settings, headless/`-p`, Agent SDK), Codex, OpenCode (server API/SSE endpoints), Aider and Goose differ in spawn/prompt/observe/interrupt/resume semantics? | adapter design | open |
| Q6 | Isolation and safety: git-worktree-per-session patterns, sandboxing (seatbelt/bubblewrap/containers), approval models, secret/env isolation, and the risk profile of shell access from a web UI. | table stakes / guardrails | open |
| Q7 | State and observability: session/event storage schemas, output capture and search, completion detection, replay/resume after host restart, token/cost accounting per session. | what to store, how to resume | open |
| Q8 | Quantities: adoption (stars/contributors/release cadence), licence, pricing (where commercial), platform support — with units and dates. | scale and momentum | open |
| Q9 | Thuon fit: what Thuon already has that this builds on (sysadmin SSH wrappers + validators, scheduler, MCP server, run persistence, chat tool-calling) and what is missing. Measured from this repo, not researched. | the adoption seam | open (coordinator) |
| Q10 | Contested questions: terminal-scraping vs API-first control; who owns the terminal (browser xterm vs server PTY); security posture of browser-driven shells. Both sides with evidence. | what not to copy blindly | open |

## Method

**Source classes (per DEEP-RESEARCH.md §3):** at minimum one `repo`/`oss` primary source per candidate (GitHub repo + docs), one independent `press`/`review` where available, vendor docs for harness surfaces (`vendor`), and standards/runtime docs for substrates (tmux manpages/wiki = `oss`). Vendor claims are reported, never ranking evidence alone. At least one source independent of any single vendor per sub-question.

**Planned queries (recorded before searching; engine: RustXNG lane 1, GitHub raw fetch for archives):**

- Q1/Q2: `pingdotgg T3 code agent terminal` · `github pingdotgg/T3` · site docs if any
- Q3: `multi-agent coding terminal manager parallel Claude Code sessions` · `Conductor Vibe Kanban cmux Crystal Superset compare` · `manage multiple Claude Code sessions GUI`
- Q4: `tmux control mode pipe-pane capture output programmatically` · `node-pty architecture` · `xterm.js WebSocket terminal backend`
- Q5: `OpenCode server API SSE endpoints` · `Claude Code hooks settings headless` · `Agent Client Protocol ACP harness`
- Q6: `git worktree per agent session isolation` · `agent sandbox seatbelt bubblewrap coding agent safety`
- Q7: `tmux resurrect session persistence` · `terminal output capture search session replay`
- Q8: GitHub API repo metadata for each candidate (stars, licence, pushed_at) — measured, dated 2026-12-12
- Q10: `terminal scraping vs API control coding agents` · `browser exposed shell security terminal web UI risk`

**Inclusion:** serves a single user driving multiple agent CLIs from one interface; public evidence exists; still maintained (commit/release within ~12 months) or historically significant with a stated reason.
**Exclusion:** single-agent IDEs with no multi-session management; defunct projects with no code available; vendor comparison pages as sole evidence for a claim.

**Prior corpus:** no existing topic covers terminal management (`docs/research/findings.yaml` searched for T3/multi-harness — none). Thuon-side facts (Q9) are measured from this repo.

## Sources

48 sources archived under `sources/` (raw bytes + markdown conversion + located extracts + `sources.yaml` registry + `MANIFEST.sha256`), captured 2026-12-12. Kinds: `repo` (GitHub READMEs/source), `oss` (manpages/project docs), `vendor` (first-party product docs; `publisher_sells: true` where the publisher sells into the topic).

| id | kind | credibility | URL | archive (extract) |
|---|---|---|---|---|
| `man7-org-tmux-1` | oss | High | https://www.man7.org/linux/man-pages/man1/tmux.1.html | `sources/01-tmux-manpage.html` |
| `man7-org-screen-1` | oss | High | https://www.man7.org/linux/man-pages/man1/screen.1.html | `sources/02-screen-manpage.html` |
| `zellij-dev-session-resurrection` | oss | High | https://zellij.dev/documentation/session-resurrection.html | `sources/03-zellij-session-resurrection.html` |
| `zellij-dev-programmatic-control` | oss | High | https://zellij.dev/documentation/programmatic-control.html | `sources/04-zellij-programmatic-control.html` |
| `raw-githubusercontent-com-microsoft-node-pty-main-readme-md` | oss | High | https://raw.githubusercontent.com/microsoft/node-pty/main/README.md | `sources/05-node-pty-readme.md` |
| `devblogs-microsoft-com-conpty` | vendor | Medium | https://devblogs.microsoft.com/commandline/windows-command-line-introducing-the-windows-pseudo-console-conpty/ | `sources/06-conpty-devblog.html` |
| `xtermjs-org-terminal-api` | oss | High | https://xtermjs.org/docs/api/terminal/classes/terminal/ | `sources/07-xterm-terminal-api.html` |
| `code-claude-com-headless` | vendor | High | https://code.claude.com/docs/en/headless | `sources/08-claude-code-headless.html` |
| `code-claude-com-hooks` | vendor | High | https://code.claude.com/docs/en/hooks | `sources/09-claude-code-hooks.html` |
| `developers-openai-com-codex-app-server` | vendor | High | https://developers.openai.com/codex/app-server | `sources/10-codex-app-server.html` |
| `developers-openai-com-codex-non-interactive` | vendor | High | https://developers.openai.com/codex/non-interactive-mode | `sources/11-codex-non-interactive.html` |
| `opencode-ai-docs-build-api` | vendor | Medium | https://opencode.ai/docs/build/api | `sources/12-opencode-api.html` |
| `aider-chat-scripting` | oss | High | https://aider.chat/docs/scripting.html | `sources/13-aider-scripting.html` |
| `raw-githubusercontent-com-aaif-goose-main-running-tasks-md` | oss | High | https://raw.githubusercontent.com/aaif-goose/goose/main/documentation/docs/guides/running-tasks.md | `sources/14-goose-running-tasks.md` |
| `raw-githubusercontent-com-pingdotgg-t3code-main-readme-md` | repo | Medium | https://raw.githubusercontent.com/pingdotgg/t3code/main/README.md | `sources/15-t3code-readme.md` |
| `raw-githubusercontent-com-pingdotgg-t3code-main-docs-internals-01-architecture-md` | repo | Medium | https://raw.githubusercontent.com/pingdotgg/t3code/main/docs/internals/01_architecture.md | `sources/16-t3code-architecture-doc.md` |
| `raw-githubusercontent-com-pingdotgg-t3code-main-docs-internals-03-providers-md` | repo | Medium | https://raw.githubusercontent.com/pingdotgg/t3code/main/docs/internals/03_providers.md | `sources/17-t3code-providers-doc.md` |
| `raw-githubusercontent-com-pingdotgg-t3code-main-docs-internals-09-connection-runtime-md` | repo | Medium | https://raw.githubusercontent.com/pingdotgg/t3code/main/docs/internals/09_connection-runtime.md | `sources/18-t3code-connection-runtime-doc.md` |
| `raw-githubusercontent-com-pingdotgg-t3code-main-apps-server-src-terminal-manager-ts` | repo | Medium | https://raw.githubusercontent.com/pingdotgg/t3code/main/apps/server/src/terminal/Manager.ts | `sources/19-t3code-terminal-manager-ts.ts` |
| `raw-githubusercontent-com-pingdotgg-t3code-main-apps-server-src-orchestration-v2-adapters-claudeadapterv2-ts` | repo | Medium | https://raw.githubusercontent.com/pingdotgg/t3code/main/apps/server/src/orchestration-v2/Adapters/ClaudeAdapterV2.ts | `sources/20-t3code-claude-adapter-ts.ts` |
| `raw-githubusercontent-com-pingdotgg-t3code-main-apps-server-src-orchestration-v2-adapters-codexadapterv2-ts` | repo | Medium | https://raw.githubusercontent.com/pingdotgg/t3code/main/apps/server/src/orchestration-v2/Adapters/CodexAdapterV2.ts | `sources/21-t3code-codex-adapter-ts.ts` |
| `raw-githubusercontent-com-pingdotgg-t3code-main-docs-user-terminal-md` | repo | Medium | https://raw.githubusercontent.com/pingdotgg/t3code/main/docs/user/terminal.md | `sources/22-t3code-user-terminal-doc.md` |
| `raw-githubusercontent-com-bloopai-vibe-kanban-main-readme-md` | repo | Medium | https://raw.githubusercontent.com/BloopAI/vibe-kanban/main/README.md | `sources/23-vibe-kanban-readme.md` |
| `raw-githubusercontent-com-paradevai-paradev-main-readme-md` | repo | Medium | https://raw.githubusercontent.com/ParadevAI/Paradev/main/README.md | `sources/24-paradev-readme.md` |
| `raw-githubusercontent-com-stablyai-orca-main-readme-md` | repo | Medium | https://raw.githubusercontent.com/stablyai/orca/main/README.md | `sources/25-orca-readme.md` |
| `raw-githubusercontent-com-generalaction-emdash-main-readme-md` | repo | Medium | https://raw.githubusercontent.com/generalaction/emdash/main/README.md | `sources/26-emdash-readme.md` |
| `raw-githubusercontent-com-nimbalyst-nimbalyst-main-readme-md` | repo | Medium | https://raw.githubusercontent.com/Nimbalyst/nimbalyst/main/README.md | `sources/27-nimbalyst-readme.md` |
| `raw-githubusercontent-com-kbwo-ccmanager-main-readme-md` | repo | Medium | https://raw.githubusercontent.com/kbwo/ccmanager/main/README.md | `sources/28-ccmanager-readme.md` |
| `raw-githubusercontent-com-smtg-ai-claude-squad-main-readme-md` | repo | Medium | https://raw.githubusercontent.com/smtg-ai/claude-squad/main/README.md | `sources/29-claude-squad-readme.md` |
| `raw-githubusercontent-com-manaflow-ai-cmux-main-readme-md` | repo | Medium | https://raw.githubusercontent.com/manaflow-ai/cmux/main/README.md | `sources/30-cmux-readme.md` |
| `raw-githubusercontent-com-traycerai-traycer-main-readme-md` | repo | Medium | https://raw.githubusercontent.com/traycerai/traycer/main/README.md | `sources/31-traycer-readme.md` |
| `raw-githubusercontent-com-coder-agentapi-main-readme-md` | repo | Medium | https://raw.githubusercontent.com/coder/agentapi/main/README.md | `sources/32-agentapi-readme.md` |
| `conductor-build-multiple-claude-code-sessions` | vendor | Medium | https://conductor.build/docs/guides/parallel-agents/run-multiple-claude-code-sessions | `sources/33-conductor-multiple-sessions.html` |
| `docs-warp-dev-multiple-agents` | vendor | Medium | https://docs.warp.dev/guides/agent-workflows/running-multiple-agents-at-once-with-warp | `sources/34-warp-multiple-agents.html` |
| `raw-githubusercontent-com-tmux-python-tmuxp-master-readme-md` | repo | Medium | https://raw.githubusercontent.com/tmux-python/tmuxp/master/README.md | `sources/35-tmuxp-readme.md` |
| `raw-githubusercontent-com-git-git-master-documentation-git-worktree-adoc` | oss | High | https://raw.githubusercontent.com/git/git/master/Documentation/git-worktree.adoc | `sources/36-git-worktree-doc.adoc` |
| `code-claude-com-worktrees-md` | vendor | High | https://code.claude.com/docs/en/worktrees.md | `sources/37-claude-worktrees-doc.md` |
| `code-claude-com-sandboxing-md` | vendor | High | https://code.claude.com/docs/en/sandboxing.md | `sources/38-claude-sandboxing-doc.md` |
| `code-claude-com-sandbox-reference-md` | vendor | High | https://code.claude.com/docs/en/sandbox-reference.md | `sources/39-claude-sandbox-reference.md` |
| `code-claude-com-sessions-md` | vendor | High | https://code.claude.com/docs/en/sessions.md | `sources/40-claude-sessions-doc.md` |
| `code-claude-com-costs-md` | vendor | High | https://code.claude.com/docs/en/costs.md | `sources/41-claude-costs-doc.md` |
| `developers-openai-com-codex-sandboxing` | vendor | High | https://developers.openai.com/codex/sandboxing | `sources/42-codex-sandboxing-doc.html` |
| `man-archlinux-org-bwrap-1` | oss | High | https://man.archlinux.org/man/extra/bubblewrap/bwrap.1.en | `sources/43-bwrap-manpage.html` |
| `raw-githubusercontent-com-tmux-plugins-tmux-resurrect-master-readme-md` | oss | High | https://raw.githubusercontent.com/tmux-plugins/tmux-resurrect/master/README.md | `sources/44-tmux-resurrect-readme.md` |
| `raw-githubusercontent-com-tmux-plugins-tmux-continuum-master-readme-md` | oss | High | https://raw.githubusercontent.com/tmux-plugins/tmux-continuum/master/README.md | `sources/45-tmux-continuum-readme.md` |
| `raw-githubusercontent-com-owasp-cheatsheetseries-master-csrf-md` | oss | High | https://raw.githubusercontent.com/OWASP/CheatSheetSeries/master/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.md | `sources/46-owasp-csrf-cheat-sheet.md` |
| `raw-githubusercontent-com-owasp-cheatsheetseries-master-llm-prompt-injection-md` | oss | High | https://raw.githubusercontent.com/OWASP/CheatSheetSeries/master/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.md | `sources/47-owasp-llm-prompt-injection.md` |
| `raw-githubusercontent-com-anthropics-sandbox-runtime-main-readme-md` | repo | Medium | https://raw.githubusercontent.com/anthropics/sandbox-runtime/main/README.md | `sources/48-anthropic-sandbox-runtime-readme.md` |

## Decisions

| Decision | Evidence | Reversal trigger |
|---|---|---|
| Adopt T3's split: provider adapters (structured, event-sourced) + separate user PTYs, not TUI scraping for agents | F-AGENTTERM-02/03: T3 drives Claude via Agent SDK pipe-stdio and Codex via shared app-server; node-pty only for user terminals | A harness fleet member with no structured surface (Aider-class) becomes the primary target — then substrate scraping is the only path, already covered by the terminal adapter |
| Substrate: tmux first (Python subprocess CLI, no Node sidecar), zellij as later option | F-AGENTTERM-05 (richest programmatic surface, daemon persistence) vs F-AGENTTERM-06 (zellij resurrection but rendered-viewport subscribe + per-action subprocess cost); node-pty needs Node (F-AGENTTERM-07) | Thuon gains a Node sidecar, or tmux control-mode complexity proves worse than zellij JSON actions in a spike |
| Manager owns resume: registry of (harness, cwd, session-id, spawn command) + harness resume verbs; resurrect only as fallback | F-AGENTTERM-04/18: no substrate restores live process state; only harness resume (Claude --resume, Codex thread/resume, Goose -r, zellij set-resurrect-command) continues a conversation | A substrate ships true process checkpointing (CRIU-class) that is practical on macOS |
| Worktree-per-session for code agents, never presented as sandboxing | F-AGENTTERM-15/16: worktrees share .git/config and object store; confinement is the harness permissions+sandbox layer | None — definitional |
| Terminal endpoints require token auth before any non-loopback exposure; keep same-origin/Host guards | F-AGENTTERM-17 + Thuon F-AGENTTERM-20 (guards exist) | — |

## Capability matrix (Q3/Q4/Q5 synthesis)

| Capability | T3 | Conductor | Vibe Kanban | Paradev | cmux | Claude Squad | ccmanager | OpenCode (server) | Warp/Zed terminals |
|---|---|---|---|---|---|---|---|---|---|
| Worktree per session | ✓ | ✓ | ✓ | ✓ | — | ✓ | ✓ | — | manual |
| Structured agent adapters (no scraping) | ✓ SDK/app-server | Claude-focused | multi-provider | multi | ACP chat tabs | tmux scrape | tmux-free TUI scrape | ✓ HTTP API | ACP (Zed) |
| Completion/idle events | ✓ events | ✓ | ✓ | ✓ | rings | tmux watch | busy/waiting detection | ✓ session.idle | — |
| Persistent background sessions | server-owned | ✓ | ✓ | ✓ | ✓ | tmux | TUI-owned | server | — |
| Resume after host restart | scrollback + thread state (PTYs die) | worktree persists | workspace persists | background sessions | pane state | tmux detach | session state | sessionID (unverified) | — |
| Approvals/permissions UI | per-thread modes | ✓ | ✓ | ✓ | — | — | — | permission.* events | — |
| Diff review with comments | ✓ | ✓ | ✓ | ✓ | — | — | — | — | Zed editor |
| Mobile client | ✓ | — | — | — | — | — | — | — | — |
| Licence | MIT | proprietary (Free/Pro) | Apache-2.0 (sunsetting per README) | MIT | — | AGPL-3.0 | MIT | MIT | proprietary |

## Grounding

- **Terminal standards:** ECMA-48/VT escape semantics are the substrate contract every PTY consumer emulates (screen manpage states VT100 + ISO 6429); tmux control mode and zellij subscribe are the two structured observation dialects found.
- **Web-shell security:** OWASP CSRF Prevention Cheat Sheet (synchronizer tokens, no GET mutations) — F-AGENTTERM-17. Thuon already implements same-origin/Origin checks and an opt-in token (measured, F-AGENTTERM-20); a terminal manager must not weaken either.
- **Sandboxing references:** Claude Code sandboxing docs (confinement ≠ permission; Bash-only coverage), Codex sandboxing (Seatbelt/bwrap + approvals), bubblewrap manpage. What they do not cover: the agent process itself outside its Bash tool, MCP servers, and hooks — full confinement needs process/container/VM isolation (Q6 note).

## Quantities

| Quantity | Unit | Source | Date |
|---|---|---|---|
| T3 Code stars / forks | count | GitHub API via researcher fetch (vendor-reported, contested by nature) | 2026-12-12 |
| T3 scrollback bound | lines / MiB | Manager.ts source | 2026-12-12 |
| T3 scrollback debounce | ms | Manager.ts source | 2026-12-12 |
| Zellij serialization interval (default) | seconds | zellij.dev docs | 2026-12-12 |
| Conductor Pro price | USD/month (reported) | secondary pricing coverage; vendor page contested post-Nov-2026 reports | 2026-12-12 |
| Other candidates' stars | count | GitHub API (Q3 packet) | 2026-12-12 |
| Research cost | tokens | unknown (not metered per-agent in this run) | 2026-12-12 |

Stars are claims, not measurements of adoption quality; Orca's ~176k is flagged anomalous (F-AGENTTERM-14, unresolved).

## Contradictions

- **Orca popularity:** ~176k stars vs every peer ≤~29k with no commensurate release/community evidence found — recorded unresolved (F-AGENTTERM-14); do not rank on it.
- **Conductor pricing:** vendor pricing page vs secondary reporting of post-acquisition (Meta) changes — pricing treated as reported/contested in Q3 note.
- **"Sandboxed" marketing vs docs:** harness marketing implies confinement; Claude's own docs state the Bash sandbox is a convenience boundary, not a security boundary (F-AGENTTERM-16).

## Gaps

- No researched operator combines: structured adapters per harness + user PTYs + manager-owned resume registry + local-first single-user deployment on Python — that composition is Thuon's opening (see SYNTHESIS implications).
- No standard protocol emerged for manager↔harness control (ACP is the nearest candidate; adoption evidence thin).

## Limitations

Docs-only research: no harness was spawned live in this run; OpenCode resume/persistence semantics and Goose server-mode surfaces were not fully verified (recorded in the Q4/Q5 note). Zellij exact resize action names and xterm.js fit-addon behaviour were not fetched verbatim.

## Rejected options

| Option | Reason |
|---|---|
| tmux wrapper as the whole product | Solves transport, not management: no prompt semantics, completion detection, or per-agent state (framing 3, rejected at Stage 1) |
| API-only orchestration (OpenCode-style for everything) | Coverage patchy per harness; loses interactive TUI parity; Aider/Goose have no complete APIs (F-AGENTTERM-10/11) |
| node-pty as Thuon's substrate | Requires a Node sidecar/native build in a Python stack; persists nothing (F-AGENTTERM-07) |
| GNU screen as substrate | No resurrect, thin remote-command surface, VT100 ceiling (Q4 note) |
| Ranking landscape by GitHub stars | Orca anomaly (F-AGENTTERM-14) and vendor-reported counts; stars used only as reported quantities |

## Negative results

- **GNU screen resurrection:** no built-in session serialization found in manpage/manual (detach + logging only).
- **Aider:** no documented JSON events, interrupt, or resume API on the scripting page (fetched in full).
- **Goose:** no interrupt/cancel API on the Running Tasks page (fetched raw, full).
- **OpenCode:** no explicit resume verb in the fetched route list; persistence across `opencode serve` restart not verified.
- **Apple primary doc** for `sandbox-exec` CLI: none found (deprecated per secondary sources; vendors use Seatbelt internally).
- **Codex JSONL rollout path:** confirmed only via secondary sources in Q6 packet.
- **No prior corpus:** no existing topic covered terminal management (findings.yaml searched before searching).

## PRISMA flow

- Identified: ~64 candidate URLs across the four packets (repo docs, manpages, vendor docs, listicles).
- Screened: all identified URLs.
- Excluded: ~16 (listicle-only tools with no primary repo — SwarmPane/Podium/Agentastic class; secondary-only pricing/blog claims not load-bearing; duplicates of archived docs).
- Included + archived: **48 sources** (this folder's `sources.yaml`), each with raw + markdown + located extract.
- Claims ledger: 20 claims (19 supported incl. 2 measured-from-repo, 1 unresolved [F-AGENTTERM-14]) — see `docs/research/findings.yaml`.

## Search lanes

Lane 1 (native web search + direct fetch) throughout, 2026-12-12. Four parallel researcher packets with disjoint questions; coordinator archived primary URLs fetched by the packets. Representative verbatim queries per packet:

- Q1/Q2 (T3): `pingdotgg T3 code agent terminal`, `github pingdotgg/t3code`, then direct raw fetches of README, `docs/internals/*`, `docs/user/*`, `apps/server/src/terminal/*`, orchestration adapters.
- Q3 (landscape): `multi-agent coding terminal manager parallel Claude Code sessions`, `Conductor Vibe Kanban cmux Crystal Superset compare`, `manage multiple Claude Code sessions GUI`; GitHub API metadata measured 2026-12-12.
- Q4/Q5: `tmux control mode pipe-pane capture-pane`, `zellij session resurrection set-resurrect-command`, `OpenCode server API SSE events`, `Claude Code hooks PermissionRequest headless stream-json`, `Codex app-server turn interrupt`.
- Q6/Q7: `git worktree per agent session isolation`, `Claude Code sandbox security boundary`, `tmux-resurrect restore pane contents`, `OWASP CSRF synchronizer token`, `prompt injection untrusted tool output`.

Hits were working from: vendor first-party docs (code.claude.com, developers.openai.com, opencode.ai, zellij.dev), manpages (man7.org, archlinux), GitHub repos/raw files. No lane-2 (Ollama web search) was needed; no paywalled load-bearing source was relied on.

## Citation discharge

### D1 — A terminal manager must not present worktree isolation as confinement
- **Requirement:** Isolation claims must match the mechanism's actual boundary (git-worktree docs: separate HEAD/index/checkout, shared object store and .git/config — `raw-githubusercontent-com-git-git-master-documentation-git-worktree-adoc`).
- **Conditions:** (1) sessions share one repository object store; (2) .git/config is shared; (3) checkout refusal is about branch state, not filesystem access.
- **Discharge:** (1) holds by design (linked worktrees share the object database). (2) holds (single config file, hooks in shared dirs can be planted). (3) holds ("branch already checked out" is a safety rail, not a sandbox).
- **Derivation:** worktree-per-session (F-AGENTTERM-15) gives collision-free parallel editing, never confinement; confinement must come from the harness sandbox/permission layer (F-AGENTTERM-16) or OS isolation.
- **Stop:** says nothing about harness sandbox internals — see `code-claude-com-sandboxing-md`.

### D2 — Browser-driven shell control requires CSRF tokens and no GET mutations
- **Requirement:** State-changing browser requests must carry synchronizer tokens; GET must not mutate (OWASP CSRF Prevention Cheat Sheet — `raw-githubusercontent-com-owasp-cheatsheetseries-master-csrf-md`).
- **Conditions:** (1) endpoint changes state (spawn/kill/write keys); (2) browser-initiated with ambient cookies; (3) cross-origin pages can trigger requests if tokens absent.
- **Discharge:** (1) all terminal manager endpoints mutate process state. (2) Thuon UI uses cookie session when token auth enabled (measured in web_app). (3) Thuon already enforces same-origin/Origin checks (measured, F-AGENTTERM-20); token auth is opt-in with a loopback default.
- **Derivation:** a Thuon terminal manager must sit behind the existing guards and require token auth before any non-loopback bind (F-AGENTTERM-17).
- **Stop:** covers CSRF only; DNS-rebinding/Host validation handled by Thuon's existing Host guard (measured), XSS via terminal output is a separate rendering-safety duty (xterm.js treats output as data — F-AGENTTERM-07 context).

## Depth review

Same-author review, 2026-12-12 (no separate reviewer subagent was commissioned; claims were entailment-checked against archived extracts by the coordinator instead — recorded honestly per protocol).

| Axis | Score | Sentence |
|---|---|---|
| Specificity | 2 | Load-bearing claims carry file-level locators, numbers (5,000 lines/8 MiB scrollback, 250 ms debounce, 60s zellij serialization, 15-min continuum) with dates; landscape pricing/stars remain reported-grade. |
| Independence | 2 | Primary repos/manpages/vendor docs plus OWASP standards; several landscape cells rest on vendor READMEs alone (flagged in Q3 note). |
| Corroboration | 2 | Core mechanism claims (T3 adapters, tmux surface, harness events) each rest on 2–3 archived sources; Orca adoption is single-source/anomalous (unresolved). |
| Contradiction | 2 | Three contradictions pursued and recorded (Orca stars, Conductor pricing, sandbox marketing vs docs); none silently averaged away. |
| Completeness | 2 | Matrix covers the multi-session job across 9 operators/substrates; Goose server mode and zellij resize actions not fetched verbatim (named gaps). |
| Actionability | 3 | SYNTHESIS names the build order, adapter contract, invariants with numbers, and the measurements that would change the substrate choice. |

1. **Weakest claim:** F-AGENTTERM-14-adjacent landscape maturity (Orca) and any star-based ordering — single-source, anomalous, unresolved by design.
2. **What would change the conclusion:** a live spike showing tmux control-mode friction (octal decoding, one-pipe limit) exceeding zellij's rendered-viewport limits in practice; or OpenCode dropping their experimental API churn.
3. **Not checked:** live spawning of any harness; Windows substrates beyond ConPTY docs; Goose server mode; zellij exact resize actions; xterm.js fit-addon behaviour.
4. **Fixed during review:** single-passage extracts regenerated to two located passages (8 sources); ledger claim arithmetic corrected; ANSI/whitespace-verbatim quoting verified by the repo validator + pfct gate.
