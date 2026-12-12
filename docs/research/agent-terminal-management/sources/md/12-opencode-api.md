API Experimental HttpApi surface for selected instance routes. The reference covers 215 operations and 617 schemas from the OpenAPI 3.1.0 document .

Server get `/api/info`Get server info Return the server identity, connection URLs, paths, and readiness status.

Operation ID `server.info`

post `/api/pair`Create pairing code Create a short-lived, single-use code for a /auth/connect/:code pairing link.

Operation ID `server.pair`

get `/auth/connect/{code}`Redeem pairing code Redeem a pairing code. Browsers receive a session cookie and a redirect to the web app; requests that accept JSON receive a session token to use as the password.

Parameter In Type Required Description `code`path string Required 

Operation ID `server.connect`

Location get `/api/location`Get location Resolve the requested location or the server default location.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `location.get`

post `/api/location/reload`Reload configuration Shut down and rebuild every loaded location. Pending permissions and forms are cancelled; running sessions continue with fresh services at the next step boundary. Emits location.shutdown for client recovery and responds once all replacement builds settle.

Operation ID `location.reload`

Agent get `/api/agent`List agents Retrieve currently registered agents.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `agent.list`

get `/api/agent/{agentID}`Get agent Retrieve a single currently registered agent.

Parameter In Type Required Description `agentID`path Agent.ID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `agent.get`

Plugin Experimental plugin routes.

get `/api/plugin`List plugins Retrieve enabled server plugins and their current status.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `plugin.list`

get `/api/plugin/gui`Read plugin GUI bundle Read an active plugin's prebuilt CommonJS `./gui-experimental` bundle. Desktop app windows run its default export; the desktop app's main process runs its `main` export. Fails with not found when no active plugin has the id or the plugin exports no `./gui-experimental`.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. `id`query Plugin.ID Required 

Operation ID `plugin.gui`

post `/api/plugin/check`Check plugin updates Check one or all package plugins for available updates.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Request body Type Required Description `application/json`object Required 

Operation ID `plugin.check`

post `/api/plugin/update`Update plugins Update package plugins concurrently and notify active locations to reload them. Responds once every update has finished; fails when any update fails.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Request body Type Required Description `application/json`object Required 

Operation ID `plugin.update`

Session Experimental session routes.

get `/api/session`List sessions Retrieve sessions in the requested order. Items keep that order across pages; use cursor.next or cursor.previous to move through the ordered list.

Parameter In Type Required Description `limit`query string Optional Maximum number of sessions to return. Defaults to the newest 50 sessions. `order`query "asc" | "desc" Optional Session order for the first page. Use desc for newest first or asc for oldest first. `search`query string Optional Only sessions whose title contains this text, ignoring case. % and _ act as wildcards. `parentID`query Session.ID  | "null" Optional Filter by parent session. Use null to return only root sessions. `archived`query "true" | "false" Optional Filter by archive state. Use true to return only archived sessions or false to exclude them. Omit to include both. `directory`query AbsolutePath Optional Only sessions whose directory is exactly this absolute path. `project`query Project.ID Optional `subpath`query RelativePath Optional With project, only sessions at this path relative to the project directory. `cursor`query SessionsCursor Optional Opaque cursor from a previous page's cursor.next or cursor.previous. It carries that page's filters and order, so other filters are ignored. 

Operation ID `session.list`

post `/api/session`Create session Create a session at the requested location. A parentID creates a linked child session at its parent's location.

Request body Type Required Description `application/json`object Required 

Operation ID `session.create`

get `/api/experimental/session/stats`Get session statistics Aggregate local session activity, usage, and tool reliability for a time range.

Parameter In Type Required Description `from`query string Optional Start of the range in Unix milliseconds, inclusive. Defaults to the earliest recorded message. `to`query string Optional End of the range in Unix milliseconds, exclusive. Defaults to now. `project`query Project.ID Optional `timezone`query string Optional IANA time zone used to group activity by day. Defaults to UTC. `tools`query "none" | "summary" | "detail" Optional How much tool usage to report: none, summary totals, or per-tool detail. Defaults to summary. 

Operation ID `experimental.session.stats`

post `/api/experimental/session/import`Import session Import a projected session transcript at the requested location. Accepts transcripts exported by earlier releases. If parentID is supplied, the parent session must already exist; import parents before children.

Request body Type Required Description `application/json`object Required 

Operation ID `experimental.session.import`

get `/api/experimental/session/{sessionID}/export`Export session Export a complete projected session transcript.

Parameter In Type Required Description `sessionID`path Session.ID Required `sanitize`query "true" | "false" Optional Set to true to redact titles, message text, file data, paths and metadata from the export. 

Operation ID `experimental.session.export`

get `/api/session/active`List active sessions List the sessions whose agent is running right now in this server process. Sessions missing from the result are idle.

Operation ID `session.active`

get `/api/session/{sessionID}`Get session Retrieve a session by ID.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Operation ID `session.get`

patch `/api/session/{sessionID}`Update session Update mutable session properties.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Request body Type Required Description `application/json`object Required 

Operation ID `session.update`

delete `/api/session/{sessionID}`Delete session Delete a session and its child sessions.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Operation ID `session.remove`

post `/api/session/{sessionID}/fork`Fork session Create a child session with this session's history before a message. Omit before to copy the full history.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Request body Type Required Description `application/json`object Required 

Operation ID `session.fork`

post `/api/session/{sessionID}/agent`Switch session agent Change the agent the session uses from its next model call on.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Request body Type Required Description `application/json`object Required 

Operation ID `session.switchAgent`

post `/api/session/{sessionID}/model`Switch session model Change the model the session uses from its next model call on.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Request body Type Required Description `application/json`object Required 

Operation ID `session.switchModel`

post `/api/session/{sessionID}/move`Move session Move a session to another project directory at the requested delivery boundary.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Request body Type Required Description `application/json`object Required 

Operation ID `session.move`

post `/api/session/{sessionID}/prompt`Send message Send a user message and start the agent unless resume is false. Returns once the message is queued, not when the agent finishes: wait with POST /api/experimental/session/:sessionID/wait or the session.execution.* events, then read the reply with GET /api/session/:sessionID/message.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Request body Type Required Description `application/json`object Required 

Operation ID `session.prompt`

post `/api/session/{sessionID}/command`Run command Run a named command in the session. Most commands send a prompt, so like session.prompt this returns before the agent finishes.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Request body Type Required Description `application/json`object Required 

Operation ID `session.command`

post `/api/experimental/session/{sessionID}/skill`Activate skill Activate a skill for a session by appending a skill message and resuming execution.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Request body Type Required Description `application/json`object Required 

Operation ID `experimental.session.skill`

post `/api/session/{sessionID}/synthetic`Add synthetic message Add a message the model reads as user input but the user didn't type, such as a notification. Starts the agent unless resume is false or the session has a staged revert.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Request body Type Required Description `application/json`object Required 

Operation ID `session.synthetic`

post `/api/session/{sessionID}/shell`Run shell command Execute one shell command in the session's working directory. Emits a shell.started event before execution and a shell.ended event with the merged output after.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Request body Type Required Description `application/json`object Required 

Operation ID `session.shell`

post `/api/session/{sessionID}/compact`Compact session Queue a summary of the session's history. Steers by default: it runs before the next model call, ahead of queued messages.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Request body Type Required Description `application/json`object Required 

Operation ID `session.compact`

post `/api/experimental/session/{sessionID}/wait`Wait for session Wait until the session's agent stops running in this server process. Returns at once when idle. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Operation ID `experimental.session.wait`

post `/api/session/{sessionID}/revert/stage`Stage session revert Stage or move a reversible session boundary and optionally apply its file changes.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Request body Type Required Description `application/json`object Required 

Operation ID `session.revert.stage`

delete `/api/session/{sessionID}/revert`Clear staged revert Parameter In Type Required Description `sessionID`path Session.ID Required 

Operation ID `session.revert.clear`

post `/api/session/{sessionID}/revert/commit`Commit staged revert Parameter In Type Required Description `sessionID`path Session.ID Required 

Operation ID `session.revert.commit`

get `/api/experimental/session/{sessionID}/context/usage`Get session context usage Experimental: may change without compatibility guarantees. Compute per-step provider-delta context occupancy and bucket breakdown for a session's active epoch.

Parameter In Type Required Description `sessionID`path Session.ID Required `topItems`query string Optional Maximum number of top items returned per bucket (1-50). Defaults to 12. `includeText`query "true" | "false" Optional When true, include verbatim text/JSON bodies on prompt.system[] and prompt.tools[] entries. Defaults to false. 

Operation ID `experimental.session.contextUsage`

get `/api/session/{sessionID}/context`Get session context Retrieve the active context messages for a session (all messages after the last compaction).

Parameter In Type Required Description `sessionID`path Session.ID Required 

Operation ID `session.context`

get `/api/session/{sessionID}/diff`Diff session turns Structured per-file diffs of the files a turn changed. A turn runs from the first prompt after the session was last idle until its next idle marker, so prompts steered in while it was busy belong to the same turn; `to` extends the range through a later turn. Compares the range's first recorded snapshot with its last; a step still running in the active session compares against the working copy. Ranges that span a location change are rejected. In sessions without any idle marker, a prompt's turn spans until the next user message.

Parameter In Type Required Description `sessionID`path Session.ID Required `from`query Session.Message.ID Optional User message whose turn to diff. Defaults to the turn of the newest user message. `to`query Session.Message.ID Optional Later user message whose turn ends the range. Defaults to the turn of `from` alone. `context`query string Optional Unchanged lines around each hunk. Omit for full-file patches. 

Operation ID `session.diff`

get `/api/session/{sessionID}/inbox`List session inbox List user, synthetic, compaction and move items not yet delivered to the agent, oldest first. Delivered user and synthetic items move to session.message.list.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Operation ID `session.inbox.list`

patch `/api/session/{sessionID}/inbox/{inboxID}`Update inbox item Change a pending inbox item's delivery mode. Steering wakes session execution.

Request body Type Required Description `application/json`object Required 

Operation ID `session.inbox.update`

delete `/api/session/{sessionID}/inbox/{inboxID}`Cancel inbox input Cancel an inbox item that has not yet been delivered. Unavailable items are a no-op.

Operation ID `session.inbox.cancel`

get `/api/experimental/session/{sessionID}/instructions/entries`List instruction entries List API-managed instruction entries attached to the session.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Operation ID `experimental.session.instructions.entry.list`

put `/api/experimental/session/{sessionID}/instructions/entries/{key}`Put instruction entry Attach or replace one durable instruction entry. Changes announce as updates at the next step boundary.

Request body Type Required Description `application/json`object Required 

Operation ID `experimental.session.instructions.entry.put`

delete `/api/experimental/session/{sessionID}/instructions/entries/{key}`Remove instruction entry Remove one instruction entry; the removal is announced to the model at the next step boundary.

Operation ID `experimental.session.instructions.entry.remove`

post `/api/session/{sessionID}/generate`Generate text from session context Generate transient text from the current session context without mutating session history. Its tokens and cost count toward the session's totals.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Request body Type Required Description `application/json`object Required 

Operation ID `session.generate`

get `/api/experimental/session/{sessionID}/log`Read the session log Experimental durable session event log. Reads events after an exclusive aggregate sequence and continues with live events when follow=true.

Parameter In Type Required Description `sessionID`path Session.ID Required `after`query string Optional Only return events after this sequence number. `follow`query "true" | "false" Optional Set to true to keep the stream open and send live events after the stored ones. 

Operation ID `experimental.session.log`

post `/api/session/{sessionID}/interrupt`Interrupt session execution Stop the session's agent if it is running in this server process; interrupted=false means nothing was running. With resume=true it continues with pending steer items, compaction and moves, while queued messages keep waiting.

Parameter In Type Required Description `sessionID`path Session.ID Required `resume`query "true" | "false" Optional Set to true to resume pending steering input and next-in-line control items after interrupting. 

Operation ID `session.interrupt`

post `/api/session/{sessionID}/background`Background blocking session tools Move active foreground backgroundable tools for this session into background observation. Idle requests are a no-op.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Operation ID `session.background`

get `/api/session/{sessionID}/message/{messageID}`Get session message Retrieve one message of the session by ID.

Operation ID `session.message.get`

get `/api/session/{sessionID}/form`List session forms Retrieve pending forms for a session.

Parameter In Type Required Description `sessionID`path string Required 

Operation ID `session.form.list`

post `/api/session/{sessionID}/form`Create session form Create a form for a session.

Parameter In Type Required Description `sessionID`path string Required 

Operation ID `session.form.create`

get `/api/session/{sessionID}/form/{formID}`Get session form Retrieve a form and its current state for a session.

Parameter In Type Required Description `sessionID`path string Required `formID`path Form.ID Required 

Operation ID `session.form.get`

delete `/api/session/{sessionID}/form/{formID}`Cancel form Cancel a pending form, optionally telling the asker why it was not answered.

Parameter In Type Required Description `sessionID`path string Required `formID`path Form.ID Required `message`query string Optional Why the form was not answered, passed on to the asker. 

Operation ID `session.form.cancel`

post `/api/session/{sessionID}/form/{formID}/reply`Reply to form Submit an answer to a pending form.

Parameter In Type Required Description `sessionID`path string Required `formID`path Form.ID Required 

Request body Type Required Description `application/json`Form.Reply Required 

Operation ID `session.form.reply`

put `/api/session/{sessionID}/environment`Set session environment Replace the process environment used by local shell commands for this session.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Request body Type Required Description `application/json`object Required 

Operation ID `session.environment`

post `/api/session/{sessionID}/view`View session Mark the idle transition observed by the viewer as viewed.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Request body Type Required Description `application/json`object Required 

Operation ID `session.view`

get `/api/session/{sessionID}/message`Get session messages List a session's messages, optionally filtered by type. Follow cursor.next or cursor.previous with the same type filter. Items still in the inbox aren't included.

Parameter In Type Required Description `sessionID`path Session.ID Required `limit`query string Optional Maximum number of messages to return. When omitted, the endpoint returns its default page size. `order`query "asc" | "desc" Optional Message order for the first page. Use desc for newest first or asc for oldest first. `cursor`query string Optional Opaque pagination cursor returned as cursor.previous or cursor.next in the previous response. Do not combine with order. `type`query "agent-switched" | "model-switched" | "location-switched" | "user" | "synthetic" | "system" | "skill" | "shell" | "assistant" | "compaction" | "idle" Optional Filter by message type before pagination. When omitted, all message types are returned. Pass the same type when following cursors. 

Operation ID `session.message.list`

Model Experimental model routes.

get `/api/model`List models Retrieve the current snapshot of available models of the requested types, chat by default, ordered by release date within each type. The snapshot may precede initial plugin settlement.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. `types`query Model.Type  | Model.Type []Optional Only list models of these types. Defaults to chat, the only type offered for sessions. 

Operation ID `model.list`

get `/api/model/default`Get default model Retrieve the model used when a session has no explicit model selection.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `model.default`

Generate Experimental one-shot generation routes.

post `/api/experimental/generate/text`Generate text Run one stateless model generation using the server's base configuration and return the assistant text. Uses the base configuration's default model when none is specified.

Request body Type Required Description `application/json`object Required 

Operation ID `experimental.generate.text`

post `/api/experimental/generate`Generate text (deprecated path) Deprecated alias of POST /api/experimental/generate/text.

Request body Type Required Description `application/json`object Required 

Operation ID `experimental.generate.textLegacy`

post `/api/experimental/generate/image`Generate images Generate or edit images with an image model using the server's base configuration and return them as base64. Stateless: nothing is stored.

Operation ID `experimental.generate.image`

post `/api/experimental/generate/speech`Generate speech Speak text with a speech model using the server's base configuration and stream the audio back as the provider makes it, with the format's media type, such as audio/mpeg for mp3. Stateless: nothing is stored.

Operation ID `experimental.generate.speech`

post `/api/experimental/generate/transcription`Transcribe audio Transcribe base64 audio, such as audio/wav, audio/mpeg or audio/webm, with a transcription model using the server's base configuration and return the text. Stateless: nothing is stored. Experimental: may change without compatibility guarantees.

Operation ID `experimental.generate.transcription`

post `/api/experimental/generate/video`Create a video generation Submit a video job to a video model using the server's base configuration and return its ID once the provider accepted it. The server polls the job and stores the finished videos as blobs; read the job with GET /api/experimental/generate/video/:id and the video with GET /api/experimental/blob/:blobID/content. Experimental: may change without compatibility guarantees.

Operation ID `experimental.generate.video.create`

get `/api/experimental/generate/video/{id}`Read a video generation Read a video job: running, completed with its videos' blobs, or error with a reason. Jobs survive a server restart, which resumes polling running ones. A job is not found 24 hours after it finished, or once none of its blobs remain. Experimental: may change without compatibility guarantees.

Operation ID `experimental.generate.video.get`

post `/api/experimental/generate/decisions`Generate decisions Ask a decision model typed predicate, choice and score questions about the input and return one probability-bearing answer per question, in question order. Stateless: nothing is stored.

Operation ID `experimental.generate.decisions`

Voice Experimental server-brokered voice session routes.

get `/api/experimental/voice/models`List voice models List supported voice models, their transports, and whether the server has a usable API key for each provider.

Operation ID `experimental.voice.models`

post `/api/experimental/voice/session`Create voice session Create a server-brokered voice session using the server's configured provider credentials and return the WebRTC SDP answer or WebSocket ephemeral token.

Request body Type Required Description `application/json`object Required 

Operation ID `experimental.voice.session`

Provider Experimental provider routes.

get `/api/provider`List providers Retrieve active AI providers so clients can show provider availability and configuration.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `provider.list`

get `/api/provider/{providerID}`Get provider Retrieve a single AI provider so clients can inspect its availability and endpoint settings.

Parameter In Type Required Description `providerID`path Provider.ID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `provider.get`

Integration Integration discovery and authentication routes.

get `/api/integration`List integrations Retrieve available integrations and their authentication methods.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `integration.list`

get `/api/integration/{integrationID}`Get integration Retrieve one integration and its authentication methods.

Parameter In Type Required Description `integrationID`path Integration.ID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `integration.get`

post `/api/experimental/integration/wellknown`Add wellknown integration Discover and persist an experimental wellknown integration source.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Request body Type Required Description `application/json`object Required 

Operation ID `experimental.integration.wellknown.add`

post `/api/integration/{integrationID}/connect/key`Connect with key Run a key authentication method and store the resulting credential.

Parameter In Type Required Description `integrationID`path Integration.ID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Request body Type Required Description `application/json`object Required 

Operation ID `integration.connect.key`

post `/api/integration/{integrationID}/connect/external`Connect with external credentials Run an external authentication method and store a reference to its credential source.

Parameter In Type Required Description `integrationID`path Integration.ID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Request body Type Required Description `application/json`object Required 

Operation ID `integration.connect.external`

post `/api/integration/{integrationID}/connect/oauth`Begin OAuth connection Start an OAuth attempt and return the authorization details.

Parameter In Type Required Description `integrationID`path Integration.ID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Request body Type Required Description `application/json`object Required 

Operation ID `integration.oauth.connect`

get `/api/integration/{integrationID}/connect/oauth/{attemptID}`Get OAuth attempt status Poll the current status of an OAuth attempt.

Parameter In Type Required Description `integrationID`path Integration.ID Required `attemptID`path Integration.AttemptID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `integration.oauth.status`

delete `/api/integration/{integrationID}/connect/oauth/{attemptID}`Cancel OAuth connection Cancel an OAuth attempt and release its resources.

Parameter In Type Required Description `integrationID`path Integration.ID Required `attemptID`path Integration.AttemptID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `integration.oauth.cancel`

post `/api/integration/{integrationID}/connect/oauth/{attemptID}/complete`Complete OAuth connection Complete a code-based OAuth attempt and store the resulting credential. For an automatic attempt with `paste`, `code` is the redirect URL copied from the browser, and the result arrives through the attempt status.

Parameter In Type Required Description `integrationID`path Integration.ID Required `attemptID`path Integration.AttemptID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Request body Type Required Description `application/json`object Required 

Operation ID `integration.oauth.complete`

post `/api/integration/{integrationID}/connect/command`Begin command connection Start a command authentication attempt.

Parameter In Type Required Description `integrationID`path Integration.ID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Request body Type Required Description `application/json`object Required 

Operation ID `integration.command.connect`

get `/api/integration/{integrationID}/connect/command/{attemptID}`Get command attempt status Poll the current status and output of a command authentication attempt.

Parameter In Type Required Description `integrationID`path Integration.ID Required `attemptID`path Integration.AttemptID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `integration.command.status`

delete `/api/integration/{integrationID}/connect/command/{attemptID}`Cancel command connection Cancel a command authentication attempt and terminate its process.

Parameter In Type Required Description `integrationID`path Integration.ID Required `attemptID`path Integration.AttemptID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `integration.command.cancel`

MCP MCP server and resource routes.

get `/api/mcp`List MCP servers Retrieve configured MCP servers and their connection status.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `mcp.list`

put `/api/experimental/mcp/{server}`Add MCP server Add an MCP server at runtime or replace an existing one, connecting it immediately.

Parameter In Type Required Description `server`path string Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Request body Type Required Description `application/json`object Required 

Operation ID `experimental.mcp.add`

delete `/api/experimental/mcp/{server}`Remove MCP server Stop an MCP server and remove it from the runtime set until restart.

Parameter In Type Required Description `server`path string Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `experimental.mcp.remove`

post `/api/experimental/mcp/{server}/connect`Connect MCP server Connect an MCP server at runtime, overriding a disabled configuration until restart.

Parameter In Type Required Description `server`path string Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `experimental.mcp.connect`

post `/api/experimental/mcp/{server}/disconnect`Disconnect MCP server Disconnect an MCP server at runtime, removing its tools until reconnected.

Parameter In Type Required Description `server`path string Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `experimental.mcp.disconnect`

get `/api/mcp/resource`List MCP resources Retrieve resources and resource templates from connected MCP servers.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `mcp.resource.catalog`

post `/api/experimental/mcp/{server}/app/resource`Read MCP App resource Read a resource of an MCP server for its MCP App's view shown in a Session, such as the view's own ui:// document. Resources other than ui:// ones are asked for as the read_mcp_resource tool asks. Requires the mcp_apps flag. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `server`path string Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Request body Type Required Description `application/json`object Required 

Operation ID `experimental.mcp.app.resource`

post `/api/experimental/mcp/{server}/app/call`Call MCP tool from an MCP App Call a tool of an MCP server for its MCP App's view shown in a Session, asking for permission as the model's call of the tool would. Only tools the server lets its app call run; a failed call returns a result with isError. Requires the mcp_apps flag. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `server`path string Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Request body Type Required Description `application/json`object Required 

Operation ID `experimental.mcp.app.call`

post `/api/experimental/client-mcp/token`Create client MCP WebSocket token Create a short-lived single-use ticket for opening a client MCP WebSocket connection from a browser.

Parameter In Type Required Description `x-opencode-ticket`header string Optional Must be 1; requests without it are refused. `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. `name`query string Required Name of the MCP server the client hosts. 

Operation ID `experimental.mcp.client.token`

get `/api/experimental/client-mcp`Attach client MCP server Upgrade to a WebSocket over which the client hosts an MCP server named after `name`; its tools stay available while the socket is open. One JSON-RPC message per text frame. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. `name`query string Required Name of the MCP server the client hosts. `ticket`query string Optional Single-use ticket from experimental.mcp.client.token, which authorizes the connection without the usual credentials. 

Operation ID `experimental.mcp.client`

Credential get `/api/credential`List credentials List every stored integration credential, including its secret value.

Operation ID `credential.list`

post `/api/credential`Create credential Store an integration credential. It becomes the integration's active credential unless activate is false and the integration already has one. Fails with a conflict when the requested ID already exists, and with an invalid request when an `integration.connect` policy denies the integration.

Operation ID `credential.create`

patch `/api/credential/{credentialID}`Update credential Update a stored credential label.

Parameter In Type Required Description `credentialID`path Credential.ID Required 

Request body Type Required Description `application/json`object Required 

Operation ID `credential.update`

delete `/api/credential/{credentialID}`Remove credential Remove a stored integration credential.

Parameter In Type Required Description `credentialID`path Credential.ID Required 

Operation ID `credential.remove`

post `/api/credential/{credentialID}/activate`Activate credential Activate a stored integration credential.

Parameter In Type Required Description `credentialID`path Credential.ID Required 

Operation ID `credential.activate`

Project Project routes.

get `/api/project`List projects List known projects. Archived projects are excluded unless archived=true.

Parameter In Type Required Description `archived`query "true" | "false" Optional Set to true to include archived projects. 

Operation ID `project.list`

patch `/api/project/{projectID}`Update project Update the project canonical directory, display metadata, and workspace commands.

Parameter In Type Required Description `projectID`path Project.ID Required 

Request body Type Required Description `application/json`object Required 

Operation ID `project.update`

Location form routes.

get `/api/form`List pending forms Retrieve pending forms for a location.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `form.list`

Permission Experimental permission routes.

get `/api/permission/request`List pending permission requests Retrieve pending permission requests for a location.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `permission.request.list`

get `/api/permission/saved`List saved permissions Retrieve saved permissions, optionally filtered by project.

Parameter In Type Required Description `projectID`query Project.ID Optional Project whose saved permissions to list. Defaults to the project of the requested location. 

Operation ID `permission.saved.list`

patch `/api/permission/saved/{id}`Update saved permission Change the action or resource of a saved permission. Fails with a conflict when the project already has a saved permission with the same action and resource.

Request body Type Required Description `application/json`object Required 

Operation ID `permission.saved.update`

delete `/api/permission/saved/{id}`Remove saved permission Remove a saved permission by ID.

Operation ID `permission.saved.remove`

get `/api/session/{sessionID}/permission`List session permission requests Retrieve pending permission requests owned by a session.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Operation ID `session.permission.list`

post `/api/session/{sessionID}/permission`Create permission request Evaluate and, when approval is required, create a permission request for a session.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Request body Type Required Description `application/json`object Required 

Operation ID `session.permission.create`

get `/api/session/{sessionID}/permission/{requestID}`Get permission request Retrieve a pending permission request owned by a session.

Operation ID `session.permission.get`

post `/api/session/{sessionID}/permission/{requestID}/reply`Reply to pending permission request Respond to a pending permission request owned by a session.

Request body Type Required Description `application/json`object Required 

Operation ID `session.permission.reply`

Filesystem Experimental location-scoped filesystem routes.

get `/api/fs/read/*`Read file Stream one file relative to the requested location with ETag, Last-Modified, and single-range HTTP Range support (206 Partial Content, 416 Range Not Satisfiable, and 304 Not Modified; multi-range and malformed Range headers fall back to 200).

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `fs.read`

get `/api/fs/list`List directory List direct children using an absolute path or a path relative to the requested location, including parents and siblings outside its directory. Entry paths remain relative to the requested location; listing does not switch locations.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. `path`query string Optional An absolute path or a path relative to the requested location. Defaults to the location directory. 

Operation ID `fs.list`

get `/api/fs/find`Find files Find recursively ranked filesystem entries relative to the requested location.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. `query`query string Required `type`query "file" | "directory" Optional `limit`query string Optional 

Operation ID `fs.find`

post `/api/experimental/fs/write`Write file Write the raw request body to an absolute path or a path relative to the requested location, creating parent directories, and return the resolved absolute path. Unlike read, the target is not confined to the location. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. `path`query string Required An absolute path or a path relative to the requested location. Missing parent directories are created. 

Request body Type Required Description `application/octet-stream`string<binary> Required 

Operation ID `experimental.fs.write`

post `/api/experimental/fs/watch`Watch file Watch one file relative to the requested location for 24 hours, publishing filesystem.changed on that location when it changes. Watching an already watched file resets its expiry. Paths follow read confinement. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Request body Type Required Description `application/json`object Required 

Operation ID `experimental.fs.watch`

delete `/api/experimental/fs/watch`Unwatch file Stop watching one file relative to the requested location. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Request body Type Required Description `application/json`object Required 

Operation ID `experimental.fs.unwatch`

Command Experimental command routes.

get `/api/command`List commands Retrieve currently registered commands.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `command.list`

Skill Experimental skill routes.

get `/api/skill`List skills Retrieve currently registered skills.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `skill.list`

Experimental get `/api/experimental/skill/{skillID}/file/*`Read skill file Read one file of a skill, loading it when the skill serves it on demand. SKILL.md returns the body without frontmatter. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `skillID`path Skill.ID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `experimental.skill.file`

get `/api/experimental/media/{hash}`Read media blob Read a content-addressed media blob by SHA-256 hash with immutable Cache-Control, ETag, and 304 Not Modified support. Only blobs a stored message or inbox item still references are served. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `hash`path MediaHash Required 

Operation ID `experimental.media.get`

get `/api/experimental/blob`List blobs List stored blobs newest first, one session's or every blob, or those whose mime type starts with a prefix. Use cursor.next or cursor.previous to move through the pages. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `sessionID`query Session.ID Optional Only blobs made in this session. `mime`query string Optional Only blobs whose mime type starts with this, matched case-sensitively: video/ for every video, image/png for PNGs. `limit`query string Optional Maximum number of blobs to return. Defaults to 50. `cursor`query Blob.ListCursor Optional Opaque cursor from a previous page's cursor.next or cursor.previous. It carries that page's filter, so sessionID and mime are ignored. 

Operation ID `experimental.blob.list`

post `/api/experimental/blob`Create blob Store the raw request body as a new blob. Its type is read from its first bytes, falling back to the request's content-type; an image's or video's size and a video's length are read from its headers. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `name`query string Optional A display name, such as the file name. `sessionID`query Session.ID Optional The session the blob belongs with. A label only: deleting the session keeps the blob. 

Request body Type Required Description `application/octet-stream`string<binary> Required 

Operation ID `experimental.blob.create`

get `/api/experimental/blob/{blobID}`Get blob Read a stored blob's info. Its bytes are at /content. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `blobID`path Blob.ID Required 

Operation ID `experimental.blob.get`

patch `/api/experimental/blob/{blobID}`Update blob Change a blob's name or metadata. Its bytes, and what was read from them, never change. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `blobID`path Blob.ID Required 

Operation ID `experimental.blob.update`

delete `/api/experimental/blob/{blobID}`Delete blob Delete a blob and its bytes. Returns 409 if it is still referenced by a session. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `blobID`path Blob.ID Required 

Operation ID `experimental.blob.remove`

get `/api/experimental/blob/{blobID}/content`Read blob content Stream a stored blob's bytes, such as a generated video, with single byte Range, ETag and 304 Not Modified support. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `blobID`path Blob.ID Required 

Operation ID `experimental.blob.content`

get `/api/experimental/browser/tunnel`Open a browser attachment binary stream tunnel Upgrade to a binary WebSocket carrying multiplexed TCP streams for one live desktop browser attachment. Requires a short-lived, single-use attachment-bound ticket in the x-opencode-browser-ticket header minted through authenticated browser RPC. Never accepts a session ID or browser cookie alone. Experimental: may change without compatibility guarantees.

Operation ID `experimental.browser.tunnel`

get `/api/experimental/automation`List automations List automations, oldest first. Experimental: may change without compatibility guarantees. Set automations to false in the directory's config to disable access.

Parameter In Type Required Description `sessionID`query Session.ID Optional Only automations created by this Session. `directory`query string Optional Only automations in the project that owns this directory. 

Operation ID `experimental.automation.list`

post `/api/experimental/automation`Create automation Create an automation that sends a prompt, runs a Code Mode program, or runs a shell command at a time, every interval, or on a cron. Creating an MCP event watch requires the automation_create tool in a local session; a session ID over HTTP is not a watch authorization. Experimental: may change without compatibility guarantees. Set automations to false in the directory's config to disable access.

Operation ID `experimental.automation.create`

get `/api/experimental/automation/{automationID}`Get automation Read one automation. Experimental: may change without compatibility guarantees. Set automations to false in the directory's config to disable access.

Parameter In Type Required Description `automationID`path Automation.ID Required 

Operation ID `experimental.automation.get`

patch `/api/experimental/automation/{automationID}`Update automation Update an automation in place, keeping its id, session, run count, and omitted fields. A new trigger or expires reactivates a done automation (a paused one stays paused), and runs in progress finish with the old settings. Updating an MCP event watch requires the automation_update tool in a local session. Experimental: may change without compatibility guarantees. Set automations to false in the directory's config to disable access.

Parameter In Type Required Description `automationID`path Automation.ID Required 

Operation ID `experimental.automation.update`

delete `/api/experimental/automation/{automationID}`Delete automation Delete an automation. Experimental: may change without compatibility guarantees. Set automations to false in the directory's config to disable access.

Parameter In Type Required Description `automationID`path Automation.ID Required 

Operation ID `experimental.automation.delete`

post `/api/experimental/automation/{automationID}/pause`Pause automation Stop an automation from running until it is resumed. Experimental: may change without compatibility guarantees. Set automations to false in the directory's config to disable access.

Parameter In Type Required Description `automationID`path Automation.ID Required 

Operation ID `experimental.automation.pause`

post `/api/experimental/automation/{automationID}/resume`Resume automation Resume a paused automation. A missed `at` runs once; repeating timers resume at their next slot. Event watches request replay from their saved cursor. Experimental: may change without compatibility guarantees. Set automations to false in the directory's config to disable access.

Parameter In Type Required Description `automationID`path Automation.ID Required 

Operation ID `experimental.automation.resume`

post `/api/experimental/automation/{automationID}/run`Run automation now Run an active timer automation once now. Its schedule stays as it was, so it still runs at its next slot. Event automations run only when their event arrives. Experimental: may change without compatibility guarantees. Set automations to false in the directory's config to disable access.

Parameter In Type Required Description `automationID`path Automation.ID Required 

Operation ID `experimental.automation.run`

get `/api/experimental/artifacts/providers`List artifact providers Return active artifact providers and default. Experimental: needs experimental.artifacts in the Location's config and may change without notice.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `experimental.artifacts.providers`

get `/api/experimental/artifacts`List artifacts List published artifacts, newest update first. Experimental: needs experimental.artifacts in the Location's config and may change without notice.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. `sessionID`query Session.ID Optional `provider`query string Optional 

Operation ID `experimental.artifacts.list`

post `/api/experimental/artifacts`Create artifact Publish a new artifact through the selected or default artifact provider. Experimental: needs experimental.artifacts in the Location's config and may change without notice.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `experimental.artifacts.create`

get `/api/experimental/artifacts/{artifactID}`Read artifact Read an artifact's metadata and file contents. Experimental: needs experimental.artifacts in the Location's config and may change without notice.

Parameter In Type Required Description `artifactID`path Artifact.ID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `experimental.artifacts.get`

patch `/api/experimental/artifacts/{artifactID}`Update artifact Replace an artifact's files at the same ID and URL. Experimental: needs experimental.artifacts in the Location's config and may change without notice.

Parameter In Type Required Description `artifactID`path Artifact.ID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `experimental.artifacts.update`

delete `/api/experimental/artifacts/{artifactID}`Delete artifact Remove an artifact and its stored files. Experimental: needs experimental.artifacts in the Location's config and may change without notice.

Parameter In Type Required Description `artifactID`path Artifact.ID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `experimental.artifacts.delete`

get `/api/experimental/artifacts/{artifactID}/view/*`View local artifact Serve HTML and static files from the local provider. Experimental: needs experimental.artifacts in the Location's config and may change without notice.

Parameter In Type Required Description `artifactID`path Artifact.ID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `experimental.artifacts.view`

get `/api/experimental/secret`List environment secrets List stored environment secret metadata (names, scopes, timestamps). Secret values are never returned. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `projectID`query Project.ID Optional Optional project ID to include project-scoped secrets alongside global secrets. `scope`query EnvSecret.Scope Optional Optional scope filter: global or project. 

Operation ID `experimental.secret.list`

put `/api/experimental/secret`Set environment secret Create or rotate a write-only environment secret in global or project scope. Experimental: may change without compatibility guarantees.

Operation ID `experimental.secret.set`

delete `/api/experimental/secret`Remove environment secret Delete a stored environment secret by name and scope. Experimental: may change without compatibility guarantees.

Operation ID `experimental.secret.remove`

get `/api/experimental/job`List background jobs List active and unconsumed background jobs, optionally filtered by owning session, descendants, or kind. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `sessionID`query Session.ID Optional Filter to background jobs owned by this session. `kind`query Job.Kind Optional Filter by background job kind. `status`query Job.Status Optional Filter by job status (running, completed, error, or cancelled). `descendants`query "true" | "false" Optional When sessionID is set, also include background jobs owned by child and nested subagent sessions. 

Operation ID `experimental.job.list`

post `/api/experimental/job/{id}/cancel`Cancel background job Cancel a running background job, interrupting the work it started. Cancelling a job that already finished does nothing. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `id`path string Required 

Operation ID `experimental.job.cancel`

get `/api/experimental/machine/link`Connect a machine Upgrade to a WebSocket that carries a machine's link to this server: binary messages only, each at most 65,535 bytes. It takes no server password. The link's own handshake, which starts with the machine's first message, is the only way in: it admits a key this server has paired or a valid join string, and closes the socket on anything else without saying why. Behind the machines flag; without it the route does not exist. Experimental: may change without compatibility guarantees.

Operation ID `experimental.machine.link`

get `/api/experimental/machine`List machines List known machines and the status of each. Behind the machines flag. Experimental: may change without compatibility guarantees.

Operation ID `experimental.machine.list`

post `/api/experimental/machine`Add or invite a machine Add a machine by name if it does not exist, then create a single-use join string carrying the given reach addresses. Behind the machines flag. Experimental: may change without compatibility guarantees.

Operation ID `experimental.machine.add`

delete `/api/experimental/machine/{name}`Remove a machine Forget a machine by name, closing any live link and revoking its key. Behind the machines flag. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `name`path string Required 

Operation ID `experimental.machine.remove`

post `/api/experimental/machine/{name}/update`Update a machine's worker Ask an online machine's worker to update itself to a version, fetched and verified from its own update source, and return its first answer. `drain` (the default) waits for running commands and port forwards to finish; `force` stops them. The machine lists the new version once it reconnects. An invalid version is a 400 InvalidRequestError, a worker that refuses is a 409 ConflictError, and an offline machine or one that does not answer is a 503 ServiceUnavailableError. Behind the machines flag. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `name`path string Required 

Operation ID `experimental.machine.update`

post `/api/experimental/machine/file/ticket`Create a machine file URL Create a read URL for one machine path that media elements can load without credentials. With a server password it carries a ticket valid for an hour, across any number of range requests, for that exact path only; changing the password revokes it. A path that is not a machine path is a 400 InvalidRequestError; the machine need not be online. Behind the machines flag. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `path`query string Required A machine or workspace path, absolute or from its home: `gpu:/work/a.png`, `gpu:~/a.png`, `win:C:/Users/a.png`, `wrk_…:/workspace/a.png`. 

Operation ID `experimental.machine.file.ticket`

get `/api/experimental/machine/file/read`Read a machine file Stream one file on a paired machine or in a workspace with the same ETag, Last-Modified and single-range support as fs.read. A workspace is woken by the read. A relative path is a 400 InvalidRequestError, a ticket that is invalid, expired or for another path a 401 UnauthorizedError, a file the machine may not open a 403 ForbiddenError, an unknown machine or workspace or a missing file a 404, any other refusal by the machine a 409 ConflictError with its reason, and an offline machine or a workspace that cannot be woken a 503 ServiceUnavailableError. Behind the machines flag. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `path`query string Required A machine or workspace path, absolute or from its home: `gpu:/work/a.png`, `gpu:~/a.png`, `win:C:/Users/a.png`, `wrk_…:/workspace/a.png`. `ticket`query string Optional A ticket from experimental.machine.file.ticket for this exact path, which authorizes the read without the usual credentials. 

Operation ID `experimental.machine.file.read`

get `/api/experimental/machine/file/list`List a machine directory List the files and directories directly in a directory on a paired machine or in a workspace, directories first. A symlink is listed as what it points to, and a dangling one is left out. Errors as in file.read. Behind the machines flag. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `path`query string Required A machine or workspace path, absolute or from its home: `gpu:/work/a.png`, `gpu:~/a.png`, `win:C:/Users/a.png`, `wrk_…:/workspace/a.png`. 

Operation ID `experimental.machine.file.list`

get `/api/experimental/push`Get push settings List the registered phones with their choices, bells and pauses, the server-wide pause and the shared session bells. Never returns callback URLs or keys. Experimental: may change without compatibility guarantees.

Operation ID `experimental.push.get`

put `/api/experimental/push/device/{deviceID}`Register a phone Register or renew a phone's relay callback URL and public key, and answer with the server's public key for it. Keeps the phone's pause, session bells and, unless given, its level. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `deviceID`path Push.DeviceID Required 

Request body Type Required Description `application/json`Push.Register Required 

Operation ID `experimental.push.device.register`

patch `/api/experimental/push/device/{deviceID}`Update a phone Pause or resume notifications to one phone, or change the level it gets by default. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `deviceID`path Push.DeviceID Required 

Operation ID `experimental.push.device.update`

delete `/api/experimental/push/device/{deviceID}`Remove a phone Stop sending notifications to a phone. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `deviceID`path Push.DeviceID Required 

Operation ID `experimental.push.device.remove`

put `/api/experimental/push/device/{deviceID}/session/{sessionID}`Set a phone's session bell Choose what one phone gets for one session. Experimental: may change without compatibility guarantees.

Request body Type Required Description `application/json`Push.Bell Required 

Operation ID `experimental.push.device.session.set`

delete `/api/experimental/push/device/{deviceID}/session/{sessionID}`Clear a phone's session bell Let one phone follow the shared bell or its default for one session again. Experimental: may change without compatibility guarantees.

Operation ID `experimental.push.device.session.remove`

put `/api/experimental/push/session/{sessionID}`Set a session bell Choose what every phone gets for one session. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Request body Type Required Description `application/json`Push.Bell Required 

Operation ID `experimental.push.session.set`

delete `/api/experimental/push/session/{sessionID}`Clear a session bell Let every phone follow its default for one session again. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `sessionID`path Session.ID Required 

Operation ID `experimental.push.session.remove`

put `/api/experimental/push/settings`Pause all notifications Pause or resume notifications to every phone. Experimental: may change without compatibility guarantees.

Request body Type Required Description `application/json`Push.Settings Required 

Operation ID `experimental.push.settings.set`

post `/api/experimental/space/write`Write values Commit 1 to 1024 changes, across any spaces, in one transaction, their values at most 1 MiB of UTF-8 in total. A string value sets the space's key, replacing any previous value; null deletes it, and deleting an unset key changes nothing. In request order, each change that changes a key takes its space's next revision and goes to that space's subscribers as its own experimental.space.updated or experimental.space.deleted event, so a key that appears twice keeps its last value. Values are client-defined, such as JSON text, and sent back unchanged. Returns each space's revision after the write, in the order the spaces first appear. To follow a space, a client opens /api/event and reads its stream ID from server.connected, syncs with experimental.space.sync until no space has a `next` or is left without a page, then subscribes the stream with the saved cursor through experimental.space.subscribe and applies the stream's events in order. On experimental.space.resync it syncs and subscribes that space again; after a reconnect it subscribes again with its latest cursor. Experimental: may change without compatibility guarantees.

Request body Type Required Description `application/json`object Required 

Operation ID `experimental.space.write`

post `/api/experimental/space/sync`Sync spaces Read one page for each of 1 to 100 distinct spaces, in request order, with at most 500 keys across all pages: a snapshot page, or a delta of the keys changed and deleted since the cursor. A delta whose deletions were purged comes back as a snapshot. Apply a delta page at once; apply a snapshot page's entries at once, and remove the keys none of the snapshot's pages held after its last one, the page without `next` or the one before a delta. Once the 500 keys are used up, the remaining spaces get no page: sync them again with the same cursor, together with the `next` of the pages that have one. To follow a space, a client opens /api/event and reads its stream ID from server.connected, syncs with experimental.space.sync until no space has a `next` or is left without a page, then subscribes the stream with the saved cursor through experimental.space.subscribe and applies the stream's events in order. On experimental.space.resync it syncs and subscribes that space again; after a reconnect it subscribes again with its latest cursor. Experimental: may change without compatibility guarantees.

Request body Type Required Description `application/json`object Required 

Operation ID `experimental.space.sync`

post `/api/experimental/space/subscribe`Subscribe stream Send 1 to 100 distinct spaces' changes to an open event stream, replacing any earlier subscription of those spaces on it: first the changes since each cursor as experimental.space.updated and experimental.space.deleted events in revision order, then every later change the same way, none missed or repeated. The catch-ups read at most 500 changes together, in request order: a space whose changes do not fit what is left, every space after they are used up, and one whose cursor is unusable get experimental.space.resync instead. To follow a space, a client opens /api/event and reads its stream ID from server.connected, syncs with experimental.space.sync until no space has a `next` or is left without a page, then subscribes the stream with the saved cursor through experimental.space.subscribe and applies the stream's events in order. On experimental.space.resync it syncs and subscribes that space again; after a reconnect it subscribes again with its latest cursor. Experimental: may change without compatibility guarantees.

Request body Type Required Description `application/json`object Required 

Operation ID `experimental.space.subscribe`

post `/api/experimental/space/unsubscribe`Unsubscribe stream Stop sending these 1 to 100 distinct spaces' changes to an open event stream, including a catch-up still going out. Spaces it does not follow are ignored. To follow a space, a client opens /api/event and reads its stream ID from server.connected, syncs with experimental.space.sync until no space has a `next` or is left without a page, then subscribes the stream with the saved cursor through experimental.space.subscribe and applies the stream's events in order. On experimental.space.resync it syncs and subscribes that space again; after a reconnect it subscribes again with its latest cursor. Experimental: may change without compatibility guarantees.

Request body Type Required Description `application/json`object Required 

Operation ID `experimental.space.unsubscribe`

post `/api/experimental/space/reset`Reset revisions Replace the epoch, so every client's saved cursor becomes unusable and its next sync starts from a snapshot. A restored backup brings back its old epoch, and cursors issued after the backup would then get wrong deltas: after restoring one, call this before clients reconnect, and do not serve writes or subscribers until it has run. To follow a space, a client opens /api/event and reads its stream ID from server.connected, syncs with experimental.space.sync until no space has a `next` or is left without a page, then subscribes the stream with the saved cursor through experimental.space.subscribe and applies the stream's events in order. On experimental.space.resync it syncs and subscribes that space again; after a reconnect it subscribes again with its latest cursor. Experimental: may change without compatibility guarantees.

Operation ID `experimental.space.reset`

RPC Plugin RPC routes.

post `/api/rpc/{rpcID}/{method}`Call a plugin RPC Dispatch a method to the currently registered RPC at the requested location.

Parameter In Type Required Description `rpcID`path string Required `method`path string Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Request body Type Required Description `application/json`Rpc.Input Required 

Operation ID `rpc.call`

Event Experimental event stream routes.

get `/api/event`Subscribe to events Subscribe to native events and plugin RPC events across all server locations. Volatile by contract: a slow consumer overflows and fails the stream, and events during disconnection are missed.

Parameter In Type Required Description `types`query "location.shutdown" | "models-dev.refreshed" | "credential.updated" | "credential.switched" | "integration.updated" | "provider.updated" | "model.updated" | "agent.updated" | "session.created" | "session.agent.selected" | "session.model.selected" | "session.moved" | "session.renamed" | "session.metadata.updated" | "session.permissions" | "session.viewed" | "session.archived" | "session.unarchived" | "session.usage.updated" | "session.deleted" | "session.forked" | "session.inbox.delivered" | "session.inbox.enqueued" | "session.inbox.cancelled" | "session.inbox.delivery.changed" | "session.execution.started" | "session.execution.succeeded" | "session.execution.failed" | "session.execution.interrupted" | "session.instructions.updated" | "session.synthetic" | "session.skill.activated" | "session.shell.started" | "session.shell.ended" | "session.step.started" | "session.step.first-token" | "session.step.streamed" | "session.step.ended" | "session.step.failed" | "session.text.started" | "session.text.delta" | "session.text.ended" | "session.reasoning.started" | "session.reasoning.delta" | "session.reasoning.ended" | "session.tool.input.started" | "session.tool.input.delta" | "session.tool.input.ended" | "session.tool.called" | "session.tool.durable" | "session.tool.progress" | "session.tool.success" | "session.tool.failed" | "session.retry.scheduled" | "session.compaction.started" | "session.compaction.delta" | "session.compaction.ended" | "session.compaction.failed" | "session.revert.staged" | "session.revert.cleared" | "session.revert.committed" | "filesystem.changed" | "reference.updated" | "permission.asked" | "permission.replied" | "plugin.updated" | "project.updated" | "worktree.updated" | "worktree.resolved" | "command.updated" | "config.updated" | "skill.updated" | "pty.created" | "pty.updated" | "pty.exited" | "pty.deleted" | "persistent-pty.added" | "persistent-pty.removed" | "persistent-pty.updated" | "shell.created" | "shell.exited" | "shell.deleted" | "experimental.job.updated" | "form.created" | "form.replied" | "form.cancelled" | "websearch.updated" | "experimental.push.updated" | "artifact.updated" | "env_secret.updated" | "session.status" | "session.idle" | "tui.prompt.append" | "tui.command.execute" | "tui.toast.show" | "tui.session.select" | "installation.updated" | "installation.update-available" | "vcs.branch.updated" | "mcp.status.changed" | "mcp.resources.changed" | "experimental.mcp.event"  | string  | "location.shutdown" | "models-dev.refreshed" | "credential.updated" | "credential.switched" | "integration.updated" | "provider.updated" | "model.updated" | "agent.updated" | "session.created" | "session.agent.selected" | "session.model.selected" | "session.moved" | "session.renamed" | "session.metadata.updated" | "session.permissions" | "session.viewed" | "session.archived" | "session.unarchived" | "session.usage.updated" | "session.deleted" | "session.forked" | "session.inbox.delivered" | "session.inbox.enqueued" | "session.inbox.cancelled" | "session.inbox.delivery.changed" | "session.execution.started" | "session.execution.succeeded" | "session.execution.failed" | "session.execution.interrupted" | "session.instructions.updated" | "session.synthetic" | "session.skill.activated" | "session.shell.started" | "session.shell.ended" | "session.step.started" | "session.step.first-token" | "session.step.streamed" | "session.step.ended" | "session.step.failed" | "session.text.started" | "session.text.delta" | "session.text.ended" | "session.reasoning.started" | "session.reasoning.delta" | "session.reasoning.ended" | "session.tool.input.started" | "session.tool.input.delta" | "session.tool.input.ended" | "session.tool.called" | "session.tool.durable" | "session.tool.progress" | "session.tool.success" | "session.tool.failed" | "session.retry.scheduled" | "session.compaction.started" | "session.compaction.delta" | "session.compaction.ended" | "session.compaction.failed" | "session.revert.staged" | "session.revert.cleared" | "session.revert.committed" | "filesystem.changed" | "reference.updated" | "permission.asked" | "permission.replied" | "plugin.updated" | "project.updated" | "worktree.updated" | "worktree.resolved" | "command.updated" | "config.updated" | "skill.updated" | "pty.created" | "pty.updated" | "pty.exited" | "pty.deleted" | "persistent-pty.added" | "persistent-pty.removed" | "persistent-pty.updated" | "shell.created" | "shell.exited" | "shell.deleted" | "experimental.job.updated" | "form.created" | "form.replied" | "form.cancelled" | "websearch.updated" | "experimental.push.updated" | "artifact.updated" | "env_secret.updated" | "session.status" | "session.idle" | "tui.prompt.append" | "tui.command.execute" | "tui.toast.show" | "tui.session.select" | "installation.updated" | "installation.update-available" | "vcs.branch.updated" | "mcp.status.changed" | "mcp.resources.changed" | "experimental.mcp.event"  | string Optional Only send events of these types, plus the initial server.connected event. When omitted, all events are sent. 

Operation ID `event.subscribe`

PTY Experimental location-scoped PTY routes.

get `/api/pty`List PTY sessions List PTY sessions for a location, including exited sessions retained until removal.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `pty.list`

post `/api/pty`Create PTY session Create a pseudo-terminal session for a location.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Request body Type Required Description `application/json`object Required 

Operation ID `pty.create`

get `/api/pty/{ptyID}`Get PTY session Get one PTY session, including its exit code once exited.

Parameter In Type Required Description `ptyID`path Pty.ID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `pty.get`

put `/api/pty/{ptyID}`Update PTY session Update the title or viewport size of one PTY session.

Parameter In Type Required Description `ptyID`path Pty.ID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Request body Type Required Description `application/json`object Required 

Operation ID `pty.update`

delete `/api/pty/{ptyID}`Remove PTY session Terminate and remove one PTY session.

Parameter In Type Required Description `ptyID`path Pty.ID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `pty.remove`

post `/api/pty/{ptyID}/connect-token`Create PTY WebSocket token Create a short-lived single-use ticket for opening a PTY WebSocket connection.

Parameter In Type Required Description `ptyID`path Pty.ID Required `x-opencode-ticket`header string Optional Must be 1; requests without it are refused. `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `pty.connect.token`

get `/api/pty/{ptyID}/connect`Connect to PTY session Establish a WebSocket connection streaming PTY output and accepting terminal input.

Parameter In Type Required Description `ptyID`path Pty.ID Required `location[directory]`query string Optional Absolute path of the location directory. Omit to use the server's default location. `cursor`query string Optional Output offset to replay from. Use -1 to start at the current end; omit to replay all retained output. `ticket`query string Optional Single-use ticket from pty.connect.token, which authorizes the connection without the usual credentials. 

Operation ID `pty.connect`

Persistent PTY Prototype persistent PTY routes.

get `/api/experimental/session/{sessionID}/terminal/read`Read the session's most recently controlled terminal Read the last physical rows without changing selection or taking control. Omitted lines uses the live terminal height; larger counts include retained history. Blank rows are preserved. Screen dimensions and cursor remain relative to the live screen. Returns null when no current terminal exists. Selection is server-local and resets on restart. Experimental: may change without compatibility guarantees.

Parameter In Type Required Description `sessionID`path Session.ID Required `lines`query string Optional Number of trailing rows to read, up to 65535. Defaults to the live terminal height; larger counts include retained history. 

Operation ID `experimental.persistentPty.read`

get `/api/experimental/session/{sessionID}/terminal`Parameter In Type Required Description `sessionID`path Session.ID Required 

Operation ID `experimental.persistentPty.list`

post `/api/experimental/session/{sessionID}/terminal`Parameter In Type Required Description `sessionID`path Session.ID Required 

Operation ID `experimental.persistentPty.create`

post `/api/experimental/persistent-pty/shutdown`Operation ID `experimental.persistentPty.shutdown`

post `/api/experimental/persistent-pty/handoff`Operation ID `experimental.persistentPty.handoff`

get `/api/experimental/persistent-pty/{ptyID}`Parameter In Type Required Description `ptyID`path Pty.ID Required 

Operation ID `experimental.persistentPty.get`

put `/api/experimental/persistent-pty/{ptyID}`Resize when size is present and rename when title is present; a null title clears the user title so the shell's title shows again. Renaming fails with 501 while the terminal service predates renaming.

Parameter In Type Required Description `ptyID`path Pty.ID Required 

Operation ID `experimental.persistentPty.update`

delete `/api/experimental/persistent-pty/{ptyID}`Parameter In Type Required Description `ptyID`path Pty.ID Required 

Operation ID `experimental.persistentPty.remove`

get `/api/experimental/persistent-pty/{ptyID}/snapshot`Parameter In Type Required Description `ptyID`path Pty.ID Required 

Operation ID `experimental.persistentPty.snapshot`

post `/api/experimental/persistent-pty/{ptyID}/connect-token`Parameter In Type Required Description `ptyID`path Pty.ID Required `x-opencode-ticket`header string Optional Must be 1; requests without it are refused. 

Operation ID `experimental.persistentPty.connectToken`

get `/api/experimental/persistent-pty/{ptyID}/connect`Connect to a persistent PTY Stream persistent PTY output through the OpenCode server.

Parameter In Type Required Description `ptyID`path Pty.ID Required `attachment_id`query string Optional `cursor`query string Optional Output offset to replay from. Defaults to 0. `role`query string Optional Attach as controller (the default) or observer. `takeover`query string Optional Set to true to take over control of the terminal. `input_protocol`query string Optional Set to 1 to send framed input messages instead of raw terminal input. `ticket`query string Optional Single-use ticket from experimental.persistentPty.connectToken, which authorizes the connection without the usual credentials. 

Operation ID `experimental.persistentPty.connect`

Shell Location-scoped shell command routes.

get `/api/shell`List running shell commands List currently running shell commands for a location. Exited commands are not included.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `shell.list`

post `/api/shell`Run shell command Spawn one non-interactive shell command for a location. Combined stdout/stderr is captured to a file pageable via output.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Request body Type Required Description `application/json`object Required 

Operation ID `shell.create`

get `/api/shell/{id}`Get shell command Get one shell command, including its status and exit code once exited.

Parameter In Type Required Description `id`path Shell.ID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `shell.get`

delete `/api/shell/{id}`Remove shell command Terminate and remove one shell command and its retained output.

Parameter In Type Required Description `id`path Shell.ID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `shell.remove`

get `/api/shell/{id}/output`Read shell output Page through captured combined output by absolute byte cursor.

Parameter In Type Required Description `id`path Shell.ID Required `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. `cursor`query string Optional Byte offset to read from, such as the cursor of the previous page. Defaults to 0. `limit`query string Optional Maximum number of bytes to return. Defaults to 65536. 

Operation ID `shell.output`

Reference Location-scoped project references.

get `/api/reference`List references List references available in the requested location.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `reference.list`

Worktree Project-based worktree management routes.

get `/api/worktree`List worktrees Return the project's saved worktree inventory without loading configuration or running discovery.

Parameter In Type Required Description `projectID`query Project.ID Required 

Operation ID `worktree.list`

post `/api/worktree`Create worktree Load the project's canonical configuration, create a local worktree using its selected strategy, then run the project's setup script.

Operation ID `worktree.create`

delete `/api/worktree`Remove worktree Load the project's canonical configuration and remove a saved worktree using its recorded strategy.

Operation ID `worktree.remove`

post `/api/worktree/refresh`Refresh worktrees Load the project's canonical configuration, discover worktrees across known checkout roots using all available strategies, and reconcile saved state.

Request body Type Required Description `application/json`object Required 

Operation ID `worktree.refresh`

VCS Location-scoped version control routes.

post `/api/vcs/init`Initialize VCS repository Initialize a repository using the selected VCS provider in a markerless project's directory and refresh its location services. Omitting provider defaults to git; built-in git and hg providers support initialization. An unknown provider returns 400; a registered provider without init returns 501.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. `provider`query string Optional VCS provider to initialize. Defaults to git. 

Operation ID `vcs.init`

get `/api/vcs`VCS info Get current and default branch information for the requested location.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `vcs.get`

get `/api/vcs/base`VCS review base Infer a local review base from named branch creation history, or the repository default only when currently on that branch. Returns null before the first commit or when the provider lacks base metadata; ambiguous Git history requires an explicit base on diff requests.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `vcs.base`

get `/api/vcs/status`VCS status List uncommitted working-copy changes relative to the requested location.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `vcs.status`

get `/api/vcs/branch`VCS branches List local and remote branches available at the requested location.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. `search`query string Optional `limit`query string Optional 

Operation ID `vcs.branch.list`

get `/api/vcs/diff`VCS diff Diff HEAD to the working copy (working), the base merge-base to the working copy (branch), or the base merge-base to HEAD (committed). Omitting base preserves repository-default comparison; supplying it overrides the comparison without saving it.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. `mode`query Vcs.Mode Required `base`query string Optional `context`query string Optional `untracked`query Vcs.Untracked Optional 

Operation ID `vcs.diff`

Debug post `/api/debug/heap-dump`Write a heap snapshot Write a JavaScript heap snapshot of the server process into its log directory, or the requested directory, and return the server-local path once the file is complete. Pauses the server while the heap serializes and can temporarily increase its memory use. The snapshot can contain credentials, prompts, and file contents.

Parameter In Type Required Description `directory`query string Optional Absolute server-local directory to write the snapshot into, created when missing. Defaults to the server's log directory. 

Operation ID `debug.heapDump`

get `/api/debug/location`List loaded locations List locations currently loaded by the server.

Operation ID `debug.location.list`

delete `/api/debug/location`Evict a loaded location Dispose the requested location's cached services so its next use boots them fresh.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `debug.location.evict`

Migration get `/api/experimental/migration/v1`Get V1 migration status Return the progress of the V1 to V2 session history migration.

Operation ID `experimental.migration.v1.status`

Web search Location-scoped web search routes.

get `/api/websearch/provider`List web search providers Return the registered web search providers.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `websearch.providers`

post `/api/websearch`Search the web Run one web search through the selected provider. Specify a provider to override the configured default.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Request body Type Required Description `application/json`object Required 

Operation ID `websearch.query`

Usage Experimental usage limit routes.

get `/api/experimental/usage/limits`Get usage limits Return the OpenCode Go allowance and Console budgets of the OpenCode Console workspace the location is signed in to, or null when it isn't signed in.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `experimental.usage.limits`

Flag Experimental feature flag routes.

get `/api/experimental/flag`Get feature flags Experimental. Return the resolved feature flags the location's clients may act on, keyed by flag name. Flags not listed are off.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `experimental.flag.get`

Config Location-scoped configuration routes.

get `/api/config`Get configuration Return configuration documents and discovery sources for the requested location, from lowest to highest priority.

Parameter In Type Required Description `location`query object Optional Location to run the request in, sent as location[directory]. Omit to use the server's default location. 

Operation ID `config.get`

get `/api/config/shell`List available shells Return shells available to terminal and agent execution.

Operation ID `config.shells`

patch `/api/experimental/config`Update global configuration Patch supported fields in the highest-precedence global configuration document.

Request body Type Required Description `application/json`Config.Patch Required 

Operation ID `experimental.config.update`

Schemas The data types the operations above refer to.

`AbsolutePath`string `Agent.Color`string `Agent.ID`string `Agent.Info`object Field Type Required Description `id`Agent.ID Required `name`string Required `model`Model.Ref Optional `request`Provider.Request Required `system`string Optional `instructions`string  | object Optional `description`string Optional `mode`"subagent" | "primary" | "all" Required `hidden`boolean Required `color`Agent.Color Optional `steps`integer Optional `permissions`Permission.Ruleset Required 

`AgentNotFoundErrorEncoded`object Field Type Required Description `_tag`"AgentNotFoundError" Required `agentID`string Required `message`string Required 

`Artifact.Capability`"static" | "spa" | "server-code" | "sqlite" | "kv" | "blob" | "cron" | "durable-objects" `"static" | "spa" | "server-code" | "sqlite" | "kv" | "blob" | "cron" | "durable-objects"`

`Artifact.Content`object Field Type Required Description `info`Artifact.Info Required `files`object Required `omitted`object Required `source`"live" | "snapshot" Required 

`Artifact.CreateInput`object Field Type Required Description `title`string Required `files`object Required `entry`string Optional `provider`string Optional `visibility`Artifact.Visibility Optional `sessionID`Session.ID Optional 

`Artifact.ID`string `Artifact.Info`object `Artifact.Provider`object `Artifact.ProviderIDEncoded`string `Artifact.Time`object Field Type Required Description `created`number Required `updated`number Required 

`Artifact.UpdateInput`object Field Type Required Description `title`string Optional `files`object Required `entry`string Optional `sessionID`Session.ID Optional 

`Artifact.Visibility`"local" | "private" | "public" `"local" | "private" | "public"`

`ArtifactNotFoundErrorEncoded`object Field Type Required Description `_tag`"ArtifactNotFoundError" Required `artifactID`string Required `message`string Required 

`Automation.Action`Automation.Action.Prompt | Automation.Action.Code | Automation.Action.Shell `Automation.Action.Code`object Field Type Required Description `type`"code" Required `code`string Required `args`object Optional 

`Automation.Action.Prompt`object Field Type Required Description `type`"prompt" Required `prompt`string Required `to`Automation.Target Required 

`Automation.Action.Shell`object Field Type Required Description `type`"shell" Required `command`string Required 

`Automation.ActionInput`Automation.PromptActionInput | Automation.CodeActionInput | Automation.ShellActionInput `Automation.CodeActionInput`object Field Type Required Description `type`"code" Required `code`string Required Code Mode JavaScript run on each trigger with no model (32 KB output cap). Call tools statically as tools.<ns>.<tool>(...) or tools["ns-name"].tool(...); each is authorized once at creation to run unattended. A shell command still running at its timeout is stopped and the call throws; it never moves to the background. Receives input = { state, now, runs, args } (also globals): state starts null, now is epoch ms, runs counts earlier runs. Event triggers also receive input.event = { id, timestamp, data }; data follows the event type's payloadSchema. Return nothing, or { state?, done?, send? }. JSON state is kept for the next run; done: true stops. lastOutput shows the delivery target and any logs. Return at most one send per run. { send: { prompt } } steers the creating session; { send: { prompt, to: { subagent, model? } } } starts a permitted child that does not report back, where model "providerID/modelID" (or "providerID/modelID#variant") picks the child's model. No session IDs. Omit send to stay quiet. A rejected send commits neither state nor done. Example code string: if (runs < 2) return; return { done: true, send: { prompt: "Three checks elapsed. Review the build." } } `args`object Optional JSON passed to every run as input.args. 

`Automation.CreatePayload`object Field Type Required Description `sessionID`Session.ID Optional `directory`string Optional Where it runs when there is no Session. Defaults to the server user's home folder. `name`string Required A short label shown in lists. `trigger`Automation.Trigger Required `action`Automation.ActionInput Required `expires`string Optional When it stops for good: an instant, a wall-clock time in tz, or "in 8 hours". `timeout`string Optional Max run duration for code and shell only, like "10 minutes" (no limit if unset). `state`object Optional Initial JSON state (`input.state` for code actions). Defaults to `null`. 

`Automation.Duration`string A duration such as "90 seconds", "5 minutes" or "2 hours".

string 

`Automation.ID`string `Automation.Info`object `Automation.Outcome`"fired" | "late" | "skipped" | "disabled" | "failed" | "expired" `"fired" | "late" | "skipped" | "disabled" | "failed" | "expired"`

`Automation.PromptActionInput`object Field Type Required Description `type`"prompt" Required `prompt`string Required The message the target Session receives, with enough context to act on it without this conversation. `to`Automation.Target  & object Optional 

`Automation.ShellActionInput`object Field Type Required Description `type`"shell" Required `command`string Required The fixed shell command to run on each trigger without a model. 

`Automation.Status`"active" | "paused" | "done" `"active" | "paused" | "done"`

`Automation.Target`object | object `Automation.Trigger`Automation.Trigger.At | Automation.Trigger.Every | Automation.Trigger.Cron | Automation.Trigger.Event `Automation.Trigger.At`object Field Type Required Description `type`"at" Required `at`string Required An instant with an offset, a wall-clock time in tz such as "2026-10-27T09:00", or "in 10 minutes". `tz`string Optional IANA time zone. Defaults to the configured timezone, then the server's local zone. 

`Automation.Trigger.Cron`object Field Type Required Description `type`"cron" Required `cron`string Required `tz`string Optional IANA time zone. Defaults to the configured timezone, then the server's local zone. 

`Automation.Trigger.Event`object Field Type Required Description `type`"event" Required `server`string Required `event`string Required `args`object Optional 

`Automation.Trigger.Every`object Field Type Required Description `type`"every" Required `every`Automation.Duration Required `tz`string Optional IANA time zone. Defaults to the configured timezone, then the server's local zone. 

`Automation.Trigger_1`Automation.Trigger.At | Automation.Trigger.Every | Automation.Trigger.Cron | Automation.Trigger.Event `Automation.UpdatePayload`object Field Type Required Description `name`string Optional A short label shown in lists. `trigger`Automation.Trigger Optional `action`Automation.ActionInput Optional `expires`string  | false Optional When it stops for good: an instant, a wall-clock time in tz, "in 8 hours", or false to remove. `timeout`string  | false Optional Max run duration for code and shell only, like "10 minutes", or false to remove. `state`object Optional 

`AutomationNotFoundErrorEncoded`object Field Type Required Description `_tag`"AutomationNotFoundError" Required `automationID`string Required `message`string Required 

`Blob.Audio`object Field Type Required Description `type`"audio" Required `id`Blob.ID Required `sessionID`Session.ID  | null Optional The session the blob was made in. A label only: deleting the session keeps the blob. `mime`string Required `bytes`number Required `name`string  | null Optional `metadata`Blob.Metadata  | null Optional `time`object Required `durationMs`number  | null Optional Length in milliseconds, read from the bytes when stored. Missing when the headers don't say. 

`Blob.File`object Field Type Required Description `type`"file" Required `id`Blob.ID Required `sessionID`Session.ID  | null Optional The session the blob was made in. A label only: deleting the session keeps the blob. `mime`string Required `bytes`number Required `name`string  | null Optional `metadata`Blob.Metadata  | null Optional `time`object Required 

`Blob.ID`string A stored blob, such as a generated video or an uploaded image

string 

`Blob.Image`object Field Type Required Description `type`"image" Required `id`Blob.ID Required `sessionID`Session.ID  | null Optional The session the blob was made in. A label only: deleting the session keeps the blob. `mime`string Required `bytes`number Required `name`string  | null Optional `metadata`Blob.Metadata  | null Optional `time`object Required `size`Blob.Size  | null Optional Missing when the headers don't say. 

`Blob.Info`Blob.Image | Blob.Video | Blob.Audio | Blob.File `Blob.ListCursor`string Opaque pagination cursor returned as cursor.previous or cursor.next in the previous response.

string 

`Blob.ListResponse`object Field Type Required Description `data`Blob.Info []Required `cursor`object Required 

`Blob.Metadata`object `Blob.Size`object Display size in pixels, rotation applied, read from the bytes when stored

Field Type Required Description `width`number Required `height`number Required 

`Blob.UpdatePayload`object Field Type Required Description `name`string  | null Optional `metadata`Blob.Metadata  | null Optional Replaces the blob's metadata. At most 100 KB as JSON. 

`Blob.Video`object Field Type Required Description `type`"video" Required `id`Blob.ID Required `sessionID`Session.ID  | null Optional The session the blob was made in. A label only: deleting the session keeps the blob. `mime`string Required `bytes`number Required `name`string  | null Optional `metadata`Blob.Metadata  | null Optional `time`object Required `size`Blob.Size  | null Optional Missing when the headers don't say. `durationMs`number  | null Optional Length in milliseconds, read from the bytes when stored. Missing when the headers don't say. 

`BlobNotFoundErrorEncoded`object Field Type Required Description `_tag`"BlobNotFoundError" Required `blobID`string Required `message`string Required 

`Command.Info`object Field Type Required Description `name`string Required `description`string Optional 

`CommandExecutionErrorEncoded`object Field Type Required Description `_tag`"CommandExecutionError" Required `command`string Required `message`string Required 

`CommandNotFoundErrorEncoded`object Field Type Required Description `_tag`"CommandNotFoundError" Required `command`string Required `message`string Required 

`Config.AgentEncoded`object Field Type Required Description `model`Config.ModelShort  | object Optional `request`object Optional `system`string Optional `description`string Optional `mode`"subagent" | "primary" | "all" Optional `hidden`boolean Optional `color`string Optional `steps`integer Optional `disabled`boolean Optional `permissions`Permission.Ruleset Optional 

`Config.CommandEncoded`object Field Type Required Description `template`string Required `description`string Optional `agent`string Optional `model`Config.ModelShort  | object Optional `subagent`boolean Optional `subtask`boolean Optional Deprecated alias for subagent. 

`Config.Compaction.Percent`string `Config.DirectoryEncoded`object Field Type Required Description `type`"directory" Required `path`AbsolutePath Required 

`Config.DocumentEncoded`object `Config.Entry`Config.DocumentEncoded | Config.DirectoryEncoded `Config.Formatter.EntryEncoded`object Field Type Required Description `disabled`boolean Optional `command`string []Optional `environment`object Optional `extensions`string []Optional 

`Config.Identity.CommandEncoded`object Field Type Required Description `type`"command" Required `name`string Required Name shown in messages, such as Acme SSO. `command`string []Required Program and arguments that print a token: either the bare token, or JSON with "token" and an optional "expires_at" (ISO 8601 or Unix seconds). Runs on the machine running the opencode server. 

`Config.Identity.OidcEncoded`object Field Type Required Description `type`"oidc" Required `name`string Required Name of the sign-in, such as Acme SSO. Providers offer it as "Sign in with <name>" in /connect. `issuer`string Required OpenID Connect issuer URL. Its endpoints are discovered from /.well-known/openid-configuration. `client_id`string Required Client ID registered with the identity provider. `client_secret`string Optional `scope`string Optional `token`Config.Identity.Token Optional `callback_port`integer Optional `redirect_uri`string Optional 

`Config.Identity.Token`"access" | "id" Which token to send: "access" (default), the access token, or "id", the OpenID Connect ID token, for gateways that validate ID tokens.

`"access" | "id"`

`Config.InfoEncoded`object Field Type Required Description `$schema`string Optional `shell`string Optional `model`Config.ModelShort  | object Optional `default_agent`string Optional `update`"disable" | "notify" | "auto" Optional `share`"manual" | "auto" | "disabled" Optional `enterprise`object Optional `username`string Optional `timezone`string Optional `automations`boolean Optional `permissions`Permission.Ruleset Optional `policies`object []Optional `agents`object Optional `snapshots`boolean Optional `watcher`object Optional `formatter`boolean  | object Optional `lsp`boolean  | object Optional `media`object Optional `tool_output`object Optional `mcp`object Optional `compaction`object Optional `skills`string []Optional `commands`object Optional `instructions`string []Optional `references`object Optional `websearch`false  | ConfigWebSearch.InfoEncoded Optional `plugins`string  | Config.Plugin.EntryEncoded Optional `worktree`Config.Worktree Optional `warming`boolean  | Config.WarmingEncoded Optional `providers`object Optional `identities`object Optional `experimental`object Optional 

`Config.LSP.ServerEncoded`object Field Type Required Description `command`string []Required `extensions`string []Optional `disabled`boolean Optional `env`object Optional `initialization`object Optional 

`Config.Model.Capabilities`object `Config.Model.CostEncoded`object `Config.Model.Reasoning`object | object `Config.Model.Settings`object `Config.Model.VariantSettings`object `Config.ModelEncoded`object `Config.ModelShort`string `Config.Patch`object Field Type Required Description `shell`string  | null Optional `agents`object Optional `experimental`object Optional 

`Config.Plugin.EntryEncoded`object Field Type Required Description `package`string Required `options`object Optional 

`Config.Provider.Settings`object `Config.ProviderEncoded`object `Config.Reference.GitEncoded`object Field Type Required Description `repository`string Required `branch`string Optional `description`string Optional `hidden`boolean Optional 

`Config.Reference.LocalEncoded`object Field Type Required Description `path`string Required `description`string Optional `hidden`boolean Optional 

`Config.WarmingEncoded`object Field Type Required Description `prompt`string Optional `interval`"auto"  | string Optional `duration`string Optional 

`Config.Worktree`object Field Type Required Description `directory`string Required 

`ConfigShell.Option`object Field Type Required Description `path`string Required `name`string Required `acceptable`boolean Required 

`ConfigWebSearch.InfoEncoded`object Field Type Required Description `provider`"random"  | WebSearch.ID Required 

`ConflictErrorEncoded`object Field Type Required Description `_tag`"ConflictError" Required `message`string Required `resource`string  | null Optional 

`Connection.CredentialInfo`object Field Type Required Description `type`"credential" Required `id`Credential.ID Required `label`string Required `method`"key" | "oauth" | "external" Required `status`Connection.Status Optional `experimental`object Optional 

`Connection.EnvInfo`object Field Type Required Description `type`"env" Required `name`string Required `status`Connection.Status Optional 

`Connection.Info`Connection.CredentialInfo | Connection.EnvInfo `Connection.Status`object Field Type Required Description `status`"needs_auth" Required `message`string Required `url`string Optional 

`Credential.CreateInput`object `Credential.Entry`object `Credential.External`object Field Type Required Description `type`"external" Required `methodID`Integration.MethodID Required `metadata`object Optional 

`Credential.ID`string `Credential.Key`object Field Type Required Description `type`"key" Required `key`string Required `metadata`object Optional 

`Credential.OAuth`object Field Type Required Description `type`"oauth" Required `methodID`Integration.MethodID Required `refresh`string Required `access`string Required `expires`integer Required `metadata`object Optional 

`Credential.Value`Credential.OAuth | Credential.Key | Credential.External `EnvSecret.ID`string `EnvSecret.Name`string POSIX-style uppercase environment variable name (e.g. ELEVENLABS_API_KEY).

string 

`EnvSecret.Scope`"global" | "project" `EnvSecret.SetInput`object `EnvSecret.Summary`object `Event.ID`string `Event.Seq`integer `Event.VersionEncoded_c3ea984aceae`2 `Event.VersionEncoded_c77c5abcb68d`1 `EventLog.Synced`object Marker emitted once when a log read reaches its captured watermark. The reader holds every event committed at or below seq.

Field Type Required Description `type`"log.synced" Required `aggregateID`string Required `seq`Event.Seq Optional 

`FileDiff.Info`object Field Type Required Description `file`string Required `patch`string Required `additions`integer Required `deletions`integer Required `status`"added" | "deleted" | "modified" Required `more`true Optional 

`FileNotFoundErrorEncoded`object Field Type Required Description `_tag`"FileNotFoundError" Required `path`string Required `message`string Required 

`FileSystem.Entry`object Field Type Required Description `path`RelativePath Required `type`"file" | "directory" Required 

`FileSystem.Write`object `ForbiddenErrorEncoded`object Field Type Required Description `_tag`"ForbiddenError" Required `message`string Required 

`Form.Answer`object `Form.Answer_1`object `Form.BooleanField`object Field Type Required Description `key`string Required `title`string Optional `description`string Optional `required`boolean Optional `hidden`boolean Optional `when`Form.When []Optional `type`"boolean" Required `default`boolean Optional 

`Form.BooleanField_1`object Field Type Required Description `key`string Required `title`string Optional `description`string Optional `required`boolean Optional `hidden`boolean Optional `when`Form.When_1 []Optional `type`"boolean" Required `default`boolean Optional 

`Form.CreatePayload`object `Form.Detail`object `Form.ExternalField`object Field Type Required Description `key`string Required `type`"external" Required `url`string Required `title`string Optional `description`string Optional 

`Form.Field`Form.StringField | Form.NumberField | Form.IntegerField | Form.BooleanField | Form.MultiselectField | Form.ExternalField `Form.Field_1`Form.StringField_1 | Form.NumberField_1 | Form.IntegerField_1 | Form.BooleanField_1 | Form.MultiselectField_1 | Form.ExternalField `Form.Fields`Form.Field[] `Form.Fields_1`Form.Field_1[] `Form.ID`string `Form.Info`object `Form.Info_1`object `Form.IntegerField`object Field Type Required Description `key`string Required `title`string Optional `description`string Optional `required`boolean Optional `hidden`boolean Optional `when`Form.When []Optional `type`"integer" Required `minimum`number  | "Infinity" | "-Infinity" | "NaN" Optional `maximum`number  | "Infinity" | "-Infinity" | "NaN" Optional `default`number  | "Infinity" | "-Infinity" | "NaN" Optional 

`Form.IntegerField_1`object Field Type Required Description `key`string Required `title`string Optional `description`string Optional `required`boolean Optional `hidden`boolean Optional `when`Form.When_1 []Optional `type`"integer" Required `minimum`number  | "NaN" | "Infinity" | "-Infinity" Optional `maximum`number  | "NaN" | "Infinity" | "-Infinity" Optional `default`number  | "NaN" | "Infinity" | "-Infinity" Optional 

`Form.Metadata`object `Form.MultiselectField`object Field Type Required Description `key`string Required `title`string Optional `description`string Optional `required`boolean Optional `hidden`boolean Optional `when`Form.When []Optional `type`"multiselect" Required `options`Form.Option []Required `minItems`integer Optional `maxItems`integer Optional `custom`boolean Optional `default`string []Optional 

`Form.MultiselectField_1`object Field Type Required Description `key`string Required `title`string Optional `description`string Optional `required`boolean Optional `hidden`boolean Optional `when`Form.When_1 []Optional `type`"multiselect" Required `options`Form.Option []Required `minItems`integer Optional `maxItems`integer Optional `custom`boolean Optional `default`string []Optional 

`Form.NumberField`object Field Type Required Description `key`string Required `title`string Optional `description`string Optional `required`boolean Optional `hidden`boolean Optional `when`Form.When []Optional `type`"number" Required `minimum`number  | "Infinity" | "-Infinity" | "NaN" Optional `maximum`number  | "Infinity" | "-Infinity" | "NaN" Optional `default`number  | "Infinity" | "-Infinity" | "NaN" Optional 

`Form.NumberField_1`object Field Type Required Description `key`string Required `title`string Optional `description`string Optional `required`boolean Optional `hidden`boolean Optional `when`Form.When_1 []Optional `type`"number" Required `minimum`number  | "NaN" | "Infinity" | "-Infinity" Optional `maximum`number  | "NaN" | "Infinity" | "-Infinity" Optional `default`number  | "NaN" | "Infinity" | "-Infinity" Optional 

`Form.Option`object Field Type Required Description `value`string Required `label`string Required `description`string Optional 

`Form.Reply`object `Form.State`object | object | object `Form.StringField`object Field Type Required Description `key`string Required `title`string Optional `description`string Optional `required`boolean Optional `hidden`boolean Optional `when`Form.When []Optional `type`"string" Required `format`"email" | "uri" | "date" | "date-time" Optional `minLength`integer Optional `maxLength`integer Optional `pattern`string Optional `placeholder`string Optional `default`string Optional `options`Form.Option []Optional `custom`boolean Optional 

`Form.StringField_1`object Field Type Required Description `key`string Required `title`string Optional `description`string Optional `required`boolean Optional `hidden`boolean Optional `when`Form.When_1 []Optional `type`"string" Required `format`"email" | "uri" | "date" | "date-time" Optional `minLength`integer Optional `maxLength`integer Optional `pattern`string Optional `placeholder`string Optional `default`string Optional `options`Form.Option []Optional `custom`boolean Optional 

`Form.Value`string | number | "Infinity" | "-Infinity" | "NaN" | boolean | string[] string  | number  | "Infinity" | "-Infinity" | "NaN"  | boolean  | string []

`Form.Value_1`string | number | "NaN" | "Infinity" | "-Infinity" | boolean | string[] string  | number  | "NaN" | "Infinity" | "-Infinity"  | boolean  | string []

`Form.When`object Field Type Required Description `key`string Required `op`"eq" | "neq" Required `value`string  | number  | "Infinity" | "-Infinity" | "NaN"  | boolean Required 

`Form.When_1`object Field Type Required Description `key`string Required `op`"eq" | "neq" Required `value`string  | number  | "NaN" | "Infinity" | "-Infinity"  | boolean Required 

`FormAlreadySettledErrorEncoded`object Field Type Required Description `_tag`"FormAlreadySettledError" Required `id`string Required `message`string Required 

`FormInvalidAnswerErrorEncoded`object Field Type Required Description `_tag`"FormInvalidAnswerError" Required `id`string Required `message`string Required 

`FormNotFoundErrorEncoded`object Field Type Required Description `_tag`"FormNotFoundError" Required `id`string Required `message`string Required 

`Generate.ChoiceAnswer`object Field Type Required Description `type`"choice" Required `name`string Required `choice`Generate.ChoiceValue Required `probabilities`object []Required `confidence`number Required 

`Generate.ChoiceQuestion`object Pick one value from a fixed set

Field Type Required Description `type`"choice" Required `name`string Required Unique within the request; echoed on the matching answer `instructions`string Required `choices`object []Required 

`Generate.ChoiceValue`string | boolean Choice values are typed: true and "true" are different values

string  | boolean 

`Generate.DecisionAnswer`Generate.PredicateAnswer | Generate.ChoiceAnswer | Generate.ScoreAnswer | Generate.ErrorAnswer `Generate.DecisionFilePart`object Field Type Required Description `type`"file" Required `data`Prompt.Base64 Required `mime`string Required `name`string Optional 

`Generate.DecisionJsonPart`object Field Type Required Description `type`"json" Required `value`object Required 

`Generate.DecisionPart`Generate.DecisionTextPart | Generate.DecisionJsonPart | Generate.DecisionFilePart `Generate.DecisionQuestion`Generate.PredicateQuestion | Generate.ChoiceQuestion | Generate.ScoreQuestion `Generate.DecisionRequest`object `Generate.DecisionResult`object `Generate.DecisionTextPart`object Field Type Required Description `type`"text" Required `text`string Required 

`Generate.ErrorAnswer`object This one question has no answer; the other answers still came back

Field Type Required Description `type`"error" Required `name`string Required `reason`string Required Why the question has no answer, for example refusal `message`string Optional 

`Generate.File`object Field Type Required Description `data`Prompt.Base64 Required `mime`string Required `name`string Optional 

`Generate.ImageAspect`string Aspect ratio as width:height, for example 16:9

string 

`Generate.ImageFile`object Field Type Required Description `data`Prompt.Base64 Required `mime`string Required `name`string Optional 

`Generate.ImageOutput`object Field Type Required Description `type`"image" Required `data`Prompt.Base64 Required `mime`string Required `name`string Optional 

`Generate.ImageRequest`object `Generate.ImageResolution`"1K" | "2K" | "4K" | string Size tier such as 1K, 2K or 4K; 1K is about as many pixels as 1024x1024 at the requested aspect

"1K" | "2K" | "4K"  | string 

`Generate.ImageResult`object `Generate.Native`object Provider-specific data the shared fields do not cover

object 

`Generate.PredicateAnswer`object Field Type Required Description `type`"predicate" Required `name`string Required `probability`number Required 

`Generate.PredicateQuestion`object The probability that a statement is true

Field Type Required Description `type`"predicate" Required `name`string Required Unique within the request; echoed on the matching answer `instructions`string Required `criteria`object Optional 

`Generate.ScoreAnswer`object Field Type Required Description `type`"score" Required `name`string Required `score`number Required Probability-weighted level index, so it can fall between levels `probabilities`object []Required `confidence`number Required 

`Generate.ScoreQuestion`object Place the input on ordered levels, lowest first

Field Type Required Description `type`"score" Required `name`string Required Unique within the request; echoed on the matching answer `instructions`string Required `levels`object []Required 

`Generate.SpeechRequest`object Field Type Required Description `model`Model.Ref Required `text`string Required Text to speak; expressive models read inline tags such as [laughs] `voice`string Optional `format`string Optional `speed`number Optional `language`string Optional `instructions`string Optional 

`Generate.TranscriptionRequest`object Field Type Required Description `model`Model.Ref Required `audio`Generate.File Required `language`string Optional `prompt`string Optional 

`Generate.TranscriptionResult`object `Generate.Usage`object Token counts, when the provider reports them

Field Type Required Description `input`number Optional `output`number Optional 

`Generate.VideoAspect`Generate.ImageAspect | "auto" `Generate.VideoCompleted`object Field Type Required Description `id`Generate.VideoID Required `status`"completed" Required `blobs`Blob.Info []Required The finished videos, usually one. Read each with GET /api/experimental/blob/:blobID/content 

`Generate.VideoError`object `Generate.VideoErrorReason`"failed" | "cancelled" | "expired" | "unknown" failed: the provider failed the job. cancelled: the provider cancelled it. expired: the provider expired it. unknown: the provider gave no result in time

`"failed" | "cancelled" | "expired" | "unknown"`

`Generate.VideoID`string `Generate.VideoJob`Generate.VideoRunning | Generate.VideoCompleted | Generate.VideoError `Generate.VideoRequest`object `Generate.VideoResolution`"480p" | "720p" | "1080p" | "4k" | string "480p" | "720p" | "1080p" | "4k"  | string 

`Generate.VideoRunning`object `GenerateDecisionsResponse`object `GenerateImageResponse`object `GenerateTextResponse`object Field Type Required Description `data`object Required 

`GenerateTranscriptionResponse`object `GenerateVideoCreateResponse`object `GenerateVideoGetResponse`object `Instruction.Hash`string `Instruction.Key`string `InstructionEntry.Info`object Field Type Required Description `key`InstructionEntry.Key Required `value`object Required JSON value attached to the session's instructions 

`InstructionEntry.Key`string Instruction entry key (lowercase alphanumerics plus . _ -)

string 

`InstructionEntry.Snapshot`object[] `InstructionEntryValueTooLargeErrorEncoded`object Field Type Required Description `_tag`"InstructionEntryValueTooLargeError" Required `actualBytes`integer Required `maxBytes`integer Required `message`string Required 

`Integration.AttemptEncoded`object Field Type Required Description `attemptID`Integration.AttemptID Required `url`string Required `instructions`string Required `mode`"auto" | "code" Required `paste`true Optional `notice`string Optional `time`object Required 

`Integration.AttemptID`string `Integration.AttemptStatus`object | object | object | object object  | object  | object  | object 

`Integration.CommandAttempt`object `Integration.CommandAttemptStatus`object | object | object | object object  | object  | object  | object 

`Integration.CommandMethod`object Field Type Required Description `id`Integration.MethodID Required `type`"command" Required `label`string Required `command`string []Required 

`Integration.EnvMethod`object Field Type Required Description `type`"env" Required `names`string []Required 

`Integration.ExternalMethod`object `Integration.ID`string `Integration.Info`object `Integration.KeyMethod`object Field Type Required Description `type`"key" Required `label`string Optional `form`Form.Fields Optional 

`Integration.Method`Integration.OAuthMethod | Integration.CommandMethod | Integration.KeyMethod | Integration.ExternalMethod | Integration.EnvMethod `Integration.MethodID`string `Integration.OAuthMethod`object `IntegrationAttemptNotFoundErrorEncoded`object Field Type Required Description `_tag`"IntegrationAttemptNotFoundError" Required `integrationID`string Required `attemptID`string Required `message`string Required 

`IntegrationMethodNotFoundErrorEncoded`object Field Type Required Description `_tag`"IntegrationMethodNotFoundError" Required `integrationID`string Required `methodID`string Required `message`string Required 

`IntegrationNotFoundErrorEncoded`object Field Type Required Description `_tag`"IntegrationNotFoundError" Required `integrationID`string Required `message`string Required 

`InvalidCursorErrorEncoded`object Field Type Required Description `_tag`"InvalidCursorError" Required `message`string Required 

`InvalidRequestErrorEncoded`object Field Type Required Description `_tag`"InvalidRequestError" Required `message`string Required `kind`string  | null Optional `field`string  | null Optional 

`Job.CodeMode`object Field Type Required Description `kind`"codemode" Required `id`string Required `sessionID`Session.ID Required `status`Job.Status Required `title`string Optional `time`Job.Time Required 

`Job.Image`object Field Type Required Description `kind`"image" Required `id`string Required `sessionID`Session.ID Required `status`Job.Status Required `title`string Optional `time`Job.Time Required `path`string Required `model`string Required 

`Job.Info`Job.Shell | Job.Subagent | Job.Image | Job.Video | Job.CodeMode `Job.Kind`"shell" | "subagent" | "image" | "video" | "codemode" `"shell" | "subagent" | "image" | "video" | "codemode"`

`Job.Shell`object Field Type Required Description `kind`"shell" Required `id`string Required `sessionID`Session.ID Required `status`Job.Status Required `title`string Optional `time`Job.Time Required `shellID`string Required `command`string Required 

`Job.Status`"running" | "completed" | "error" | "cancelled" `"running" | "completed" | "error" | "cancelled"`

`Job.Subagent`object Field Type Required Description `kind`"subagent" Required `id`string Required `sessionID`Session.ID Required `status`Job.Status Required `title`string Optional `time`Job.Time Required `childSessionID`Session.ID Required `agent`string Required `description`string Required 

`Job.Time`object Field Type Required Description `started`number Required Start time in milliseconds since the Unix epoch `completed`number Optional 

`Job.Video`object Field Type Required Description `kind`"video" Required `id`string Required `sessionID`Session.ID Required `status`Job.Status Required `title`string Optional `time`Job.Time Required `path`string Required 

`Location.PublicInfo`object Field Type Required Description `directory`AbsolutePath Required `project`object Required 

`Location.PublicRef`object `Location.Ref`object `LocationNotFoundErrorEncoded`object Field Type Required Description `_tag`"LocationNotFoundError" Required `location`Location.PublicRef Required `message`string Required 

`Machine.AddPayload`object Field Type Required Description `name`string Required `reach`Machine.Reach []Required `replace`boolean  | null Optional 

`Machine.FileEntry`object Field Type Required Description `path`string Required The entry's machine path; Windows drive paths use forward slashes. `type`"file" | "directory" Required 

`Machine.FileTicket`object Field Type Required Description `url`string Required The server-relative read URL, carrying the ticket when the server has a password. `expires`integer  | null Optional When the ticket expires, in milliseconds. 

`Machine.Info`object Field Type Required Description `id`string Required `status`Machine.Status Required 

`Machine.Invite`object Field Type Required Description `name`string Required `join`string Required `expires`integer Required `reach`Machine.Reach  | object Required 

`Machine.Reach`object Field Type Required Description `type`"url" Required `url`string Required 

`Machine.Refusal`object | object `Machine.Status`object | object | object | object object  | object  | object  | object 

`Machine.Transport`object | object `Machine.UpdateMode`"drain" | "force" `Machine.UpdatePayload`object `Machine.UpdateResult`object Field Type Required Description `machine`string Required `version`Machine.Version Required `state`Machine.UpdateState Required `runningProcesses`integer Optional `activeForwards`integer Optional 

`Machine.UpdateState`"downloading" | "draining" | "restarting" | "up-to-date" `"downloading" | "draining" | "restarting" | "up-to-date"`

`Machine.Version`string `MachineNotFoundErrorEncoded`object Field Type Required Description `_tag`"MachineNotFoundError" Required `machine`string Required `message`string Required 

`Mcp.AppCallResult`object Field Type Required Description `isError`boolean Required `content`object []Required `structuredContent`object Optional `_meta`object Optional 

`Mcp.LocalConfigEncoded`object Field Type Required Description `type`"local" Required `command`string []Required `cwd`string Optional `environment`object Optional `disabled`boolean Optional `codemode`boolean Optional `timeout`object Optional `protocol`Mcp.Protocol Optional `pool`boolean Optional 

`Mcp.OAuthConfigEncoded`object Field Type Required Description `client_id`string Optional `client_secret`string Optional `scope`string Optional `callback_port`integer Optional `redirect_uri`string Optional `auth_server_metadata_url`string Optional 

`Mcp.Protocol`"legacy" | "auto" | "2026-07-28" MCP protocol negotiation. "auto" (default) probes for the 2026-07-28 revision and falls back to legacy when the server does not support it. "legacy" opens with the initialize handshake and speaks protocol revisions up to 2025-11-25. "2026-07-28" requires that revision and fails otherwise.

`"legacy" | "auto" | "2026-07-28"`

`Mcp.RemoteConfigEncoded`object Field Type Required Description `type`"remote" Required `url`string Required `headers`object Optional `oauth`Mcp.OAuthConfigEncoded  | false Optional `identity`string Optional `disabled`boolean Optional `codemode`boolean Optional `timeout`object Optional `protocol`Mcp.Protocol Optional `pool`boolean Optional 

`Mcp.Resource`object Field Type Required Description `server`string Required `name`string Required `uri`string Required `description`string Optional `mimeType`string Optional 

`Mcp.ResourceCatalog`object `Mcp.ResourceContent`object `Mcp.ResourceContentPart`object | object `Mcp.ResourceTemplate`object Field Type Required Description `server`string Required `name`string Required `uriTemplate`string Required `description`string Optional `mimeType`string Optional 

`Mcp.Server`object `Mcp.Status.Connected`object Field Type Required Description `status`"connected" Required 

`Mcp.Status.Disabled`object Field Type Required Description `status`"disabled" Required 

`Mcp.Status.Failed`object Field Type Required Description `status`"failed" Required `error`string Required 

`Mcp.Status.NeedsAuth`object Field Type Required Description `status`"needs_auth" Required `error`string Required 

`Mcp.Status.Pending`object Field Type Required Description `status`"pending" Required 

`McpServerNotFoundErrorEncoded`object Field Type Required Description `_tag`"McpServerNotFoundError" Required `server`string Required `message`string Required 

`MediaHash`string `MessageNotFoundErrorEncoded`object Field Type Required Description `_tag`"MessageNotFoundError" Required `sessionID`string Required `messageID`string Required `message`string Required 

`Model.CacheFormat`"anthropic" | "alibaba" `Model.Capabilities`object Field Type Required Description `tools`boolean Required `freeform`Tool.FreeformFormat []Optional `input`string []Required `output`string []Required `temperature`boolean Optional 

`Model.Compatibility`object Field Type Required Description `reasoningField`Model.ReasoningField Optional `requireReasoning`boolean Optional `maxTokensField`Model.MaxTokensField Optional `requireFinishReason`boolean Optional `requireAssistantAfterTool`boolean Optional `supportsPromptCacheKey`boolean Optional `streamUsage`boolean Optional `cacheFormat`Model.CacheFormat Optional `requireSignature`boolean Optional `supportsThinkingBlockBinding`boolean Optional `supportsEffortUpdates`boolean Optional `supportsSystemUpdates`boolean Optional `mediaInput`Model.MediaInput Optional 

`Model.Cost`object `Model.Info`object Field Type Required Description `id`string Required `modelID`string Required `providerID`Provider.ID Required `canonical`Provider.ID Optional `type`Model.Type Optional `family`string Optional `name`string Required `compatibility`Model.Compatibility Optional `package`string Optional `settings`Model.Settings Optional `headers`object Optional `body`object Optional `capabilities`Model.Capabilities Required `variants`Model.Variant []Required `experimental`object Optional `time`object Required `cost`Model.Cost []Required `status`"alpha" | "beta" | "deprecated" | "active" Required `enabled`boolean Required `limit`object Required 

`Model.MaxTokensField`"max_completion_tokens" | "max_tokens" `"max_completion_tokens" | "max_tokens"`

`Model.MediaInput`"assets" | "state" | "root" `"assets" | "state" | "root"`

`Model.Promotion`object Field Type Required Description `factor`number Required `until`string Required 

`Model.ReasoningField`"reasoning" | "reasoning_content" | "reasoning_text" | string "reasoning" | "reasoning_content" | "reasoning_text"  | string 

`Model.Ref`object Field Type Required Description `id`string Required `providerID`Provider.ID Required `variant`string Optional 

`Model.Settings`object `Model.Speed`object Field Type Required Description `base`string Required `id`string Required `faster`boolean Required 

`Model.Type`"chat" | "decision" | "image" | "video" | "realtime" | "embedding" | "transcription" | "speech" | string "chat" | "decision" | "image" | "video" | "realtime" | "embedding" | "transcription" | "speech"  | string 

`Model.Variant`object Field Type Required Description `id`string Required `settings`Model.VariantSettings Optional `headers`object Optional `body`object Optional 

`Model.VariantSettings`object `ModelNotFoundErrorEncoded`object Field Type Required Description `_tag`"ModelNotFoundError" Required `providerID`string Required `modelID`string Required `message`string Required 

`Money.USD`number `Money.USDPerMillionTokens`number `PairingCode`object Field Type Required Description `code`string Required `expires_in`integer Required 

`PairingSession`object Field Type Required Description `token`string Required 

`Permission.Effect`"allow" | "deny" | "ask" `Permission.ID`string `Permission.Reply`"once" | "always" | "reject" `"once" | "always" | "reject"`

`Permission.Request`object Field Type Required Description `id`Permission.ID Required `sessionID`Session.ID Required `action`string Required `resources`string []Required `save`string []Optional `metadata`object Optional `source`Permission.Source Optional `message`string Optional 

`Permission.Rule`object Field Type Required Description `action`string Required `resource`string Required `effect`Permission.Effect Required 

`Permission.Ruleset`Permission.Rule[] `Permission.Source`object `PermissionNotFoundErrorEncoded`object Field Type Required Description `_tag`"PermissionNotFoundError" Required `requestID`string Required `message`string Required 

`PermissionSaved.ID`string `PermissionSaved.Info`object Field Type Required Description `id`PermissionSaved.ID Required `projectID`Project.ID Required `action`string Required `resource`string Required `time`object Required 

`PermissionSavedNotFoundErrorEncoded`object Field Type Required Description `_tag`"PermissionSavedNotFoundError" Required `id`string Required `message`string Required 

`PersistentPty.CreateInput`object Field Type Required Description `command`string Optional `args`string []Required `cwd`string Optional `title`string Required `env`object Required `size`object Optional 

`PersistentPty.Handoff`object Field Type Required Description `directory`string Required `instanceID`string Required `ticket`string Required `expiresAt`number  | "Infinity" | "-Infinity" | "NaN" Required 

`PersistentPty.Info`object Field Type Required Description `id`Pty.ID Required `title`string Required `command`string Required `args`string []Required `cwd`string Required `status`"running" | "exited" Required `pid`integer Required `exitCode`integer Optional `sessionID`Session.ID Required `userTitle`string  | null Required `foregroundProcess`string  | null Required `size`object Required `output`object Required 

`PersistentPty.ReadResult`object Field Type Required Description `ptyID`Pty.ID Required `title`string Required `cwd`string Required `foregroundProcess`string  | null Required `screen`object Required 

`PersistentPty.Snapshot`object Field Type Required Description `info`PersistentPty.Info Required `text`string Required `checkpoint`string<byte> Required `cursor`object Required 

`PersistentPty.UpdateInput`object Field Type Required Description `attachmentID`string Optional `size`object Optional `title`string  | null Optional 

`Plugin.Features`object Field Type Required Description `server`true Optional `tui`true Optional `rpc`true Optional `gui`true Optional 

`Plugin.GuiBundle`object Field Type Required Description `code`string Required `revision`string Required `options`object Required 

`Plugin.ID`string `Plugin.Info`object `Plugin.Source`object | object | object | object object  | object  | object  | object 

`Plugin.State`object | object `PluginNotFoundErrorEncoded`object Field Type Required Description `_tag`"PluginNotFoundError" Required `pluginID`string Required `message`string Required 

`Project`object `Project.Commands`object Field Type Required Description `start`string Optional Startup script to run when creating a new workspace (worktree) 

`Project.ID`string `Project.Icon`object Field Type Required Description `url`string Optional `override`string Optional `color`string Optional 

`Project.Time`object Field Type Required Description `created`integer Required `updated`integer Required `active`integer Required `archived`integer Optional 

`Project.Vcs`string `ProjectNotFoundErrorEncoded`object Field Type Required Description `_tag`"ProjectNotFoundError" Required `projectID`string Required `message`string Required 

`Prompt.AgentAttachment`object An agent @-mentioned in the prompt, such as @explore, to suggest the model use it. Only the @name in text reaches the model; this records which agent it names and doesn't change the session's own agent.

Field Type Required Description `name`string Required `mention`Prompt.Mention Optional 

`Prompt.Base64`string `Prompt.FileAttachment`object `Prompt.FileSource`object | object `Prompt.Mention`object Field Type Required Description `start`number Required `end`number Required `text`string Required 

`Prompt.SkillAttachment`object `PromptInput.FileAttachment`object Field Type Required Description `uri`string Required A file: URL on the server (a file, a directory, or ?start=N&end=M for lines of a text file), a data: URL, or a media: ref from a message. Up to 20 MB. `source`Prompt.FileSource Optional `name`string Optional `description`string Optional `mention`Prompt.Mention Optional 

`PromptInput.SkillAttachment`object `Provider.Cache`object `Provider.CacheTTL`string `Provider.CacheWarming`boolean | object `Provider.Compaction`object | object `Provider.Compatibility`object Field Type Required Description `reasoningField`Model.ReasoningField Optional `requireReasoning`boolean Optional `maxTokensField`Model.MaxTokensField Optional `requireFinishReason`boolean Optional `requireAssistantAfterTool`boolean Optional `supportsPromptCacheKey`boolean Optional `streamUsage`boolean Optional `cacheFormat`Model.CacheFormat Optional `requireSignature`boolean Optional `mediaInput`Model.MediaInput Optional 

`Provider.Encoding`"zstd" | "gzip" | "none" `Provider.ID`string `Provider.Info`object `Provider.Request`object Field Type Required Description `settings`Provider.Settings Required `headers`object Required `body`object Required 

`Provider.Settings`object `Provider.Tls`object Field Type Required Description `cert`string Required PEM client certificate, usually `{file:/path/to/client.pem}` `key`string Required PEM private key, usually `{file:/path/to/client.key}` `passphrase`string Optional 

`Provider.Transport`"http" | "websocket" `ProviderNotFoundErrorEncoded`object Field Type Required Description `_tag`"ProviderNotFoundError" Required `providerID`string Required `message`string Required 

`ProviderRequestErrorEncoded`object Field Type Required Description `_tag`"ProviderRequestError" Required `providerID`string Required `reason`"authentication" | "rate_limit" | "content_filter" | "invalid_request" | "overloaded" | "provider" Required `message`string Required `status`integer  | null Optional `retryAfterMs`integer  | null Optional 

`Pty`object Field Type Required Description `id`Pty.ID Required `title`string Required `command`string Required `args`string []Required `cwd`string Required `status`"running" | "exited" Required `pid`integer Required `exitCode`integer Optional 

`Pty.ID`string `PtyFeatureUnsupportedErrorEncoded`object Field Type Required Description `_tag`"PtyFeatureUnsupportedError" Required `feature`string Required `message`string Required 

`PtyNotFoundErrorEncoded`object Field Type Required Description `_tag`"PtyNotFoundError" Required `ptyID`string Required `message`string Required 

`PtyTicket.ConnectToken`object Field Type Required Description `ticket`string Required `expires_in`integer Required 

`Push.Bell`object Field Type Required Description `level`Push.Level Required `until`integer Optional Milliseconds since the Unix epoch 

`Push.Device`object Field Type Required Description `id`Push.DeviceID Required `name`string Required `platform`Push.Platform Required `expiresAt`integer Required Milliseconds since the Unix epoch `settings`Push.DeviceSettings Required `paused`boolean Required `sessions`object Required `time`object Required 

`Push.DeviceID`string A lowercase canonical UUID chosen by the phone

string 

`Push.DevicePatch`object `Push.DeviceSettings`object Field Type Required Description `default`Push.Level Required 

`Push.Info`object `Push.Level`"all" | "attention" | "none" `"all" | "attention" | "none"`

`Push.Platform`"android" | "ios" `Push.Register`object Field Type Required Description `callbackURL`string Required `expiresAt`integer Required Milliseconds since the Unix epoch `publicKey`string Required `platform`Push.Platform Required `name`string Required `settings`Push.DeviceSettings Optional 

`Push.Registered`object Field Type Required Description `publicKey`string Required 

`Push.Settings`object Field Type Required Description `paused`boolean Required `until`integer Optional Milliseconds since the Unix epoch 

`PushDeviceNotFoundErrorEncoded`object Field Type Required Description `_tag`"PushDeviceNotFoundError" Required `deviceID`string Required `message`string Required 

`Reference.GitSource`object Field Type Required Description `type`"git" Required `repository`string Required `branch`string Optional 

`Reference.Info`object Field Type Required Description `name`string Required `path`AbsolutePath Required `description`string Optional `hidden`boolean Optional `source`Reference.Source Required 

`Reference.LocalSource`object Field Type Required Description `type`"local" Required `path`AbsolutePath Required 

`Reference.Source`Reference.LocalSource | Reference.GitSource `RelativePath`string `Rpc.Input`object Field Type Required Description `input`object Optional 

`Rpc.Output`object Field Type Required Description `output`object Optional 

`RpcErrorEncoded`object Field Type Required Description `_tag`"RpcError" Required `type`string Required `message`string Required `data`object  | null Optional 

`RpcInternalErrorEncoded`object Field Type Required Description `_tag`"RpcInternalError" Required `type`"rpc.internal" | "rpc.invalid_output" Required `message`string Required `data`object  | null Optional 

`ServerInfo`object Field Type Required Description `version`string Required `pid`integer Required `hostname`string  | null Optional `urls`string []Required `paths`object Required `capabilities`object  | null Optional 

`ServiceUnavailableErrorEncoded`object Field Type Required Description `_tag`"ServiceUnavailableError" Required `message`string Required `service`string  | null Optional 

`Session.Event.Durable`session.created | session.agent.selected | session.model.selected | session.moved | session.renamed | session.metadata.updated | session.permissions | session.viewed | session.archived | session.unarchived | session.deleted | session.forked | session.inbox.delivered | session.inbox.enqueued | session.inbox.cancelled | session.inbox.delivery.changed | session.execution.started | session.execution.succeeded | session.execution.failed | session.execution.interrupted | session.instructions.updated | session.synthetic | session.skill.activated | session.shell.started | session.shell.ended | session.step.started | session.step.first-token | session.step.streamed | session.step.ended | session.step.failed | session.text.started | session.text.ended | session.reasoning.started | session.reasoning.ended | session.tool.input.started | session.tool.input.ended | session.tool.called | session.tool.durable | session.tool.success | session.tool.failed | session.retry.scheduled | session.compaction.started | session.compaction.ended | session.compaction.failed | session.revert.staged | session.revert.cleared | session.revert.committed | session.usage.recorded | session.message.content.updated `Session.ForkBoundary`object | object `Session.ID`string `Session.Inbox.Compaction`object `Session.Inbox.CompactionPayload`object `Session.Inbox.Delivery`"steer" | "queue" steer delivers before the agent's next model call, even mid-work. queue waits until the agent finishes its current work, then delivers one queued item at a time. Sending defaults to steer.

`"steer" | "queue"`

`Session.Inbox.Info`Session.Inbox.User | Session.Inbox.Synthetic | Session.Inbox.Compaction | Session.Inbox.Move `Session.Inbox.Item`object | object | object | object object  | object  | object  | object 

`Session.Inbox.Move`object `Session.Inbox.MovePayload`object `Session.Inbox.MovePayload_1`object `Session.Inbox.Synthetic`object `Session.Inbox.SyntheticPayload`object Field Type Required Description `text`string Required `description`string Optional `metadata`object Optional 

`Session.Inbox.User`object `Session.Inbox.UserPayload`object `Session.Info`object `Session.Message.AgentSelected`object `Session.Message.Assistant`object `Session.Message.Assistant.Reasoning`object Field Type Required Description `type`"reasoning" Required `text`string Required `native`Session.Message.Native Optional `time`object Optional 

`Session.Message.Assistant.Retry`object `Session.Message.Assistant.Text`object `Session.Message.Assistant.Tool`object `Session.Message.AssistantContent.Encoded`Session.Message.Assistant.Text | Session.Message.Assistant.Reasoning | Session.Message.Assistant.Tool `Session.Message.Compaction`Session.Message.Compaction.Running | Session.Message.Compaction.Completed | Session.Message.Compaction.Failed `Session.Message.Compaction.Completed`object `Session.Message.Compaction.Failed`object `Session.Message.Compaction.Running`object Field Type Required Description `type`"compaction" Required `id`Session.Message.ID Required `metadata`object Optional `time`object Required `status`"running" Required `reason`"auto" | "manual" Required `summary`string Required 

`Session.Message.ID`string `Session.Message.Idle`object `Session.Message.Info`Session.Message.AgentSelected | Session.Message.ModelSelected | Session.Message.LocationSwitched | Session.Message.User | Session.Message.Synthetic | Session.Message.System | Session.Message.Skill | Session.Message.Shell | Session.Message.Assistant | Session.Message.Compaction | Session.Message.Idle `Session.Message.LocationSwitched`object `Session.Message.ModelSelected`object `Session.Message.Native`object `Session.Message.Shell`object Field Type Required Description `id`Session.Message.ID Required `metadata`object Optional `time`object Required `type`"shell" Required `shellID`Shell.ID Required `command`string Required `status`"running" | "exited" | "timeout" | "killed" Required `exit`number  | "Infinity" | "-Infinity" | "NaN" Optional `output`object Optional 

`Session.Message.Skill`object `Session.Message.Synthetic`object Field Type Required Description `id`Session.Message.ID Required `metadata`object Optional `time`object Required `text`string Required `description`string Optional `type`"synthetic" Required 

`Session.Message.System`object Field Type Required Description `id`Session.Message.ID Required `metadata`object Optional `time`object Required `type`"system" Required `text`string Required `description`string Optional 

`Session.Message.ToolState.Completed`object Field Type Required Description `status`"completed" Required `input`object Required `content`Tool.Content []Required `metadata`object Optional 

`Session.Message.ToolState.Error`object `Session.Message.ToolState.Running`object Field Type Required Description `status`"running" Required `input`object Required `metadata`object Required `data`object Optional 

`Session.Message.ToolState.Streaming`object Field Type Required Description `status`"streaming" Required `input`string Required 

`Session.Message.User`object `Session.Metadata`object `Session.Revert`object `Session.StructuredError`object Field Type Required Description `type`string Required `message`string Required `status`integer Optional `response`object Optional `retryAfterMs`integer Optional 

`SessionActive`object Field Type Required Description `type`"running" Required 

`SessionBusyErrorEncoded`object Field Type Required Description `_tag`"SessionBusyError" Required `sessionID`string Required `message`string Required 

`SessionContextUsage.Bucket`object `SessionContextUsage.BucketID`"codemode" | "files" | "shell" | "agents" | "media" | "compaction" | "notices" | "skills" | "agents_global" | "agents_local" | "mcp" | "cm_catalog" | "baseline" | "reasoning" | "chat" `"codemode" | "files" | "shell" | "agents" | "media" | "compaction" | "notices" | "skills" | "agents_global" | "agents_local" | "mcp" | "cm_catalog" | "baseline" | "reasoning" | "chat"`

`SessionContextUsage.BucketItem`object Field Type Required Description `id`string Required `label`string Required `tokens`integer Required `chars`integer Required `ref`SessionContextUsage.ItemRef Optional `inTok`integer Optional `outTok`integer Optional 

`SessionContextUsage.Cache`object `SessionContextUsage.CacheTokens`object Field Type Required Description `input`integer Required `cacheRead`integer Required `cacheWrite`integer Required 

`SessionContextUsage.Info`object `SessionContextUsage.ItemRef`object `SessionContextUsage.ItemRefKind`"system" | "tools" | "instruction" | "message" | "part" | "compaction" `"system" | "tools" | "instruction" | "message" | "part" | "compaction"`

`SessionContextUsage.Media`object `SessionContextUsage.MediaDim`object Field Type Required Description `width`integer Required `height`integer Required `mime`string Required 

`SessionContextUsage.Prompt`object `SessionContextUsage.PromptPart`object Field Type Required Description `label`string Required `source`string Required `chars`integer Required `tokens`integer Required `text`string Optional 

`SessionContextUsage.PromptSource`"live" | "estimated" `SessionContextUsage.RawInfo`object `SessionContextUsage.RawPart`object `SessionContextUsage.RawRole`"system" | "tools" | "user" | "assistant" | "tool" `"system" | "tools" | "user" | "assistant" | "tool"`

`SessionContextUsage.RawSlot`"system" | "tools" | "messages" `"system" | "tools" | "messages"`

`SessionContextUsage.Step`object Field Type Required Description `seq`integer Required `messageID`Session.Message.ID Required `prompt`integer Required `input`integer Required `output`integer Required `reasoning`integer Required `cacheRead`integer Required `cacheWrite`integer Required `delta`integer Required `primary`SessionContextUsage.BucketID Optional `label`string Required 

`SessionContextUsage.Window`object Field Type Required Description `measured`integer Required `limit`integer Required `compactionTrigger`integer Optional `reserve`integer Optional `lastOutput`integer Required `lastReasoning`integer Required `model`Model.Ref Optional 

`SessionGenerateResponse`object Field Type Required Description `data`object Required 

`SessionInterruptResponse`object Field Type Required Description `interrupted`boolean Required Whether an active execution owned by this OpenCode process was interrupted. 

`SessionLogItem`Session.Event.Durable | EventLog.Synced `SessionLogItemEncoded`string `SessionMessagesResponse`object `SessionNotFoundErrorEncoded`object Field Type Required Description `_tag`"SessionNotFoundError" Required `sessionID`string Required `message`string Required 

`SessionStats.Activity`object Field Type Required Description `date`string Required `steps`integer Required 

`SessionStats.Info`object `SessionStats.ModelUsage`object `SessionStats.ToolTotals`object Field Type Required Description `calls`integer Required `succeeded`integer Required `failed`integer Required `unfinished`integer Required 

`SessionStats.ToolUsage`object Field Type Required Description `name`string Required `calls`integer Required `succeeded`integer Required `failed`integer Required `unfinished`integer Required `durationP50`number Optional 

`SessionStats.Tools`object | object | object `SessionStatus`object | object | object `SessionStatusUpdated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.status" Required `location`Location.Ref Optional `data`object Required 

`SessionTransfer.Data`object `SessionsCursor`string Opaque pagination cursor returned as cursor.previous or cursor.next in the previous response.

string 

`SessionsResponse`object Field Type Required Description `data`Session.Info []Required `cursor`object Required 

`Shell.ID`string `Shell.Info`object Field Type Required Description `id`Shell.ID Required `status`"running" | "exited" | "timeout" | "killed" Required `command`string Required `cwd`string Required `shell`string Required `file`string Required `pid`integer Optional `exit`number Optional `signal`string Optional `metadata`object Required `time`object Required 

`ShellNotFoundErrorEncoded`object Field Type Required Description `_tag`"ShellNotFoundError" Required `id`string Required `message`string Required 

`Skill.ID`string `Skill.Info`object Field Type Required Description `id`Skill.ID Required `name`Skill.Name Required `description`string Optional `autoinvoke`boolean Optional `path`AbsolutePath Required `content`string Required The SKILL.md body. Empty for a skill whose body loads on demand, such as an MCP skill. 

`Skill.Name`string `SkillLoadErrorEncoded`object Field Type Required Description `_tag`"SkillLoadError" Required `skill`Skill.ID Required `message`string Required 

`SkillNotFoundErrorEncoded`object Field Type Required Description `_tag`"SkillNotFoundError" Required `skill`Skill.ID Required `message`string Required 

`Snapshot.ID`string `Space.Change`object `Space.Cursor`string Covers this write and every change of the space before it.

string 

`Space.Cursor_1`string `Space.Cursor_2`string Covers every change up to this page; save it to subscribe or sync from.

string 

`Space.Delta`object `Space.Entry`object `Space.Epoch`string `Space.Key`string `Space.Name`string Client-chosen namespace: 1-128 letters, digits, '.', '_' or '-'.

string 

`Space.Page`Space.Snapshot | Space.Delta `Space.Revision`integer `Space.Snapshot`object `Space.Value`string `TokenUsage.Info`object Field Type Required Description `input`number Required `output`number Required `reasoning`number Required `cache`object Required 

`Tool.Content`Tool.TextContent | Tool.FileContent `Tool.FileContent`object Field Type Required Description `type`"file" Required `uri`string Required `mime`string Required `name`string  | null Optional 

`Tool.FreeformFormat`"text" | "regex" | "lark" `"text" | "regex" | "lark"`

`Tool.TextContent`object Field Type Required Description `type`"text" Required `text`string Required 

`UnauthorizedErrorEncoded`object Field Type Required Description `_tag`"UnauthorizedError" Required `message`string Required 

`UnknownErrorEncoded`object Field Type Required Description `_tag`"UnknownError" Required `message`string Required `ref`string  | null Optional 

`UnsupportedModelErrorEncoded`object Field Type Required Description `_tag`"UnsupportedModelError" Required `providerID`string Required `modelID`string Required `capability`string Required `message`string Required 

`UsageLimits.Budget`object Field Type Required Description `id`string Required `limit`Money.USD Required `spent`Money.USD Required `scope`"each" | "combined" Required `per`"set" | "model" Required `coverage`"all" | "models" Required `models`UsageLimits.BudgetModel []Required `vendors`string []Required `inputPriceAtLeast`Money.USDPerMillionTokens Optional `picked`boolean Required `shared`boolean Required `resetsAt`number Required Milliseconds since the Unix epoch 

`UsageLimits.BudgetModel`object Field Type Required Description `providerID`Provider.ID Required `modelID`string Required `name`string Required `spent`Money.USD Optional 

`UsageLimits.Go`object `UsageLimits.Info`object `UsageLimits.Meter`object Field Type Required Description `percent`number Required `limited`boolean Required `resetsAt`number Required Milliseconds since the Unix epoch 

`V2Event`location.shutdown | models-dev.refreshed | credential.updated | credential.switched | integration.updated | provider.updated | model.updated | agent.updated | session.created | session.agent.selected | session.model.selected | session.moved | session.renamed | session.metadata.updated | session.permissions | session.viewed | session.archived | session.unarchived | session.usage.updated | session.deleted | session.forked | session.inbox.delivered | session.inbox.enqueued | session.inbox.cancelled | session.inbox.delivery.changed | session.execution.started | session.execution.succeeded | session.execution.failed | session.execution.interrupted | session.instructions.updated | session.synthetic | session.skill.activated | session.shell.started | session.shell.ended | session.step.started | session.step.first-token | session.step.streamed | session.step.ended | session.step.failed | session.text.started | session.text.delta | session.text.ended | session.reasoning.started | session.reasoning.delta | session.reasoning.ended | session.tool.input.started | session.tool.input.delta | session.tool.input.ended | session.tool.called | session.tool.durable | session.tool.progress | session.tool.success | session.tool.failed | session.retry.scheduled | session.compaction.started | session.compaction.delta | session.compaction.ended | session.compaction.failed | session.revert.staged | session.revert.cleared | session.revert.committed | filesystem.changed | reference.updated | permission.asked | permission.replied | plugin.updated | project.updated | worktree.updated | worktree.resolved | command.updated | config.updated | skill.updated | pty.created | pty.updated | pty.exited | pty.deleted | persistent-pty.added | persistent-pty.removed | persistent-pty.updated | shell.created | shell.exited | shell.deleted | experimental.job.updated | form.created | form.replied | form.cancelled | websearch.updated | experimental.push.updated | artifact.updated | env_secret.updated | SessionStatusUpdated | session.idle | tui.prompt.append | tui.command.execute | tui.toast.show | tui.session.select | installation.updated | installation.update-available | vcs.branch.updated | mcp.status.changed | mcp.resources.changed | experimental.mcp.event | experimental.space.resync | experimental.space.updated | experimental.space.deleted | V2Event.rpc | V2Event.server.connected `V2Event.rpc`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object  | null Optional `type`string Required `location`Location.PublicRef Required `data`object Required 

`V2Event.server.connected`object Field Type Required Description `id`Event.ID Required `metadata`object  | null Optional `location`Location.PublicRef  | null Optional `type`"server.connected" Required `data`object Required 

`V2EventEncoded`string `Vcs.Base`object Field Type Required Description `name`string Required `ref`string Required `source`"reflog" | "default" Required 

`Vcs.Branch`object Field Type Required Description `current`string Optional `default`string Optional 

`Vcs.BranchList`string[] `Vcs.FileStatus`object Field Type Required Description `file`string Required `additions`integer Required `deletions`integer Required `status`"added" | "deleted" | "modified" Required 

`Vcs.Info`object Field Type Required Description `provider`string Optional `branch`Vcs.Branch Required 

`Vcs.Mode`"working" | "branch" | "committed" `"working" | "branch" | "committed"`

`Vcs.Untracked`"files" | "folders" `VcsInitNotSupportedErrorEncoded`object Field Type Required Description `_tag`"VcsInitNotSupportedError" Required `providerID`string Required `message`string Required 

`VideoNotFoundErrorEncoded`object Field Type Required Description `_tag`"VideoNotFoundError" Required `videoID`string Required `message`string Required 

`VoiceModel`object Field Type Required Description `model`string Required `name`string Required `engine`string Required `provider`string Required `transports`VoiceTransportType []Required `available`boolean Required 

`VoiceModelsResponse`object Field Type Required Description `data`object Required 

`VoiceSessionResponse`object Field Type Required Description `data`object Required 

`VoiceTransport`VoiceWebRTCTransport | VoiceWebSocketTransport `VoiceTransportInput`VoiceWebRTCTransportInput | VoiceWebSocketTransportInput `VoiceTransportType`"webrtc" | "websocket" `VoiceWebRTCTransport`object Field Type Required Description `type`"webrtc" Required `sdp`string Required 

`VoiceWebRTCTransportInput`object Field Type Required Description `type`"webrtc" Required `sdp`string Required `dcid`number  | "Infinity" | "-Infinity" | "NaN"  | null Optional 

`VoiceWebSocketTransport`object Field Type Required Description `type`"websocket" Required `url`string Required `token`string Required `expiresAt`number  | "Infinity" | "-Infinity" | "NaN" Required 

`VoiceWebSocketTransportInput`object Field Type Required Description `type`"websocket" Required 

`WebSearch.ID`string `WebSearch.Provider`object Field Type Required Description `id`WebSearch.ID Required `name`string Required 

`WebSearch.ResponseEncoded`object `WebSearch.Result`object Field Type Required Description `url`string Required `title`string Optional `content`string Optional `time`object Required 

`Workspace.ID`string `Worktree.CreateInput`object `Worktree.Directory`object Field Type Required Description `directory`AbsolutePath Required `strategy`string Optional 

`Worktree.Info`object `Worktree.List`Worktree.Directory[] `Worktree.RemoveInput`object `WorktreeErrorEncoded`object Field Type Required Description `_tag`"WorktreeError" Required `name`"WorktreeError" Required `data`object Required 

`agent.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"agent.updated" Required `location`Location.Ref Optional `data`object Required 

`artifact.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"artifact.updated" Required `location`Location.Ref Optional `data`object Required 

`command.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"command.updated" Required `location`Location.Ref Optional `data`object Required 

`config.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"config.updated" Required `location`Location.Ref Optional `data`object Required 

`credential.switched`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"credential.switched" Required `location`Location.Ref Optional `data`object Required 

`credential.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"credential.updated" Required `location`Location.Ref Optional `data`object Required 

`env_secret.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"env_secret.updated" Required `location`Location.Ref Optional `data`object Required 

`experimental.job.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"experimental.job.updated" Required `location`Location.Ref Optional `data`object Required 

`experimental.mcp.event`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"experimental.mcp.event" Required `location`Location.Ref Optional `data`object Required 

`experimental.push.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"experimental.push.updated" Required `location`Location.Ref Optional `data`object Required 

`experimental.space.deleted`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"experimental.space.deleted" Required `location`Location.Ref Optional `data`object Required 

`experimental.space.resync`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"experimental.space.resync" Required `location`Location.Ref Optional `data`object Required 

`experimental.space.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"experimental.space.updated" Required `location`Location.Ref Optional `data`object Required 

`filesystem.changed`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"filesystem.changed" Required `location`Location.Ref Optional `data`object Required 

`form.cancelled`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"form.cancelled" Required `location`Location.Ref Optional `data`object Required 

`form.created`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"form.created" Required `location`Location.Ref Optional `data`object Required 

`form.replied`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"form.replied" Required `location`Location.Ref Optional `data`object Required 

`installation.update-available`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"installation.update-available" Required `location`Location.Ref Optional `data`object Required 

`installation.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"installation.updated" Required `location`Location.Ref Optional `data`object Required 

`integration.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"integration.updated" Required `location`Location.Ref Optional `data`object Required 

`location.shutdown`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"location.shutdown" Required `location`Location.Ref Optional `data`object Required 

`mcp.resources.changed`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"mcp.resources.changed" Required `location`Location.Ref Optional `data`object Required 

`mcp.status.changed`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"mcp.status.changed" Required `location`Location.Ref Optional `data`object Required 

`model.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"model.updated" Required `location`Location.Ref Optional `data`object Required 

`models-dev.refreshed`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"models-dev.refreshed" Required `location`Location.Ref Optional `data`object Required 

`permission.asked`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"permission.asked" Required `location`Location.Ref Optional `data`object Required 

`permission.replied`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"permission.replied" Required `location`Location.Ref Optional `data`object Required 

`persistent-pty.added`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"persistent-pty.added" Required `location`Location.Ref Optional `data`object Required 

`persistent-pty.removed`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"persistent-pty.removed" Required `location`Location.Ref Optional `data`object Required 

`persistent-pty.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"persistent-pty.updated" Required `location`Location.Ref Optional `data`object Required 

`plugin.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"plugin.updated" Required `location`Location.Ref Optional `data`object Required 

`project.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"project.updated" Required `location`Location.Ref Optional `data`object Required 

`provider.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"provider.updated" Required `location`Location.Ref Optional `data`object Required 

`pty.created`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"pty.created" Required `location`Location.Ref Optional `data`object Required 

`pty.deleted`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"pty.deleted" Required `location`Location.Ref Optional `data`object Required 

`pty.exited`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"pty.exited" Required `location`Location.Ref Optional `data`object Required 

`pty.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"pty.updated" Required `location`Location.Ref Optional `data`object Required 

`reference.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"reference.updated" Required `location`Location.Ref Optional `data`object Required 

`session.agent.selected`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.agent.selected" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.archived`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.archived" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.compaction.delta`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.compaction.delta" Required `location`Location.Ref Optional `data`object Required 

`session.compaction.ended`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.compaction.ended" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.compaction.failed`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.compaction.failed" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.compaction.started`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.compaction.started" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.created`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.created" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.deleted`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.deleted" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.execution.failed`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.execution.failed" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.execution.interrupted`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.execution.interrupted" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.execution.started`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.execution.started" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.execution.succeeded`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.execution.succeeded" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.forked`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.forked" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.idle`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.idle" Required `location`Location.Ref Optional `data`object Required 

`session.inbox.cancelled`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.inbox.cancelled" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.inbox.delivered`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.inbox.delivered" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.inbox.delivery.changed`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.inbox.delivery.changed" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.inbox.enqueued`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.inbox.enqueued" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.instructions.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.instructions.updated" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.message.content.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.message.content.updated" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.metadata.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.metadata.updated" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.model.selected`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.model.selected" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.moved`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.moved" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.permissions`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.permissions" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.reasoning.delta`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.reasoning.delta" Required `location`Location.Ref Optional `data`object Required 

`session.reasoning.ended`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.reasoning.ended" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.reasoning.started`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.reasoning.started" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.renamed`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.renamed" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.retry.scheduled`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.retry.scheduled" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.revert.cleared`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.revert.cleared" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.revert.committed`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.revert.committed" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.revert.staged`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.revert.staged" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.shell.ended`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.shell.ended" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.shell.started`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.shell.started" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.skill.activated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.skill.activated" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.step.ended`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.step.ended" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.step.failed`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.step.failed" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.step.first-token`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.step.first-token" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.step.started`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.step.started" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.step.streamed`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.step.streamed" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.synthetic`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.synthetic" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.text.delta`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.text.delta" Required `location`Location.Ref Optional `data`object Required 

`session.text.ended`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.text.ended" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.text.started`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.text.started" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.tool.called`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.tool.called" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.tool.durable`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.tool.durable" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.tool.failed`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.tool.failed" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.tool.input.delta`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.tool.input.delta" Required `location`Location.Ref Optional `data`object Required 

`session.tool.input.ended`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.tool.input.ended" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.tool.input.started`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.tool.input.started" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.tool.progress`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.tool.progress" Required `location`Location.Ref Optional `data`object Required 

`session.tool.success`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.tool.success" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.unarchived`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.unarchived" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.usage.recorded`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.usage.recorded" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`session.usage.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.usage.updated" Required `location`Location.Ref Optional `data`object Required 

`session.viewed`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"session.viewed" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`shell.created`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"shell.created" Required `location`Location.Ref Optional `data`object Required 

`shell.deleted`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"shell.deleted" Required `location`Location.Ref Optional `data`object Required 

`shell.exited`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"shell.exited" Required `location`Location.Ref Optional `data`object Required 

`skill.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"skill.updated" Required `location`Location.Ref Optional `data`object Required 

`tui.command.execute`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"tui.command.execute" Required `location`Location.Ref Optional `data`object Required 

`tui.prompt.append`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"tui.prompt.append" Required `location`Location.Ref Optional `data`object Required 

`tui.session.select`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"tui.session.select" Required `location`Location.Ref Optional `data`object Required 

`tui.toast.show`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"tui.toast.show" Required `location`Location.Ref Optional `data`object Required 

`vcs.branch.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"vcs.branch.updated" Required `location`Location.Ref Optional `data`object Required 

`websearch.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"websearch.updated" Required `location`Location.Ref Optional `data`object Required 

`worktree.resolved`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"worktree.resolved" Required `durable`object Required `location`Location.Ref Optional `data`object Required 

`worktree.updated`object Field Type Required Description `id`Event.ID Required `created`number Required `metadata`object Optional `type`"worktree.updated" Required `location`Location.Ref Optional `data`object Required