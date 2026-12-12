`-p` with your prompt and the CLI options you need:
`claude -p`). For the Python and TypeScript SDK packages with structured outputs, tool approval callbacks, and native message objects, see the full Agent SDK documentation.
## Basic usage

Add the`-p` (or `--print`) flag to any `claude` command to run it non-interactively. Not every CLI option combines with `-p`. Claude Code rejects `--bg`, and rejects `--cloud` with a task description, with an error naming the conflict; `--cloud` with a session ID and `-p` instead queues a message into that cloud session and exits. Options you’ll combine with `-p` often include:
- `--continue`for continuing conversations
- `--allowedTools`for auto-approving tools
- `--output-format`for structured output

### Start faster with bare mode

Add`--bare` to reduce startup time by skipping auto-discovery of your hooks, skills, custom commands, subagents, MCP servers, auto memory, and CLAUDE.md. Without it, `claude -p` discovers and loads them as an interactive session would, including anything configured in the working directory or `~/.claude`.
In bare mode, Claude Code still reads settings files and their permission rules, but a hook in `~/.claude/settings.json` or an MCP server in the project’s `.mcp.json` won’t run. A directory you name with `--add-dir` is a special case: bare mode loads skills from its `.claude/skills/` folder, but still skips its `.claude/commands/` and `.claude/agents/` folders. Skills from additional directories covers what does and doesn’t load.
This example runs a one-off summarize task in bare mode and pre-approves the Read tool so the call completes without a permission prompt. Set `ANTHROPIC_API_KEY` before running it, because bare mode doesn’t use your subscription login:
`ANTHROPIC_API_KEY` in the environment, with a key created in the Claude Console, or supply an `apiKeyHelper` in the `--settings` JSON. In this mode, Claude Code doesn’t use your claude.ai login, your Console login, or the `CLAUDE_CODE_OAUTH_TOKEN` variable. Amazon Bedrock, Google Cloud’s Agent Platform, and Microsoft Foundry continue to read their own provider credentials as usual.
In bare mode Claude has access to the Bash, file read, and file edit tools. Pass the context you need with a flag:
Hooks still don’t run in bare mode when you pass them with 

`--settings`, or in the `hooks/hooks.json` or `hooks` manifest key of a plugin you load with a flag. Agent SDK hook callbacks don’t run either. Don’t use bare mode for a run that needs these hooks.
Bare mode also limits what happens while the session runs:
- **MCP servers**: only servers supplied on the command line connect, for example with- `--mcp-config`. In an interactive session, Claude Code also skips the automatic IDE connection unless you pass- `--ide`.
- **System reminders**: Claude receives your prompts and the tool results without the system reminders Claude Code would add alongside them. For example, Claude isn’t told when a file it edited earlier changes on disk, and it doesn’t get the list of available skills, including skills from an- `--add-dir`folder.
- **Background tasks**: Claude can’t run background commands or background subagents, and the other features that- `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS`turns off are off too. A command that reaches its timeout stops instead of moving to the background.

`--bare` session connected the MCP servers that a normal session would, every `--bare` session sent system reminders, and background tasks stayed available.
`--bare` is the recommended mode for scripted and SDK calls that don’t need hooks, and will become the default for `-p` in a future release.### Background tasks at exit

After Claude finishes its turn and stdin has closed, a`claude -p` run can stay open to wait for background work that Claude started.
Unless a background command that the main conversation started is still running, Claude Code stops whatever is still running after 10 minutes of continuous idle waiting by default and drops its partial result. To change the 10-minute cap, set `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS`, or set it to `0` to wait without one.
The run waits for background work such as background commands, subagents and workflows, Monitor watches, and pending `/loop` wakeups:
- **Background commands**: for a command that the main conversation started, for example a dev server or a watch build, the run waits until the command exits or reaches its time limit. Claude then takes one more turn with the outcome. While the command runs, the 10-minute cap doesn’t end the wait.
- **Background subagents and workflows**: the run stays open until each one finishes or the 10-minute cap ends the wait.
- **Monitor watches**: the run waits until the watch times out or the 10-minute cap ends the wait, whichever comes first. While it waits, Claude keeps responding to what the watch reports. By default, a watch times out five minutes after Claude starts it.
- **Pending wakeups**: in a run whose prompt you passed as text rather than with- `--input-format stream-json`, when Claude has scheduled a self-paced- `/loop`wakeup, the run waits for each wakeup to fire and runs its iteration until the loop ends, even past the 10-minute cap.

`Waiting for background work to finish` and names the work. With `json` or `stream-json` output, the line prints only when stdout isn’t a terminal, so the JSON your script reads never carries it.
Background work can stop before it finishes or times out, for example:
- **Closed stdout**: if your program passes the- `--input-format stream-json`flag and closes both stdin and stdout, background commands and Monitor watches can stop, with- `Nothing reads the output any more`on stderr. To let them finish, keep reading stdout until the run exits.
- **Budget cap**: if you set a- `--max-budget-usd`cap and the run reaches it, Claude Code stops the remaining background work instead of waiting.

`text` output and the last turn’s result with `json` output. Before v2.1.295, the run printed only the last turn’s result with `text` output too.
#### Give a long subagent command more time

When a subagent’s long command moves to the background at its timeout, a`claude -p` run can exit with code 0 before the command finishes.
To raise the default timeout above the command’s run time, set `BASH_DEFAULT_TIMEOUT_MS`, for example `BASH_DEFAULT_TIMEOUT_MS=300000 claude -p "<prompt>"` for five minutes. For a background subagent’s command over 10 minutes, also raise the 10-minute cap.
#### MCP work when a non-interactive run ends

A`claude -p` run doesn’t wait for MCP work in the background:
- **MCP tasks**: on a remote server the job goes on. To follow it again, resume that session, not as a one-shot- `claude -p "<prompt>"`run.
- **MCP calls that automatic backgrounding moved**: the call’s result is lost.

### Stop a run with SIGTERM

If you stop a`claude -p` run with SIGTERM, for example with `kill` or from a process supervisor, Claude Code exits with code 143. Claude Code leaves the turn that was in progress unfinished and records no result for it. To end the turn instead, send SIGINT, or call the Agent SDK’s `interrupt()`, before you stop the process.
On SIGTERM, Claude Code terminates the process tree of any Bash command that is still running. Claude Code then runs `SessionEnd` hooks and exits. While exiting, Claude Code starts no new tool call, sends no new model request, and runs no hook other than `SessionEnd`. If the run was in the middle of a command or waiting on a permission prompt when the signal arrived, Claude Code handles that step as follows:
- **Running a command**: Claude Code records the command as killed in the session.
- **Waiting for an answer to a permission prompt**: if you send SIGTERM to the process, Claude Code leaves the prompt unanswered. If your program closes the session through the Agent SDK, the SDK ends Claude Code’s input before sending any signal, and Claude Code cancels the prompt as soon as the input ends.

`CLAUDE_CODE_RESUME_INTERRUPTED_TURN=1`.
### If the working directory is deleted

If the working directory of a`claude -p` or Agent SDK session is deleted mid-session, the session keeps running. When a turn starts while the directory is missing, Claude Code emits a warning message in `stream-json` output, and shell commands fail until the directory exists again.
### If a sandboxed command can’t find your credentials

With the Bash sandbox on, commands such as`aws` or an SSH-signed `git commit` can fail in a `claude -p` run. In Claude Code v2.1.341 or later, the sandbox hides common credential locations by default. If retrying the command outside the sandbox needs approval and nobody is there to give it, the retry is denied.
To give the command access to your credentials, follow A command says you aren’t logged in on the machine that runs the script.
## Examples

These examples highlight common CLI patterns. Where a command names a file such as`auth.py` or `build-error.txt`, substitute a file from your own project. In CI or other scripted environments, add `--bare` so Claude Code starts without loading your hooks, auto memory, or `CLAUDE.md`.
### Pipe data through Claude

Non-interactive mode reads stdin, so you can pipe data in and redirect the response out. This example pipes a build log into Claude and writes the explanation to a file:`--output-format json`, the response payload includes `total_cost_usd` and a per-model cost breakdown, so scripted callers can track spend without consulting the usage dashboard. When you continue an earlier conversation with `--continue` or `--resume`, the run reports the conversation’s whole total, earlier runs’ spend included. Both figures are client-side estimates and can differ from your actual bill.
Piped stdin is capped at 10MB. If you exceed the cap, Claude Code exits with a clear error and a non-zero status. To work with larger inputs, write the content to a file and reference the file path in your prompt instead of piping it.

### Add Claude to a build script

You can wrap a non-interactive call in a script to use Claude as a project-specific linter or reviewer. This`package.json` script pipes the diff against `main` into Claude and asks it to report typos. Piping the diff means Claude doesn’t need Bash permission to read it, and the escaped double quotes keep the script portable to Windows:
`npm run lint:claude`.
### Get structured output

Use`--output-format` to control how responses are returned:
- `text`(default): plain text output
- `json`: structured JSON with result, session ID, and metadata
- `stream-json`: newline-delimited JSON for real-time streaming

`result` field:
`--output-format json` with `--json-schema` and a JSON Schema definition. The response includes metadata about the request (session ID, usage, etc.) with the structured output in the `structured_output` field.
This example extracts function names and returns them as an array of strings:
`claude` exits with `Error: --json-schema is not a valid JSON Schema` followed by the validator’s diagnostic. Claude Code accepts schemas that use the `format` keyword, such as `"format": "email"`, but treats `format` as an annotation and doesn’t enforce it.
If a run ends without valid structured output, for example because Claude declined the request, the response has no `structured_output` field. Before your script uses `structured_output`, check that the field is present.
### Stream responses

Use`--output-format stream-json` with `--verbose` and `--include-partial-messages` to receive tokens as they’re generated. Each line is a JSON object representing an event:
`result` message by `type`, because a message such as a task notification can follow a result and start another turn. A successful `result` message holds any final response text, the running cost total, and session metadata.
If your program reads the stream slowly, Claude Code waits up to 30 seconds for queued output to drain before exiting.
The following example uses jq to filter for text deltas and display only the streaming text. The `-r` flag outputs raw strings (no quotes) and `-j` joins without newlines so tokens stream continuously:
#### Follow subagent messages

Messages from subagents and from skills that run in a subagent appear in the stream as`assistant` and `user` messages. Their `parent_tool_use_id` field says which run each one belongs to. Messages from the main conversation carry `null` in that field.
The first message from a forked skill, or from a foreground subagent other than a fork, is a `user` message with the subagent’s prompt or the skill’s content. After that first message, Claude Code emits:
- **By default**: the run’s- `tool_use`and- `tool_result`blocks.
- **With**: the run’s text and thinking blocks too, so you can reconstruct each run’s transcript.- `--forward-subagent-text`or- `CLAUDE_CODE_FORWARD_SUBAGENT_TEXT`

`parent_tool_use_id`, the nested subagent’s messages carry the ID of the Agent or Skill tool call that started it, so you can rebuild the full nesting tree by following those IDs.
A run that Claude starts with a tool call carries that tool call’s ID. A forked skill that you start by passing `/<skill-name>` as the prompt has no tool call, so its messages carry a `forked-command-` value instead and arrive after it finishes.
The following table lists ways a run starts, with the `parent_tool_use_id` value and when messages arrive:
For a forked skill started from the prompt, match 

`parent_tool_use_id` on the `forked-command-` prefix, because the name after it can differ from the one you typed.
If some of these messages are missing from your stream, check your Claude Code version against these minimums:
- **A forked skill that Claude starts with the Skill tool from the main conversation**: v2.1.86 or later for its- `tool_use`and- `tool_result`blocks, and v2.1.265 or later for its first- `user`message and its text and thinking blocks
- **Messages of subagents that a forked skill spawns, and of forked skills started inside a subagent or another forked skill**: v2.1.275 or later
- **Messages of a forked skill you start by passing**: v2.1.287 or later- `/<skill-name>`as the prompt

#### Handle API retries

When an API request fails with a retryable error, Claude Code emits a`system/api_retry` event before retrying. On v2.1.246 or later, when a `401` or `403` rejects an `apiKeyHelper` credential, Claude Code makes the first two retries quietly with no event, then emits the event as usual from the third consecutive retry onward. The quiet retries still count toward `attempt`. You can use the event to show retry progress in your own interface.
#### Read session metadata

The`system/init` event reports session metadata including the model, tools, MCP servers, and loaded plugins. It is the first event in the stream unless startup events precede it:
- `plugin_install`events, when- `CLAUDE_CODE_SYNC_PLUGIN_INSTALL`is set.
- `hook_started`,- `hook_progress`, and- `hook_response`events, while a configured- `SessionStart`or- `Setup`hook runs. These stream as the hook produces them.

`capabilities` array of strings naming the protocol behaviors this Claude Code version implements, such as `interrupt_receipt_v1` or `interrupt_cancel_queued_v1`. Check it to feature-detect instead of comparing version strings, and ignore values you don’t recognize. See `SDKSystemMessage` for the capability list.
#### Fail CI when a plugin or MCP server doesn’t load

Use the plugin fields in the`system/init` event to catch a plugin that didn’t load:
When a 

`--plugin-dir` directory or archive itself fails to load, its `plugin_errors` entry includes the resolved absolute path as `path`. Use it to tell which of several `--plugin-dir` values failed. The `path` field requires Claude Code v2.1.283 or later.
Use the MCP server fields the same way. When you pass `--mcp-config` with `-p`, Claude Code waits for still-pending servers before running the first turn, up to the `MCP_TIMEOUT` startup timeout, 30 seconds by default. A remote server with a cached tool list skips the wait, shows `pending` in `system/init`, and connects on its first tool call. In a self-hosted environment, a shorter wait applies instead. The wait requires Claude Code v2.1.221 or later.
Claude Code validates each `--mcp-config` entry at startup and skips entries that fail validation, for example a `url` entry with no `type`. The run continues and exits cleanly, so check these fields to catch a server that never loaded:
When you run the command yourself in a terminal, Claude Code also prints a startup warning to stderr, such as 

`Warning: 1 MCP server skipped due to invalid config:`, followed by the reason for each skipped entry.
When you redirect stderr, or when a program such as a CI runner or an SDK host captures it, Claude Code prints no warning. It reports the skipped entries only in the `mcp_server_errors` field.
#### Track plugin installs

When`CLAUDE_CODE_SYNC_PLUGIN_INSTALL` is set, Claude Code emits `system/plugin_install` events while marketplace plugins install before the first turn. Use these to surface install progress in your own UI.
### Auto-approve tools

Use`--allowedTools` to let Claude use certain tools without prompting. Listing `Read` and `Edit` lets Claude read and edit files without asking for permission, apart from reads from network paths. Listing `Bash` does the same for shell commands, except in a run that starts in auto mode, where Claude Code drops a bare `Bash` entry as a broad allow rule and auto mode evaluates each command instead. This example runs a test suite and fixes failures with those three tools listed:
`claude -p` run, a call that needs approval is denied unless something approves it, such as a `PermissionRequest` hook or a `--permission-prompt-tool`. With Claude Code v2.1.302 or later, `claude -p` runs start in Manual mode when nothing sets a permission mode.
To set a baseline for the whole session instead of listing individual tools, pass a permission mode with `--permission-mode`, such as `auto`, `dontAsk`, or `acceptEdits`:
- 
`auto``--permission-mode auto`to have a classifier review most actions instead of you
- 
`dontAsk``--allowedTools`entries or`permissions.allow`rules also run.`AskUserQuestion`, connector tools your organization set to`ask`, MCP tools marked`requiresUserInteraction`, and reads from network paths are denied even when an allow rule matches
- 
`acceptEdits``mkdir`,`touch`,`mv`, and`cp`. The actions no mode auto-approves still apply. Apart from the read-only command set, other shell commands and network requests still need an`--allowedTools`entry or a`permissions.allow`rule. See what`acceptEdits`auto-approves for the full list

`acceptEdits` as the baseline:
### Turn off permission prompts in unattended runs

Pass`--permission-prompts none` when nobody is available to answer permission prompts, for example in a scheduled job. The flag matters most when your run has a permission host: an Agent SDK app with a `canUseTool` callback, or an MCP tool you pass with `--permission-prompt-tool`. Without the flag or the `permissions.denyInsteadOfPrompting` setting, your run waits for that host to answer each permission request.
With the flag, your run doesn’t consult the host or wait on it. Anything that would prompt is denied unless a `PermissionRequest` hook allows it, Claude is told that nobody can approve the request and not to retry it, and the run continues. Permission rules, `PermissionRequest` hooks, and the permission mode you set still decide every call first; Claude Code denies only the requests that nothing else resolves.
The 

`--permission-prompts none` flag lasts for one run. To deny calls that would wait on a permission prompt in later runs too, set `permissions.denyInsteadOfPrompting` to `true` in your user or managed settings.`--permission-prompts none`, Claude Code removes the tools that need an answer from a person, such as `AskUserQuestion`, so Claude can’t call them. Any MCP elicitation request that no `Elicitation` hook answers is cancelled.
With `--output-format stream-json`, denials appear as `permission_denied` system messages, and the final result message lists them in `permission_denials`.
The 

`--permission-prompts` flag requires Claude Code v2.1.259 or later. Earlier versions reject it with an unknown-option error.### Create a commit

This example commits your staged changes with only a`git commit` rule in the `--allowedTools` flag, because Claude can run the read-only command `git diff --staged` without one:
`--allowedTools` flag uses permission rule syntax. With the trailing ` *`, `Bash(git commit *)` matches `git commit` with or without arguments. The space before `*` is important: without it, `Bash(git commit*)` would also match `git commit-tree`.
Command support differs in 

`-p` mode:- User-invoked skills and custom commands work. To run one, start the prompt with `/skill-name`.
- Skills from MCP servers aren’t supported.
- Built-in commands that only run in the terminal interface, such as `/login`, aren’t available.
- `/model`,- `/effort`,- `/fast`,- `/color`, and- `/rename`accept the value as an argument, for example- `/model sonnet`, and- `/mcp`with no argument prints a text summary of server status. These forms follow each command’s availability notes.
- To change a setting, pass `key=value`to`/config`, for example`/config verbose=true`.
- `/output-style <style>`switches output styles and- `/output-style`alone lists them. Requires Claude Code v2.1.269 or later.

### Customize the system prompt

Use`--append-system-prompt` to add instructions while keeping Claude Code’s default behavior. This example pipes a PR diff to Claude and instructs it to review for security vulnerabilities. Save it as a shell script, for example `review.sh`:
`"$1"` stands for the first argument you pass on the command line. Run `bash review.sh 123` and the shell replaces `"$1"` with `123`, so the script fetches the diff for PR 123. Claude Code prints the review as JSON, with the text in the `result` field.
See system prompt flags for more options including `--system-prompt` to fully replace the default prompt. If you replace it, the run also starts without the git status snapshot.
### Continue conversations

Use`--continue` to continue the most recent conversation, or `--resume` with a session ID to continue a specific conversation. On Claude Code v2.1.257 or later, when you pass `--continue`, Claude Code opens a background session that has finished, but not one that is still running. This example runs a review, then sends follow-up prompts:
`--resume` the absolute path to a session’s `.jsonl` transcript file, and Claude Code continues the conversation stored in that file.
### Change when a session compacts

If you haven’t set an auto-compact window,`claude -p` and Agent SDK sessions use `auto`, a size that Anthropic tunes per model. For the size on current models, see Compaction near 400K on a 1M model. To opt out of `auto`, set the auto-compact window in your settings.
## Next steps

- Agent SDK quickstart: build your first agent with Python or TypeScript
- CLI reference: all CLI flags and options
- GitHub Actions: use the Agent SDK in GitHub workflows
- GitLab CI/CD: use the Agent SDK in GitLab pipelines