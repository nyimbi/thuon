# Extract - 18-t3code-connection-runtime-doc.md

- source id: `raw-githubusercontent-com-pingdotgg-t3code-main-docs-internals-09-connection-runtime-md`
- raw sha256: `db94fe82a06f19696145792571989f846b6ced77aaf353f98cf61c9c0b288942`
- conversion: verbatim (already markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "Connection runtime"

> consume the runtime. Keeping retry and session ownership here prevents competing reconnect loops.

## One transport retry owner

- The [supervisor](../../packages/client-runtime/src/connection/supervisor.ts) is the sole owner of
  transport retries. Endpoint resolution and opening an RPC session are single attempts. Transient
  failures use jittered, capped exponential backoff that resets only after a connection stays up;
  offline and auth failures wait for an explicit wakeup.
- Foregrounding, network changes, explicit retries, offline reports, and a request the socket
  leaves unanswered probe the established session rather than blindly reconnecting (OS offline
  reports are often wrong, especially for loopback). Only a failed probe replaces the socket, with

## Passage 2
- locator: "One transport retry owner"

> failures use jittered, capped exponential backoff that resets only after a connection stays up;
  offline and auth failures wait for an explicit wakeup.
- Foregrounding, network changes, explicit retries, offline reports, and a request the socket
  leaves unanswered probe the established session rather than blindly reconnecting (OS offline
  reports are often wrong, especially for loopback). Only a failed probe replaces the socket, with
  one exception: a socket that died while a phone was suspended gives no close event, so a mobile
  resume connects a replacement beside a probe that is slow to answer, and whichever answers first
  wins. On mobile, a passed probe also keeps
  shell and thread subscriptions as they are: a socket that answers it has delivered every earlier

## Claim

Supports the claims in `../findings.yaml` that cite `raw-githubusercontent-com-pingdotgg-t3code-main-docs-internals-09-connection-runtime-md`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
