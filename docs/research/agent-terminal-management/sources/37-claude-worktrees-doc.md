# Extract - 37-claude-worktrees-doc.md

- source id: `code-claude-com-worktrees-md`
- raw sha256: `ead128bc89f5273eefb4cb39e5582b7c353de5614a2a5bff3cf7c65e16ac5320`
- conversion: verbatim (already markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "Start Claude in a worktree"

> Pass `--worktree` or `-w` with a name to create a worktree and start Claude in it. By default, the worktree is created under `.claude/worktrees/<name>/` at your repository root, on a new branch named `worktree-<name>`:

```bash theme={null}
claude --worktree feature-auth
```

Run the command again with a different name in another terminal to start a second isolated session. If you omit the name, Claude generates one such as `bright-running-fox`.

Interactive runs require [workspace trust](https://code.claude.com/docs/en/security.md): if you haven't run Claude in the directory before, run `claude` once there to accept the trust dialog, or `--worktree` exits with an error prompting you to. Non-interactive runs with `-p` skip the trust check, so `claude -p --worktree` proceeds without it.

## Passage 2
- locator: "Run parallel sessions with worktrees"

> # Run parallel sessions with worktrees

> Isolate parallel Claude Code sessions in separate git worktrees so changes don't collide. Covers the `--worktree` flag, subagent isolation, `.worktreeinclude`, cleanup, and non-git VCS hooks.

A [git worktree](https://git-scm.com/docs/git-worktree) is a separate working directory with its own files and branch, sharing the same repository history and remote as your main checkout. Running each Claude Code session in its own worktree gives it a separate copy of the files to edit, so one session can build a feature while a second fixes a bug.

> [!NOTE]
>
> If you use another version control system or the desktop app, follow the instructions for your setup:
>
> * **Other version control systems**: worktrees require a git repository; [configure hooks to replace the git logic](#non-git-version-control)

## Claim

Supports the claims in `../findings.yaml` that cite `code-claude-com-worktrees-md`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
