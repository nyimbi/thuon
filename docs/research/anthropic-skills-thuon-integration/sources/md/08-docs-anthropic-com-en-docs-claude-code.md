Claude Code runs on several surfaces: the terminal, IDE extensions, a desktop app, and the web. Choose one from the tabs below to get started. Most surfaces require a [Claude subscription](https://claude.com/pricing?utm_source=claude_code&utm_medium=docs&utm_content=overview_pricing)or
[Anthropic Console](https://platform.claude.com/)account. The Terminal CLI, VS Code, and JetBrains also support
[third-party providers](/docs/en/third-party-integrations).
- Terminal
- VS Code
- Desktop app
- Web
- JetBrains
The full-featured CLI for working with Claude Code directly in your terminal. Edit files, run commands, and manage your entire project from the command line.To install Claude Code, open a terminal and run the command for your system. If you haven’t used a terminal before, the You can also install with Claude Code prompts you to log in on first use. If you’ve set the 
[terminal guide](/docs/en/terminal-guide)shows how to open one and paste the command.- Native Install (Recommended)
- Homebrew
- WinGet
macOS, Linux, WSL:On Windows, your prompt shows Windows CMD:The install command shows no progress while it downloads Claude Code. When the installer finishes, open a new terminal window and run 
PS C:\ when you’re in PowerShell and C:\ without the PS when you’re in CMD.Windows PowerShell:claude --version. A working installation prints a version number. If your shell says claude isn’t found or isn’t recognized, the install directory isn’t on your PATH yet: see [Fix your PATH](/docs/en/troubleshoot-install#command-not-found-claude-after-installation).If you seeThe token '&&' is not a valid statement separator, you’re in PowerShell, not CMD. If you see 'irm' is not recognized as an internal or external command, you’re in CMD, not PowerShell.If the install command fails with syntax error near unexpected token '<', a 403, or any other error, see [Troubleshoot installation](/docs/en/troubleshoot-install#find-your-error)to match the error to a fix and for alternative install methods.[Git for Windows](https://git-scm.com/downloads/win)is recommended on native Windows so Claude Code can use the Bash tool. If Git for Windows is not installed, Claude Code uses PowerShell as the shell tool instead. WSL setups do not need Git for Windows.Native installations automatically update in the background to keep you on the latest version.
[apt, dnf, or apk](/docs/en/setup#install-with-linux-package-managers)on Debian, Fedora, RHEL, and Alpine.Then start Claude Code in any project. Replaceyour-project with the path to a project directory on your machine:ANTHROPIC_API_KEY environment variable and you approve the key when Claude Code asks whether to use it, Claude Code skips the login prompt. [Continue with the Quickstart →](/docs/en/quickstart)
Here are some of the ways you can use Claude Code:
Automate the work you keep putting off
Automate the work you keep putting off
Claude Code handles the tedious tasks that eat up your day: writing tests for untested code, fixing lint errors across a project, resolving merge conflicts, updating dependencies, and writing release notes.
Build features and fix bugs
Build features and fix bugs
Describe what you want in plain language. Claude Code plans the approach, writes the code across multiple files, and verifies it works.For bugs, paste an error message or describe the symptom. Claude Code traces the issue through your codebase, identifies the root cause, and implements a fix. See 
[common workflows](/docs/en/common-workflows)for more examples.Create commits and pull requests
Create commits and pull requests
Claude Code works directly with git. It stages changes, writes commit messages, creates branches, and opens pull requests.In CI, you can automate code review and issue triage with 
[GitHub Actions](/docs/en/github-actions)or[GitLab CI/CD](/docs/en/gitlab-ci-cd).Connect your tools with MCP
Connect your tools with MCP
The 
[Model Context Protocol (MCP)](/docs/en/mcp)is an open standard for connecting AI tools to external data sources. With MCP, Claude Code can read your design docs in Google Drive, update tickets in Jira, pull data from Slack, or use your own custom tooling. The[MCP quickstart](/docs/en/mcp-quickstart)connects your first server end to end.Customize with instructions, skills, and hooks
Customize with instructions, skills, and hooks
[is a markdown file you add to your project root that Claude Code reads at the start of every session. Use it to set coding standards, architecture decisions, preferred libraries, and review checklists. If your repository already has an](/docs/en/memory)
CLAUDE.mdAGENTS.md for other coding agents, Claude Code [can read that](/docs/en/memory#agents-md)in place of a
CLAUDE.md. Claude also builds [auto memory](/docs/en/memory#auto-memory)as it works, saving learnings across sessions without you writing anything.Create
[skills](/docs/en/skills)to package repeatable workflows your team can share, like
/review-pr or /deploy-staging.[Hooks](/docs/en/hooks)let you run shell commands before or after Claude Code actions, like auto-formatting after every file edit or running lint before a commit.
Run agents in parallel and build custom agents
Run agents in parallel and build custom agents
Spawn 
[multiple Claude Code agents](/docs/en/sub-agents)that work on different parts of a task simultaneously. A lead agent coordinates the work, assigns subtasks, and merges results.To run several full sessions in parallel and watch them from one screen, use[background agents](/docs/en/agent-view). For fully custom workflows, the[Agent SDK](/docs/en/agent-sdk/overview)lets you build your own agents powered by Claude Code’s tools and capabilities, with full control over orchestration, tool access, and permissions.Pipe, script, and automate with the CLI
Pipe, script, and automate with the CLI
Claude Code is composable and follows the Unix philosophy. Pipe logs into it, run it in CI, or chain it with other tools:See the 
[CLI reference](/docs/en/cli-reference)for the full set of commands and flags.Schedule recurring tasks
Schedule recurring tasks
Run Claude on a schedule to automate work that repeats: morning PR reviews, overnight CI failure analysis, weekly dependency audits, or syncing docs after PRs merge.
- [Cloud scheduled tasks](/docs/en/routines), formerly routines, run in the cloud, so they keep running even when your computer is off. They can also trigger on API calls or GitHub events. Create them from the web, the Desktop app, or by running- /schedulein the CLI.
- [Desktop scheduled tasks](/docs/en/desktop-scheduled-tasks)run on your machine, with direct access to your local files and tools
- /loop
Work from anywhere
Work from anywhere
Sessions aren’t tied to a single surface. Move work between them as your context changes:
- Step away from your desk and keep working from your phone or any browser with [Remote Control](/docs/en/remote-control)
- Start a long-running task on the [web](/docs/en/claude-code-on-the-web)or the[Claude mobile app](/docs/en/mobile), then pull it into your terminal withclaude --teleport. Teleport requires a claude.ai subscription.
- Run /desktopto continue your current terminal session in the[Desktop app](/docs/en/desktop), where you can review diffs visually. The command requires a claude.ai subscription and a[supported platform](/docs/en/desktop#coming-from-the-cli).
- Route tasks from team chat on Team and Enterprise plans: mention @Claudein[Slack](https://claude.com/docs/claude-tag/overview)with a bug report and get a pull request back
Each [surface](/docs/en/glossary#surface)connects to the same underlying Claude Code engine, so your repo’s CLAUDE.md files, settings, and MCP servers work across all of them. Beyond the
[Terminal](/docs/en/quickstart),
[VS Code](/docs/en/vs-code),
[JetBrains](/docs/en/jetbrains),
[Desktop](/docs/en/desktop), and
[Web](/docs/en/claude-code-on-the-web)surfaces above, Claude Code integrates with CI/CD, chat, and browser workflows:
Once you’ve installed Claude Code, these guides help you go deeper.
- [Quickstart](/docs/en/quickstart): walk through your first real task, from exploring a codebase to committing a fix
- [Store instructions and memories](/docs/en/memory): give Claude persistent instructions with CLAUDE.md files and auto memory
- [Common workflows](/docs/en/common-workflows)and- [best practices](/docs/en/best-practices): patterns for getting the most out of Claude Code
- [Claude Academy](https://academy.claude.com/): free self-paced courses, including- [Claude Code 101](https://academy.claude.com/courses/claude-code-101)and- [Claude Code in Action](https://academy.claude.com/courses/claude-code-in-action)
- [A harness for every task](https://claude.com/blog/a-harness-for-every-task-dynamic-workflows-in-claude-code): how the Claude Code team uses- [dynamic workflows](/docs/en/workflows)to orchestrate many subagents at once
- [Settings](/docs/en/settings): customize Claude Code for your workflow
- [Troubleshooting](/docs/en/troubleshooting): solutions for common issues
- [code.claude.com](https://code.claude.com/): demos, pricing, and product details