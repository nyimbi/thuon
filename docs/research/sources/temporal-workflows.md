# temporal-workflows

- title: Temporal workflows
- publisher: Temporal
- url: https://docs.temporal.io/workflows
- raw_sha256: 3e113ad4c6a82b298fc15242f18dfe27c7ad01e6ac1b339c5cb5ad6ada57771f

## Passage 1
- locator: "Intro to Workflows"

> - A **Workflow Definition**is the code that defines your Workflow. - The **Workflow Type**is the name that maps to a Workflow Definition. It's an identifier that makes it possible to distinguish one type of Workflow (such as order processing) from another (such as customer onboarding). - A **Workflow Execution**is a running Workflow, which is created by combining a Workflow Definition with a request to execute it. You can execute a Workflow Definition any number of times, potentially providing different input each time (that is, a Workflow Definition for order processing might process order #123 in one execution and order #567 in another execution). It is the actual instance of the Workflow Definition running in the Temporal Platform.

## Passage 2
- locator: "Intro to Workflows"

> In day-to-day conversations, the term Workflow might refer to Workflow Type, a Workflow Definition, or a Workflow Execution.

## Passage 3
- locator: "Resuming a Workflow"

> When it's time to continue the Workflow, Temporal doesn't restore memory from a snapshot. It starts the Workflow code from the beginning, replays the Event History step by step, and uses that history to guide the code back to the exact state as before. So the Workflow code is re-run, but uses the recorded events instead of redoing work. Although Temporal doesn't always have to start from the beginning if the state is cached.

## Claim

Temporal workflows are durable executions whose state is recovered by replay.

## Stop

Covers only what the passages above state; pricing, limits and anything beyond the quoted text are not established by this source.
