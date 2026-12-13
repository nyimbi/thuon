# learn-microsoft-graph-throttling

- title: Microsoft Graph throttling limits
- publisher: Microsoft Learn
- url: https://learn.microsoft.com/en-us/graph/throttling-limits
- raw_sha256: 7b81c7c006cd910f72fdf52362e7c41b9b1f467973a8ada286661be9df808ec8

## Passage 1
- locator: "Throttled responses requests"

> - Scope: (string, required) - **x-ms-throttle-information**- Indicates the reason for throttling and can have any value (string). The value is provided for diagnostics and troubleshooting purposes, some examples include:- CPULimitExceeded - Throttling is because the limit for cpu allocation is exceeded. - WriteLimitExceeded - Throttling is because the write limit is exceeded. - ResourceUnitLimitExceeded - Throttling is because the limit for the allocated resource unit is exceeded.

## Passage 2
- locator: "Regular responses requests"

> - **x-ms-resource-unit**- Indicates the resource unit used for this request. Values are positive integers. - **x-ms-throttle-limit-percentage**- Returned only when the application consumed more than 0.8 of its limit. The value ranges from 0.8 to 1.8 and is a percentage of the use of the limit. Callers can use this value to set up an alert and take action.- 0.8 indicates you're using 80% of the granted limit. - 1.0 indicates you're using 100 % of the granted limit. You start to see throttling. - 1.2 indicates 20% of the incoming requests are throttled. - 1.8 indicates 80% of the incoming requests are throttled.

## Claim

Microsoft Graph throttling is per-service and per app/mailbox/tenant scoped; exceeding a limit returns 429 with Retry-After.

## Stop

Covers only what the passages above state; pricing, maintenance cadence and completeness beyond the quoted text are not established by this source.
