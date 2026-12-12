# Extract - 11-codex-non-interactive.html

- source id: `developers-openai-com-codex-non-interactive`
- raw sha256: `bb402c8419369f8afb9c393fbb42cb07f6b4a8078fee4b4e87aabc6af103ef1f`
- conversion: trafilatura (markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "document body"

> You invoke it with `codex exec`.

For flag-level details, see `codex exec`.

## When to use `codex exec`

Use `codex exec` when you want Codex to:

- Run as part of a pipeline (CI, pre-merge checks, scheduled jobs).
- Produce output you can pipe into other tools (for example, to generate release notes or summaries).
- Fit naturally into CLI workflows that chain command output into Codex and pass Codex output to other tools.
- Run with explicit, pre-set sandbox and approval settings.

## Basic usage

## Passage 2
- locator: "Make output machine-readable"

> `codex exec --json "summarize the repo structure" | jq`When you enable `--json`, `stdout` becomes a JSON Lines (JSONL) stream so you can capture every event Codex emits while it’s running. Event types include `thread.started`, `turn.started`, `turn.completed`, `turn.failed`, `item.*`, and `error`.

Item types include agent messages, reasoning, command executions, file changes, MCP tool calls, web searches, and plan updates.

Sample JSON stream (each line is a JSON object):

```
{"type":"thread.started","thread_id":"0199a213-81c0-7800-8aa1-bbab2a035a53"}
{"type":"turn.started"}
{"type":"item.started","item":{"id":"item_1","type":"command_execution","command":"bash -lc ls","status":"in_progress"}}
{"type":"item.completed","item":{"id":"item_3","type":"agent_message","text":"Repo contains docs, sdk, and examples directories."}}

## Claim

Supports the claims in `../findings.yaml` that cite `developers-openai-com-codex-non-interactive`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
