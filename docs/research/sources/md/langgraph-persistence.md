- **Checkpointers**persist a thread’s graph state as checkpoints. Use them for short-term, thread-scoped memory, including conversation continuity, human-in-the-loop workflows, time travel, and fault tolerance.
- **Stores**persist application-defined data outside the graph state. Use them for long-term, cross-thread memory, including user preferences, facts, and shared knowledge.

## Quickstart

Compile your graph with a checkpointer, a store, or both:**Agent Server handles persistence automatically**When using the Agent Server, you do not need to implement or configure checkpointers or stores manually. The server handles persistence infrastructure behind the scenes.

## Checkpointer vs. store

## Troubleshooting common issues

### PostgresSaver: `thread_id` too long

When using `PostgresSaver` (or `AsyncPostgresSaver`), the `thread_id` is stored in a column with limited length. If your `thread_id` exceeds the column size, you will see a database error.
**Fix:**Keep

`thread_id` values under 255 characters. Use a UUID or hash if you need deterministic IDs:
`MemorySaver` does not persist between restarts

`MemorySaver` and `InMemorySaver` store checkpoints in RAM. When the process restarts, all checkpoints are lost.
**Fix:**Use a persistent checkpointer for production:

- `PostgresSaver`: PostgreSQL with async support
- `SqliteSaver`: Local file-based storage for development

### Checkpoints growing unboundedly

Over long conversations, checkpoints accumulate. This can increase latency and storage costs.**Fix:**Prune old checkpoints periodically or set a retention policy:

### State access from parent graph to subgraph

When a subgraph updates state, the parent graph may not see the changes immediately. This is because each subgraph manages its own checkpoint namespace.**Fix:**Use shared state via Store for data that needs to cross graph boundaries, or configure your subgraph to write to the parent checkpoint.

## Next steps

- Use checkpointers to persist and inspect thread state.
- Use stores to persist durable data across threads.

Connect these docs to your agent of choice via MCP for real-time answers.