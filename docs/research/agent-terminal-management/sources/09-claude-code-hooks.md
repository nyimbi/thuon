# Extract - 09-claude-code-hooks.html

- source id: `code-claude-com-hooks`
- raw sha256: `f4dc5c0c690311d93a2761bbec712b52164853326e4c36559fa5c30047cd6124`
- conversion: trafilatura (markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "Match MCP tools"

> MCP server tools appear as regular tools in tool events (`PreToolUse`, `PostToolUse`, `PostToolUseFailure`, `PermissionRequest`, `PermissionDenied`), so you can match them the same way you match any other tool name.
MCP tools follow the naming pattern `mcp__<server>__<tool>`, for example:
- `mcp__memory__create_entities`: Memory server’s create entities tool
- `mcp__filesystem__read_file`: Filesystem server’s read file tool
- `mcp__github__search_repositories`: GitHub server’s search tool

`.*` to the server prefix. The `.*` is required: a matcher like `mcp__memory` or `mcp__brave-search` contains only exact-match characters, so it is compared as an exact string and matches no tool.
- `mcp__memory__.*`matches all tools from the- `memory`server

## Passage 2
- locator: "Hook lifecycle"

> Claude Code runs hooks at specific points during a session. When an event fires and a matcher matches, Claude Code passes JSON context about the event to your hook handler. For command hooks, input arrives on stdin. For HTTP hooks, it arrives as the POST request body. Your handler can then inspect the input, take action, and optionally return a decision. Events fall into three cadences:- per session: `SessionStart`and`SessionEnd`
- per turn: `UserPromptSubmit`,`Stop`,`StopFailure`, and`Interrupt`
- on every tool call inside the agentic loop: `PreToolUse`and`PostToolUse`, except`EndConversation`calls, which skip both

### How a hook resolves

To see how the event, the matcher, and the handler fit together, consider this`PreToolUse` hook that blocks `rm -rf` commands.

## Claim

Supports the claims in `../findings.yaml` that cite `code-claude-com-hooks`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
