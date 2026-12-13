# langgraph-interrupts

- title: LangGraph interrupts
- publisher: LangChain
- url: https://docs.langchain.com/oss/python/langgraph/interrupts
- raw_sha256: 4113ccadd8775a50ec70912c5fb351660561d73c89a54a819e1e3f7b3ad50a52

## Passage 1
- locator: "Define an interrupt response schema"

> `langgraph>=1.2.12`.`TypedDict` from `typing_extensions`, or a dataclass to validate resume values. LangGraph converts the type to JSON Schema and includes it in `Interrupt.response_schema`, separately from the interrupt’s `value` payload. The schema is available on interrupts returned to the caller and in checkpoint task interrupts. This example uses the approval schema from LangGraph’s interrupt tests: `interrupt()` returns the validated object: a Pydantic model instance, a dictionary for a `TypedDict`, or a dataclass instance. Pydantic’s validation and coercion rules apply. Invalid input raises `pydantic.ValidationError`; you can retry with a corrected `Command(resume=...)` using the same thread ID. You can also pass a JSON Schema dictionary as `response_schema`. LangGraph exposes that dictionary unchanged but does **not**validate resume values against it. When you omit

## Passage 2
- locator: "Define an interrupt response schema"

> The key thing that interrupts unlock is the ability to pause execution and wait for external input. This is useful for a variety of use cases, including:- Approval workflows: Pause before executing critical actions (API calls, database changes, financial transactions) - Handling multiple interrupts: Pair interrupt IDs with resume values when resuming multiple interrupts in a single invocation - Review and edit: Let humans review and modify LLM outputs or tool calls before continuing - Interrupting tool calls: Pause before executing tool calls to review and edit the tool call before execution - Validating human input: Pause before proceeding to the next step to validate human input

## Passage 3
- locator: "body"

> `interrupt`, here’s what happens: - **Graph execution gets suspended**at the exact point where`interrupt`is called - **State is saved**using the checkpointer so execution can be resumed later, In production, this should be a persistent checkpointer (e.g. backed by a database) - **Value is returned**to the caller on`result.interrupts`when using`version="v2"`(or under`__interrupt__`with the default v1 invoke API). It can be any JSON-serializable value (string, object, array, etc.) - **Graph waits indefinitely**until you resume execution with a response - **Response is passed back**into the node when you resume, becoming the return value of the`interrupt()`call

## Claim

LangGraph interrupts pause execution for human input and resume from checkpoint.

## Stop

Covers only what the passages above state; pricing, current limits and anything beyond the quoted text are not established by this source.
