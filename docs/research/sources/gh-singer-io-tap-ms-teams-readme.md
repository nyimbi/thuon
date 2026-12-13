# gh-singer-io-tap-ms-teams-readme

- title: tap-ms-teams README (Microsoft Graph Singer tap)
- publisher: singer-io
- url: https://github.com/singer-io/tap-ms-teams
- raw_sha256: 06df366db5fdabf1aa4c2fe0d6ecdf6118cf8e52c85663857396a1c71a4d6910

## Passage 1
- locator: "tap-ms-teams [![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue"

> - Pulls raw data from the [Microsoft Graph API](https://docs.microsoft.com/en-us/graph/) - Extracts the following resources: - [users](https://learn.microsoft.com/en-us/graph/api/user-list?view=graph-rest-1.0&tabs=http) - [groups](https://learn.microsoft.com/en-us/graph/teams-list-all-teams?context=graph%2Fapi&view=graph-rest-1.0) - [group_members](https://docs.microsoft.com/en-us/graph/api/group-list-members?view=graph-rest-1.0&tabs=http) - [group_owners](https://docs.microsoft.com/en-us/graph/api/group-list-owners?view=graph-rest-1.0&tabs=http) - [channels](https://docs.microsoft.com/en-us/graph/api/channel-list?view=graph-rest-1.0&tabs=http) - [channel_members](https://learn.microsoft.com

## Passage 2
- locator: "App and Authentication"

> 1. Login to [Azure Portal](https://portal.azure.com/#home) 2. Click upper-left menu icon and select Azure Active Directory 3. Select App Registrations 4. Click New registration 5. Register an application 1. Name: tap-microsoft-teams 2. Supported account types: Accounts in this organizational directory only 3. Redirect URL: Web - https://YOURDOMAIN/callback 4. Register (button) 6. Record the client_id, tenant_id, and application_id (Object ID) which will be used by the tap for authentication and API integration. 7. Select Branding 1. Name: tap-microsoft-teams 2. Logo: [singer-io-logo.png, 512x512 px] 3. Homepage URL: https://YOURDOMAIN 4. ToS URL: https://www.stitchdata.com/eula/ 5. Privacy U

## Claim

tap-ms-teams (singer-io) pulls users/groups/teams data from the Microsoft Graph API following the Singer spec.

## Stop

Covers only what the passages above state; pricing, maintenance cadence and completeness beyond the quoted text are not established by this source.
