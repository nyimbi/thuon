# langgraph-persistence

- title: LangGraph persistence
- publisher: LangChain
- url: https://docs.langchain.com/oss/python/langgraph/persistence
- raw_sha256: 9a4e8893fc2d660d1430202de26c71638de34481ffdc4023d4566c4c96c0f250

## Passage 1
- locator: "body"

> - **Checkpointers**persist a thread’s graph state as checkpoints. Use them for short-term, thread-scoped memory, including conversation continuity, human-in-the-loop workflows, time travel, and fault tolerance. - **Stores**persist application-defined data outside the graph state. Use them for long-term, cross-thread memory, including user preferences, facts, and shared knowledge.

## Passage 2
- locator: "Quickstart"

> Compile your graph with a checkpointer, a store, or both:**Agent Server handles persistence automatically**When using the Agent Server, you do not need to implement or configure checkpointers or stores manually. The server handles persistence infrastructure behind the scenes.

## Passage 3
- locator: "PostgresSaver: `thread_id` too long"

> `MemorySaver` and `InMemorySaver` store checkpoints in RAM. When the process restarts, all checkpoints are lost. **Fix:**Use a persistent checkpointer for production:

## Claim

LangGraph persists thread state via checkpointers so runs resume after interruption.

## Stop

Covers only what the passages above state; pricing, current limits and anything beyond the quoted text are not established by this source.
