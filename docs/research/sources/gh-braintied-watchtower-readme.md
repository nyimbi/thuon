# gh-braintied-watchtower-readme

- title: watchtower README (capture coding sessions from Claude/Grok/Codex/Cursor/OpenCode)
- publisher: braintied
- url: https://github.com/braintied/watchtower
- raw_sha256: c80195989106c09b262d9d6e8b80127064cc59c6b5c687b819ec43d300b2dbfc

## Passage 1
- locator: "Watchtower"

> ```mermaid flowchart LR A["Coding agent<br/>Claude Code · Cursor · Codex<br/>Grok · OpenCode · Gemini"] -->|Stop hook| H["hooks/session-ingest.sh"] A -->|session files on disk| D["src/session-adapters.ts"] H -->|POST /webhooks/session| S["Watchtower server :5003<br/>(your machine)"] D -->|POST /webhooks/session| S S -->|redact secrets, insert| P[("Your Postgres<br/>watchtower.coding_sessions")] ```

## Passage 2
- locator: "Session keys"

> It finds the tool by walking the parent process on every event. Recognised: `claude`, `codex`, `cursor` / `cursor-agent`, `opencode`, `grok`, `kimi`, `zai`, `minimax`. `GROK_AGENT` / `GROK_HOME` short-circuit to `grok`. With no match it writes `claude`, because Claude Code is the host that loads `~/.claude/settings.json` for other tools too. The `source` column is `claude_code` for Claude Code and the tool id otherwise.

## Claim

watchtower captures coding sessions across Claude, Grok, Codex, Cursor and OpenCode into a shared capture store.

## Stop

Covers only what the passages above state; pricing, maintenance cadence and completeness beyond the quoted text are not established by this source.
