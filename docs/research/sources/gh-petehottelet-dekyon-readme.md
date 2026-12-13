# gh-petehottelet-dekyon-readme

- title: dekyon README (Claude Code/Codex session capture to Git notes)
- publisher: petehottelet
- url: https://github.com/petehottelet/dekyon
- raw_sha256: 8cfcb5be8fe3f18b863fbcc2fe64ab7870b12c76d0907978e0bb6a189ce81bb0

## Passage 1
- locator: "How it works (and why)"

> - **Detached worker.** Hook time budgets are bounded (and the exact limits have shifted across Claude Code releases); summarize-then-push can take tens of seconds. So the hook only spools the payload and spawns the worker fully detached, then exits in milliseconds. Your terminal never waits; the worker outlives the agent. - **Recursion guards.** `claude -p` fires hooks too, which would loop (session end → summarize → session end → ...). The worker sets `DEKYON_ACTIVE=1` (the hook bails if it's present) *and* passes `--settings '{"disableAllHooks": true}'` to the child claude. - **Trivial-session filter.** Tool results ride on user-role transcript entries; the parser counts only real typed pr

## Passage 2
- locator: "2. Claude Code - as a plugin (recommended)"

> The marketplace plugin's conservative default is capture-only. For the full memory loop (startup recall plus pre-compaction checkpoints), use the skill-only install together with the plain-hook installer below. Do not also install the marketplace plugin, or SessionEnd would be registered twice. (`hooks/hooks.context.json` in this repo documents that full-loop hook set; `install.py --with-context --with-precompact` wires the equivalent into your user settings.)

## Claim

dekyon captures ended Claude Code/Codex sessions into narrative Markdown notes committed to a private Git repo, with optional recall injection at next session start.

## Stop

Covers only what the passages above state; pricing, maintenance cadence and completeness beyond the quoted text are not established by this source.
