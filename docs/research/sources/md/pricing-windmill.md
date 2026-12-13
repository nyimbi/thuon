# Pricing

Open source. Open pricing. No lock-in.

Payment frequency

Cloud

Self-hosted

White Label

Payment period

Monthly

Annually

### Free and Open-source

from$0/mo

Unlimited executions.

Self-host in minutes- Easy deployment on Fargate / Docker / Kubernetes
- Community support on Discord
- Max 10 users with SSO
- 100 free app guests per 30 days: they sign in through your identity provider, hold no account and take no seat

### Enterprise

from$120/mo

For advanced needs in observability, security and performance.

Try it for a month- Windmill **Enterprise**Edition features (see table below), including:
- Audit logs
- Distributed dependency cache backed by S3
- SAML support including groups synchronization
- Uncapped SSO (requires seats)
- Commercial licence
- SLA & Priority Support 24/7 with 3h response time and engineer assistance
- Dedicated Slack or Discord channel
- Design partners for roadmap

### Price

$170/mo

- 1 builder A builder is a workspace admin, or a user whose role can write code or build flows or apps, in at least one workspace.$20 /mo/builder
- 0 non-builder, ext JWT user or service account A non-builder is a user whose role cannot write code or build flows or apps in any workspace: they run, view and manage what others built. Each unique external JWT user (counted per username/email + scope + instance, active in the last 30 days) also counts here, and so does each enabled service account. Non-builders, ext JWT users and service accounts are 1/2 price of builders (or 1/2 seats).$10 /mo/non-builder
- 100 app guests A guest signs in through one of the instance's identity providers (SSO, or SAML on Enterprise), or carries a JWT your own backend signs, and can then open one app and nothing else, without holding a Windmill account. This is not the same as a public app, which anyone with the URL opens anonymously with no login and no limit. Guests take no seat: the first 100 distinct guest emails over the last 30 days are free, including on the free Community Edition. Past 100, 4 guests count as 1 seat, rounded up.FreeFirst 100 guests per 30 days are free and take no seat
- ###### Worker group 12 standard workers2 CU · $100/mo2GB memory limit per worker$50 /worker/mo
- ###### Native subworkers Native subworkers run within a native worker, in the native worker group. This group is pre-configured to listen to native jobs tags (query languages). Those jobs are executed under a special mode with native subworkers, which go 8 by 8, for increased throughput. You can set the number of native subworkers to 0.8 native subworkers$50 /mo
- ###### Agent workers Agent workers are remote computing resources that can execute jobs from anywhere. Each agent worker counts as 1 Compute Unit on self-hosted if not used for compute, and 0.5 Compute Unit on cloud if not used for compute.0 agent workers$0 /mo

Get a simulation of the number of Units needed by reproducing your workers config below. More details.

##### Summary

$170/mo

## Feature comparison

### Free and Open-source

Unlimited executions.

#### Platform

- Executions per month
- Unlimited
- Number of workspaces
- 3
- Maximum number of users
- 50
- Variables, resources, scripts, apps, flows
- Unlimited
- Groups, folders and granular permissions
- Maximum 4 groups
- Guest app users (identity-provider sign-in, no account)
- 100 max / 30 days
- Workspace object storage
- 10 GiB storage quota
- Range backfill for partitioned pipelines
- Single-partition runs only
- Freshness watchdog (auto re-run of stale pipeline assets)
- Fresh/stale badge only
- Email triggers
- Max 100 emails per day
- Commercial licence
- No

#### Security & Support

- External secret backends (HashiCorp Vault, Azure Key Vault, AWS Secrets Manager, generic HTTP store)
- No
- Custom workspace roles
- Override default roles
- Support level
- Community support on Discord
- Design partners for roadmap
- No

#### Observability

#### Developers & Deployments

- Isolated & dedicated workers and database
- No
- Sync Windmill to a git repository (Git sync)
- Up to 2 users
- Workspace forks
- Counts toward 3-workspace limit
- Dev workspaces (persistent fork paired with a lockable prod workspace)
- Counts toward 3-workspace limit

#### Performance

#### Flows

### Enterprise

For advanced needs in observability, security and performance.

#### Platform

- Executions per month
- Unlimited
- Number of workspaces
- Unlimited
- Maximum number of users
- Unlimited
- Variables, resources, scripts, apps, flows
- Unlimited
- Guest app users (identity-provider sign-in, no account)
- 100 free, then 4 guests = 1 seat
- Workspace object storage
- Unlimited
- Email triggers
- Unlimited
- SQS triggers
- Yes
- GCP triggers
- Yes
- Private Hub
- Yes
- Commercial licence
- Yes

#### Security & Support

- Number of users with SSO
- Uncapped (requires seats)
- External secret backends (HashiCorp Vault, Azure Key Vault, AWS Secrets Manager, generic HTTP store)
- Yes
- Custom OAuth
- Yes
- Support level
- 24/7 Priority support with 3h response and dedicated Slack channel
- Design partners for roadmap
- Yes

#### Observability

- Audit logs
- Unlimited
- Prometheus metrics
- Yes
- HTTP tracing
- Yes

#### Developers & Deployments

- Isolated & dedicated workers and database
- No
- GitHub App
- Yes

#### Performance

#### Flows

## Feature comparison

Free and Open-source

Unlimited executions.

Enterprise

For advanced needs in observability, security and performance.

### Platform

| Feature | tier-free-selfhost tier | tier-enterprise-selfhost tier | 
|---|---|---|
| Unlimited | Unlimited | |
| Number of workspaces | 3 | Unlimited | 
| Maximum number of users | 50 | Unlimited | 
| Variables, resources, scripts, apps, flows | Unlimited | Unlimited | 
| Maximum 4 groups | Unlimited | |
| Yes | Yes | |
| Yes | Yes | |
| 100 max / 30 days | 100 free, then 4 guests = 1 seat | |
| No | Yes | |
| No | Yes | |
| Yes | Yes | |
| 10 GiB storage quota | Unlimited | |
| No | Yes | |
| Single-partition runs only | Yes | |
| Fresh/stale badge only | Yes | |
| Max 100 emails per day | Unlimited | |
| Yes | Yes | |
| Yes | Yes | |
| Yes | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | |
| Commercial licence | No | Yes | 

### Security & Support

| Feature | tier-free-selfhost tier | tier-enterprise-selfhost tier | 
|---|---|---|
| 10 | Uncapped (requires seats) | |
| Yes | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | |
| Override default roles | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | |
| Community support on Discord | 24/7 Priority support with 3h response and dedicated Slack channel | |
| No | Yes | |
| Design partners for roadmap | No | Yes | 

### Observability

| Feature | tier-free-selfhost tier | tier-enterprise-selfhost tier | 
|---|---|---|
| No | Unlimited | |
| <= 30 days | Unlimited | |
| No | Yes | |
| No | Yes | |
| No | Yes | |
| Prometheus metrics | No | Yes | 
| No | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | 

### Developers & Deployments

| Feature | tier-free-selfhost tier | tier-enterprise-selfhost tier | 
|---|---|---|
| Yes | Yes | |
| Isolated & dedicated workers and database | No | No | 
| Yes | Yes | |
| Up to 2 users | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | |
| Counts toward 3-workspace limit | Yes | |
| Counts toward 3-workspace limit | Yes | |
| Yes | Yes | |
| Yes | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | |
| Yes | Yes | |
| No | Yes | |
| No | Yes | 

### Performance

| Feature | tier-free-selfhost tier | tier-enterprise-selfhost tier | 
|---|---|---|
| No | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | 

### Flows

| Feature | tier-free-selfhost tier | tier-enterprise-selfhost tier | 
|---|---|---|
| No | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes | |
| Yes | Yes | 

### Apps

| Feature | tier-free-selfhost tier | tier-enterprise-selfhost tier | 
|---|---|---|
| No | Yes | |
| No | Yes | |
| No | Yes | |
| No | Yes |