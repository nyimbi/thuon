# n8n-webhook-node

- title: n8n Webhook node
- publisher: n8n
- url: https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.webhook
- raw_sha256: 27f39f368d04498dcc6676a6def22de68a91e57ae8b814f6281c23c458424f1b

## Passage 1
- locator: "Respond"

> - **Respond**is- **Using 'Respond to Webhook' Node**, but the workflow has no- **Respond to Webhook**node after the- **Webhook**node:- `No Respond to Webhook node found in the workflow`. - A - **Respond to Webhook**node follows the- **Webhook**node, but- **Respond**is another value:- `Unused Respond to Webhook node found in the workflow`. A- **Respond to Webhook**node that answers a later- **Wait**node doesn't count.

## Passage 2
- locator: "Node options"

> - **Allowed Origins (CORS)**: Set the permitted cross-origin domains. Enter a comma-separated list of URLs allowed for cross-origin non-preflight requests. Use- `*`(default) to allow all origins. - **Field Name for Binary Data**: The name of the field the node writes a received file to. From node version 1.1, the node receives binary data, such as an image or audio file, without extra settings. - **Ignore Bots**: Ignore requests from bots like link previewers and web crawlers. - **IP(s) Allowlist**: Enable this to limit who (or what) can invoke a Webhook trigger URL. Enter a comma-separated list of allowed IP addresses. Access from IP addresses outside the allowlist throws a 403 error. If left blank, all IP addresses can invoke the webhook trigger URL. - **No Response Body**: Enable this to prevent n8n sending a body with the response. - **OAuth2 Client**: How n8n handles a request without a bearer token when- **Authentication**is- **n8n User Auth (OAuth2)**.- **Auto-Detect**(default) redirects browser navigations through the n8n sign-in page and requires a bearer token from everything else.- **Bearer Token Only**always requires a bearer token and never redirects.- **Browser (Virtual Client)**always redirects GET requests without a bearer token through the n8n sign-in page. Only GET requests can be redirected. From node version 2.2,- **Auto-Detect**applies when you don't set this option. Earlier node versions behave like- **Bearer Token Only**until you set it. - **Only Run If**: An expression evaluated against the incoming request. The workflow only runs if the expression returns- `true`. Use- `$json`to access the request as- `{ body, headers, params, query }`. For example,- `{{ $json.body.campaign_id === 'user-research-invite' }}`. Requests that don't match receive a 200 response without creating an execution. If the expression fails to evaluate, n8n logs a warning and lets the request through rather than blocking it. This runs after IP allowlist and authentication checks, and applies to both test and production webhook URLs. - **Raw Body**: Specify that the Webhook node will receive data in a raw format, such as JSON or XML. - **Response Code**: Customize the HTTP response code that the- **Webhook**node returns upon successful execution. Select from common response codes or create a custom code. From node version 2. Earlier node versions show- **Response Code**as a main parameter. - **Response Content-Type**: Choose the format for the webhook body. - **Response Data**: Send custom data with the response. - **Response Headers**: Send extra headers in the Webhook response. Refer to MDN Web Docs | Response header to learn more about response headers. - **Property Name**: by default, n8n returns all available data. You can choose to return a specific JSON key, so that n8n returns the value.

## Passage 3
- locator: "Respond"

> - **Immediately**: The Webhook node returns the response code and the message- **Workflow got started**. - **When Last Node Finishes**: The Webhook node returns the response code and the data output from the last node executed in the workflow. - **Using 'Respond to Webhook' Node**: The Webhook node responds as defined in the Respond to Webhook node. - **Streaming response**: Enables real-time data streaming back to the user as the workflow processes. Requires nodes with streaming support in the workflow (for example, the AI agent node). From node version 2.1.

## Claim

The Webhook node triggers workflows from HTTP calls and can respond with workflow output.

## Stop

Covers only what the passages above state; pricing, current limits and anything beyond the quoted text are not established by this source.
