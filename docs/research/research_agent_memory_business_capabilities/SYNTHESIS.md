# Synthesis: Agent Memory Architecture & Business Capabilities

**Date range:** original 2026-06-13; reviewed 2026-12-12 ·
**Audit trail:** [`../research_agent_memory_business_capabilities.md`](../research_agent_memory_business_capabilities.md) ·
**Sources:** [`sources/INDEX.md`](sources/INDEX.md) · **Claims:** `F-MEMORY-*` in `../findings.yaml`

## Executive synthesis

Hermes Agent's tiered memory (semantic user/world files + episodic SQLite FTS5
log) is now implemented in Thuon as `core/memory_store.py`, alongside task,
calendar, CRM, session, lineage, feedback and A/B stores. The business
capability surface discussed here has grown to 105 registered capabilities.
Confidence: high (implementation verified in code, not just docs).

## Problem framing

Question: what persistent memory does a business-automation agent need?
Chosen framing: three tiers (user semantic, world semantic, episodic log)
mirroring Hermes, rather than a single vector store.

## Historical context and evolution

| Period | Development | Why it mattered |
|---|---|---|
| 2023–2025 | MemGPT/Letta tiered-memory framing | OS-style memory hierarchy for agents |
| 2025–2026 | Hermes Agent four-tier memory | File-backed semantic + FTS5 episodic in practice |
| 2026-06 | This research → Thuon's `memory_store` | Same tiers, SQLite-backed |

## Theoretical underpinnings

Tiering is a cost/latency trade: files are `O(1)` to read and human-editable;
episodic search is `O(log n)` FTS5 and exact. Consolidation moves facts
episodic → semantic, trading storage for inference-time tokens saved.

## SOTA synthesis

| Practice | Evidence | Thuon today |
|---|---|---|
| Semantic files (USER.md/MEMORY.md) | hermes-agent (archived) | `memory_store` tiers 1–2 |
| Episodic log with FTS5 | hermes-agent (archived) | `sessions.db` tier 3 |
| Background consolidation | Hermes pattern | `memory_consolidator` capability |

## Contested and open questions

- Vector (Chroma) vs FTS5 episodic recall — both exist in Thuon; which wins
  per query type is unmeasured.

## Implications for design

From F-MEMORY-01: keep the three tiers; consolidation is a capability, not a
cron side-effect. New stores must join this family rather than inventing
parallel persistence.

## Gaps and next research

- Recall-quality comparison (FTS5 vs Chroma) on the episodic tier. Re-review
  trigger: a measured regression or a memory redesign.
