# Extract - 10-codex-app-server.html

- source id: `developers-openai-com-codex-app-server`
- raw sha256: `9e5a41359743bb7627d24e1ced9c8b37960e9bdb9b58fb83ad1e4f3b4600e8d2`
- conversion: trafilatura (markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "Message schema"

> `{ "method": "turn/started", "params": { "turn": { "id": "turn_456" } } }`You can generate a TypeScript schema or a JSON Schema bundle from the CLI. Each output is specific to the Codex version you ran, so the generated artifacts match that version exactly:

```
codex app-server generate-ts --out ./schemas
codex app-server generate-json-schema --out ./schemas
```
## Getting started

- Start the server with `codex app-server`(default stdio transport),`codex app-server --listen ws://127.0.0.1:4500`(TCP WebSocket), or`codex app-server --listen unix://`(default Unix socket).
- Connect a client over the selected transport, then send `initialize`followed by the`initialized`notification.
- Start a thread and a turn, then keep reading notifications from the active transport stream.

## Passage 2
- locator: "Protocol"

> - `websocket`(- `--listen ws://IP:PORT`, experimental and unsupported): one JSON-RPC message per WebSocket text frame.
- Unix socket (`--listen unix://`or`--listen unix://PATH`): WebSocket connections over Codex’s default app-server control socket or a custom Unix socket path, using the standard HTTP Upgrade handshake.
- `off`(- `--listen off`): don’t expose a local transport.

When you run with `--listen ws://IP:PORT`, the same listener also serves basic
HTTP health probes:

- `GET /readyz`returns- `200 OK`once the listener accepts new connections.
- `GET /healthz`returns- `200 OK`when the request doesn’t include an- `Origin`header.
- Requests with an `Origin`header are rejected with`403 Forbidden`.

WebSocket transport is experimental and unsupported. Local listeners such as

## Claim

Supports the claims in `../findings.yaml` that cite `developers-openai-com-codex-app-server`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
