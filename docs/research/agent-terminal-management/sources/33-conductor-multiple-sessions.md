# Extract - 33-conductor-multiple-sessions.html

- source id: `conductor-build-multiple-claude-code-sessions`
- raw sha256: `2ee06436e20c265b0b2e79da09af51bef9e1993d6f66ab14257c14d6002386fc`
- conversion: trafilatura (markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "Run multiple Claude Code sessions in parallel"

> Claude Code also documents a native `claude --worktree` workflow for parallel CLI sessions. Use Conductor when you want that separation plus Conductor's workspace sidebar, setup scripts, actions, diff review, checks, and pull request flow.

For the decision model, see Parallel agents. For Claude Code's native worktree behavior, see the official Claude Code worktrees docs and Claude Code overview.

## Choose the unit of parallel work

Before you start more sessions, decide whether the work needs isolation or shared state.

Use separate workspaces when each Claude Code task should become its own branch, review, or pull request. This is the common path for independent features, bug fixes, issue fanout, and experiments.

## Passage 2
- locator: "Run multiple Claude Code sessions in parallel"

> Use Conductor workspaces to run several Claude Code tasks at once without sharing one checkout, branch, or review path

Use this guide when you want more than one Claude Code task moving at the same time.

In Conductor, the unit of independent Claude Code work is a workspace. Create one workspace for each task that should have its own branch, working tree, setup context, terminal, diff, and pull request path.

Claude Code also documents a native `claude --worktree` workflow for parallel CLI sessions. Use Conductor when you want that separation plus Conductor's workspace sidebar, setup scripts, actions, diff review, checks, and pull request flow.

For the decision model, see Parallel agents. For Claude Code's native worktree behavior, see the official Claude Code worktrees docs and Claude Code overview.

## Claim

Supports the claims in `../findings.yaml` that cite `conductor-build-multiple-claude-code-sessions`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
