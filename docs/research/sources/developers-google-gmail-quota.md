# developers-google-gmail-quota

- title: Gmail API quotas and limits
- publisher: Google for Developers
- url: https://developers.google.com/workspace/gmail/api/reference/quota
- raw_sha256: ae3c5e7071269edc511be7301ccdfe1658205122223a906e982ae89c0c1864c1

## Passage 1
- locator: "Gmail API quotas"

> - **Per minute per project:**The maximum number of quota units your Cloud project can use in one minute. - **Per minute per user per project:**The maximum number of quota units that any single user can make within your Cloud project in one minute. This quota helps ensure a fair distribution of capacity among your app's users.

## Passage 2
- locator: "Daily no-charge allowances"

> - **Gmail API**: Your linked Google Cloud Billing account receives daily no-charge allowances of HTTP- `2xx`(- `200`–- `299`) requests—including- `200 OK`and- `204 No Content`responses—for each billing tier bucket (70,000,000 Light, 10,000,000 Medium, and 1,000,000 Premium requests per day across all projects sharing the billing account), resetting at midnight Pacific Time (PT). Both Google Cloud Billing and the Google Cloud console count only HTTP- `2xx`responses, excluding- `3xx`,- `4xx`, and- `5xx`responses. - **Gmail MCP server**: Scaled Tier MCP usage has no daily no-charge allowance (0 billing units per day), so charges apply from the first successful HTTP- `2xx`request starting April 

## Claim

Gmail API usage is metered in quota units per minute/day per project and per user, with per-method costs.

## Stop

Covers only what the passages above state; pricing, maintenance cadence and completeness beyond the quoted text are not established by this source.
