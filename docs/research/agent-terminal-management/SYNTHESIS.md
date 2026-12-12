# SYNTHESIS — Managing coding/agent terminals from Thuon (multi-harness operators)

Researched 2026-12-12. Audit trail: [`README.md`](README.md). Claims: `docs/research/findings.yaml` (F-AGENTTERM-01…20). Sources are linked inline by id; the archive under `sources/` is authoritative.

## Executive synthesis

**Established.** The field has converged on a two-layer architecture, exemplified by T3 Code: (1) **structured provider adapters** drive agents without scraping TUIs — Claude via the Agent SDK over pipe-stdio, Codex via one shared app-server JSON-RPC process multiplexing threads, OpenCode via its HTTP session/event API — feeding an event-sourced orchestration core where threads survive provider-process death and lost effects are retired, not replayed ([raw-githubusercontent-com-pingdotgg-t3code-main-readme-md](https://raw.githubusercontent.com/pingdotgg/t3code/main/README.md), [raw-githubusercontent-com-pingdotgg-t3code-main-apps-server-src-orchestration-v2-adapters-claudeadapterv2-ts](https://raw.githubusercontent.com/pingdotgg/t3code/main/apps/server/src/orchestration-v2/Adapters/ClaudeAdapterV2.ts), [raw-githubusercontent-com-pingdotgg-t3code-main-apps-server-src-orchestration-v2-adapters-codexadapterv2-ts](https://raw.githubusercontent.com/pingdotgg/t3code/main/apps/server/src/orchestration-v2/Adapters/CodexAdapterV2.ts)) — F-AGENTTERM-01, F-AGENTTERM-02. (2) **User terminals are separate server-owned PTYs** (T3: node-pty, scrollback persisted 5,000 lines/8 MiB, shared sizing across viewers) that explicitly do *not* survive server shutdown — reopening is a new shell with scrollback replay (F-AGENTTERM-03, F-AGENTTERM-04). Around T3, the landscape converged on **worktree-per-session** as the isolation unit ([raw-githubusercontent-com-bloopai-vibe-kanban-main-readme-md](https://raw.githubusercontent.com/BloopAI/vibe-kanban/main/README.md), [conductor-build-multiple-claude-code-sessions](https://conductor.build/docs/guides/parallel-agents/run-multiple-claude-code-sessions)) — F-AGENTTERM-12.

**Contested.** Adoption numbers are not trustworthy evidence: Orca's ~176k stars dwarf every peer (~29k next) with no commensurate corroboration (F-AGENTTERM-14, unresolved); Conductor pricing reporting conflicts post-acquisition; OpenCode's rich API is self-labelled experimental with visible route churn (F-AGENTTERM-10).

**What it changes for Thuon:** build a session manager, not a terminal emulator — a registry of agent sessions (harness, cwd/worktree, session-id, spawn command) over a tmux substrate, with structured adapters (Claude hooks/stream-json first, OpenCode second, Codex app-server third), xterm.js rendering, and harness-level resume as the persistence story. Details and invariants below.

## Problem framing

Chosen framing (from the README's three): a **PTY-owning terminal manager with API-first adapters layered on top**. Rejected: pure API-first orchestration (coverage patchy — Aider/Goose have no complete control APIs, F-AGENTTERM-11) and pure tmux-wrapper (transport without management semantics). Hidden assumptions surfaced: single local user, macOS-first, external CLI harnesses Thuon does not own, Python/Flask stack constraint. The decision this informs: build an `agent_terminal` subsystem, on tmux first, with the adapter contract in §8.

## Historical context and evolution

| Date | Development | Why it mattered |
|---|---|---|
| 1970s–80s | VT100/ECMA-48 terminal semantics; GNU screen (1987) | The escape-code contract every substrate still emulates ([man7-org-screen-1](https://www.man7.org/linux/man-pages/man1/screen.1.html)) |
| 2007 | tmux server/client split with sessions surviving disconnect | The detach/reattach primitive modern managers still build on ([man7-org-tmux-1](https://www.man7.org/linux/man-pages/man1/tmux.1.html)) |
| 2018 | Windows ConPTY ships; node-pty wraps it | Owned-PTY model reaches Windows; lifetime tied to creator process ([devblogs-microsoft-com-conpty](https://devblogs.microsoft.com/commandline/windows-command-line-introducing-the-windows-pseudo-console-conpty/)) |
| 2020–23 | tmux-resurrect/continuum: serialize layout+cwd+commands, restore on start | "Resurrection" enters the vocabulary — but recreates commands, not live state (F-AGENTTERM-18) |
| 2024–25 | Claude Code hooks/headless stream-json; Codex app-server; OpenCode server API | Structured lifecycle events (Stop, turn/completed, session.idle) make scraping optional |
| Feb 2026 | T3 Code created (pingdotgg, MIT); tmux-based Claude Squad/cmux-class tools spread | Event-sourced orchestration + server-owned PTYs becomes the reference design (F-AGENTTERM-01…04) |
| 2026 | Landscape shakeout: Crystal deprecated into Nimbalyst, AgentAPI archived, Vibe Kanban sunsetting notice | Tool churn is high; mechanisms, not brands, are the durable layer |

Forcing functions: agent CLIs grew TUIs that humans live in (scraping them is fragile), harnesses shipped event APIs under pressure from IDE integrations, and multi-agent parallel work made worktree-per-session the unit of isolation.

## Theoretical underpinnings

**Session state machine.** A managed agent session is a finite-state transducer:

```
SPAWNING → RUNNING ⇄ IDLE ⇄ WAITING_APPROVAL → RUNNING
RUNNING → INTERRUPTED → RUNNING (resume) | DEAD
any → KILLED
```

Invariants (the conformance targets a Thuon implementation must state):

1. **Event total order per session:** events `e_1…e_n` are append-only; projections (transcript, status) derive from the log. T3's commands→events→projections+outbox is exactly this ([raw-githubusercontent-com-pingdotgg-t3code-main-docs-internals-01-architecture-md](https://raw.githubusercontent.com/pingdotgg/t3code/main/docs/internals/01_architecture.md)) — F-AGENTTERM-02.
2. **Scrollback bound:** persisted output per terminal `B ≤ min(5000 lines, 8 MiB)` (T3's constants) with debounced flush `Δ=250ms`; worst-case write amplification for input at rate `r` bytes/s is `≤ r·Δ` bytes per flush batch deferred, and storage per session is O(B) regardless of runtime.
3. **Reconnect backoff bound:** attempt `n` waits `min(cap, base·2^n)·(1±jitter)`; with base=250ms, cap=8s: waits ≈ 0.25, 0.5, 1, 2, 4, 8, 8…s (cumulative ≈16s to steady-state retry) — the shape T3's client supervisor implements (F-AGENTTERM-04).
4. **Worktree disjointness:** for sessions i≠j, checkout trees `W_i ∩ W_j = ∅` for tracked files, while object store and `.git/config` are shared — isolation of edits, not of trust (F-AGENTTERM-15).
5. **No-replay invariant:** a mutation whose process died before ack is retired, never auto-replayed (T3); queued prompts pause across restart until explicit resume (F-AGENTTERM-04).

*Worked instance.* A 2-hour Claude session emitting 2,000 lines/min of tool output: unbounded capture = 240k lines ≈ 19 MB at 80 cols... with the 5,000-line/8 MiB bound, persisted scrollback stays ≤8 MiB while the *event log* (structured turns) grows linearly in turns, not output volume — the separation T3 exploits and Thuon should copy.

Not formalisable here: "approval quality" and diff-review ergonomics — recorded qualitative.

## SOTA synthesis

Frontier (T3-class) vs common practice vs claims:

| Dimension | Frontier (measured in sources) | Common practice | Vendor claim only |
|---|---|---|---|
| Agent control | SDK/app-server adapters, event-sourced threads (F-AGENTTERM-02) | tmux pane per agent + screen scraping (Claude Squad, ccmanager) | "Orchestration" without named mechanisms |
| Completion signal | hooks/events: Stop, turn/completed, session.idle (F-AGENTTERM-08/09/10) | pane-content polling / busy-state heuristics | "real-time awareness" |
| Persistence | event log + projections; PTY scrollback bounded 5k lines/8MiB (F-AGENTTERM-03) | tmux detach; resurrect recreates commands (F-AGENTTERM-18) | "sessions never die" |
| Isolation | worktree per session + harness permissions (F-AGENTTERM-12/15/16) | worktree per session | "sandboxed agents" (see F-AGENTTERM-16: Claude's own docs deny the boundary claim) |
| Substrate | server-owned PTY (node-pty) or tmux control mode (F-AGENTTERM-03/05) | tmux/screen subprocess | — |
| Resume | harness resume verbs (Claude --resume, Codex thread/resume, Goose -r) + scrollback replay (F-AGENTTERM-04/08/09/11) | restart session fresh | — |

Pattern across sources: **events beat scraping where they exist; scraping is the fallback; the manager owns the registry because no substrate persists live processes** (F-AGENTTERM-06, F-AGENTTERM-18).

## Contested and open questions

- **Orca's adoption signal** (F-AGENTTERM-14): 176k stars with thin corroboration. Settled by: independent usage measurement or GitHub traffic data — neither public. Treat as marketing-grade evidence until then.
- **OpenCode resume semantics:** docs expose fork/import/export but no resume verb; persistence across `opencode serve` restart unverified (Q4/Q5 note). Settled by: live spike against a pinned version.
- **Substrate choice tmux vs zellij for Thuon:** tmux control-mode decoding (octal `%output`, one pipe/pane) vs zellij rendered-viewport subscribe (no raw bytes) — no source measures implementation friction in Python; settled by a throwaway spike measuring both against Claude Code TUI.
- **Web-shell risk appetite:** OWASP CSRF controls are table stakes (F-AGENTTERM-17); whether terminal *output* (untrusted, potentially prompt-injecting) may be fed back into Thuon's own chat tool-calling is a design decision this research flags but does not settle — default: never auto-feed terminal output into Thuon LLM context without user action.

## Implications for design

Every item names its claim ids.

1. **Build `agent_terminal` as a session manager, not a shell page** (F-AGENTTERM-01/02/19/20): a registry (SQLite, beside `chat_store.db`) of sessions — harness kind, cwd/worktree, harness session-id, spawn command, state machine state (§Theoretical), created/updated — reusing Thuon's persistence patterns.
2. **Substrate: tmux first** via Python subprocess CLI (no Node sidecar in a Flask stack): `new-session -d`, `send-keys -l`, `capture-pane -p -e -S/-E` for snapshots, `pipe-pane` or control-mode for streaming, `refresh-client -C` sizing (F-AGENTTERM-05). Zellij (`subscribe --format json`, `set-resurrect-command`) is the documented upgrade path if resurrection matters more than raw bytes (F-AGENTTERM-06).
3. **Adapter contract** (F-AGENTTERM-08/09/10/11): `spawn(cwd, command, env) → handle; prompt(handle, text); observe(handle) → events; interrupt(handle); resume(handle); kill(handle); resize(handle, cols, rows)`. Two backends: `TerminalAdapter` (tmux, universal) and per-harness `HarnessAdapter`s. Build order: Claude hooks (`Stop`/`PermissionRequest` HTTP hooks into Thuon — structured completion/approval without scraping) → OpenCode HTTP (version-pinned) → Codex app-server over stdio (never ws) → Aider/Goose terminal-only.
4. **Persistence = event log + bounded scrollback** (F-AGENTTERM-02/03/04): append-only per-session events (spawn, prompt, tool events where structured, completion, approval), scrollback capped at T3's bound (5,000 lines/8 MiB, debounced writes), queued prompts pause across restart and require explicit Resume; reconnect with jittered backoff, never auto-replay mutations.
5. **Worktree-per-session for code agents; never call it a sandbox** (F-AGENTTERM-12/15): `git worktree add` per session in a Thuon-owned directory, `.env` excluded by default, branch per session; confinement claims only from harness permissions/sandbox layers (F-AGENTTERM-16).
6. **Security posture** (F-AGENTTERM-17/20): terminal endpoints inherit Thuon's same-origin/Host guards and **require token auth before any non-loopback bind**; scrub harness credentials from session env by default; terminal output is untrusted data — rendered by xterm.js as data, never auto-injected into Thuon chat context.
7. **UX** (F-AGENTTERM-03): xterm.js front-end over WebSocket/SSE; multiple viewers share one PTY sized to the smallest (or fixed-size with scrollback replay); session list mirrors the chat rail (status dots: running/idle/waiting/dead), deep-linkable like conversations.

## Gaps and next research

- **Live spikes (re-review triggers):** (a) tmux control-mode vs capture-pane polling against Claude Code's TUI — measure output fidelity/latency; (b) OpenCode resume-after-restart behaviour on a pinned version; (c) Codex app-server stdio handshake from Python. Any could change the substrate/adapter order in §8.
- **Not researched:** Windows beyond ConPTY docs; Goose server mode; zellij exact resize actions (not fetched verbatim); xterm.js fit-addon behaviour; cost accounting beyond Claude `/usage` estimates.
- **Monitoring triggers:** OpenCode API stabilisation out of "Experimental" (promotes it to adapter #1); pi.dev/ACP adoption by a second major harness (would justify an ACP adapter); T3 upstream changes to scrollback/process-death semantics.
- **Re-review condition:** before implementing `agent_terminal`, re-run the spike outcomes above; this synthesis is docs-only and dated 2026-12-12.

*Claims ledger:* F-AGENTTERM-01…20 in `docs/research/findings.yaml` (19 supported incl. 2 measured, 1 unresolved). Full audit trail in [`README.md`](README.md).
