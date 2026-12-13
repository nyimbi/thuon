# pipedream-destinations

- title: Pipedream destinations
- publisher: Pipedream
- url: https://pipedream.com/docs/destinations/
- raw_sha256: 765e1a8a183ce1b60bdb5bf2e10c40e71a6d40bee0d529dbe6234e52b811d926

## Passage 1
- locator: "Using destinations in workflows"

> **This means you’re not waiting for network or connection I/O in the middle of your function, which can be costly**. Some destination payloads, like HTTP, are delivered within seconds. For other destinations, like S3 and SQL, we collect individual events into a batch and send the batch to the destination. See the docs for a specific destination for the relevant batch delivery frequency.

## Passage 2
- locator: "Using destinations in workflows"

> If you’re authoring a component action, you can deliver data to destinations, too.`$.send` isn’t directly available to actions like it is for workflow code steps. Instead, you use `$.send` to access the destination-specific functions: ## Asynchronous Delivery

## Passage 3
- locator: "body"

> - Events are delivered to the Destinations asynchronously, after your workflow completes. This means you don’t wait for network I/O (e.g. for HTTP requests or connection overhead for data warehouses) within your workflow code, so you can process more events faster. - In the case of data stores like S3, you typically don’t want to send every event on its own. This can be costly and carries little benefit. Instead, you typically want to batch a collection of events together, sending the batch at some frequency. Destinations handle that batching for relevant services.

## Claim

Pipedream destinations deliver workflow output asynchronously after completion.

## Stop

Covers only what the passages above state; pricing, current limits and anything beyond the quoted text are not established by this source.
