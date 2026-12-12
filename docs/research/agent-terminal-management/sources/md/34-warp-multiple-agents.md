Guides > Agent workflows

# Run multiple AI coding agents

Run Claude Code, Codex, Warp Agent, and other coding agents across worktrees, tabs, and cloud orchestration with clear task ownership.

Use multiple coding agents, including Warp Agent, Claude Code, Codex, and other CLI agents, when work can be split into independent tasks, reviewed from separate branches, or delegated to cloud agents while you keep working locally. In Warp, you can coordinate agents in three ways:

- **Local parallel sessions**- run Warp Agent, Claude Code, Codex, OpenCode, or another CLI agent in separate tabs or panes.
- **Isolated worktrees**- give each agent its own Git worktree and branch so parallel edits do not collide.
- **Automation Platform cloud orchestration**- use- `/orchestrate`,- `/plan`, the Oz CLI, the Oz web app, or the Warp Platform API to fan work out to child agents in cloud environments.

The best multi-agent workflows have one thing in common: each agent owns a clear slice of work, reports back with validation results, and hands off a branch, diff, PR, or concise finding you can review.

Plan on about 15 minutes for the local setup. Cloud orchestration takes longer only if you need to create or select an environment first.

## Prerequisites

- **Any coding agent**— Any combination of supported agents works well: Warp Agent, Claude Code, Codex CLI, OpenCode, Gemini CLI, Amp, Pi, Droid, and others.
- **A Git-tracked project**— Notifications and code review work best in a Git repository.

## Choose a multi-agent pattern

| Pattern | Use it when | How to run it in Warp | 
|---|---|---|
| Same task, different agents | You want to compare approaches or pick the best implementation. | Run each agent in a separate tab and worktree, then compare diffs in the Code Review panel. | 
| Split by file or subsystem | A feature spans independent modules that can be changed in parallel. | Assign each agent a worktree, branch, file boundary, and validation command. | 
| Builder plus reviewer | One agent implements while another reviews, writes tests, or checks edge cases. | Put the reviewer in a read-only or review-focused tab, or use a separate branch for test-only changes. | 
| Cloud fan-out | The work is large, slow, or can run away from your laptop. | Use Multi-agent orchestration or Running orchestrated agents to spawn cloud children. | 
| Team-wide development workflows | You want your team to share and improve how agents investigate issues, implement changes, or review code. | Use Warp Factories to define workflows as code, customize agents and tools, and measure results with evals and benchmarks. | 

## Plan the split before launching agents

Before you start agents, decide:

- **Task ownership**- Which files, packages, tests, issues, or PRs each agent owns.
- **Workspace ownership**- Which branch or Git worktree each agent uses.
- **Validation ownership**- Which agent runs unit tests, typechecks, lint, smoke tests, or manual verification.
- **Handoff format**- Whether each agent should leave a local diff, branch, PR, patch, summary, or code review comments.
- **Merge strategy**- Whether you will keep one winner, cherry-pick changes, merge multiple branches, or open separate PRs.

Use boundaries that minimize overlapping edits. For example, assign one agent to `packages/api`, another to `packages/web`, and a third to tests or docs. If two agents must touch the same files, make one the owner and ask the other to review or propose changes without editing.

## 1. Switch to vertical tabs

Vertical tabs are the foundation of a multi-agent workflow. Unlike horizontal tabs, they show rich metadata for each session: which agent is running, which branch you’re on, which directory, and the current status.

To enable vertical tabs:

- In the Warp app, go to **Settings**>**Appearance**>**Tabs**.
- Select **Use vertical tab layout**.

You can configure what information to display for each tab:

- The running agent (Warp Agent, Claude Code, Codex, etc.)
- The current Git branch
- The working directory
- A status indicator showing whether the agent is active, waiting for input, or idle

## 2. Launch agents in separate tabs

Open a new tab for each agent session. Within each tab, navigate to your project directory and start an agent:

**Tab 1 — Claude Code:**

**Tab 2 — Codex:**

Give each agent a different task, or give them the same task to compare approaches:

For split work, include the same operating contract in every prompt:

If one agent depends on another, do not let both edit at once. Ask the first agent to finish and report its branch, patch, or PR before starting the dependent work.

## 3. Monitor agents with notifications

When you have multiple agents running, you don’t need to watch each tab. Warp sends notifications when an agent needs your attention, for example, when it needs permission to run a command or approval to apply a code diff.

Look for the attention-needed indicator on the tab in the vertical sidebar. Click the tab to jump directly to the agent that needs input.

Notification setup varies by agent:

- **Claude Code**— Install the Warp notification plugin. Warp shows a one-click install chip when you first run Claude Code, or you can install manually. See the Claude Code guide for details.
- **Codex**— Warp automatically sets up notifications when you first run Codex. No manual setup required.
- **OpenCode**— Add the Warp notification plugin to your- `opencode.json`configuration.

## 4. Compare outputs from different agents

A practical use of parallel agents is running the same task in different Git worktrees, with different agents, to compare their approaches. For example, prompt both Claude Code and Codex with the following:

After both agents complete, open the Code Review panel (`⌘+Shift++`) in each tab to compare their diffs side-by-side. You might find one agent produces cleaner code while the other catches an edge case the first missed.

## 5. Save your workspace with tab configs

If you regularly work with the same multi-agent setup, save it as a tab config so you can recreate it with one click:

- Hover over the tab and click the three dots on the right-hand side.
- Click **Save as new config**.

Tab configs are TOML files that define the directory, startup commands, and layout for a tab. For example, you might create a config that:

- Opens two panes side-by-side
- Drops you into your project repo automatically
- Starts Claude Code in one pane and Codex in the other

## 6. Use Git worktrees for isolated agent workspaces

When multiple agents modify the same files, they can create conflicts. Git worktrees give each agent its own copy of your repo on a separate branch.

- 
Create one worktree per agent so each agent has an isolated branch. 
- 
Point each agent tab at its assigned worktree directory. 
- 
Give every worktree a branch name that makes ownership obvious: - `agent/claude-auth-refactor`
- `agent/codex-auth-tests`
- `agent/warp-review-pass`
 
- 
Keep a merge note somewhere lightweight, such as your parent Warp Agent conversation or PR description: - Which branch each agent owns.
- Which tests each agent ran.
- Which branch should be merged first.
- Which conflicts or follow-up decisions remain.
 
- 
After both agents finish, compare the branches and merge the best results. 
- 
Remove worktrees after you merge or discard the branch. 

## 7. Fan out work to cloud agents

Use cloud agents when the work is long-running, resource-intensive, easy to shard, or better handled away from your local machine. For example:

- Review every open PR in a repo.
- Run a migration across many packages.
- Ask one child agent per service to inspect logs, tests, or incidents.
- Let a parent agent coordinate a plan while children research, implement, or validate.

- 
Start in the Warp app with `/orchestrate`when you want a parent agent to propose the child-agent breakdown.
- 
Use `/plan`for larger changes where you want to review the plan, orchestration config, child ownership, and merge strategy before agents launch.
- 
For repeatable or unattended workflows, start the parent from the Oz CLI, the Oz web app, or the Warp Platform API. See Running orchestrated agents for launch options. 
- 
Inspect parent and child runs from the Oz web app or the Agent Management Panel in the Warp app. 

Cloud orchestration is the best fit when you need:

- **Parallel fan-out**across many files, packages, PRs, issues, or services.
- **Clear observability**across parent and child runs.
- **Durable handoff**through child run summaries, session links, artifacts, PRs, or messages.
- **Team-scale execution**from Slack, Linear, schedules, GitHub Actions, the CLI, or the API.

## 8. Validate, merge, and hand off

Do not merge every agent’s output automatically. Use a fan-in pass:

- Review each agent’s summary, changed files, and validation results.
- Open the Code Review panel for local branches, or use session sharing to inspect cloud children’s artifacts and session links.
- Merge or cherry-pick one branch at a time.
- Re-run the full validation suite from the final integrated branch.
- Attach context for reviewers: agent session links, changed files, validation commands, known risks, and reviewer asks.

For GitHub handoff, see Attach agent session context to GitHub PRs. For reviewing the generated code itself, see How to review AI-generated code.

## Productivity tips

- **Use the Agent Management Panel**— Open it to see all active agents across tabs. This gives you a dashboard view of what’s running, what’s waiting, and what’s finished.
- **Color-code your tabs**— Assign different themes or colors to agent tabs so you can visually distinguish them at a glance in the vertical sidebar.
- **Compose with**— Use Warp’s rich input editor (- `Ctrl+G`- `Ctrl+G`) when composing prompts for third-party agents. This gives you click-to-edit instead of arrow-key navigation in the raw CLI.
- **Review all changes before committing**— After running multiple agents, open the Code Review panel to see the combined diff across all files. Use “Changes vs. main” view to see the full scope of all agent-generated changes on your branch.

## Next steps

You set up a multi-agent workspace with vertical tabs, launched different agents in parallel, monitored them with notifications, compared their outputs, and learned how to use tab configs and Git worktrees for isolated, reproducible multi-agent workflows.

- How to review AI-generated code - Review and refine the code your agents produced
- Multi-agent orchestration - Coordinate parent and child agents across local and cloud runs
- Warp Factories - Build shared development workflows your team can customize, measure, and improve
- How to run unattended agents - Start recurring or event-driven cloud agents without staying in the terminal