# Extract - 12-opencode-api.html

- source id: `opencode-ai-docs-build-api`
- raw sha256: `66dba04d87e849440aa2c43da8d0898b91a7ad8bfe90678eb48c3dbd938ea73c`
- conversion: trafilatura (markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "document body"

> API Experimental HttpApi surface for selected instance routes. The reference covers 215 operations and 617 schemas from the OpenAPI 3.1.0 document .

Server get `/api/info`Get server info Return the server identity, connection URLs, paths, and readiness status.

Operation ID `server.info`

post `/api/pair`Create pairing code Create a short-lived, single-use code for a /auth/connect/:code pairing link.

Operation ID `server.pair`

get `/auth/connect/{code}`Redeem pairing code Redeem a pairing code. Browsers receive a session cookie and a redirect to the web app; requests that accept JSON receive a session token to use as the password.

Parameter In Type Required Description `code`path string Required

## Passage 2
- locator: "document body"

> post `/api/session/{sessionID}/prompt`Send message Send a user message and start the agent unless resume is false. Returns once the message is queued, not when the agent finishes: wait with POST /api/experimental/session/:sessionID/wait or the session.execution.* events, then read the reply with GET /api/session/:sessionID/message.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Request body Type Required Description `application/json`object Required 

Operation ID `session.prompt`

post `/api/session/{sessionID}/command`Run command Run a named command in the session. Most commands send a prompt, so like session.prompt this returns before the agent finishes.

Parameter In Type Required Description `sessionID`path Session.ID Required

## Claim

Supports the claims in `../findings.yaml` that cite `opencode-ai-docs-build-api`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
