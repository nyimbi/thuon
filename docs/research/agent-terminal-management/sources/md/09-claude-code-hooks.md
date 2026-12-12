## Hook lifecycle

Claude Code runs hooks at specific points during a session. When an event fires and a matcher matches, Claude Code passes JSON context about the event to your hook handler. For command hooks, input arrives on stdin. For HTTP hooks, it arrives as the POST request body. Your handler can then inspect the input, take action, and optionally return a decision. Events fall into three cadences:- per session: `SessionStart`and`SessionEnd`
- per turn: `UserPromptSubmit`,`Stop`,`StopFailure`, and`Interrupt`
- on every tool call inside the agentic loop: `PreToolUse`and`PostToolUse`, except`EndConversation`calls, which skip both

### How a hook resolves

To see how the event, the matcher, and the handler fit together, consider this`PreToolUse` hook that blocks `rm -rf` commands.
- macOS/Linux
- Windows (PowerShell)

The The script reads the JSON input from stdin, extracts the command, and returns a This script, like the other Bash examples on this page that parse JSON input, uses 

`matcher` narrows to Bash tool calls and Monitor commands, and the `if` condition narrows further to Bash subcommands matching `rm *`:`permissionDecision` of `"deny"` if it contains `rm -rf`. Save it to `.claude/hooks/block-rm.sh` in your project and make it executable with `chmod +x .claude/hooks/block-rm.sh` so Claude Code can run it:`jq`, so install `jq` and make sure it is on your `PATH` before trying them.`Bash "rm -rf /tmp/build"` against the macOS/Linux config. Here’s what happens:
1

Event fires

The 

`PreToolUse` event fires. Claude Code sends the tool input as JSON on stdin to the hook:2

Matcher checks

The matcher 

`"Bash"` matches the tool name, so this hook group activates. If you omit the matcher or use `"*"`, the group activates on every occurrence of the event.3

If condition checks

The 

`if` condition `"Bash(rm *)"` matches because `rm -rf /tmp/build` is a subcommand matching `rm *`, so this handler spawns. If the command had been `npm test`, the `if` check would fail and `block-rm.sh` would never run, avoiding the process spawn overhead. The `if` field is optional; without it, every handler in the matched group runs.4

Hook handler runs

The script inspects the full command and finds If the command had been a safer 

`rm -rf`, so it prints a decision to stdout:`rm` variant like `rm file.txt`, the script would hit `exit 0` instead. Exit code 0 with no output means the hook has no decision to report, so the tool call continues through the normal permission flow. The hook can deny the call, but staying silent doesn’t approve it.5

Claude Code acts on the result

Claude Code reads the JSON decision, blocks the tool call, and shows Claude the reason.

## Configuration

Hooks are defined in JSON settings files. The configuration has three levels of nesting:- Choose a hook event to respond to, like `PreToolUse`or`Stop`
- Add a matcher group to filter when it fires, like “for the Bash tool”
- Define one or more hook handlers to run when matched

This page uses specific terms for each level: 

**hook event**for the lifecycle point,**matcher group**for the filter, and**hook handler**for the shell command, HTTP endpoint, MCP tool, prompt, or agent that runs. “Hook” on its own refers to the general feature.### Hook locations

Where you define a hook determines its scope:
Cloud sessions don’t read your local 

`~/.claude/settings.json`. In a self-hosted environment, Claude Code also runs the hooks the operator seeded from the runner host’s `~/.claude/`, and it runs the hooks in the runner image’s managed settings file when that file is among the managed sources Claude Code applies, which by default means only when neither server-managed settings nor an MDM-delivered Claude Code policy supplies the managed tier. See what carries over from your setup for which settings files and plugins, and so which hooks, reach a cloud session.
For details on settings file resolution, see settings.
Hooks from settings files, managed policy settings, and plugins also run inside subagents. When a subagent calls a tool, tool events such as `PreToolUse` and `PostToolUse` fire the same configured hooks as in the main conversation, and the input carries the `agent_id` and `agent_type` common input fields that identify the subagent.
Administrators can use `allowManagedHooksOnly` in managed settings to restrict which hooks run:
- Your user, project, local, and plugin hooks are blocked. Hooks from plugins force-enabled in managed settings `enabledPlugins`are exempt
- Claude Code also narrows your `statusLine`and`fileSuggestion`settings to managed settings
- Claude Code also disables plugins with a `command`source, including plugins force-enabled in managed settings`enabledPlugins`, unless`disableCommandPluginSources`is explicitly set to`false`.`command`sources require Claude Code v2.1.229 or later
- Claude Code also blocks marketplace `headersHelper`commands unless`disableCommandPluginSources`is explicitly set to`false`, except for a marketplace that managed settings themselves declare

`allowManagedHooksOnly`.
Hook entries merge across settings levels rather than replacing each other: user, project, and local settings add their own hooks without removing managed ones, and the `disableAllHooks` setting can’t disable managed hooks from outside managed settings.
#### Limit HTTP hooks

Set these HTTP hook allowlists in managed settings to cover hooks your organization deploys, or in any settings file to cover other hooks:- `allowedHttpHookUrls`: when defined, Claude Code runs an HTTP hook handler only if its URL matches the merged allowlist
- `httpHookAllowedEnvVars`: when defined, Claude Code interpolates only the environment variables on that list into hook headers

### Matcher patterns

The`matcher` field filters when hooks fire. How a matcher is evaluated depends on the characters it contains:
A matcher on the regular-expression path is tested with JavaScript’s 

`RegExp.prototype.test`, which succeeds on a match anywhere in the value. `Edit.*` matches both `Edit` and `NotebookEdit`; wrap the pattern in `^` and `$`, as in `^Edit$`, when you need a whole-string match.
`FileChanged` and `StopFailure` use a narrower exact-match set of letters, digits, `_`, and `|` only. A hyphen, space, or comma in a matcher for those two events keeps it on the regular-expression path, and only `|` separates alternatives. Every other event with matcher support in the table that follows accepts `|` or `,`.
The `FileChanged` event doesn’t follow these rules when building its watch list. See FileChanged.
Each event type matches on a different field:
Matching 

`StopFailure` on `cloud_credential_error` requires Claude Code v2.1.267 or later, the first version that reports credential-load failures under that value rather than `server_error` or `unknown`.
For most events, Claude Code evaluates the matcher against a field from the JSON input it sends to your hook on stdin. On tool events, that field is `tool_name`. For `PreModelSwitch` and `PostModelSwitch`, Claude Code evaluates the matcher against the canonical name it derives from the `to_model` field, as described under PreModelSwitch. Each hook event section lists the matcher values and the input schema for that event.
This example runs a linting script only when Claude writes or edits a file:
`matcher` field to an event without matcher support, it is silently ignored.
For tool events, you can filter more narrowly by setting the `if` field on individual hook handlers. `if` uses permission rule syntax to match against the tool name and arguments together, so `"Bash(git *)"` runs when any subcommand of the Bash input matches `git *` and `"Edit(*.ts)"` runs only for TypeScript files.
#### Match MCP tools

MCP server tools appear as regular tools in tool events (`PreToolUse`, `PostToolUse`, `PostToolUseFailure`, `PermissionRequest`, `PermissionDenied`), so you can match them the same way you match any other tool name.
MCP tools follow the naming pattern `mcp__<server>__<tool>`, for example:
- `mcp__memory__create_entities`: Memory server’s create entities tool
- `mcp__filesystem__read_file`: Filesystem server’s read file tool
- `mcp__github__search_repositories`: GitHub server’s search tool

`.*` to the server prefix. The `.*` is required: a matcher like `mcp__memory` or `mcp__brave-search` contains only exact-match characters, so it is compared as an exact string and matches no tool.
- `mcp__memory__.*`matches all tools from the- `memory`server
- `mcp__brave-search__.*`matches all tools from a server whose name contains a hyphen
- `mcp__.*__write.*`matches any tool whose name starts with- `write`from any server

`mcp__plugin_<plugin-name>_<server-name>__<tool>`. A matcher written against the bare server key never fires for these tools. For a plugin named `my-plugin` that bundles a server under the key `db`, a `query` tool appears as `mcp__plugin_my-plugin_db__query`, so the matcher for every tool from that server is `mcp__plugin_my-plugin_db__.*`. Use the same scoped tool name in a handler’s `if` field. See Plugin-provided MCP servers for how the scoped name is built.
This example logs all memory server operations and validates write operations from any MCP server:
#### Match Monitor commands

A`PreToolUse` or `PermissionRequest` hook with a `Bash` matcher also runs on shell commands Claude starts with the Monitor tool, but its `allow` and `updatedInput` have no effect on them. Requires Claude Code v2.1.314 or later. Matchers such as `Bash|PowerShell`, `^Bash$`, and `Bash.*` are `Bash` matchers too. A hook with a `Bash` matcher doesn’t run for a WebSocket watch, and a `PostToolUse` hook with one doesn’t run for Monitor.
A hook that runs for a Monitor command can deny it or have Claude Code ask you about it. To allow or rewrite the command, switch from a `Bash` matcher to one that includes Monitor:
- **Matcher that includes Monitor**: with a matcher such as- `Bash|Monitor`or- `.*`, or with no matcher, the hook gets the Monitor call’s own input, and- `allow`and- `updatedInput`apply. In- `if`, name Monitor, as in- `Monitor(tail *)`, which matches by the rules- `Bash(tail *)`follows. If its- `if`names Bash, the hook still gets the Monitor call’s input, but- `allow`and- `updatedInput`have no effect
- `Bash`matcher- `if`, name Bash, as in- `Bash(tail *)`. The hook doesn’t run if its- `if`names Monitor

### Hook handler fields

Each object in the inner`hooks` array is a hook handler: the shell command, HTTP endpoint, MCP tool, LLM prompt, or agent that runs when the matcher matches. There are five types:
- **Command hooks**(- `type: "command"`): run a shell command. Your script receives the event’s JSON input on stdin and communicates results back through exit codes and stdout.
- **HTTP hooks**(- `type: "http"`): send the event’s JSON input as an HTTP POST request to a URL. The endpoint communicates results back through the response body using the same JSON output format as command hooks.
- **MCP tool hooks**(- `type: "mcp_tool"`): call a tool on a configured MCP server.
- **Prompt hooks**(- `type: "prompt"`): send a prompt to a Claude model for single-turn evaluation. The model returns its decision as JSON. See Prompt-based hooks.
- **Agent hooks**(- `type: "agent"`): spawn a subagent that can use tools like Read, Grep, and Glob to verify conditions before returning a decision. Agent hooks are experimental and may change. See Agent-based hooks.

`timeout` starts counting when that hook starts.
If you define the same handler in more than one settings file, it runs once. A plugin’s or skill’s copy of the same handler stays separate.
Handlers run in the current directory with Claude Code’s environment. If the current directory no longer exists, for example a worktree or temp directory that another shell deleted mid-session, Claude Code runs command hooks from the first of these that still exists: the directory the session started in, the project root, your home directory, or the system temp directory. Claude Code records a warning naming the fallback directory in the debug log. For a worktree session that you start from the desktop app, see What worktrees share with the main checkout.
The `$CLAUDE_CODE_REMOTE` environment variable is `"true"` in remote web environments and not set in the local CLI. Claude Code v2.1.199 and later sets `$CLAUDE_CODE_BRIDGE_SESSION_ID` to the Remote Control session ID while the local session has an active Remote Control connection.
#### Common fields

These fields apply to all hook types:
The 

`if` field holds exactly one permission rule. There is no `&&`, `||`, or list syntax for combining rules; to apply multiple conditions, define a separate hook handler for each.
In an `if` condition for a file tool, a `dir/**` pattern such as `"Edit(src/**)"` matches only the `src` directory in the working directory and the files under it. To match a directory named `src` at any depth, write `"Edit(**/src/**)"`.
#### How `if` patterns match Bash commands

For Bash patterns in the `if` field, whether your hook command runs depends on the shape of the pattern and the Bash command Claude is invoking. Leading `VAR=value` assignments are stripped before matching.
When Claude Code can’t split the Bash input into subcommands, it runs your hook without applying the pattern. Because the 

`if` filter is best-effort, use the permission system rather than a hook to enforce an allow or deny.
#### Command hook fields

In addition to the common fields, command hooks accept these fields:##### Exec form and shell form

A command hook runs as exec form when`args` is set, and shell form when `args` is omitted. Set `args` whenever the hook references a path placeholder, since each element is passed as one argument with no quoting. Omit `args` when you need shell features like pipes or `&&`, or when neither concern applies.
**Exec form**runs when

`args` is present. Claude Code resolves `command` as an executable on `PATH` and spawns it directly with `args` as the argument vector. There is no shell, so each `args` element is one argument exactly as written, and path placeholders like `${CLAUDE_PLUGIN_ROOT}` are substituted into `command` and into each `args` element as plain strings.
**Shell form**runs when

`args` is absent. The `command` string is passed to a shell: `sh -c` on macOS and Linux, Git Bash on Windows, or PowerShell when Git Bash isn’t installed. Set the `shell` field to choose explicitly. The shell tokenizes the string, expands variables, and interprets pipes, `&&`, redirects, and globs.
On Windows, exec form requires 

`command` to resolve to a real executable such as a `.exe`. The `.cmd` and `.bat` shims that npm, npx, eslint, and other tools install in `node_modules/.bin` are not executables and can’t be spawned without a shell. To run them in exec form, invoke the underlying script with `node` directly, for example `"command": "node", "args": ["${CLAUDE_PLUGIN_ROOT}/node_modules/eslint/bin/eslint.js"]`. The `node` plus script-path pattern works on every platform because `node.exe` is a real binary. To run a `.cmd` or `.bat` shim by name, use shell form.`CLAUDE_PROJECT_DIR`, `CLAUDE_PLUGIN_ROOT`, and `CLAUDE_PLUGIN_DATA` on the spawned process, so a script can read `process.env.CLAUDE_PLUGIN_ROOT` regardless of how it was launched.
Plugin hooks additionally substitute `${user_config.*}` values, in exec form only: the value is substituted into `command` and into each `args` element as a plain string, so no shell re-parses it.
A shell-form plugin hook whose `command` references `${user_config.*}` fails with an error instead of running. To use an option value from a shell-form hook, read the `$CLAUDE_PLUGIN_OPTION_<KEY>` environment variable, such as `$CLAUDE_PLUGIN_OPTION_WEBHOOK_URL` for a `webhook_url` option, or set `args` to switch the hook to exec form. Before v2.1.207, shell-form plugin hook commands also substituted `${user_config.*}`.
In exec form, 

`command` is the executable name or path only. If `command` is a bare name with no path separator and contains whitespace alongside `args`, Claude Code logs a warning because the spawn will fail: there is no executable named `node script.js`. Move the extra tokens into `args`. Absolute paths with spaces, such as `C:\Program Files\nodejs\node.exe`, are a single valid executable and don’t trigger the warning.#### HTTP hook fields

In addition to the common fields, HTTP hooks accept these fields:
Claude Code sends the hook’s JSON input as the POST request body with 

`Content-Type: application/json`. The response body uses the same JSON output format as command hooks.
Error handling differs from command hooks; see HTTP response handling.
This example sends each `PreToolUse` event for the Bash tool to a service that checks the command, authenticating with a token from the `MY_TOKEN` environment variable:
#### MCP tool hook fields

In addition to the common fields, MCP tool hooks accept these fields:
This example calls the 

`security_scan` tool on the `my_server` MCP server after each `Write` or `Edit`, passing the edited file’s path:
##### How the tool’s result is read

To block an action or add context for Claude, have the MCP tool return a single text content item containing only a JSON output object. If the tool returns`isError: true`, the hook produces a non-blocking error and execution continues. To block the action instead, set `onFailure: "block"`.
If a hook error contains one of these messages, Claude Code couldn’t read the tool’s answer, so the hook gave no verdict:
`PreToolUse`, Claude Code refuses the tool call the hook was checking. On other events such as `UserPromptSubmit`, `PostToolUse`, and `Stop`, the error is non-blocking.
If the error keeps appearing, return less data from the tool, or change the hook’s `tool` or `input` so the answer is smaller.
##### When the server is still connecting

On events where a hook can block or change the result, such as`PreToolUse` or `Stop`, Claude Code waits for a connecting server before it calls the tool, for at most `MCP_TIMEOUT` and within the hook’s own `timeout`. On observational events, such as `Notification` or `SessionEnd`, it doesn’t wait.
A server showing the `cached` status connects when the hook calls its tool. If the server isn’t connected at that point, the hook fails. The hook doesn’t start an OAuth flow, so authenticate the server from `/mcp` first.
##### Events that fire before MCP servers are available

`SessionStart` at launch, including with `--continue` or `--resume`, and every `Setup` event fire before the session’s MCP servers are available to hooks. Claude Code skips their `mcp_tool` hooks without calling the tool, and the debug log records `mcp_tool hooks are not available for the 'SessionStart' hook event (no MCP client context)`, or the same message naming `Setup`. When `SessionStart` fires again later in the session, after `/clear` or a compaction, its `mcp_tool` hooks run. For anything the session needs at launch, use a `type: "command"` hook on `SessionStart` instead.
#### Prompt and agent hook fields

In addition to the common fields, prompt and agent hooks accept these fields:### Reference scripts by path

Use these placeholders to reference hook scripts relative to the project or plugin root, regardless of the working directory when the hook runs:- `${CLAUDE_PROJECT_DIR}`: the directory the session started in, which is the worktree when you start with the- `--worktree`flag. Claude Code also sets this variable in the environment of stdio MCP servers and plugin LSP servers. On v2.1.345 or later, after you run- `/cd`, command hooks defined only in the new directory’s settings get that directory.
- `${CLAUDE_PLUGIN_ROOT}`: the plugin’s installation directory, for scripts bundled with a plugin. See plugin environment variables for how the path behaves across updates.
- `${CLAUDE_PLUGIN_DATA}`: the plugin’s persistent data directory, for dependencies and state that should survive plugin updates.

**Worktrees are different.**If Claude enters a worktree during the session, Claude Code keeps

`${CLAUDE_PROJECT_DIR}` where it was and passes the worktree path to your hooks a different way:- `${CLAUDE_PROJECT_DIR}`remains the same- `${CLAUDE_PROJECT_DIR}/.claude/hooks/check-style.sh`still runs the script there.
- `cwd`follows Claude- `cwd`field in the hook’s input JSON is the worktree root after Claude enters a worktree, and the new directory after Claude runs- `cd`. Read it when a hook needs to know which directory Claude is working in.

`${CLAUDE_PROJECT_DIR}` points.- Project scripts
- Plugin scripts

This example uses 

`${CLAUDE_PROJECT_DIR}` to run a style checker from the project’s `.claude/hooks/` directory after any `Write` or `Edit` tool call:### Hooks in skills and agents

In addition to settings files and plugins, hooks can be defined directly in skills and subagents using frontmatter, in the same configuration format as settings-based hooks. How long Claude Code keeps them registered depends on the component:- **Subagent hooks**: Claude Code runs them only while that subagent is running and removes them when it finishes. Claude Code converts a- `Stop`hook here to- `SubagentStop`, the event it fires when a subagent completes.
- **Skill hooks**: these don’t run before you or Claude invoke the skill. They’re removed when you exit or leave the conversation with a command such as- `/clear`or- `/resume`. To remove one sooner, see- `once`.

`PreToolUse` hook that matches `Bash` and runs a security validation script:
`-p` in a folder you haven’t trusted.
Frontmatter hooks in a project subagent run only after you accept the workspace trust dialog for the folder the agent file came from. A `-p` session doesn’t count as accepting it. What runs before you trust a folder compares this with the settings-file rule, and the subagents page lists which scopes are exempt.
#### Limits on skill hooks

When a skill’s frontmatter hooks don’t fire after you or Claude invoke the skill, run`/hooks` in that session. If it lists them, see Hook not firing. If it lists none of them, the skill may be under a plugin-only lock or past a hook limit, and runs without any of its frontmatter hooks. Check for each case:
- **Plugin-only lock**: if you’re in an organization, your administrator can lock hooks to plugins and managed settings with the- `strictPluginOnlyCustomization`managed setting. A skill keeps its frontmatter hooks under that lock only if it’s a plugin skill, a bundled skill, or a skill in the managed settings directory. The hooks in your own settings files don’t run either.- **Check**: type- `/status`in a Claude Code session. If the- `Setting sources`line includes- `Enterprise managed settings`, ask your administrator whether- `strictPluginOnlyCustomization`locks hooks.
- **Fix**: move the skill into a plugin, because plugin skills keep their frontmatter hooks. List the plugin in a marketplace, then install it from there. If Claude Code refuses the marketplace with- `is blocked by enterprise policy`, ask your administrator to allow that marketplace.
 
- **Hook limit**: in Claude Code v2.1.304 or later, each source of skills has its own limit per session. Your project, your personal skills folder, and each plugin count as separate sources. The skills from one source can register at most 1,024 hooks. Those hooks’ matchers can total at most 16,384 characters. A matcher with several hooks under it counts once for each hook.- **Check**: repeat the session where the hook didn’t fire, with debug logging on:- Start a new session from your shell with `claude --debug`. In the Desktop app, type`/debug`first in a new local session instead.
- Invoke the same skills in the same order, including the ones Claude invoked, because both totals build up skill by skill. Ask Claude to invoke any skill you can’t type as a command.
- Search the debug log for `registers none of its hooks`. A line containing that text names the skill that went past the limit.
 
- Start a new session from your shell with 
- **Fix**: declare fewer hooks or shorter matchers in that skill or in the other skills from its source, then start a new session. If those skills aren’t yours to edit, ask their author for that change. Until then, start a new session and invoke the skill you need before any other skill from its source.
 

### The `/hooks` menu

Type `/hooks` in a terminal session to open a read-only browser for your configured hooks. The list labels each hook with where it comes from, such as user settings, project settings, local settings, a plugin, or the current session.
Select a hook to see the full text of what it runs and where it’s defined, such as the path of its settings file or the name of its plugin.
To browse all hook events, including ones with no hooks configured, select `All events` at the end of the list.
### Disable or remove hooks

To remove a hook defined in a settings file, delete its entry from that file. To temporarily disable all hooks without removing them, set`"disableAllHooks": true` in your settings file. Claude Code reads the value left after settings precedence applies, so a `"disableAllHooks": false` in a project’s `.claude/settings.json` overrides a `true` in your user settings. To turn hooks off for one run whatever the project’s settings say, pass `--settings '{"disableAllHooks": true}'`, which takes precedence over project and local settings. There is no way to disable an individual hook while keeping it in the configuration.
The `disableAllHooks` setting respects the managed settings hierarchy. If an administrator has configured hooks through managed policy settings, `disableAllHooks` set in user, project, or local settings can’t disable those managed hooks. Only `disableAllHooks` set at the managed settings level can disable managed hooks. For the full reach of each level, see `disableAllHooks`.
Direct edits to hooks in settings files are normally picked up automatically by the file watcher.
## Hook input and output

Command hooks receive JSON data via stdin and communicate results through exit codes, stdout, and stderr. HTTP hooks receive the same JSON as the POST request body and communicate results through the HTTP response body. This section covers fields and behavior common to all events. Each event’s section under Hook events includes its specific input schema and decision control options. On macOS and Linux, command hooks run in their own session without a controlling terminal. The hook process and any child processes can’t open`/dev/tty` or send escape sequences directly to the Claude Code interface. To show the user a message, return the `systemMessage` field, which some events discard or deliver elsewhere. To trigger a desktop notification, set a window title, or ring the bell, return `terminalSequence` instead.
### Common input fields

Hook events receive these fields as JSON, in addition to event-specific fields documented in each hook event section. For command hooks, this JSON arrives via stdin. For HTTP hooks, it arrives as the POST request body.`agent_id` and `agent_type` tell your script which agent a hook fired in, such as a subagent, an in-process teammate, or the agent you chose with `--agent`:
`SessionStart` hooks can also receive a `model` field. `PreModelSwitch` and `PostModelSwitch` hooks receive `from_model` and `to_model` instead, so use a PostModelSwitch hook to follow the model as it changes during a session.
There is no `$CLAUDE_MODEL` environment variable. The hook can read `$ANTHROPIC_MODEL` if you set it in your shell, but that value doesn’t change when you switch models with `/model` during a session.
A hook process inherits the parent environment, apart from the `OTEL_*` exporter variables that Claude Code removes from every subprocess it spawns and, when `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB` is set to `1`, the variables it strips. In a session that gets the HIPAA configuration, Claude Code also removes Anthropic credentials from the hook’s environment.
For example, a `PreToolUse` hook for a Bash command receives this on stdin:
`tool_name`, `tool_input`, and `tool_use_id` fields are event-specific. Each hook event section documents the additional fields for that event.
### Exit code output

When your hook’s run finishes, Claude Code uses its exit code to decide whether to continue with the action that triggered it, such as a tool call or a prompt:- **Success**: your hook exits 0. Claude Code applies any JSON output fields your hook printed, and the action goes ahead unless those fields block or deny it. Hooks that start a background process covers the exception.
- **Blocking error**: your hook exits 2. On events that can block, Claude Code stops the action.
- **Non-blocking error**: your hook exits with any other code, or fails in some other way, such as failing to start or printing invalid JSON. The action proceeds unless the hook is one whose failure blocks the action, such as a hook with its- `onFailure`field set to- `"block"`. When a- `PreToolUse`hook fails and the call proceeds, look for a- `<hook name> hook failed`notice in the terminal transcript.

`PreToolUse` hook exits 1 but prints JSON that passes validation, that JSON can still decide what happens.
The following table shows the outcome on an event such as `PreToolUse` for each combination of stdout and exit code:
Some events have their own rules:

- `WorktreeCreate`
- `WorktreeRemove`
- `Stop`,- `SubagentStop`,- `TaskCompleted`,- `TeammateIdle`, and a plugin’s- `UserPromptSubmit`hook- `No such file`or- `can't open`in any letter case, Claude Code assumes a missing script, so exit 2 is a non-blocking error. Correct the script path if it’s wrong. Otherwise, print- `decision: "block"`JSON with a- `reason`on stdout and exit 0.
- `Elicitation`and- `ElicitationResult`- `hookSpecificOutput`when your hook exits 0, and ignores it on any other exit code.
- **Events that discard hook output, such as**: Claude Code ignores your JSON on any exit code, apart from side-effect fields like- `StopFailure`- `terminalSequence`, which still fire.

#### Exit code 0

Exit 0 means success, and is the intended exit code when you print JSON for structured control. When your hook exits 0 but prints JSON that can’t be parsed or fails schema validation, the action goes ahead unless the hook is one whose failure blocks the action. Instead of a success with your fields applied, the run is a non-blocking error. If you see a parse or validation message under a`<hook name> hook failed` notice, use it to fix your output. For a hook that isn’t async, your stdout counts as JSON output only when you print one JSON object, on one line or several, with nothing around it but whitespace. Claude Code reads any other stdout as plain text or a parse failure:
- **Output that doesn’t start with**: plain text. A JSON array and a quoted JSON string are plain text by this rule.- `{`, or that starts with- `{`and doesn’t end with- `}`
- **Two or more lines that each parse as JSON on their own, the first starting with**: plain text when no line is a JSON output object that sets a field. When one line is, the output is a parse failure, so print that object with nothing else on stdout.- `{`and the last ending with- `}`
- **Anything else that starts with**: a parse failure.- `{`and ends with- `}`but isn’t valid JSON

- `UserPromptSubmit`,- `UserPromptExpansion`,- `SessionStart`, and- `PostModelSwitch`
- `PreCompact`

`PreToolUse`, enable debug logging. To surface a warning to Claude from a `PostToolUse` or `PostToolUseFailure` hook, exit 2 instead so Claude sees the stderr even though the tool already ran.
#### Exit code 2

Exit with code 2 to block the action. On events that can block, Claude Code stops the action: a`PreToolUse` hook blocks the tool call, for example, and a `UserPromptSubmit` hook rejects the prompt.
The message that comes with the block is your hook’s stderr. If your hook also printed JSON that makes a blocking decision, Claude Code uses that decision’s reason instead.
Exit code 2 still blocks with most JSON your hook prints:
- **JSON that sets**: on events such as- `continue: false`- `Stop`and- `SubagentStop`, the field takes precedence over exit code 2, so Claude or the subagent ends its turn. To keep Claude or the subagent working, leave the field out. On- `PreToolUse`, the tool call stays blocked with or without the field.
- **Other JSON that passes schema validation**: Claude Code still reads the JSON output fields. Even a- `permissionDecision`of- `"allow"`doesn’t let the action through. On- `Elicitation`and- `ElicitationResult`, an exit-2 hook’s- `hookSpecificOutput`is ignored.
- **JSON that fails schema validation**: the hook still blocks. Claude Code uses your stderr as the blocking reason and records the validation failure in the debug log.

`rm` and any input it can’t read with `jq`, and leaves every other command to the normal permission flow:
`PreToolUse` hook on `Bash`, a command that starts with `rm` is blocked, and Claude receives the hook’s stderr as the tool’s error, prefixed with the event name, the tool name, and the hook’s command:
#### Other exit codes

If you see a`PreToolUse:<tool> hook failed` notice with your hook’s stderr under it, your hook didn’t stop the call.
For example, a `PreToolUse` hook on `Bash` that prints `something broke` to stderr and exits with code 1 leaves this line under the `PreToolUse:Bash hook failed` notice:
`No such file or directory` message for your script’s path means the hook didn’t run:
`hook failed` notice. To block the action when the hook can’t start, set `onFailure: "block"`.
#### Timeouts

By default, a`command`, `http`, or `mcp_tool` hook can run for 600 seconds, a `prompt` hook for 30, and an `agent` hook for 60. To change a hook’s limit, set its `timeout` field. These events have their own defaults:
- `UserPromptSubmit`,- `Interrupt`,- `PreModelSwitch`, and- `PostModelSwitch`: 30 seconds
- `MessageDisplay`: 10 seconds
- `SessionEnd`: hooks share a 1.5-second budget

`command`, `http`, or `mcp_tool` hook reaches its timeout, Claude Code cancels it and discards its output, unless it’s a command hook running in the background with `async: true`. On most events, a timed-out hook renders no decision. On `PreModelSwitch`, a hook canceled at its timeout blocks the model switch.
On `PreToolUse`, a timed-out `command`, `http`, or `mcp_tool` hook doesn’t block the tool call, except for hooks whose failure blocks the action. The call continues through the normal permission flow, so don’t count on a stalled hook to act as a gate. To block the call when the hook times out, set `onFailure: "block"`. An Agent SDK callback hook that exceeds its timeout blocks the tool call.
If you use Code Mode, timeouts on 

`PreToolUse` work differently. See Tool call refused by a hook.#### Hooks that start a background process

A hook can start a long-running program, such as a dev server, and leave it running while the session continues. In the hook’s script or shell form command:- Run the program in the background
- Redirect its stdout and stderr. For example, the Bash command `npm run dev > dev-server.log 2>&1 &`sends both to a file. If you don’t redirect them, a hook that isn’t async takes up to 10 seconds to finish after its own process exits.

`stdio went quiet` and `refusing to honor the suspect capture`.
This `PreToolUse` hook script prints the decision with `policy-check.sh`, then uploads metrics in the background:
- `|| exit $?`
- `>/dev/null 2>&1 &`- `upload-metrics.sh`in the background with its output redirected, so it doesn’t keep the hook’s output open.

`policy-check.sh` exit 2, then trigger a tool call that the hook matches. The tool call is blocked.
#### Block the action when a hook fails

On most events, when a hook fails or times out, Claude Code still carries out the action. A policy hook with a wrong path or a crashing script then lets everything through. To block the action instead, set`"onFailure": "block"` on a `command`, `http`, or `mcp_tool` hook. Requires Claude Code v2.1.295 or later. On `mcp_tool` hooks, `onFailure` requires v2.1.328 or later.
For Agent SDK callback hooks, see Block the action when a callback fails.
On Windows without Git Bash, a shell-form 

`PreToolUse`, `PermissionRequest`, or `PreSkillShellCommand` command hook that fails with `onFailure` unset can instead block the action.`PreToolUse` hook in `.claude/settings.json` runs a project script before each Bash tool call, and blocks the command if the script fails:
`check-command.js` missing and ask Claude to run a Bash command such as `ls`. Claude Code blocks the call, and the error includes `failed; blocking because onFailure is "block"` followed by node’s own error output, trimmed here to one line:
`timed out` instead of `failed`. Without `onFailure` set, the same missing script is a non-blocking error and `ls` runs.
Each of these counts as a failure:
- **Can’t start**: a command hook fails to start, for example because the script or executable doesn’t exist
- **Exit code other than 0 or 2**: counts for a command hook even if it printed JSON that allows the action, such as- `permissionDecision: "allow"`. To return a JSON decision, exit 0
- **HTTP error**: an HTTP hook’s connection fails, or the response status isn’t 2xx
- **MCP failure**: an- `mcp_tool`hook’s server isn’t connected, or its tool returns an error. With- `"block"`set on an event such as- `PreToolUse`or- `UserPromptSubmit`, a non-empty answer also counts unless it’s- `{}`or JSON that sets a hook output field other than- `reason`
- **Timeout**: the hook reaches its- `timeout`
- **Invalid output**: the JSON output can’t be parsed or fails schema validation. For an HTTP hook, a 2xx body that is neither empty nor a JSON object also counts. Plain-text stdout from a command hook isn’t a failure

`"block"` set, a failure does what exit code 2 does on that event, except on `PermissionRequest`, where it denies the request. For example, a `PreToolUse` failure blocks the tool call and a `UserPromptSubmit` failure blocks the prompt.
The field has no effect on these hooks:
- `Stop`,- `SubagentStop`,- `TaskCompleted`, and- `TeammateIdle`hooks
- **Background command hooks**: command hooks that set- `async`or- `asyncRewake`

If you use Code Mode, timeouts on 

`PreToolUse` work differently. See Tool call refused by a hook.#### Failed hooks on Windows without Git Bash

If the error for a blocked tool call or injected command includes this text, a command hook on`PreToolUse`, `PermissionRequest`, or `PreSkillShellCommand` failed or timed out and blocked it:
`PowerShell started no program`, start with the fixes for a `command` that is only quoted strings, which PowerShell prints instead of running.
Without Git Bash, any exit code other than 0 or 2 from that hook counts as a failure, even when it prints JSON that doesn’t deny the call. To find out why the hook failed, check the debug log. Then pick the fix that matches your hook:
- **The call should go ahead when the hook fails**: add- `"onFailure": "continue"`to the hook
- **The hook exits 1 to warn but must block when it crashes**: with- `"onFailure": "continue"`, the call goes ahead on exit code 1, warning or crash alike. Add- `"onFailure": "block"`instead, and have the script exit 0 where it warns, so those calls go ahead. To still show the warning on- `PreToolUse`, print it to stdout as the- `systemMessage`field of one JSON object.
- **The hook is written for Bash**: without Git Bash, a shell-form hook with no- `shell`set runs in PowerShell, where it can fail. Install Git for Windows, or set- `CLAUDE_CODE_GIT_BASH_PATH`if Git Bash is installed where Claude Code doesn’t find it. Then start a new session.
- **The hook runs one**: put the program in- `.exe`, not a- `.cmd`or- `.bat`file- `command`and its arguments in- `args`to use exec form, and add- `"onFailure": "block"`. Claude Code then starts the program with no shell. Without- `"onFailure": "block"`, the call can go ahead when the program fails, is missing, or times out
- **A PowerShell guard hook that must block on failure**: with- `onFailure`unset, it stops doing so once Git for Windows is installed and Claude Code finds Git Bash. Add- `"onFailure": "block"`so a failure or a timeout blocks the call with or without Git Bash. Also set- `"shell": "powershell"`so the hook keeps running in PowerShell from then on instead of in Git Bash

`blocking because Git Bash wasn't found and this hook doesn't set "shell" to "powershell", so only exit code 0 or 2 counts as its verdict.`
#### PowerShell started no program

A hook with this error ran in PowerShell, which prints a`command` that is only quoted strings, such as `"command": "\"C:\\Tools\\guard.exe\""`, instead of running it.
- **To print text, such as JSON**: set- `"shell": "powershell"`, and the hook exits 0
- **To run a**: set- `.ps1`,- `.cmd`, or- `.bat`file, or a- `.exe`whose path has a variable- `"shell": "powershell"`and put- `&`before the quoted path. Leave- `$HOME`as written, and spell environment variables as the- `check.ps1`example spells- `$env:CLAUDE_PROJECT_DIR`
- **To run one**: remove the inner quotes from- `.exe`at a path without- `$`- `command`, then apply the fix for a hook that runs one- `.exe`, writing- `"args": []`if the program takes no arguments
- **To run a script written for Bash**: apply the fix for a hook written for Bash

#### Exit code 2 behavior per event

Exit code 2 is the way a hook signals “stop, don’t do this.” The effect depends on the event, because some events represent actions that can be blocked (like a tool call that hasn’t happened yet) and others represent things that already happened or can’t be prevented. If your hook exits 2 and also sets`continue: false`, check Exit code 2 first, because the result can differ from your event’s row.
If a 

`SessionStart`, `SubagentStart`, or `PostModelSwitch` hook exits with code 2, the session or subagent proceeds. You see the stderr under a `<hook name> hook failed` notice in the terminal transcript. For a `SubagentStart` hook, look in the subagent’s transcript.
### HTTP response handling

HTTP hooks use HTTP status codes and response bodies instead of exit codes and stdout. To block the action when the request fails or returns a non-2xx status, set`onFailure: "block"`. To block a tool call or deny a permission, return a 2xx response with a JSON body containing the appropriate decision fields.
After a non-blocking error, the action goes ahead unless the hook is one whose failure blocks the action. Except on events with their own failure contract in the per-event table, such as `WorktreeCreate`, you get these results for each response or failure:
- **2xx with an empty body**: success, equivalent to exit code 0 with no output
- **2xx with a JSON object body**: parsed using the same JSON output schema as command hooks. A body that fails schema validation is a non-blocking error
- **2xx with any other body, such as plain text**: non-blocking error, handled the same as a non-2xx status. Claude Code doesn’t add the text to Claude’s context
- **Non-2xx status**: non-blocking error
- **Connection failure**: non-blocking error
- **Timeout**: the hook is canceled, as described under Timeouts

### JSON output

Exit codes only let you block or stay silent, but JSON output gives you finer-grained control. Instead of exiting with code 2 to block, exit 0 and print a JSON object to stdout. Claude Code reads specific fields from that JSON to control behavior, including decision control for blocking, allowing, or escalating to the user.Choose one approach per hook: either use exit codes alone for signaling, or exit 0 and print JSON for structured control. For what happens when you mix them, see Exit code output.

`additionalContext`, `systemMessage`, and `initialUserMessage` strings, and its plain stdout, are capped at 10,000 characters:
- **Scope**: Claude Code measures each string on its own, even when several hooks run for the same event. For JSON output, each field is measured separately; plain stdout is measured whole.
- **Over the limit**: except for PreCompact stdout, Claude Code saves the output to a file in the session directory. It replaces the output with the file path and a preview of up to the first 2,000 characters.
- **Reading the file**: Claude Code doesn’t ask Claude to read the file, so keep anything Claude must always see within the cap.

- **Universal fields**like- `continue`are listed in the table below. Every event accepts them, but some events discard them or deliver- `systemMessage`somewhere other than the transcript.- `terminalSequence`works on those events too, with the exceptions listed under Emit terminal notifications.
- **Top-level**are used by some events to block or provide feedback.- `decision`and- `reason`
- `hookSpecificOutput`- `hookEventName`field set to the event name.

To stop the current turn:

`PreToolUse` and `PostToolUse` hooks, the stop applies even when the tool call fails or completes while Claude is still streaming a response. It doesn’t apply when the permission check refuses a `PreToolUse` call.
#### Emit terminal notifications

Hooks run without a controlling terminal, so writing escape sequences directly to`/dev/tty` fails. Instead, return the escape sequence in the `terminalSequence` field and Claude Code emits it for you through its own terminal write path. This is race-free and works on Windows where there is no `/dev/tty`.
The field accepts a string of one or more allowlisted escape sequences:
- OSC `0`,`1`,`2`: window and icon titles
- OSC `9`: iTerm2, ConEmu, Windows Terminal, and WezTerm notifications, including`9;4`taskbar progress
- OSC `99`: Kitty notifications
- OSC `777`: urxvt, Ghostty, and Warp notifications
- Bare BEL

`systemMessage` and `continue`, such as `Notification` and `StopFailure`. It has some limits:
- Claude Code writes the sequence only in an interactive session, and only while its interface is open. In non-interactive mode with the `-p`flag and in the Agent SDK, it ignores the field.
- The field works only from a hook that doesn’t run in the background, so leave `async`and`asyncRewake`off.
- A `WorktreeCreate`command hook can’t return JSON, because Claude Code reads its stdout as the worktree path. An HTTP`WorktreeCreate`hook returns JSON and can include the field.

`Notification` hook in a terminal that reads OSC `777`, such as Ghostty or Warp. The script’s `jq -nc --arg` call builds the JSON output and escapes any quotes, backslashes, and newlines in the notification message:
#### Get terminal notifications inside tmux or GNU screen

When Claude Code runs inside tmux or GNU screen, OSC sequences need the following to reach your terminal application:- **tmux 3.3 or later**: add- `set -g allow-passthrough on`to- `~/.tmux.conf`, then run- `tmux source-file ~/.tmux.conf`from a shell. The option applies to every program in those panes, not only Claude Code. With- `on`, only panes tmux is showing can send them. To let other panes in a session you’re attached to send them too, use- `all`in place of- `on`, on tmux 3.4 or later.
- **GNU screen**: keep Claude Code’s window showing in screen, because sequences from a background window don’t reach your terminal application

#### Add context for Claude

The`additionalContext` field passes a string from your hook into Claude’s context window. Claude Code wraps the string in a system reminder and inserts it into the conversation at the point where the hook fired. Claude reads the reminder on the next model request, but it doesn’t appear as a chat message in the interface.
Return `additionalContext` inside `hookSpecificOutput` alongside the event name:
- SessionStart and SubagentStart: at the start of the conversation, before the first prompt
- UserPromptSubmit and UserPromptExpansion: alongside the submitted prompt
- PreToolUse, PostToolUse, PostToolUseFailure, and PostToolBatch: next to the tool result
- Stop and SubagentStop: at the end of the turn. The conversation continues so Claude can act on the feedback. See Stop decision control
- PostModelSwitch: with the next request after the switch. See PostModelSwitch decision control for timing

`additionalContext` for the same event, Claude receives all of the values.
If your string contains a `<system-reminder>` or `</system-reminder>` tag, Claude receives the string with that tag’s `<` replaced by `<`.
Use `additionalContext` for information Claude should know about the current state of your environment or the operation that just ran:
- **Environment state**: the current branch, deployment target, or active feature flags
- **Conditional project rules**: which test command applies to the file just edited, which directories are read-only in this worktree
- **External data**: open issues assigned to you, recent CI results, content fetched from an internal service

`bun test`” reads as project information. Text framed as out-of-band system commands can trigger Claude’s prompt-injection defenses, which causes Claude to surface the text to you instead of treating it as context.
Claude Code saves the injected text in the session transcript. For mid-session events like `PostToolUse` or `UserPromptSubmit`, when you resume with `--continue` or `--resume`, Claude Code replays the saved text rather than re-running the hook for past turns, so values like timestamps or commit SHAs become stale. `SessionStart` hooks run again on resume with `source` set to `"resume"`, or `"fork"` if you added `--fork-session`, so they can refresh their context.
#### Decision control

Not every event supports blocking or controlling behavior through JSON. The events that do each use a different set of fields to express that decision. This table shows the decision pattern and key fields for each group of events:
A few events can also rewrite content rather than only allow or block it:

- `PreToolUse`:- `updatedInput`directly under- `hookSpecificOutput`replaces a tool’s arguments before it runs. See PreToolUse decision control
- `PermissionRequest`:- `updatedInput`inside the- `decision`object. See PermissionRequest decision control
- `PostToolUse`:- `updatedToolOutput`replaces the tool’s result. See PostToolUse decision control, including limits in a Cowork cloud session
- `UserPromptSubmit`: can’t replace the prompt; it only injects- `additionalContext`alongside it

- Top-level decision
- PreToolUse
- PermissionRequest

The only value for 

`decision` is `"block"`. To allow the action to proceed, omit `decision` from your JSON, or exit 0 without any JSON at all:## Hook events

Each event corresponds to a point in Claude Code’s lifecycle where hooks can run. The sections below are ordered to match the lifecycle: from session setup through the agentic loop to session end. Each section describes when the event fires, what matchers it supports, the JSON input it receives, and how to control behavior through output.### SessionStart

Runs when Claude Code starts a new session or resumes an existing session. Useful for loading development context like existing issues or recent changes to your codebase, or setting up environment variables. Only`type: "command"` and `type: "mcp_tool"` hooks are supported. See MCP tool hook fields for when `mcp_tool` hooks run.
The matcher value corresponds to how the session was initiated:
After you start a terminal session or run 

`/clear` in one, Claude Code sends your prompt once the synchronous SessionStart hooks finish, so Claude has their context. To take the prompt back into the input while it waits, press `Esc`.
If a plugin finishes loading after the session starts, your prompt can reach Claude without the context from that plugin’s hooks.
#### SessionStart input

In addition to the common input fields, SessionStart hooks receive`source` and optionally `model`, `agent_type`, and `session_title`:
A session you haven’t named can still have a generated title. That title isn’t a custom title and doesn’t appear in 

`session_title`.
When `source` is `"resume"` or `"fork"` and the transcript contains at least one response from Claude, SessionStart hooks also receive the four fields below. Your hook can use them to report what resuming a stale conversation costs before the first request, for example in a `systemMessage`. These fields require Claude Code v2.1.251 or later.
This example shows the input for a session resumed 90 minutes after its last response:

#### SessionStart decision control

A SessionStart hook can add context for Claude, supply the first user message, set the session title, watch files, and reload skills. Return the field for each one, in addition to the JSON output fields available to all hooks:
This output adds context and names the session:

`initialUserMessage` or `sessionTitle`, install the plugin before the session starts. Claude Code ignores both fields from a plugin that finishes installing after the SessionStart hooks have run.
#### Reload skills that a hook installs

To make skills that a SessionStart hook installs available in the same session, return`reloadSkills`. Skill discovery normally runs before SessionStart hooks finish, so without it, files a hook writes into `~/.claude/skills/` or `.claude/skills/` can be missing when the first prompt runs.
This example syncs a repository that has one `SKILL.md` at its root, then requests the re-scan:
`protocol.file.allow=never` in the command, you can’t clone from a folder path.
#### Persist environment variables

SessionStart hooks have access to the`CLAUDE_ENV_FILE` environment variable, which provides a file path where you can persist environment variables for the shell commands Claude runs later in the session.
To set individual environment variables, write `export` statements to `CLAUDE_ENV_FILE`. Use append (`>>`) to preserve variables set by other hooks:
`$PATH` reference in `export PATH="$PATH:./node_modules/.bin"`.
##### Persisted variables in PowerShell commands

PowerShell commands receive the variables from`CLAUDE_ENV_FILE` too, in Claude Code v2.1.296 or later, but PowerShell never runs the file. Claude Code reads the assignments out of it and copies them into the PowerShell command’s environment instead. It does so only when every line is one of the following, across what every hook in this session wrote and any script you set `CLAUDE_ENV_FILE` to before launch:
- A blank line or a `#`comment
- One assignment at the start of the line, written `export NAME=value`,`declare -x NAME=value`, or`NAME=value`, with a value Bash would use exactly as written, made of any mix of these parts: unquoted text that uses only letters, digits, and the characters`_ @ % + = : , . / -`, text in single quotes, and text in double quotes where any`$`, backtick, or`"`inside is escaped with a backslash

`export PATH="$PATH:./node_modules/.bin"` with its unescaped `$PATH`, a `source` command, or the `$'...'` strings that `direnv export bash` prints, PowerShell commands receive none of the variables, and `claude --debug` logs `Session environment is not all plain assignments`. Bash commands still receive all of them. On Windows, PowerShell commands also don’t receive a variable whose value contains `/` or `\`, because Git Bash and Windows write paths differently. A sandboxed PowerShell command receives none of the variables.
`CLAUDE_ENV_FILE` is available for SessionStart, Setup, CwdChanged, and FileChanged hooks. Other hook events don’t have access to this variable, and neither does a hook that runs in PowerShell, whether through `"shell": "powershell"` or by default on Windows without Git Bash.### Setup

Fires when you launch Claude Code with`--init-only`, or with `--init` or `--maintenance` in non-interactive mode with the `-p` flag. Use it for one-time dependency installation or scheduled cleanup that you trigger explicitly from CI or scripts. For per-session initialization, use SessionStart instead.
The matcher value corresponds to the CLI flag that triggered the hook:
When you run 

`claude --init-only`, Claude Code runs Setup hooks and `SessionStart` hooks with the `startup` matcher, then exits without starting a conversation.
When you start or continue a conversation with `-p`, you also need to supply a prompt, as an argument or piped on stdin. You can skip the prompt when a `SessionStart` hook supplies `initialUserMessage` or when you resume a session with a deferred tool call.
On success, `--init-only` prints nothing to the terminal. To confirm the hooks ran, start with `claude --debug-file <path> --init-only`, replacing `<path>` with a log file location, and check the log for the Setup and SessionStart hook entries.
Because Setup doesn’t fire on every launch, a plugin that needs a dependency installed can’t rely on Setup alone. The practical pattern is to check for the dependency on first use and install on miss, for example a hook or skill that tests for `${CLAUDE_PLUGIN_DATA}/node_modules` and runs `npm install` if absent. See the persistent data directory for where to store installed dependencies. If you distribute your plugin through a marketplace, you may not need this pattern: Claude Code installs eligible Node.js package dependencies automatically when it caches the plugin.
#### Setup input

In addition to the common input fields, Setup hooks receive a`trigger` field set to either `"init"` or `"maintenance"`:
#### Setup decision control

Setup hooks can’t block; execution continues on any exit code. On every exit code, Claude Code discards a Setup hook’s JSON output fields, such as`systemMessage`, `continue`, and `hookSpecificOutput.additionalContext`. With `-p`, a Setup hook’s stdout, stderr, and exit code appear in the run’s output only as `hook_response` events when you launch with `--output-format stream-json --verbose`.
Setup hooks have access to `CLAUDE_ENV_FILE`. If your hook writes variables to that file, they persist into subsequent Bash commands for the session, as in SessionStart hooks. Only `type: "command"` hooks run on `Setup`. A `type: "mcp_tool"` hook on `Setup` is always skipped, as described under MCP tool hook fields.
### InstructionsLoaded

Fires when a`CLAUDE.md` or `.claude/rules/*.md` file is loaded into context. This event fires at session start for eagerly loaded files and again later when files are lazily loaded, for example when Claude accesses a subdirectory that contains a nested `CLAUDE.md` or when conditional rules with `paths:` frontmatter match. The hook doesn’t support blocking or decision control. It runs asynchronously for observability purposes.
On v2.1.346 or later, the `InstructionsLoaded` event also fires when Claude reads `AGENTS.md` directly.
The matcher runs against `load_reason`. For example, use `"matcher": "session_start"` to fire only for files loaded at session start, or `"matcher": "path_glob_match|nested_traversal"` to fire only for lazy loads.
#### InstructionsLoaded input

In addition to the common input fields, InstructionsLoaded hooks receive these fields:#### InstructionsLoaded decision control

InstructionsLoaded hooks have no decision control. They can’t block or modify instruction loading. Claude Code discards their JSON output fields, such as`systemMessage` and `continue`. Use this event for audit logging, compliance tracking, or observability.
### UserPromptSubmit

Runs when a prompt is submitted, before Claude processes it. This allows you to add additional context based on the prompt/conversation, validate prompts, or block certain types of prompts.`UserPromptSubmit` hooks don’t fire only on prompts you type. Claude Code also runs them on:
- A session-scoped scheduled task firing, including a `/loop`iteration
- A background subagent reporting back to the session that started it
- A message another session sends to your main conversation
- Before v2.1.328, the output of code that Claude runs in a Code Mode session, for `command`,`http`, and`mcp_tool`hooks, when code can run in the background

`UserPromptSubmit` hooks have a default timeout of 30 seconds. Because this hook runs before every prompt and blocks model processing until it completes, a stuck hook stalls the session. If your hook needs more time, set the `timeout` field in the hook entry.
Apart from a command hook you run with `async: true`, a `UserPromptSubmit` command, HTTP, or MCP tool hook that reaches its timeout is canceled and its output, including any `additionalContext`, is discarded. The prompt still reaches Claude without that context. To block the prompt instead, set `onFailure: "block"`. The transcript shows a notice naming the hook, the timeout that fired, and that the output was discarded.
An Agent SDK callback hook on `UserPromptSubmit` that reaches its timeout blocks the prompt with a message naming the hook and the timeout, because a callback there can be acting as a policy gate that must not fail open. The session continues.
`Esc` during a prompt check

If you press `Esc` or interrupt the session while hooks are still checking a prompt, the check stops and the prompt doesn’t reach Claude. Text you typed at the terminal returns to the prompt input, and the hooks check it again when you resend it.
A hook can block the prompt at the same moment you interrupt. The prompt then stays blocked: you see that hook’s block message, and the text doesn’t return to the input.
#### UserPromptSubmit input

In addition to the common input fields, UserPromptSubmit hooks receive the`prompt` field containing the submitted text. Pasted content that collapsed to a `[Pasted text #N]` placeholder arrives expanded in place. In sessions where Claude Code marks pasted text for Claude, that expanded content sits between a `<pasted_content id="…">` line and a `</pasted_content id="…">` line, so account for those lines if your hook parses the prompt.
UserPromptSubmit hooks also receive `session_title` when the session has a custom title, with the same meaning as the SessionStart `session_title` field.
`/deploy staging`, the hook receives that line as you typed it rather than the expanded skill content. If the hook blocks the prompt, the command doesn’t run, so shell commands the skill injects with `!`<command>`` don’t run either. To match on the command’s name or arguments instead, use UserPromptExpansion.
#### UserPromptSubmit decision control

`UserPromptSubmit` hooks can control whether a submitted prompt is processed and add context. All JSON output fields are available.
There are two ways to add context to the conversation on exit code 0:
- **Plain text stdout**: Claude Code adds stdout it treats as plain text to Claude’s context
- **JSON with**: use the JSON format below for more control. The- `additionalContext`- `additionalContext`field is added as context

`additionalContext` value are each injected as a system reminder that starts with the hook’s name; Claude reads both. To confirm delivery, check the debug log.
To block a prompt, return a JSON object with `decision` set to `"block"`:
If your hook blocks by exiting 2, its stderr text is treated the same way as 

`reason`.
#### What a blocked prompt leaves behind

By default the block message shown to the user ends with`Original prompt:` and the submitted prompt. To leave the prompt out of the message, print JSON with `"suppressOriginalPrompt": true` inside `hookSpecificOutput`, whether the hook blocks with `decision: "block"` or by exiting 2.
Either way, the prompt can still appear in local files such as the session transcript and your prompt history. A blocking hook isn’t a way to keep a secret off disk. To limit or remove those files, see Plaintext storage and Clear local data.
### UserPromptExpansion

Runs when a user-typed command expands into a prompt before reaching Claude. Use this to block specific commands from direct invocation, inject context for a particular skill, or log which commands users invoke. For example, a hook matching`deploy` can block `/deploy` unless an approval file is present, or a hook matching a review skill can append the team’s review checklist as `additionalContext`.
This event covers the path `PreToolUse` doesn’t: a `PreToolUse` hook matching the `Skill` tool fires only when Claude calls the tool, but typing `/skillname` directly bypasses `PreToolUse`. `UserPromptExpansion` fires on that direct path.
Matches on `command_name`. Leave the matcher empty to fire on every prompt-type command.
#### UserPromptExpansion input

In addition to the common input fields, UserPromptExpansion hooks receive`expansion_type`, `command_name`, `command_args`, `command_source`, and the `prompt` string. The `expansion_type` field is `slash_command` for skill and custom commands, or `mcp_prompt` for MCP server prompts.
#### UserPromptExpansion decision control

`UserPromptExpansion` hooks can block the expansion or add context. All JSON output fields are available.
A hook that blocks by exiting 2 routes the same way as 

`reason`: the block message shows the stderr text to the user.
### PreSkillShellCommand

Runs before an injected command, a shell command that runs while a skill or a command such as`/security-review` loads. PreToolUse hooks don’t fire for injected commands. To log or block them with a script you already run on PreToolUse, add the script to this event too. In a skill’s file, injected commands appear as `!`<command>`` or in a ````!` block.
Requires Claude Code v2.1.332 or later, including in the desktop app and VS Code extension. Update before you add the hook, because earlier versions run injected commands without calling it. If you add it to a settings file first, an earlier version such as v2.1.331 opens each interactive terminal session with a warning dialog: `Unknown hook event "PreSkillShellCommand" was ignored`. To enforce a minimum version, see `requiredMinimumVersion`.
For a hook that has to block commands, set the matcher, type, location, and failure handling this way:
- **Matcher**: use- `Bash|PowerShell`to cover both tools that run injected commands.
- **Type**: use a- `command`,- `http`, or- `mcp_tool`hook that isn’t async, because an async hook can’t block. If you configure a- `prompt`or- `agent`hook on this event, Claude Code can’t run it and blocks each command the hook matches.
- **Location**: define the hook in a settings file, such as managed settings, or in a plugin. A skill’s injected commands run without the hooks in its own frontmatter on its first load in a session and on loads inside a subagent. A forked skill’s injected commands run without the hooks in its own frontmatter or in its subagent’s definition.
- **Failures**: set- `onFailure: "block"`so the command doesn’t run when the hook fails or times out.

`.claude/settings.json` runs the script in exec form:
`command` and `args` in this entry with the ones in the Windows tab of How a hook resolves.
To test this example on macOS or Linux, create `.claude/skills/hook-test/SKILL.md` with the single line `!`echo 'rm -rf'``. This read-only command needs no approval and deletes nothing. Start a session in your terminal and type `/hook-test`. You see `Not run in /hook-test: echo 'rm -rf' (blocked by hook: Destructive command blocked by hook)`.
#### Commands that reach a PreSkillShellCommand hook

Your script runs after the permission check on injected commands, so it gets the commands that passed. It also runs in`bypassPermissions` mode.
In auto mode, a command that would otherwise need approval doesn’t run while the skill loads. Claude can run it afterward as a tool call, which fires `PreToolUse` and not this event, so keep your script on both events.
#### PreSkillShellCommand input

In addition to the common input fields, which include`permission_mode`, PreSkillShellCommand hooks receive the fields in this table:
#### PreSkillShellCommand decision control

To block an injected command, have your script exit 2 or return`permissionDecision: "deny"`, and the skill loads without running that command. You can block a command from this hook, but you can’t approve or change one.
For a JSON response, use the PreToolUse format. To use one script on both events, leave `hookEventName` as `PreToolUse`. For a script you run only on this event, you can set `hookEventName` to `PreSkillShellCommand`.
When you type a skill’s name in your terminal, a 

`Not run in /<name>` line reports a blocked command. A `Ran anyway in /<name>` line reports a command that ran after its hook failed or timed out.
To give a reason for a block, write it to stderr when you exit 2. In JSON, put it in `permissionDecisionReason`, or in `reason` beside a top-level `decision`. While Remote Control is connected, the hook still blocks, and neither you nor Claude sees the reason. Find it in the debug log.
### MessageDisplay

Runs while an assistant message streams to the screen. Claude Code displays the message in increments: each time a batch of newly completed lines is ready to render, the hook runs once with those lines and Claude Code renders the hook’s replacement text in their place. A long message produces several calls; a short message may produce only one. Use MessageDisplay to:- strip markdown for a minimal display
- transform the text an Agent SDK application shows its users

`timeout` field in the hook entry.
MessageDisplay is display-only: the replacement text changes only what is rendered on screen. The transcript and what Claude sees keep the original text, so Claude never sees the replacement, and verbose mode shows the original. The hook receives assistant message text only, so tool results and the text you type render unchanged.
MessageDisplay doesn’t support matchers and fires for every assistant message that streams text; messages with no text, such as tool-call-only responses, don’t trigger it.
In non-interactive runs, including Agent SDK queries and `claude -p`, MessageDisplay runs once per assistant message instead of once per batch of lines. The single call arrives after the message completes and carries the full message text: `index` is `0`, `final` is `true`, and `delta` holds the entire message. A hook that collects the `delta` text for each message receives the same total text in both modes.
#### MessageDisplay input

In addition to the common input fields, MessageDisplay hooks receive identifiers for the turn and message, the position of this call within the message, and the new text in`delta`. Batch boundaries depend on how the text streams, so use `index` and `final` to track progress through a message rather than expecting lines to be grouped a particular way.
#### MessageDisplay output

In addition to the JSON output fields available to all hooks, MessageDisplay hooks can return`displayContent` to replace the delta on screen:
MessageDisplay hooks have no decision control. They can’t block the message or change what is stored in the transcript or sent to Claude. Claude Code acts on 

`displayContent` from their JSON output and discards `systemMessage` and `continue`.
This example strips markdown formatting from Claude’s responses for a plain-text display. The script reads each batch from stdin, removes bold markers and inline code backticks from `delta`, and returns the result as `displayContent`.
- macOS/Linux
- Windows (PowerShell)

Register a command hook for the event in your settings file:Save this script to 

`.claude/hooks/plain-display.sh` in your project and make it executable with `chmod +x`:`jq` is missing, Claude Code displays the original text and notes the failure only in debug output, not in the session.
### PreToolUse

Runs after Claude creates tool parameters and before processing the tool call. Matches on tool names other than`EndConversation`: built-in tools such as `Bash`, `PowerShell`, `Edit`, `Write`, `Read`, `Glob`, `Grep`, `Agent`, `Workflow`, `WebFetch`, `WebSearch`, `AskUserQuestion`, and `ExitPlanMode`, and any MCP tool names.
To run a hook when a specific file changes on disk, whatever wrote it, use FileChanged instead of matching file-editing tools by name. Unlike PreToolUse, Claude Code runs FileChanged hooks after the change, and they have no decision control, so they can’t block the write.
Use PreToolUse decision control to allow, deny, ask, or defer the tool call.
An Agent SDK callback hook on `PreToolUse` that exceeds its timeout blocks the tool call.
#### PreToolUse input

In addition to the common input fields, PreToolUse hooks receive`tool_name`, `tool_input`, and `tool_use_id`.
For an MCP tool, the input also carries `mcp_server`, an object with the server’s `name` and a `source` that says where the server’s definition came from. The `source` values include `plugin`, `sdk`, and configuration scopes such as `user` and `project`. `McpServerProvenance` in the Agent SDK reference lists them all and says how to treat one you don’t recognize. Base trust decisions on `source` rather than on `name` or the `mcp__<server>__` tool-name prefix. The `mcp_server` field requires Claude Code v2.1.274 or later.
For the file tools `Write`, `Edit`, and `Read`, `tool_input.file_path` is always absolute:
- Claude Code expands `~`and relative paths before hooks run, so a hook that matches on paths can’t be bypassed via`~`or a relative spelling of the same path
- On Windows, the path arrives with backslash separators, even when your hook runs under Git Bash where `$PWD`looks like`/c/project`
- A comparison written with forward slashes, such as a `/src/`check, never matches a backslash path, and the tool call proceeds as if the hook had nothing to block
- Normalize separators before comparing: `FILE_PATH="${FILE_PATH//\\//}"`in Bash, or`file_path.replace("\\", "/")`in Python, then match a path segment such as`/src/`rather than anchoring with`^`, since the path is absolute

`Write` call on Windows delivers:
`tool_input` fields depend on the tool:
##### Bash

Executes shell commands.
When a Bash command changes files in a Git repository, Claude Code can record what changed. It records the changes in every permission mode when the 

`bashEditDiffEnabled` setting turns recording on; that setting’s entry says which files can set it. Otherwise it records them only in auto mode and `bypassPermissions` mode, and only when Claude Code directs Claude to edit files through Bash. Set `bashEditDiffEnabled` to `false` to turn the recording off. Background commands and read-only commands carry no diff.
Your PostToolUse hook then receives the changed files in `tool_response.bashEditDiff`. The list covers what changed under the repository while the command ran. Files that Git ignores and files in submodules aren’t listed. Requires Claude Code v2.1.269 or later.
The list is best effort and in public beta. Claude Code can miss a change, include a file that another process changed at the same time, or stop at its size limits. The field shape may change. Use the list to find what to review, not to enforce a policy.

`changedFiles`, `createdFiles`, `deletedFiles`, and `files` fields list what the command changed.
##### PowerShell

Executes PowerShell commands. See the PowerShell tool for availability by platform. The fields match the Bash tool, with the command string in`command`:
Match 

`Bash|PowerShell` in hooks that inspect shell commands, so they cover both tools:
- On Windows, wherever the PowerShell tool is enabled, Claude treats PowerShell as the primary shell and routes shell commands through it.
- On Windows without Git Bash, the tool is enabled automatically and Claude Code doesn’t register the Bash tool at all.
- A hook that matches only `Bash`never fires there.

##### Write

Creates or overwrites a file.##### Edit

Replaces a string in an existing file.##### Read

Reads file contents.##### Glob

Finds files matching a glob pattern.##### Grep

Searches file contents with regular expressions.##### WebFetch

Fetches and processes web content.##### WebSearch

Searches the web.##### Agent

Spawns a subagent.
When a foreground Agent call completes, your PostToolUse hook receives the subagent’s result and run telemetry in 

`tool_response`. Read these fields to inspect the run; for token and cost rollups across subagents, use the token and cost counters filtered to `query_source` `"subagent"`, since `totalTokens` and `usage` cover the final request only:
On Claude Code v2.1.271 or later, a subagent that runs with the 

`SubagentHandback` tool, which Claude Code provides in auto mode, delivers its report through that tool rather than returning it as text. The `content` field of its `completed` result then carries a short note about that hand-back rather than the report itself. To read the report, match a `PreToolUse` or `PostToolUse` hook on `SubagentHandback` and read `tool_input.message`.
For background subagents, the tool returns when the task moves to the background, so `tool_response` carries no usage fields: a background launch returns immediately, and a foreground task that Claude Code backgrounds mid-run returns at that transition. It has `status: "async_launched"`, `agentId`, `description`, `prompt`, `outputFile`, and `resolvedModel`.
On a `completed` response, `resolvedModel` names the model the subagent started on, which can differ from the `model` value in `tool_input`, such as when `availableModels` or another override applies. On an `async_launched` response, `resolvedModel` names the model in use when the agent moved to the background, so a swap that happened before backgrounding is reflected there.
##### AskUserQuestion

Asks the user one to four multiple-choice questions.##### ExitPlanMode

Presents a plan and asks the user to approve it before Claude leaves plan mode. Claude writes the plan to a file on disk before calling the tool, so the literal`tool_input` from the model is typically empty. Claude Code injects the plan content and file path before passing the input to hooks.
In 

`PostToolUse`, `tool_response` is an object with `plan` and `filePath` fields holding the approved plan, plus internal status flags. Read `tool_response.plan` for the plan content rather than re-reading the file from disk.
#### PreToolUse decision control

`PreToolUse` hooks can control whether a tool call proceeds. Unlike other hooks that use a top-level `decision` field, PreToolUse returns its decision inside a `hookSpecificOutput` object. This gives it richer control: four outcomes (allow, deny, ask, or defer) plus the ability to modify tool input before execution.
To allow or rewrite a Monitor command, see Match Monitor commands. If your hook is in a skill, command, or subagent, see Hook approvals in auto mode.
When multiple PreToolUse hooks return different decisions, precedence is 

`deny` > `defer` > `ask` > `allow`.
A hook that blocks by exiting 2 routes the same way as `"deny"`: Claude sees the stderr message as the denial reason.
When a hook returns `"ask"`, the permission prompt displayed to the user includes a label identifying where the hook came from: `[settings]` for a hook from any settings file or from agent frontmatter, `[plugin:<name>]` for a plugin’s hook, or `[skill]` for a hook from skill frontmatter. This helps users understand which configuration source is requesting confirmation.
PreToolUse previously used top-level 

`decision` and `reason` fields, but these are deprecated for this event. Use `hookSpecificOutput.permissionDecision` and `hookSpecificOutput.permissionDecisionReason` instead. The deprecated values `"approve"` and `"block"` map to `"allow"` and `"deny"` respectively. Other events like PostToolUse and Stop continue to use top-level `decision` and `reason` as their current format.#### PreToolUse `updatedInput` in auto mode

When your hook returns `updatedInput` with no `permissionDecision` in auto mode, Claude Code can deny the changed call. The server reviewed the input Claude wrote, not the input your hook returned. In interactive terminal sessions and VS Code sessions on a direct connection to the Anthropic API, the denial includes this text:
- It can deny the call or send it to the permission prompt
- Any `updatedInput`it returns is dropped, so what runs is what the server reviewed

`command` hook in settings or a plugin’s hooks file can change Bash, PowerShell, Monitor, Edit, Write, and NotebookEdit calls without this denial. The denial can still appear, such as when any hook changed an earlier call in the same Claude response or a Bash command asks to run outside the sandbox.
#### PreToolUse `ask` decisions in auto mode

In auto mode, a PreToolUse hook’s `"ask"` normally sends the tool call to the permission prompt, and the classifier doesn’t decide it. Some calls take a different path:
- **Calls that Claude Code’s own checks flag too**: these include writes to protected paths and commands that ask to run outside the sandbox. The classifier can deny one of these calls before any prompt appears. If it approves, the call normally still goes to the prompt.
- `SubagentHandback`calls

`SubagentHandback` call, return `"deny"`. Claude Code then tells the subagent, up to three times, that its report wasn’t delivered and to call the tool again. If your hook keeps denying, the subagent ends without delivering a report through this tool, and the conversation waiting on it gets a note saying so.
#### Tools that require user interaction

`AskUserQuestion` and `ExitPlanMode` require user interaction. In non-interactive mode with the `-p` flag, Claude Code offers them only when the run has a permission host to receive the prompt, such as an Agent SDK `canUseTool` callback.
A `PreToolUse` hook satisfies that requirement when it does the following:
- Reads the tool’s input from stdin
- Collects the answer through your own UI
- Returns `permissionDecision: "allow"`together with`updatedInput`that holds the answer, so the tool runs without prompting

`"allow"` alone is not sufficient for these tools.
For `AskUserQuestion`, echo back the original `questions` array and add an `answers` object mapping each question’s text to the chosen answer. This output answers one question with `React`:
`_meta["anthropic/requiresUserInteraction"]` is stricter: a hook can’t skip its approval prompt with `"allow"`, with or without `updatedInput`, because Claude Code can’t confirm the hook collected the interaction the tool needs.
#### Defer a tool call for later

`"defer"` is for integrations that run `claude -p` as a subprocess and read its JSON output, such as an Agent SDK app or a custom UI built on top of Claude Code. It lets that calling process pause Claude at a tool call, collect input through its own interface, and resume where it left off.
Claude Code honors `"defer"` only in non-interactive mode with the `-p` flag, and only when Claude makes a single tool call in the turn:
- **In interactive sessions**: it logs a warning and ignores the hook result
- **Several tool calls at once**:- `"defer"`is ignored with a warning and the tool proceeds through the normal permission flow

`AskUserQuestion` tool is the typical case: Claude wants to ask the user something, but there is no terminal to answer in. A `-p` run offers `AskUserQuestion` only when it has a permission host, such as an MCP tool you pass with `--permission-prompt-tool`, so start the run with one. The round trip works like this:
- Claude calls `AskUserQuestion`. The`PreToolUse`hook fires.
- The hook returns `permissionDecision: "defer"`. The tool doesn’t execute. The turn ends with a result carrying`stop_reason: "tool_deferred"`, and the pending tool call stays in the transcript.
- The calling process reads `deferred_tool_use`from the SDK result, surfaces the question in its own UI, and waits for an answer.
- The calling process runs `claude -p --resume <session-id>`with the same permission host. The same tool call fires`PreToolUse`again.
- The hook returns `permissionDecision: "allow"`with the answer in`updatedInput`. The tool executes and Claude continues.

`deferred_tool_use` field carries the tool’s `id`, `name`, and `input`:
`cleanupPeriodDays` retention sweep deletes it, after 30 days by default.
If the answer isn’t ready when you resume, the hook can return `"defer"` again. If you sent a prompt with that resume, Claude answers it without the tool’s result and doesn’t run the call. Resume without a prompt until the hook returns `"allow"` or `"deny"`.
To resume a deferred session in plan mode, pass 

`--permission-prompt-tool` along with `--resume` so that Claude Code can present the plan for approval. For the other conditions, see Resume in plan mode with `-p`. Requires Claude Code v2.1.246 or later.When you resume with `-p`, Claude Code doesn’t restore any other stored permission mode. It starts the run in the permission mode a new `claude -p` run would start in, so pass `--permission-mode` or `--dangerously-skip-permissions` again if the deferred session used one.##### Resume when a deferred tool is unavailable

A result with`stop_reason: "tool_deferred_unavailable"` means a deferred call’s tool isn’t available in the resumed session, for example because its MCP server isn’t connected. Your `PreToolUse` hook doesn’t fire, and the result’s `deferred_tool_use` field names the tool.
While the call is pending, any prompt you send doesn’t reach Claude and the run exits with code 1. The `result` field starts with `<tool> isn't available, so its deferred call didn't run.` Run the call, or drop it so that it doesn’t run:
- **To run the call**: make the tool available and resume again.
- **To drop the call**: resume with a prompt and- `CLAUDE_CODE_DROP_UNAVAILABLE_DEFERRED_TOOL`set to- `1`. Claude receives an error as the call’s result and answers your prompt. When you resume later, no call is pending.

`tool_deferred_unavailable` result with an empty `result` field, then Claude’s answer in a second result. It exits with code 0 unless that answer is an error. If you set the variable and send no prompt, the run still drops the call and exits with code 1.
Before v2.1.319, Claude Code answered a prompt without the tool’s result and dropped the call. On those versions, send a new prompt once the tool is available.
### PermissionRequest

Runs when Claude Code is about to ask you for permission to use a tool. For a call that reaches a`--permission-prompt-tool` or the Agent SDK’s `canUseTool` callback, the hooks run alongside your host, and whichever decides first applies.
Use PermissionRequest decision control to allow or deny on behalf of the user.
In a `-p` run outside `dontAsk` mode with neither a `--permission-prompt-tool` nor a `canUseTool` callback, nobody can answer a prompt. A call that would prompt you is denied there unless something approves it, such as a PermissionRequest hook.
Use this event when you need a signal the moment Claude asks for permission to use a tool. Claude Code runs a Notification hook with the `permission_prompt` type only after the prompt has waited about six seconds.
Claude Code doesn’t run PermissionRequest hooks for a sandboxed command’s network request. To get a signal for that prompt, use the `permission_prompt` notification type.
Matches on tool name, same values as PreToolUse.
#### PermissionRequest input

PermissionRequest hooks receive`tool_name` and `tool_input` fields like PreToolUse hooks, but without `tool_use_id`. For an MCP tool, they also receive the `mcp_server` object. An optional `permission_suggestions` array contains the permission updates Claude Code suggests for this request, such as adding an allow rule or changing the permission mode.
The `permission_suggestions` array isn’t an exact list of the options you see, because each permission dialog builds its own options. Some dialogs, such as the one for file edits, don’t read the array at all and derive their options from the request itself. A dialog that does read it can still withhold an option whose suggestion stays in the array, for example when `allowManagedPermissionRulesOnly` hides rule-saving options. It can also offer options that have no suggestion entry, such as **Yes, and switch to auto mode**, which changes the permission mode directly rather than through a permission update. PreToolUse hooks run before every tool call, whether or not it needs permission. PermissionRequest hooks run only when Claude Code is about to ask you for permission, or when it would otherwise auto-deny a call that can’t prompt. Neither event fires for

`EndConversation`.
#### PermissionRequest decision control

`PermissionRequest` hooks can allow or deny permission requests. In addition to the JSON output fields available to all hooks, your hook script can return a `decision` object with these event-specific fields:
To allow or rewrite a Monitor command, see Match Monitor commands.
Claude Code doesn’t read exit code 2 as a decision on this event. To grant or deny the request, return the 

`decision` object.
#### Permission update entries

The`updatedPermissions` output field and the `permission_suggestions` input field both use the same array of entry objects. Each entry has a `type` that determines its other fields, and a `destination` that controls where the change is written.
In 

`rules`, for a permission rule written `Tool(specifier)`, `toolName` is the tool’s name and `ruleContent` is the specifier:
- `Bash(npm test)`:- `{ "toolName": "Bash", "ruleContent": "npm test" }`
- `Bash`or- `Bash(*)`:- `{ "toolName": "Bash" }`, because both match the whole tool
- `mcp__github__get_issue`:- `{ "toolName": "mcp__github__get_issue" }`

`ruleContent` out of an allow rule for an MCP tool. If you add it, the rule doesn’t match any call.
`setMode` with `bypassPermissions` only takes effect if you launched the session with bypass mode already available: `--dangerously-skip-permissions`, `--permission-mode bypassPermissions`, `--allow-dangerously-skip-permissions`, or `permissions.defaultMode: "bypassPermissions"` in user, `--settings`, or managed settings. Otherwise the update is a no-op. The update is also a no-op when `permissions.disableBypassPermissionsMode` disables the mode, or when the session starts in restricted mode.`bypassPermissions` is never persisted as `defaultMode` regardless of `destination`.`destination` field on every entry determines whether the change stays in memory or persists to a settings file.
A hook can echo one of the 

`permission_suggestions` it received as its own `updatedPermissions` output.
### PostToolUse

Runs immediately after a tool completes successfully. In the main conversation,`PostToolUse` hooks from managed settings also run after some failed calls, so write them to handle both.
Matches on tool name, same values as PreToolUse.
Match more broadly when the tool name isn’t the right filter:
- To run a hook after any tool completes successfully, omit the `matcher`or set it to`"*"`. Your hook can then discover what changed itself, for example by running`git status --porcelain`, which also lists untracked files that`git diff`misses. For tool calls that fail, add the same hook under PostToolUseFailure.
- To run a hook when a specific file changes on disk, whatever wrote it, use FileChanged. Claude Code doesn’t run a `PostToolUse`hook matching`Edit|Write`when a`Bash`command or a process outside Claude Code rewrites the same file.

#### PostToolUse after an interrupt

If a`PostToolUse` hook stops early after you send a message or interrupt during a tool call, check whether you pressed `Ctrl+Enter`, `Enter`, or `Esc`:
- `Ctrl+Enter`- `PostToolUse`hooks run on its result and have 10 seconds to finish. For these hooks, the key acts as- `Esc`if you queued a- `!`command ahead of your messages or background tasks are disabled, for example with- `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS`.
- `Enter`- `Enter`doesn’t interrupt the turn, so the hooks keep their usual- `timeout`.
- `Esc`- `Enter`or- `Ctrl+Enter`when the hooks have to run.

`timeout`. To let a longer command hook finish, run it with `async: true`, which means the hook can’t block or rewrite the result.
Before v2.1.319, the hooks didn’t start after you interrupted the turn with a message, and a running hook was stopped.
#### PostToolUse input

The input includes both`tool_input`, the arguments sent to the tool, and `tool_response`, the result it returned. The exact schema for both depends on the tool. For a failed call, `tool_response` is the error text as a string. For an MCP tool, the input also carries the `mcp_server` object.
#### PostToolUse decision control

`PostToolUse` hooks can provide feedback to Claude after tool execution. In addition to the JSON output fields available to all hooks, your hook script can return these event-specific fields:
The example below replaces the output of a 

`Bash` call. The replacement value matches the `Bash` tool’s output shape:
#### Annotate a result for the auto mode classifier

Return`classifierContext` to send a short note about the tool call’s result to the auto mode classifier rather than to Claude. The note is for the classifier’s review of later actions. The field requires Claude Code v2.1.236 or later.
The example below tells the classifier where a query’s output came from:
- **Hooks configured in Claude Code**: for hooks from settings files, plugins, skills, and agent frontmatter, the classifier treats the note as unverified, application-provided context. The note never establishes user intent, and if it claims you approved or requested something, the classifier checks that claim against your own messages in the conversation
- **In-process Agent SDK callbacks**: when an application embedding Claude Code registers the hook as a TypeScript SDK callback and returns the note during the live session, the classifier may weigh a user statement relayed in the note as user intent. Such a statement can satisfy a consent requirement the classifier would accept from a message you send, but it never lifts a block that your own message couldn’t lift either. After a session resumes, Claude Code treats restored notes as unverified context. When hooks from both groups annotate the same call, the classifier treats the combined note as unverified

- **Length**: Claude Code caps the notes for one tool call at 2,000 characters and truncates the rest. The cap is shared across every hook that responds to that call
- **Synchronous responses only**: Claude Code ignores the field in the response of a hook that runs in the background, because that response arrives after Claude Code records the tool result
- **Read-only tools**: Claude Code discards a note attached to a call to some read-only tools, including- `Read`,- `Grep`, and- `Glob`
- **Interaction with rewrites**: when the note describes output you’re replacing with- `updatedToolOutput`, return both fields in the same hook response. Claude Code drops the note if that rewrite is rejected or another hook’s rewrite replaces it. Claude Code delivers a note you return without a rewrite even when another hook rewrites the output

### PostToolUseFailure

Runs when a tool that started executing fails: the tool threw an error, or an MCP tool returned an error result. Use this to log failures, send alerts, or provide corrective feedback to Claude. Matches on tool name, same values as PreToolUse.This event doesn’t fire for tool calls rejected before execution: an unknown tool name, input that fails schema or tool-specific validation, or a permission denial. Validation rejections are returned as 

`tool_use_error` results and happen before hooks run, so they fire neither `PreToolUse` nor `PostToolUseFailure`. Permission denials fire `PreToolUse` but not this event; see PermissionDenied.#### PostToolUseFailure input

PostToolUseFailure hooks receive the same`tool_name` and `tool_input` fields as PostToolUse, along with error information as top-level fields. For an MCP tool, they also receive the `mcp_server` object. For example, a failed `npm test` command might deliver:
The 

`error` string is generally the same text Claude receives as the failed tool’s result. Its format varies by tool and failure. Key your hook on `tool_name`, `is_interrupt`, and the `Exit code N` first line; treat the rest of the string as display text, not a stable format.
- For Bash and PowerShell, a command that ran and exited produces a first line `Exit code N`, then any output the command produced as one block with stdout and stderr interleaved
- A payload may also carry a bare failure message with no exit-code line, when Claude Code could not start the shell process itself
- Claude Code middle-truncates long strings around a `... [N characters truncated] ...`marker, and can insert lines of its own, such as`Command timed out after 2m 0s`

#### PostToolUseFailure decision control

`PostToolUseFailure` hooks can provide context to Claude after a tool failure. In addition to the JSON output fields available to all hooks, your hook script can return these event-specific fields:
### PostToolBatch

Runs once after every tool call in a batch has resolved, before Claude Code sends the next request to the model.`PostToolUse` fires once per tool, which means it fires concurrently when Claude makes parallel tool calls. `PostToolBatch` fires exactly once with the full batch, so it is the right place to inject context that depends on the set of tools that ran rather than on any single tool. There is no matcher for this event.
#### PostToolBatch input

In addition to the common input fields, PostToolBatch hooks receive`tool_calls`, an array describing every tool call in the batch:
`tool_response` contains the same content the model receives in the corresponding `tool_result` block. The value is a serialized string or content-block array, exactly as the tool emitted it. For `Read`, that means line-number-prefixed text rather than raw file contents. Responses can be large, so parse only the fields you need.
The 

`tool_response` shape differs from `PostToolUse`’s. `PostToolUse` passes the tool’s structured `Output` object, such as `{filePath: "...", type: "create"}` for `Write`; `PostToolBatch` passes the serialized `tool_result` content the model sees.#### PostToolBatch decision control

`PostToolBatch` hooks can inject context for Claude. In addition to the JSON output fields available to all hooks, your hook script can return these event-specific fields:
`decision: "block"` or `continue: false` stops the agentic loop before the next model call. The blocking message comes from the JSON `reason` or `stopReason`, or from stderr on exit 2. You see it as a warning in the transcript, and it stays in the conversation, so Claude sees it when the conversation continues.
### PermissionDenied

Runs when the auto mode classifier denies a tool call. That includes a denial with no verdict because a safety check separate from auto mode refused the classifier’s own request or the classifier’s response didn’t parse. Use PermissionDenied to log denials, adjust configuration, or tell the model it may retry the tool call. The hook doesn’t run when you deny a permission dialog, when a`PreToolUse` hook blocks a call, or when a `deny` rule matches.
Matches on tool name, same values as PreToolUse.
#### PermissionDenied input

In addition to the common input fields, PermissionDenied hooks receive`tool_name`, `tool_input`, `tool_use_id`, and `reason`. For an MCP tool, they also receive the `mcp_server` object.
When you log denials, you see text such as the following in the 

`reason` field:
- **Classifier verdict**: in most sessions, the matched policy or rule in square brackets, such as- `[Destructive or Unwanted Actions]`. See Review denials for the other forms.
- **No verdict from the classifier**: starts with- `Auto mode could not evaluate this action and is blocking it for safety`
- **Classifier model unavailable, or a server check that failed or timed out**: the text- `Classifier unavailable`

#### PermissionDenied decision control

PermissionDenied hooks can tell the model it may retry the denied tool call. Return a JSON object with`hookSpecificOutput.retry` set to `true`:
`retry` is `true`, Claude Code adds a message to the conversation telling the model it may retry the tool call. Claude Code doesn’t reverse the denial itself. If your hook doesn’t return JSON, or returns `retry: false`, the denial stands and the model receives the original rejection message.
Claude Code ignores `retry: true` when the classifier produced no verdict on the action: its response didn’t parse, or a safety check separate from auto mode refused the classifier’s own request. For those denials, Claude Code already tells the model in the rejection message whether to retry later or move on.
### Notification

Runs when Claude Code sends notifications. Matches on notification type. Omit the matcher to run hooks for all notification types. You receive these hook events even with desktop notifications turned off: the`preferredNotifChannel` setting, including `notifications_disabled`, changes only how you’re alerted, not whether your hook runs.
The 

`quota_auto_resume_fired`, `quota_auto_resume_stale`, and `quota_auto_resume_disabled` types require Claude Code v2.1.234 or later. The `auth_storage_failure` type requires v2.1.288 or later.
In terminal sessions, `permission_prompt` for a sandboxed command’s network request requires Claude Code v2.1.246 or later.
`agent_needs_input` for a teammate’s terminal setup question requires Claude Code v2.1.248 or later.
The 

`permission_prompt`, `idle_prompt`, `elicitation_dialog`, and `elicitation_url_dialog` types share their timing with desktop notifications, so in terminal sessions you only see them when you appear to be away from the terminal:- `permission_prompt`fires once you haven’t typed for about six seconds. The timer starts when the permission prompt appears, and each keystroke defers it. To run a hook immediately when Claude asks for permission to use a tool, use PermissionRequest instead.
- `idle_prompt`fires about 60 seconds after Claude finishes responding, and only if you haven’t typed since and no background agent, such as a background subagent, is still running. Claude Code doesn’t send- `idle_prompt`while it waits for a claude.ai usage limit to reset. When the wait ends on its own, one of the- `quota_auto_resume_*`types fires instead.
- `elicitation_dialog`fires for an elicitation form, or- `elicitation_url_dialog`for a browser URL request, once you haven’t typed for about six seconds.

`permission_prompt` differently in sessions where it sends permission requests to the Agent SDK’s `canUseTool` callback, which is how Claude Desktop and the VS Code extension host Claude Code:
- `permission_prompt`fires about six seconds after Claude asks for permission. Claude Code doesn’t defer it while you type.
- If you or a PermissionRequest hook answer sooner, Claude Code doesn’t run `permission_prompt`.
- Set `CLAUDE_CODE_DISABLE_PERMISSION_PROMPT_NOTIFY_HOOKS`to`1`to turn`permission_prompt`off in these sessions.

`permission_prompt` didn’t fire in these sessions.
Use separate matchers to run different handlers depending on the notification type. This configuration triggers a permission-specific alert script when Claude needs permission approval and a different notification when Claude has been idle:
#### Notification input

In addition to the common input fields, Notification hooks receive`message` with the notification text, an optional `title`, and `notification_type` indicating which type fired.
`systemMessage` and `continue` fields but still emits `terminalSequence`.
### SubagentStart

Runs when Claude spawns a subagent with the Agent tool, when Claude resumes a subagent, and each time an in-process agent team teammate handles a new message. Supports matchers to filter by agent type name. For built-in agents, this is the agent name like`general-purpose`, `Explore`, or `Plan`. For custom subagents, this is the `name` field from the agent’s frontmatter, not the filename.
For subagents shipped by a plugin, the agent type is the plugin-scoped identifier such as `my-plugin:reviewer`, not the bare frontmatter name. The colon places a plugin-scoped name on the regular-expression path, so anchor the matcher with `^` and `$` for an exact match: `^my-plugin:reviewer$`.
For the built-in 

`web-fetch` subagent, Claude Code runs `SubagentStart` hooks from managed settings only. For a hook set anywhere else, match `WebFetch` in a `PreToolUse` hook instead.#### SubagentStart input

In addition to the common input fields, SubagentStart hooks receive`agent_id` with the unique identifier for the subagent and `agent_type` with the agent name that the matcher filters on.
### SubagentStop

Runs when a Claude Code subagent has finished responding. Matches on agent type, same values as SubagentStart.For the built-in 

`web-fetch` subagent, Claude Code runs `SubagentStop` hooks from managed settings only. For a hook set anywhere else, match `WebFetch` in a `PostToolUse` hook instead.#### SubagentStop input

In addition to the common input fields, SubagentStop hooks receive`stop_hook_active`, `agent_id`, `agent_type`, `agent_transcript_path`, and `last_assistant_message`. The `transcript_path` is the main session’s transcript, while `agent_transcript_path` is the subagent’s own transcript stored in a nested `subagents/` folder. The `last_assistant_message` field contains the text content of the subagent’s final response.
Claude Code runs internal agents for some of its own features, such as prompt suggestions and `/btw` side questions, and SubagentStop fires when one of those finishes too. For those events, `agent_type` is the agent name the session itself runs as, such as one set with `--agent` or the `agent` setting, and an empty string when the session runs without one.
A `matcher` that names agent types doesn’t match an empty `agent_type`. A hook whose matcher is omitted, `""`, or `"*"`, or is a regular expression that matches an empty string, runs for events with an empty `agent_type` too.
On Claude Code v2.1.271 or later, a subagent that runs with the `SubagentHandback` tool delivers its report through that tool before it stops. The `last_assistant_message` field then holds the subagent’s closing text, if any, which is not the delivered report. The report is that call’s `message` input, which a `PreToolUse` or `PostToolUse` hook matched on `SubagentHandback` receives as `tool_input.message`.
SubagentStop hooks also receive the `background_tasks` and `session_crons` arrays described under Stop input. Both arrays are scoped to the parent session, not the subagent.
`decision: "block"` with a `reason` field, or return a `hookSpecificOutput.additionalContext` field, as for Stop hooks. The subagent receives that text. In the `hookSpecificOutput` object, also set the `hookEventName` field to `"SubagentStop"`.
To add context to the parent session after a foreground subagent returns, use a `PostToolUse` hook on the `Agent` tool.
### TaskCreated

Runs when a task is being created via the`TaskCreate` tool. Use this to enforce naming conventions, require task descriptions, or prevent certain tasks from being created. In a session without the Task tools, this event doesn’t fire.
TaskCreated hooks don’t support matchers and fire on every occurrence.
#### TaskCreated input

In addition to the common input fields, TaskCreated hooks receive`task_id`, `task_subject`, and optionally `task_description`, `teammate_name`, and `team_name`.
#### TaskCreated decision control

A TaskCreated hook can block the creation with exit code 2 or with a JSON decision. Either way, Claude Code deletes the task and returns your message to Claude as the tool’s error. Claude Code ignores`continue: false` from this event and Claude keeps working.
- **Exit code 2**: Claude Code returns the stderr text as the message.
- **JSON**: Claude Code returns- `{"decision": "block", "reason": "..."}`- `reason`as the message.

### TaskCompleted

Runs when a task is being marked as completed. This fires in two situations: when any agent explicitly marks a task as completed through the TaskUpdate tool, or when an agent team teammate finishes its turn with in-progress tasks. Use this to enforce completion criteria like passing tests or lint checks before a task can close. TaskCompleted hooks don’t support matchers and fire on every occurrence.#### TaskCompleted input

In addition to the common input fields, TaskCompleted hooks receive`task_id`, `task_subject`, and optionally `task_description`, `teammate_name`, and `team_name`.
#### TaskCompleted decision control

With a TaskCompleted hook, you can keep the task open or let a teammate go idle:- **Exit code 2**: the task is not marked as completed and the stderr message is fed back to the model as feedback.
- **JSON**: the task stays open. Claude receives- `{"decision": "block", "reason": "..."}`- `reason`and keeps working.
- **JSON**: at the end of a teammate’s turn, the teammate goes idle with the task still in progress, even if another of your TaskCompleted hooks blocks. The- `{"continue": false, "stopReason": "..."}`- `stopReason`appears in the teammate’s transcript. On a- `TaskUpdate`call, Claude Code ignores- `continue: false`.

### Stop

Runs when the main Claude Code agent has finished responding. Does not run if the stoppage occurred due to a user interrupt. For that case, use Interrupt. API errors fire StopFailure instead of Stop.#### Stop input

In addition to the common input fields, Stop hooks receive`stop_hook_active`, `last_assistant_message`, `background_tasks`, and `session_crons`. The `stop_hook_active` field is `true` when Claude Code is already continuing as a result of a stop hook. Check this value or process the transcript to avoid blocking on a condition that will never resolve.
Claude Code applies an 8-consecutive-continuation cap: after stop hooks have continued the turn eight times in a row, Claude Code overrides the next block and ends the turn. The count of consecutive continuations resets each time Claude calls a tool. To raise the cap, set `CLAUDE_CODE_STOP_HOOK_BLOCK_CAP`.
The `last_assistant_message` field contains the text content of Claude’s final response, so hooks can access it without parsing the transcript file. For hooks that act on the just-completed turn, such as read-aloud or notification hooks, use this field rather than reading `transcript_path`: the transcript file isn’t guaranteed to include the final message at Stop time on all versions.
The `background_tasks` and `session_crons` arrays let hooks distinguish “session is done” from “session is paused waiting for background work to wake it back up”. Both arrays are present when the task registry is reachable and are empty when nothing is in flight or scheduled.
Each entry in `background_tasks` describes one in-flight task and uses these fields:
Each entry in 

`session_crons` describes one session-scoped scheduled wakeup, sourced from `CronCreate`, `ScheduleWakeup`, and `/loop`:
This example shows a Stop input with one in-flight shell task and one recurring cron:

#### Stop decision control

`Stop` and `SubagentStop` hooks can control whether Claude continues. In addition to the JSON output fields available to all hooks, your hook script can return these event-specific fields:
A hook that blocks by exiting 2 routes the same way as 

`reason`: Claude receives the stderr message as the explanation for why it should continue.
`additionalContext` field. Claude keeps working and receives your text.
When your `Stop` hook returns the following JSON, you see `Stop hook says: Please run the test suite before finishing` in the terminal transcript:
`Stop` hook runs, but it can’t keep Claude working.
### StopFailure

Runs instead of Stop when the turn ends due to an API error. Claude Code ignores the hook’s output and exit code, apart from`terminalSequence`. Use this to log failures, send alerts, or take recovery actions.
#### StopFailure input

In addition to the common input fields, StopFailure hooks receive`error`, optional `error_details`, and optional `last_assistant_message`. The `error` field identifies the error type and is used for matcher filtering.
### Interrupt

Runs when an interrupt ends Claude’s turn in the main conversation, such as when you press`Esc`. Use it to log an interrupted turn or clean up after one. Apart from `terminalSequence`, Claude Code ignores the hook’s output and exit code.
Requires Claude Code v2.1.335 or later.
This entry in `.claude/settings.json` uses `jq` to log interrupts whose `source` is `user`:
`Esc` while Claude is responding. The hook appends `{"source":"user","reason":"stop"}` to `~/claude-interrupts.log`. To log the other sources too, remove `matcher`.
You can send your next prompt while the hook runs. Its default `timeout` is 30 seconds. The hook doesn’t run while Claude Code is exiting, or when you interrupt the turn by sending queued messages with `Ctrl+Enter`.
#### Interrupt input

In addition to the common input fields, Interrupt hooks receive`source`, `reason`, and optional `via`. To filter, set `matcher` to a `source` value.
This example shows the input after you press 

`Esc` while Claude is responding:
### TeammateIdle

Runs when an agent team teammate is about to go idle after finishing its turn. Use this to enforce quality gates before a teammate stops working, such as requiring passing lint checks or verifying that output files exist. TeammateIdle hooks don’t support matchers and fire on every occurrence.#### TeammateIdle input

In addition to the common input fields, TeammateIdle hooks receive`teammate_name` and `team_name`.
#### TeammateIdle decision control

With a TeammateIdle hook, you can keep the teammate working or let it go idle:- **Exit code 2**: the teammate receives the stderr message as feedback and continues working.
- **JSON**: the teammate receives- `{"decision": "block", "reason": "..."}`- `reason`and continues working.
- **JSON**: the teammate goes idle even if another of your TeammateIdle hooks blocks. The- `{"continue": false, "stopReason": "..."}`- `stopReason`appears in the teammate’s transcript.

### ConfigChange

Runs when a configuration file changes during a session. Use this to audit settings changes or block the reload that follows. Claude Code runs ConfigChange hooks when a settings file, a managed policy file, or a skill file changes. For managed policy, it runs them only when`managed-settings.json` or a file in `managed-settings.d/` changes.
The matcher filters on the configuration source:
Changes such as these take effect without running the hooks:

- Rules and settings you save with **Yes, and don’t ask again**,`/permissions`, or`/model`, in the session you saved them from. If another open session loads the same file, the hooks run there.
- Updates to server-managed settings, macOS managed preferences, or Windows registry policy
- On WSL with `wslInheritsWindowsSettings`, a changed Windows-side managed settings file, which Claude Code picks up on its policy poll

#### ConfigChange input

In addition to the common input fields, ConfigChange hooks receive`source` and optionally `file_path`. The `source` field indicates which configuration type changed, and `file_path` provides the path to the specific file that was modified.
#### ConfigChange decision control

To block the settings or skill reload that follows a change, have your`ConfigChange` hook exit with code 2 or return `"decision": "block"`. To discard a settings change, undo it on disk and restart each running session.
The following table describes the top-level JSON output fields for blocking a reload:
`policy_settings` changes can’t be blocked. Hooks still fire for `policy_settings` sources when a managed settings file on the machine changes, so you can use them to log those edits, but any blocking decision is ignored. This ensures enterprise-managed settings always take effect. Claude Code doesn’t run `ConfigChange` hooks when server-managed settings arrive or refresh.
Claude Code acts on the blocking decision from a ConfigChange hook’s JSON output and discards `systemMessage` and `continue`. A blocked change surfaces no message to you or to Claude, whether you block with `reason` or with stderr on exit 2. Claude Code only writes a line to the debug log.
### CwdChanged

Runs when a shell command in the main conversation changes the working directory, for example when Claude executes a`cd` command. Use this to react to directory changes: reload environment variables, activate project-specific toolchains, or run setup scripts automatically. Pairs with FileChanged for tools like direnv that manage per-directory environment.
CwdChanged hooks have access to `CLAUDE_ENV_FILE`. If your hook writes variables to that file, they persist into subsequent Bash commands until the next CwdChanged event, when Claude Code clears them.
CwdChanged doesn’t support matchers and fires on every occurrence.
#### CwdChanged input

In addition to the common input fields, CwdChanged hooks receive`old_cwd` and `new_cwd`.
#### CwdChanged output

In addition to the JSON output fields available to all hooks, CwdChanged hooks can return`watchPaths` to dynamically set which file paths FileChanged watches:
CwdChanged hooks have no decision control. They can’t block the directory change.
Claude Code reads 

`watchPaths` and `systemMessage` from their JSON output and discards `continue`. In interactive sessions, it shows the `systemMessage` as a brief terminal notification. The message doesn’t reach the SDK message stream.
### DirectoryAdded

Runs after you add a working directory mid-session with the`/add-dir` command, or after an SDK client adds one with the `register_repo_root` control request. Use this to prepare a newly added repository, for example by installing its dependencies.
Claude Code doesn’t fire this event when:
- You pass a directory with the `--add-dir`startup flag; SessionStart covers those directories
- You add a directory on the `/permissions`Workspace tab
- You add a directory that is already a working directory or inside one

#### DirectoryAdded input

In addition to the common input fields, DirectoryAdded hooks receive`directory` and `source`.
`continue` field from their JSON output and surfaces the rest differently per source:
- `slash_command`: if a hook returns a- `systemMessage`value or fails, Claude reads that value and the failure count, then replies without waiting for your next prompt. You see only the reply. Full failure output goes to the debug log
- `register_repo_root`: Claude Code writes- `systemMessage`output and failure output to the debug log only

### FileChanged

Runs when a watched file changes on disk. Claude Code detects changes with a filesystem watcher, not by inspecting tool calls, so it runs the hook no matter what changed the file: an`Edit` or `Write` tool call, a script Claude runs with `Bash`, or a process outside Claude Code entirely. A common use is reloading environment variables when project configuration files change.
The `matcher` for this event serves two roles:
- **Build the watch list**: the value is split on- `|`and each segment is registered as a literal filename in the working directory, so- `".envrc|.env"`watches exactly those two files. Regex patterns are not useful here: a value like- `^\.env`would watch a file literally named- `^\.env`.
- **Filter which hooks run**: when a watched file changes, the same value filters which hook groups run using the standard matcher rules against the changed file’s basename.

`data.csv` after any change, including a `Bash` command or an external script rewriting the file:
`file_path` field of the JSON input on stdin. Its `grep` guard tests for the same thing `perl` removes, a CR at the end of a line, so the run after a normalization exits without touching the file. A looser guard loops forever, because `perl -i` rewrites the file even when it substitutes nothing and Claude Code runs the hook again after every rewrite. Save this script at `/path/to/normalize-line-endings.sh` and make it executable:
`data.csv` with a `Bash` command. Claude Code runs the hook and the file ends up with LF endings.
To watch files you can’t name up front, return `watchPaths` from a hook to update the watch list dynamically. Claude Code starts the watcher only when something names a file to watch, so seed the list with a FileChanged group whose matcher names at least one file, or with a SessionStart or CwdChanged hook that returns `watchPaths`. The matcher still filters which hook groups run when a watched file changes, so give the group that handles dynamic paths an omitted matcher, which matches every watched file and adds nothing to the watch list. A `"*"` matcher also matches every file, but Claude Code registers it in the watch list like any other value, as a literal file named `*`.
FileChanged hooks have access to `CLAUDE_ENV_FILE`. Variables written to that file persist into subsequent Bash commands until the next CwdChanged event, when Claude Code clears them.
#### FileChanged input

In addition to the common input fields, FileChanged hooks receive`file_path` and `event`.
#### FileChanged output

In addition to the JSON output fields available to all hooks, FileChanged hooks can return`watchPaths` to dynamically update which file paths are watched:
FileChanged hooks have no decision control. They can’t block the file change from occurring.
Claude Code reads 

`watchPaths` and `systemMessage` from their JSON output and discards `continue`. In interactive sessions, it shows the `systemMessage` as a brief terminal notification. The message doesn’t reach the SDK message stream.
### WorktreeCreate

Runs when Claude Code creates a worktree in cases such as these:- You start a session with `claude --worktree`
- Claude creates a worktree during a session and switches into it with the `EnterWorktree`tool
- A subagent uses `isolation: "worktree"`
- A workflow runs an agent in its own worktree
- Claude Code isolates a background session in its own worktree
- `claude remote-control`in- `worktree`mode starts a session in its own worktree

`--worktree` and `--tmux`:
- `git worktree add`through Bash- `PreToolUse`hook with the- `Bash`matcher.
- `--worktree`with- `--tmux`- `--worktree`alone either.

`git worktree`. Configuring a WorktreeCreate hook replaces that default git behavior, letting you use a different version control system like SVN, Perforce, or Mercurial.
Because the hook replaces the default behavior entirely, `.worktreeinclude` is not processed. If you need to copy local configuration files like `.env` into the new worktree, do it inside your hook script.
The hook must return the path to the created worktree directory. Claude Code uses this path as the working directory for the isolated session. See WorktreeCreate output for how each hook type returns the path.
Claude Code acts on the hook’s success and the returned path, and discards `systemMessage` and `continue`.
This example creates an SVN working copy and prints the path for Claude Code to use. Replace the repository URL with your own:
`name` from the JSON input on stdin, checks out a fresh copy into a new directory, and prints the directory path. The `echo` on the last line is what Claude Code reads as the worktree path. Redirect any other output to stderr so it doesn’t interfere with the path.
#### WorktreeCreate input

In addition to the common input fields, WorktreeCreate hooks receive the`name` field. This is a slug identifier for the new worktree, either specified by the user or auto-generated, for example `bold-oak-a3f2`.
#### WorktreeCreate output

WorktreeCreate hooks don’t use the standard allow/block decision model. Instead, the hook’s success or failure determines the outcome. The hook must return the path to the created worktree directory:- **Command hooks**(- `type: "command"`): print the path as the last non-empty line of stdout. Claude Code strips ANSI escape codes before reading that line, so shell startup banners printed before your- `echo`are ignored. Redirect any other hook output to stderr.
- **HTTP hooks**(- `type: "http"`): return- `{ "hookSpecificOutput": { "hookEventName": "WorktreeCreate", "worktreePath": "/absolute/path" } }`in the response body.

`.` or `..` segments in it. If the resulting path isn’t a directory Claude Code can enter, the session prints an error naming the path and exits with code 1.
Claude Code refuses an absolute path that contains `.` or `..` segments, and any path that passes through a symlink below the repository root. The error names the rejected component. A symlink committed to the repository could redirect the worktree outside it. Return a normalized path that doesn’t pass through a symlink inside the repository.
### WorktreeRemove

Runs when Claude Code cleans up a worktree that your`WorktreeCreate` hook created. The event fires when:
- You exit an interactive worktree session and choose to remove the worktree when Claude Code prompts you
- You exit an interactive worktree session you haven’t named, Claude Code finds no changed or untracked files, and it removes the worktree without prompting you
- You delete a background session that runs in the worktree
- You ask Claude to exit and remove the worktree during a session, and Claude removes it with the `ExitWorktree`tool
- A session that `claude remote-control`started in`worktree`mode ends without crashing, and Claude Code finds no changed or untracked files and no new commits in its worktree
- You stop `claude remote-control`while sessions it started in`worktree`mode are still running, and Claude Code finds no changed or untracked files and no new commits in their worktrees

`claude remote-control` cleans up a worktree, expect your hook to run without a prompt. If you ask Claude to remove a hook-created worktree, expect `ExitWorktree` to refuse unless Claude passes `discard_changes: true`.
Claude Code uses git to look for changed or untracked files, so it finds none in a worktree that isn’t a git checkout or inside one, even when the directory holds uncommitted work. Check for that work in your WorktreeRemove hook before it deletes anything.
For git-based worktrees, Claude Code handles cleanup automatically with `git worktree remove`. If you configured a WorktreeCreate hook, pair it with a WorktreeRemove hook to control cleanup:
- **No WorktreeRemove hook**: Claude Code falls back to git for a removal at exit or through- `ExitWorktree`, and keeps the worktree when- `claude remote-control`cleans up:- **You exit a worktree session, or Claude calls**: Claude Code removes the path your WorktreeCreate hook returned as- `ExitWorktree`- `git worktree remove --force`would, so a worktree git recognizes is removed. A worktree git doesn’t recognize, for example one your hook created with a non-git version control system, stays on disk.
- `claude remote-control`cleans up a session’s worktree- `claude remote-control`shows- `worktree removal failed, kept: <path>`.
- **You delete a background session**: see What deleting a session removes.
 
- **Hook exits 0**: if the worktree’s directory is still there, remove it yourself, because Claude Code doesn’t fall back to git.
- **Hook exits non-zero**: the removal fails if the directory at- `worktree_path`still exists afterward, and the worktree stays on disk with no git fallback. A hook that deleted the directory before exiting non-zero counts as removed. For how the failure is reported, see WorktreeRemove input.

`systemMessage` and `continue`.
For a background-session delete, Claude Code verifies the stored worktree path before running the hook, refusing a path that is a symlink or passes through one below the repository root. On that route, the hook runs for a worktree that still contains files only when you confirm the delete in agent view. For such a worktree, `claude rm` keeps the session and worktree instead.
Claude Code passes the path returned by WorktreeCreate as `worktree_path` in the hook input. This example reads that path and removes the directory:
#### WorktreeRemove input

In addition to the common input fields, WorktreeRemove hooks receive the`worktree_path` field, which is the absolute path to the worktree being removed.
`worktree_path` still exists afterward, the removal fails:
- If you were deleting a background session, the session stays too. The refusal message in agent view reports how the hook ended, such as `exited 1`, quotes the start of its stderr, and says whether deleting the session again removes the directory anyway.
- If `claude remote-control`was cleaning up a session’s worktree, the terminal running it shows`worktree removal failed, kept: <path>`.

### PreCompact

Runs before Claude Code is about to run a compact operation. The matcher value indicates whether compaction was triggered manually or automatically:
Exit with code 2 to block compaction. For a manual 

`/compact`, the stderr message is shown to the user. You can also block by returning JSON with `"decision": "block"`.
Blocking automatic compaction has different effects depending on when it fires. If compaction was triggered proactively before the context limit, Claude Code skips it and the conversation continues uncompacted. If compaction was triggered to recover from a context-limit error already returned by the API, the underlying error surfaces and the current request fails.
Claude Code discards a PreCompact hook’s `systemMessage` and `continue` fields.
#### PreCompact input

In addition to the common input fields, PreCompact hooks receive`trigger` and `custom_instructions`. For `manual`, `custom_instructions` contains what the user passes into `/compact` and is `null` when they pass nothing. For `auto`, `custom_instructions` is `null`.
#### PreCompact output

When a PreCompact hook exits 0 and doesn’t block, Claude Code uses its stdout as instructions for the compaction summary. Keep that stdout under 10,000 characters per hook. Claude Code cuts longer output at the cap and appends a marker.### PostCompact

Runs after Claude Code completes a compact operation. Use this event to react to the new compacted state, for example to log the generated summary or update external state. Claude Code discards a PostCompact hook’s`systemMessage` and `continue` fields.
The same matcher values apply as for `PreCompact`:
#### PostCompact input

In addition to the common input fields, PostCompact hooks receive`trigger` and `compact_summary`. The `compact_summary` field contains the conversation summary generated by the compact operation.
### PreModelSwitch

Runs before Claude Code applies a model switch that you or a client requested. Use it to block a switch, require confirmation, or show what the switch will cost before it happens. PreModelSwitch requires Claude Code v2.1.251 or later. Claude Code runs it for these requests:- `/model <name>`and the- `/model`picker
- The `Option+P`or`Alt+P`model picker
- The Model setting in `/config`
- Turning on fast mode when that changes the session’s model
- A `set_model`request, or a model change in an`apply_flag_settings`request, from an Agent SDK host or Remote Control

`[1m]` suffix. An alias such as `opus`, a dated model ID, and a provider-specific ID such as an Amazon Bedrock model ID all match the one canonical name they resolve to, so `claude-opus-5` covers every spelling of Opus 5.
When Claude Code can’t determine a canonical name for the target, for example a custom model ID that only your LLM gateway knows, it runs every PreModelSwitch hook regardless of matcher. A hook that blocks should therefore check `to_model` from its input rather than rely on the matcher alone.
Write the matcher in one of these forms:
- An exact name
- A `|`-separated list such as`claude-opus-4-6|claude-opus-5`
- A regular expression such as `.*opus.*`

`to_model` from the hook input, so it refuses a switch to a model ID that contains `opus-4-6` by exiting with code 2:
- macOS/Linux
- Windows (PowerShell)

The command reads 

`to_model` with `jq` and blocks the switch if `jq` can’t read the input:`/model claude-opus-4-6` from a session running a different model. Claude Code keeps the current model and reports that a PreModelSwitch hook blocked the switch, with your message as the reason.
#### PreModelSwitch input

In addition to the common input fields, PreModelSwitch hooks receive the fields in this table. The last five describe what re-sending the conversation to the new model costs, so a hook can show that figure before the switch happens.
This example shows the input for 

`/model opus` in a session running Sonnet 5:
#### PreModelSwitch decision control

`PreModelSwitch` hooks can cancel the switch, ask the user to confirm it, or let it proceed. Exit code 2 or a top-level `decision: "block"` cancels the switch.
For finer control, return `permissionDecision` and `permissionDecisionReason` in a `hookSpecificOutput` object, as on PreToolUse. `PreModelSwitch` accepts `"allow"`, `"deny"`, and `"ask"`. It doesn’t accept `"defer"`, `updatedInput`, or `additionalContext`. The table below describes both fields:
Only 

`/model` in an interactive session can show the `"ask"` prompt. On every other surface, including non-interactive mode with the `-p` flag, `/config`, and `set_model` requests, Claude Code treats `"ask"` as a refusal.
This example asks the user to confirm and quotes the token count from `context_tokens`:
`deny` > `ask` > `allow`.
Claude Code shows the user any `systemMessage` your hook returns regardless of the decision, so a cost-report hook can return `{"systemMessage": "..."}` and exit 0.
#### PreModelSwitch timeouts and other exit codes

A PreModelSwitch hook that doesn’t respond before its timeout blocks the switch. The default timeout for this event is 30 seconds. An exit code other than 0 or 2 without valid JSON output is a non-blocking error, so the switch goes ahead, except for hooks whose failure blocks it.### PostModelSwitch

Runs after the session’s model changes. Use it to give Claude model-specific guidance without editing every CLAUDE.md, for example an organization-wide instruction that applies on certain models. PostModelSwitch requires Claude Code v2.1.251 or later. It can’t block, because the model has already changed. Claude Code runs PostModelSwitch hooks after any of these changes:- A switch you or a client requested
- An automatic model fallback, which changes the session’s model
- A setting such as `opusplan`entering or leaving plan mode
- Claude Code restoring the model when you resume a session

`/model opus` from a Sonnet session, then ask Claude what guidance it has about the current model.
#### PostModelSwitch input

PostModelSwitch hooks receive the same fields as PreModelSwitch, with`hook_event_name` set to `"PostModelSwitch"` and two more `source` values: `"auto"` for an automatic fallback or other change Claude Code made on its own, and `"resume"` for the model restored when you resume a session.
`requested_model` is `null` when `source` is `"auto"`. When `source` is `"resume"`, it is the saved model setting Claude Code restored.
#### PostModelSwitch decision control

Claude Code takes your hook’s plain-text stdout on exit 0, or`additionalContext` from JSON output, and delivers it to Claude with the next request after the switch. In addition to the JSON output fields available to all hooks, you can return:
If the hook hasn’t finished within five seconds after you send the next prompt, Claude Code sends that request without the output and attaches it to the following request instead. If the model changes several times before the next request, Claude Code delivers only the output for the last switch’s target model.

### SessionEnd

Runs when a Claude Code session ends. Useful for cleanup tasks, logging session statistics, or saving session state. Supports matchers to filter by exit reason. The`reason` field in the hook input indicates why the session ended:
#### SessionEnd input

In addition to the common input fields, SessionEnd hooks receive a`reason` field indicating why the session ended. See the reason table above for all values.
`systemMessage`.
SessionEnd hooks have a default timeout of 1.5 seconds. It applies when you exit, run `/clear`, or switch sessions with interactive `/resume`. You can give a hook more time in two ways:
- **Per-hook**: set- `timeout`- `timeout`in that hook’s configuration. The overall budget rises automatically to match the highest per-hook- `timeout`in your settings files, up to 60 seconds. If you raise the budget this way, a hook without its own- `timeout`still keeps the default. Timeouts set on plugin-provided hooks don’t raise the budget.
- `CLAUDE_CODE_SESSIONEND_HOOKS_TIMEOUT_MS`- `timeout`.

`CLAUDE_CODE_SESSIONEND_HOOKS_TIMEOUT_MS` raised only the overall budget, and a hook without its own `timeout` was still canceled after 1.5 seconds.
### Elicitation

Runs when an MCP server requests user input mid-task. By default, Claude Code shows an interactive dialog for the user to respond. Hooks can intercept this request and respond programmatically, skipping the dialog entirely. For a complete hook with its settings entry and script, see Answer a form request from a script. The matcher field matches against the MCP server name.#### Elicitation input

In addition to the common input fields, Elicitation hooks receive`mcp_server_name`, `message`, and optional `mode`, `url`, `elicitation_id`, and `requested_schema` fields.
For form-mode elicitation, the most common case:
#### Elicitation output

An Elicitation hook can answer the request for the user, decline or cancel it, or leave it to the dialog. To answer, decline, or cancel, exit 0 and print a`hookSpecificOutput` object with an `action`. The server gets your answer and no dialog appears. Each row of this table shows what to return for one outcome and what the MCP server receives:
This output answers the form-mode request shown under Elicitation input. The keys in 

`content` are the property names from that request’s `requested_schema`:
`accept` skips the dialog, so the URL never opens.
Claude Code discards `reason`, `systemMessage`, and `continue` from an Elicitation hook’s JSON output, whichever `action` you return.
#### Other ways to decline an elicitation

Your hook can also decline in these ways. The server receives the same`decline` as for `"action": "decline"`:
- **Exits with code 2**: Claude Code ignores a- `hookSpecificOutput`printed by the same hook
- **Prints a top-level**: the block overrides an- `"decision": "block"`- `action`in the same output

`accept` or `cancel` from another.
This script declines URL-mode requests and any request it can’t read, and leaves form requests to the dialog:
`jq` before you use this script. Without it, the script declines every request it receives.
Neither the user nor the server sees why your hook declined, because Claude Code doesn’t show your stderr or your `reason`.
Claude Code ignored a top-level `decision` from `Elicitation` and `ElicitationResult` hooks from v2.1.105 until the fix in v2.1.284.
#### Answer a form request from a script

This example answers one recurring question for the user. An MCP server named`issue-tracker` asks for a project key in a form, and the hook fills in `DOCS`. The script accepts when `project_key` is the form’s single field. For any other request it prints nothing, so the dialog appears.
- macOS/Linux
- Windows (PowerShell)

Register a command hook for the event in your settings file, with the server name as the matcher:Save this script to 

`.claude/hooks/answer-project-key.sh` in your project and make it executable with `chmod +x`:`claude --debug` and give Claude a task that makes the server ask for the project key. No dialog appears, and the debug log has a line that contains `Elicitation resolved by hook:` and `accept`.
### ElicitationResult

Runs after a user responds to an MCP elicitation. Hooks can observe, modify, or block the response before it is sent back to the MCP server. When an Elicitation hook answers a request, Claude Code sends that answer to the server without running ElicitationResult hooks. The matcher field matches against the MCP server name.#### ElicitationResult input

In addition to the common input fields, ElicitationResult hooks receive`mcp_server_name`, `action`, and optional `mode`, `elicitation_id`, and `content` fields.
#### ElicitationResult output

An ElicitationResult hook can let the user’s response through, change its values, or block it. To change or block the response, exit 0 and print a`hookSpecificOutput` object with an `action`. Each row of this table shows what to return for one outcome and what the MCP server receives:
This output changes the response shown under ElicitationResult input, so the server receives 

`alice@example.com` where the user submitted `alice`:
`content` replaces the user’s whole `content` object, so include the fields you aren’t changing. Return `action` along with it, because Claude Code ignores a `hookSpecificOutput` that has no `action`.
ElicitationResult hooks also run when the user declines or cancels, and your `action` replaces theirs. Check that the input’s `action` is `accept` before you return `accept`, or your hook turns a declined request into an accepted one. This script makes the same change when the user accepted, keeps the other fields, and prints nothing otherwise:
`"decision": "block"` also block the response. Other ways to decline an elicitation covers which one takes effect when a hook combines them, what the user sees, and which versions ignored `decision`.
Claude Code discards `reason`, `systemMessage`, and `continue` from an ElicitationResult hook’s JSON output, whichever `action` you return.
## Prompt-based hooks

In addition to command, HTTP, and MCP tool hooks, Claude Code supports prompt-based hooks (`type: "prompt"`) that use an LLM to evaluate whether to allow or block an action, and agent hooks (`type: "agent"`) that spawn an agentic verifier with tool access. Not all events support every hook type.
Events that support all five hook types (`command`, `http`, `mcp_tool`, `prompt`, and `agent`):
- `PermissionDenied`
- `PostToolBatch`
- `PostToolUse`
- `PostToolUseFailure`
- `PreToolUse`
- `Stop`
- `SubagentStop`
- `TaskCompleted`
- `TaskCreated`
- `TeammateIdle`
- `UserPromptExpansion`
- `UserPromptSubmit`

`PermissionRequest` supports `command`, `http`, `mcp_tool`, and `prompt` hooks but not `agent` hooks. If you configure an agent hook on this event, Claude Code skips it and the permission flow proceeds unchanged. To allow or deny from a hook, return the decision object from a command or HTTP hook.
Events that support `command`, `http`, and `mcp_tool` hooks but not `prompt` or `agent`:
- `ConfigChange`
- `CwdChanged`
- `DirectoryAdded`
- `Elicitation`
- `ElicitationResult`
- `FileChanged`
- `InstructionsLoaded`
- `Interrupt`
- `MessageDisplay`
- `Notification`
- `PostCompact`
- `PostModelSwitch`
- `PreCompact`
- `PreModelSwitch`
- `PreSkillShellCommand`
- `SessionEnd`
- `StopFailure`
- `SubagentStart`
- `WorktreeCreate`
- `WorktreeRemove`

`Setup` supports only `command` hooks. `SessionStart` supports only `command` and `mcp_tool` hooks, and MCP tool hook fields describes when its `mcp_tool` hooks run.
### How prompt-based hooks work

Instead of executing a Bash command, prompt-based hooks:- Send the hook input and your prompt to a Claude model, by default the one Claude Code uses for background functionality
- The LLM responds with structured JSON containing a decision
- Claude Code processes the decision automatically

### Prompt hook configuration

Set`type` to `"prompt"` and provide a `prompt` string instead of a `command`. Use the `$ARGUMENTS` placeholder to inject the hook’s JSON input data into your prompt text.
In a prompt or agent hook, you can write the `prompt` as a rule about what to block or allow, such as “Block any Bash command that reads `.env` files”, or as a condition that must hold, such as “All unit tests pass”.
This `Stop` hook asks the LLM to evaluate whether all tasks are complete before allowing Claude to finish:
### Response schema

The LLM must respond with JSON containing:
What happens on 

`ok: false` depends on the event:
- `Stop`and- `SubagentStop`: the reason is fed back to Claude and the turn continues. If the response also sets- `impossible: true`, Claude Code allows the stop and the turn ends instead
- `PreToolUse`: the tool call is denied; by default the turn ends and the deny reason appears in the chat as a warning line. Set- `continueOnBlock: true`to instead return the reason to Claude as the tool error so it can adjust and continue, equivalent to a command hook’s- `permissionDecision: "deny"`
- `PostToolUse`: by default the turn ends and the reason appears in the chat as a warning line. Set- `continueOnBlock: true`to feed the reason back to Claude and continue the turn instead
- `PostToolBatch`,- `UserPromptSubmit`, and- `UserPromptExpansion`: the turn ends and the reason appears as a warning line. These events end the turn on- `decision: "block"`regardless of- `continue`
- `PostToolUseFailure`and- `TaskCreated`: the reason is returned to Claude as a tool error and the turn continues, regardless of- `continueOnBlock`
- `TaskCompleted`on a- `TaskUpdate`call: Claude receives the reason as the tool result and the turn continues, regardless of- `continueOnBlock`
- `TeammateIdle`, and- `TaskCompleted`at the end of a teammate’s turn: by default the teammate goes idle and the reason appears in its transcript. Set- `continueOnBlock: true`to send the reason to the teammate and keep it working
- `PermissionRequest`:- `ok: false`doesn’t deny the request. To deny an approval from a hook, use a command hook returning- `hookSpecificOutput.decision.behavior: "deny"`
- `PermissionDenied`:- `ok: false`has no effect because the denial already happened. The only output this event reads is- `hookSpecificOutput.retry`, which prompt and agent hooks can’t set. Use a command hook to return- `retry`

### Check multiple conditions before stopping

This`Stop` hook uses a detailed prompt to check three conditions before allowing Claude to stop. `SubagentStop` hooks use the same format to evaluate whether a subagent should stop. If the model returns `"ok": false` because Claude shouldn’t stop yet, Claude receives the reason and continues working:
## Agent-based hooks

Agent-based hooks (`type: "agent"`) are like prompt-based hooks but with multi-turn tool access. Instead of a single LLM call, an agent hook spawns a subagent that can read files, search code, and inspect the codebase to verify conditions. Agent hooks support the same events as prompt-based hooks, except `PermissionRequest`.
### How agent hooks work

When an agent hook fires:- Claude Code spawns a subagent with your prompt and the hook’s JSON input
- The subagent can use tools like Read, Grep, and Glob to investigate
- After up to 50 turns, the subagent returns a structured `{ "ok": true/false }`decision
- If `ok`is`false`, Claude Code handles the block as it does for a prompt hook with`continueOnBlock: true`on that event, as listed under Response schema

### Agent hook configuration

Set`type` to `"agent"` and provide a `prompt` string, using `$ARGUMENTS` as a placeholder for the hook input JSON. The configuration fields are the same as prompt hooks, except that agent hooks have their own default timeout and no `continueOnBlock` field.
The response schema is `{ "ok": false, "reason": "..." }` to block the action and `{ "ok": true }` otherwise. On `ok: false`, Claude Code handles an agent hook the way it handles a prompt hook with `continueOnBlock: true` on the same event.
This `Stop` hook verifies that all unit tests pass before allowing Claude to finish:
`dontAsk` mode, so Claude Code denies commands that need approval. To let this hook run your tests, add an allow rule such as `Bash(npm test *)`.
## Run hooks in the background

On most events, hooks block Claude’s execution until they complete. For long-running tasks like deployments, test suites, or external API calls, set`"async": true` to run the hook in the background while Claude continues working. Async hooks can’t block or control Claude’s behavior: response fields like `decision`, `permissionDecision`, and `continue` have no effect, because the action they would have controlled has already completed.
### Configure an async hook

Add`"async": true` to a command hook’s configuration to run it in the background without blocking Claude. This field is only available on `type: "command"` hooks.
This hook runs a test script after every `Write` tool call. Claude continues working immediately while `run-tests.sh` executes:
`timeout` on it. Claude Code still enforces `timeout` on a hook you run with `asyncRewake`.
Claude Code delivers an async hook’s results only while the session runs:
- In non-interactive mode with the `-p`flag, Claude Code kills any async hook still running at teardown and finalizes it with outcome`cancelled`
- If your hook’s work must outlive a `claude -p`session, start a fully detached process from it

### How async hooks execute

When an async hook fires, Claude Code starts the hook process and immediately continues without waiting for it to finish. The hook receives the same JSON input via stdin as a synchronous hook. After the background process exits, Claude Code delivers the`additionalContext` and `systemMessage` fields from the hook’s JSON response to Claude on the next conversation turn, except for repeated `SessionStart` output. Unlike a synchronous hook’s `systemMessage`, neither field is shown to you.
Print the JSON response alone on stdout or on one line of its own:
- **Alone on stdout**: when the response is the only text on stdout, it can span several lines, such as pretty-printed- `jq`output. Spanning several lines requires Claude Code v2.1.295 or later.
- **On one line of its own**: an async hook can print other text to stdout when the response fits on one line by itself, for example with- `jq -c`.

`systemMessage` that isn’t a string, instead of delivering it. Run with `--debug` to see a warning naming each dropped field.
Async hook completion notifications are suppressed by default. To see them, enable verbose mode with `Ctrl+O` or start Claude Code with `--verbose`.
### Run tests after file changes

This hook starts a test suite in the background whenever Claude writes a file, then reports the results back to Claude when the tests finish. Save this script to`.claude/hooks/run-tests-async.sh` in your project and make it executable with `chmod +x`:
`.claude/settings.json` in your project root. The `async: true` flag lets Claude keep working while tests run:
### Limitations

Async hooks have additional constraints compared to synchronous hooks:- If the session is idle, an async hook’s JSON response waits until the next user interaction. An `asyncRewake`hook that exits with code 2 wakes an idle session immediately.
- Each execution creates a separate background process.
- An async `SessionStart`hook runs every time the event fires. Claude Code skips the hook’s output when the`additionalContext`and`systemMessage`text matches what Claude last received from that hook, unless a synchronous`SessionStart`hook has added other text since. Claude Code delivers the text when it changes, and again the next time the hook runs after a compaction or`/clear`. Before v2.1.295, Claude Code added the same text to the conversation again on every resume.

## Security considerations

### Disclaimer

### Workspace trust

Claude Code checks workspace trust before it runs any hook from a settings file. What counts as trusted depends on the session type:- **Interactive session**: Claude Code holds back hooks from every settings file, including your own- `~/.claude/settings.json`, until you accept the workspace trust dialog for the folder, or for a parent directory whose trust extends to it
- `-p`or SDK session- `.claude/settings.json`run in a folder you’ve never trusted

`claude -p` over a repository you didn’t write, review its `.claude/` settings files, start with `--bare`, or turn hooks off for that run with `--settings '{"disableAllHooks": true}'`. Frontmatter hooks in a project subagent follow a stricter rule than settings-file hooks. To compare the two rules, see What runs before you trust a folder.
### Security best practices

Keep these practices in mind when writing hooks:- **Validate and sanitize inputs**: never trust input data blindly
- **Always quote shell variables**: use- `"$VAR"`not- `$VAR`
- **Block path traversal**: check for- `..`in file paths
- **Use absolute paths**: specify full paths for scripts. In exec form, use- `${CLAUDE_PROJECT_DIR}`and the path needs no quoting. In shell form, wrap it in double quotes
- **Skip sensitive files**: avoid- `.env`,- `.git/`, keys, etc.

## Windows PowerShell tool

On Windows, you can run individual hooks in PowerShell by setting`"shell": "powershell"` on a command hook. Claude Code auto-detects `pwsh.exe`, the PowerShell 7 and later executable, and falls back to `powershell.exe` for Windows PowerShell 5.1.
### Reference scripts by path in PowerShell hooks

To reference the project root from a PowerShell shell-form command, write`${CLAUDE_PROJECT_DIR}` or `$env:CLAUDE_PROJECT_DIR`. Claude Code rewrites the `${CLAUDE_PROJECT_DIR}`, `${CLAUDE_PLUGIN_ROOT}`, and `${CLAUDE_PLUGIN_DATA}` placeholders in a PowerShell shell-form command to PowerShell’s `${env:NAME}` form, whether the hook is defined in `settings.json`, a plugin, or a skill. PowerShell then resolves the value from the exported environment after parsing, so the placeholder works inside double-quoted strings but not inside single-quoted strings, where PowerShell never expands variables.
Don’t write the bare `$CLAUDE_PROJECT_DIR` spelling in a PowerShell hook. PowerShell parses it as an undefined local variable and resolves it to `$null`, which leaves the script path without its project-root prefix. Claude Code doesn’t rewrite that form; it logs a warning in the debug log instead.
The example below shows a `settings.json` hook that runs a project script with the `$env:` form:
## Debug hooks

Hook execution details are written to the debug log file. Start Claude Code with`claude --debug-file <path>` to write the log to a known location, or run `claude --debug` and read the log at `~/.claude/debug/<session-id>.txt`. The `--debug` flag doesn’t print to the terminal.
For example, a `PostToolUse` hook on `Write` whose command prints `hook-ran` produces entries like:
`Hooks:` lines that end in a duration. In Claude Code v2.1.296 or later, each command hook on a tool event, `UserPromptSubmit`, `SessionStart`, `Stop`, and several other events leaves one when it finishes, whatever it printed. The line gives the event name, joined by a colon to the tool name or other value the hook matched on, then the hook’s command in brackets, the plugin it came from if any, how the run ended, and how long it took, as in `Hooks: PostToolUse:Write [.claude/hooks/log-write.sh] finished with status 0 (31ms)`. A run can also end as `timed out after <N>ms`, `cancelled`, `moved to the background`, or `failed to start`. On some events, such as `Notification`, `SessionEnd`, and `PreCompact`, a command hook leaves a `completed with status` line without a duration instead.
For more granular hook matching details, set `CLAUDE_CODE_DEBUG_LOG_LEVEL=verbose` to see additional log lines such as hook matcher counts and query matching.
For troubleshooting common issues like hooks not firing, Stop hooks that keep blocking, or configuration errors, see Limitations and troubleshooting in the guide. For a broader diagnostic walkthrough covering `/context`, `/doctor`, and settings precedence, see Debug your config.