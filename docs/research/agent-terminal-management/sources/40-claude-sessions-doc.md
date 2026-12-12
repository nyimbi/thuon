# Extract - 40-claude-sessions-doc.md

- source id: `code-claude-com-sessions-md`
- raw sha256: `1df512333baf99e9d2293427d37e72d9f811b97cab8977c34572db55d6f43ba2`
- conversion: verbatim (already markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "Manage sessions"

> > Name, resume, branch, and switch between Claude Code conversations. Covers `--continue`, `--resume`, `--from-pr`, the `/resume` picker, session naming, exporting transcripts, and where transcripts are stored.

A [session](https://code.claude.com/docs/en/glossary.md#session) is a saved conversation tied to a project directory. Claude Code stores it locally as you work, so you can resume where you left off, branch to try a different approach, or switch between tasks.

The VS Code extension [shares the CLI's conversation history](https://code.claude.com/docs/en/vs-code-settings.md#continue-a-conversation-in-the-cli), and the [desktop app](https://code.claude.com/docs/en/desktop.md#work-in-parallel-with-sessions) can [resume a CLI session](https://code.claude.com/docs/en/desktop.md#coming-from-the-cli). This page covers the CLI. For cloud sessions, see [Use Claude Code in the cloud](https://code.claude.com/docs/en/claude-code-on-the-web.md).

## Passage 2
- locator: "Resume a session"

> Sessions are saved continuously to [local transcript files](#export-and-locate-session-data) as you work, so you can return to one after exiting or running `/clear`. Use these entry points:

| Command | What it does |
| :- | :- |
| `claude --continue` | Reopens the most recent session in the current directory |
| `claude --resume` | Opens the [session picker](#use-the-session-picker) |
| `claude --resume <name>` | Resumes the named session directly |
| `claude --resume <session-id>` | Resumes the [session with that ID](#resume-by-session-id-or-name) |
| `claude --resume <transcript-path>` | Resumes the session stored in the `.jsonl` [transcript file](#where-transcripts-are-stored) at that absolute path |

## Claim

Supports the claims in `../findings.yaml` that cite `code-claude-com-sessions-md`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
