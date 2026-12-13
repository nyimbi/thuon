# pricing-windmill

- title: Windmill pricing
- publisher: Windmill
- url: https://www.windmill.dev/pricing
- raw_sha256: 6032a6e6e5588a3d33bd986133bab42c3727b3fd06a0a1ab3320d8965c9dde49

## Passage 1
- locator: "Price"

> - 1 builder A builder is a workspace admin, or a user whose role can write code or build flows or apps, in at least one workspace.$20 /mo/builder - 0 non-builder, ext JWT user or service account A non-builder is a user whose role cannot write code or build flows or apps in any workspace: they run, view and manage what others built. Each unique external JWT user (counted per username/email + scope + instance, active in the last 30 days) also counts here, and so does each enabled service account. Non-builders, ext JWT users and service accounts are 1/2 price of builders (or 1/2 seats).$10 /mo/non-builder - 100 app guests A guest signs in through one of the instance's identity providers (SSO, or SAML on Enterprise), or carries a JWT your own backend signs, and can then open one app and nothing else, without holding a Windmill account. This is not the same as a public app, which anyone with the URL opens anonymously with no login and no limit. Guests take no seat: the first 100 distinct guest emails over the last 30 days are free, including on the free Community Edition. Past 100, 4 guests count as 1 seat, rounded up.FreeFirst 100 guests per 30 days are free and take no seat - ###### Worker group 12 standard workers2 CU · $100/mo2GB memory limit per worker$50 /worker/mo - ###### Native subworkers Native subworkers run within a native worker, in the native worker group. This group is pre-configured to listen to native jobs tags (query languages). Those jobs are executed under a special mode with native subworkers, which go 8 by 8, for increased throughput. You can set the number of native subworkers to 0.8 native subworkers$50 /mo - ###### Agent workers Agent workers are remote computing resources that can execute jobs from anywhere. Each agent worker counts as 1 Compute Unit on self-hosted if not used for compute, and 0.5 Compute Unit on cloud if not used for compute.0 agent workers$0 /mo

## Passage 2
- locator: "Platform"

> - Executions per month - Unlimited - Number of workspaces - 3 - Maximum number of users - 50 - Variables, resources, scripts, apps, flows - Unlimited - Groups, folders and granular permissions - Maximum 4 groups - Guest app users (identity-provider sign-in, no account) - 100 max / 30 days - Workspace object storage - 10 GiB storage quota - Range backfill for partitioned pipelines - Single-partition runs only - Freshness watchdog (auto re-run of stale pipeline assets) - Fresh/stale badge only - Email triggers - Max 100 emails per day - Commercial licence - No

## Passage 3
- locator: "Platform"

> - Executions per month - Unlimited - Number of workspaces - Unlimited - Maximum number of users - Unlimited - Variables, resources, scripts, apps, flows - Unlimited - Guest app users (identity-provider sign-in, no account) - 100 free, then 4 guests = 1 seat - Workspace object storage - Unlimited - Email triggers - Unlimited - SQS triggers - Yes - GCP triggers - Yes - Private Hub - Yes - Commercial licence - Yes

## Claim

Windmill lists tiered pricing with a free/self-hostable tier and paid team/enterprise tiers.

## Stop

Covers only what the passages above state; figures beyond the quoted text are not established by this source.
