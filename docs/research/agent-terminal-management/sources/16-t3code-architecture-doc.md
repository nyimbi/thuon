# Extract - 16-t3code-architecture-doc.md

- source id: `raw-githubusercontent-com-pingdotgg-t3code-main-docs-internals-01-architecture-md`
- raw sha256: `871e6eff5b5f92c0e2fdf042c5f9807e537c56984b1d761797420d31bc269200`
- conversion: verbatim (already markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "Durable intent and side effects"

> Orchestration state is decided as events, and persisted projections are the source of truth once
applied. The [orchestrator](../../apps/server/src/orchestration-v2/Orchestrator.ts) serializes
commands and decides events without doing I/O.
[EventSink](../../apps/server/src/orchestration-v2/EventSink.ts) commits events, persisted
projections, command receipts, and outbox effects in one database transaction, then notifies
subscribers.

The [effect worker](../../apps/server/src/orchestration-v2/EffectWorker.ts) runs side effects after
commit and feeds results back as commands. A command acknowledgement therefore means intent
committed, not that provider, checkpoint, or follow-up work finished. Never put external I/O in

## Passage 2
- locator: "Durable intent and side effects"

> projections, command receipts, and outbox effects in one database transaction, then notifies
subscribers.

The [effect worker](../../apps/server/src/orchestration-v2/EffectWorker.ts) runs side effects after
commit and feeds results back as commands. A command acknowledgement therefore means intent
committed, not that provider, checkpoint, or follow-up work finished. Never put external I/O in
command decisions or the database transaction. Effects tied to a lost provider process are retired
on recovery rather than replayed.

The event log retains only a bounded replay window, so projections cannot be rebuilt from scratch
from the log. Retained events must remain decodable across upgrades: schema changes affect stored

## Claim

Supports the claims in `../findings.yaml` that cite `raw-githubusercontent-com-pingdotgg-t3code-main-docs-internals-01-architecture-md`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
