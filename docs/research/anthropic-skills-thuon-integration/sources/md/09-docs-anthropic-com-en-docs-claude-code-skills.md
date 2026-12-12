SKILL.md file with instructions, and Claude adds it to its toolkit. Claude uses skills when relevant, or you can invoke one directly with /skill-name.
Create a skill when you keep pasting the same instructions, checklist, or multi-step procedure into chat, or when a section of CLAUDE.md has grown into a procedure rather than a fact. Unlike CLAUDE.md content, a skill’s body loads only when it’s used, so long reference material costs almost nothing until you need it.
For built-in commands like 
/help and /compact, and bundled skills like /debug and /code-review, see the [commands reference](/docs/en/commands).Custom commands have been merged into skills. Your existing.claude/commands/ files keep working. Claude can invoke them without you typing the command. Edit a command to stop Claude from invoking it on its own, or convert a command that needs more than one file to a skill:- Stop Claude from invoking a command on its own: add disable-model-invocation: true[frontmatter](#frontmatter-reference)
- Add [supporting files](#add-supporting-files)such as scripts: convert the command to a skill. For example, move.claude/commands/deploy.mdto.claude/skills/deploy/SKILL.md. The[folder name becomes the command](#how-a-skill-gets-its-command-name), so you still type/deploy.
[Agent Skills](https://agentskills.io)open standard, which works across multiple AI tools. Claude Code extends the standard with additional features like
[invocation control](#control-who-invokes-a-skill),
[subagent execution](#run-skills-in-a-subagent), and
[dynamic context injection](#inject-dynamic-context). See
[Using skill frontmatter outside Claude Code](#using-skill-frontmatter-outside-claude-code)for which frontmatter fields are part of the standard and which are Claude Code extensions.
Claude Code includes a set of bundled skills, such as /doctor, /code-review, /batch, /debug, /loop, and /claude-api. Bundled skills are prompt-based: they give Claude detailed instructions and let it orchestrate the work using its tools. Most built-in commands instead execute fixed logic directly.
You invoke a bundled skill by typing / followed by the skill name. Claude invokes some bundled skills automatically when relevant.
Most bundled skills are available in every session. A few depend on a specific feature: /workflow-authoring, for example, is available only when [dynamic workflows](/docs/en/workflows)are enabled. To turn bundled skills off, use the
[setting.](/docs/en/settings-reference#disablebundledskills)
disableBundledSkillsThe 
[setup checkup stays typable when](/docs/en/commands#all-commands)/doctordisableBundledSkills is on. To hide it, set the DISABLE_DOCTOR_COMMAND environment variable or a [entry of](#override-skill-visibility-from-settings)skillOverrides"doctor": "off".[commands reference](/docs/en/commands), marked Skill in the Purpose column.
/doctor
Run /doctor at the Claude Code prompt for a setup checkup that diagnoses issues and can fix them. Claude reports its findings first and asks for confirmation before changing anything. The checkup covers these areas:
- Installation health: duplicate or leftover installs, PATHproblems, unparseable settings files, and whether a newer version is available on your[release channel](/docs/en/setup#configure-release-channel)
- Extensions: unused skills, MCP servers, and plugins compared with their context cost, and slow [hooks](/docs/en/hooks)
- CLAUDE.mdfiles: local- CLAUDE.mdfiles that duplicate checked-in ones, checked-in- CLAUDE.mdcontent Claude could derive from the codebase- CLAUDE.mdfiles that load on demand
- Permissions: an offer to make [auto mode](/docs/en/permissions#permission-modes)your default permission mode and to[pre-approve](/docs/en/permissions)read-only commands that keep getting denied
- Usage: on a Pro, Max, Ultra, Team, or Enterprise plan, the [changes](/docs/en/costs#plan-usage-breakdown)to lower your plan usage, measured over the last 7 days. Claude proposes the changes it can make itself and reports the rest as advice, such as a command for you to run. The usage check requires Claude Code v2.1.305 or later, and/usagerecommends/doctorleaves it out while[Remote Control](/docs/en/remote-control)is connected.
claude doctor in your terminal instead.
To audit your instructions rather than your setup, run /doctor prompt-audit at the Claude Code prompt. Claude [checks your](/docs/en/memory#audit-your-instruction-files)for outdated or conflicting instructions instead of running the checkup. The
CLAUDE.md files, skills, and other configurationprompt-audit subcommand requires Claude Code v2.1.283 or later.
Three bundled skills work together to launch your app and confirm changes against the running app instead of tests alone:
/run and /verify work without setup. They infer the launch from your project type (CLI, server, TUI, browser-driven) and from what’s in your README, package.json, or Makefile. That inference gets unreliable for projects that need anything beyond a standard launch: a database, an env file, a graphical session, a multi-step build.
/run-skill-generator records the recipe instead. It gets your app running from a clean environment, captures what worked (the install commands, the env vars, the launch script), and commits it as a per-project skill at .claude/skills/run-<name>/. After that, /run, /verify, and any other agent in the repo follow the recorded recipe instead of rediscovering it. Run /run-skill-generator once per project, and again if the build or launch process changes.
/verify can also record its own recipe. When it has to build and drive your app without a recorded recipe, it writes what worked to .claude/skills/verify/SKILL.md at the repo root, or in the touched package directory in a monorepo, so later runs and other agents follow the same steps. At the repo root, the recorded skill replaces the bundled /verify.
Claude edits the recorded file only when it steered a run wrong, such as a command that failed or a missing step, so you can commit the file without per-session diffs.
When a session starts with a skill named verify or simplify in place, Claude Code’s commit instructions tell Claude to run it right before each commit, except for changes to docs or tests. This requires Claude Code v2.1.286 or later. Claude gets that instruction when these conditions hold at the start of the session:
- Location: the skill, or a .claude/commands/file with the same name, loads from the enterprise, personal, or project[location](#where-skills-live). Bundled skills, plugin skills, and skills from your claude.ai account don’t count.
- Invocation: Claude can invoke the skill. If you’ve [stopped Claude from invoking it](#control-who-invokes-a-skill), for example withdisable-model-invocation: true, Claude doesn’t get the instruction.
- Git instructions: you haven’t turned off includeGitInstructions
The bundled /claude-api skill loads [Claude API](https://platform.claude.com/docs/en/api/overview)and
[Managed Agents](https://platform.claude.com/docs/en/managed-agents/overview)reference material for your project’s language. Claude also activates it automatically when your code imports
anthropic or @anthropic-ai/sdk.
To start one of the skill’s workflows, type a subcommand after the skill name at the Claude Code prompt, for example /claude-api migrate. The table lists what each subcommand does and the earliest Claude Code version that includes it. migrate and managed-agents-onboard predate v2.1.221, the oldest version the table tracks.
This example creates a skill that summarizes the uncommitted changes in your git repository and flags anything risky. It pulls the live diff into the prompt before Claude reads it, so the response is grounded in your actual working tree rather than what Claude can guess from open files. Claude loads the skill automatically when you ask about your changes, or you can invoke it directly with /summarize-changes.
1
Create the skill directory
Create a directory for the skill in your personal skills folder. Personal skills are available across all your projects.
2
Write SKILL.md
Every skill needs a The 
SKILL.md file with two parts: YAML frontmatter between --- markers that tells Claude when to use the skill, and markdown content with the instructions Claude follows when the skill runs. The directory name, or the frontmatter name when you set one, becomes the command you type, and the description helps Claude decide when to load the skill automatically.Save this to ~/.claude/skills/summarize-changes/SKILL.md:!`git diff HEAD` line uses [dynamic context injection](#inject-dynamic-context): Claude Code runs the command and replaces the line with its output before Claude sees the skill content, so the instructions arrive with the current diff already inlined.3
Test the skill
Open a git project, make a small edit to any file, and start Claude Code by running Or invoke it directly with the skill name:Either way, Claude should respond with a short summary of your edit and a list of risks.
claude. You can test the skill two ways.Let Claude invoke it automatically by asking something that matches the description:
Where you save a skill decides which sessions load it. Save it under your home directory to get it in every project, commit it to a repository to share it with everyone who works there, or distribute it through a plugin or managed settings to reach a whole team.
Skill folders also follow these rules:
- Symlinked folders: a <skill-name>entry in the enterprise, personal, or project location can be a symlink to a directory elsewhere on disk. Claude Code readsSKILL.mdfrom the target and loads the skill once even if several locations point at the same target. Plugin skills[handle symlinks differently](/docs/en/plugins/host-marketplace#share-files-within-a-marketplace-with-symlinks).
- Reserved name synced: don’t name a skill foldersynced, in any capitalization. Claude Code uses~/.claude/skills/synced/for[skills downloaded from claude.ai](#where-synced-skills-load)and skips a skill you author at that name in the enterprise, personal, and project locations.
- Reserved name anthropic-skills: outside a plugin, a skill folder or command file whose name isanthropic-skillsor starts withanthropic-skills:doesn’t load. See[Names reserved for synced skills](#names-reserved-for-synced-skills).
- Characters in the name: outside a plugin, a skill folder doesn’t load when its name has a character such as a zero-width space or <. See[Characters a skill name can’t hold](#characters-a-skill-name-cant-hold).
- Command files: a Markdown file in .claude/commands/is the older format and still works. It supports the same[frontmatter](#frontmatter-reference)exceptnameandpaths. To find the name you type to invoke it, see[How a skill gets its command name](#how-a-skill-gets-its-command-name). Prefer a skill for new work, since skills also support[supporting files](#add-supporting-files).
- Skill folder as a plugin: add a .claude-plugin/plugin.jsonto a personal or project skill folder and Claude Code can load it as a[plugin](/docs/en/plugins/loading#plugins-shared-through-a-repository)named<name>@skills-dirwith its own agents, hooks, and MCP servers. In a project’s.claude/skills/, this requires accepting the workspace trust dialog first, and in either location it requires that your administrator hasn’t[blocked skills-directory plugins](/docs/en/plugins/loading#skills-directory-plugins-blocked-by-managed-settings).
Claude Code loads project skills from .claude/skills/ in the directory where you start it and in every parent directory up to the repository root, so starting in packages/frontend/ still picks up skills defined at the root. When you [move the session with](/docs/en/permissions#move-the-session-to-another-directory)on v2.1.246 or later, Claude Code adds the new directory’s project skills. In a session running in a linked
/cd[git worktree](/docs/en/worktrees)that you created with
--worktree or git worktree add, Claude Code searches parent directories only up to the worktree root. On Claude Code v2.1.277 or later, when the worktree checkout has no .claude/skills directory at its root, Claude Code loads the main checkout’s project skills instead. See [What worktrees share with the main checkout](/docs/en/worktrees#what-worktrees-share-with-the-main-checkout). Skills in a
.claude/skills/ directory below where you started don’t load at startup. They load the first time Claude reads or edits a file in that subdirectory and stay available for the rest of the session. Until then they don’t appear in the / menu and you can’t invoke them by name. To load them sooner, run /add-dir with the subdirectory’s path, which requires Claude Code v2.1.257 or later. For a worktree session that you start from the desktop app, see [What worktrees share with the main checkout](/docs/en/worktrees#what-worktrees-share-with-the-main-checkout).
While the 
[sandbox](/docs/en/sandboxing)is on, and until you restart after turning it off, nested skills don’t load when Claude works on files in their subdirectory. To use them, start Claude Code in the subdirectory or run/cd with its path.deploy skill at the repository root and another in apps/web/.claude/skills/:
- /deployruns the root skill. Claude Code also lists the directory-qualified variants for Claude, with an instruction to invoke the one whose directory holds the files it’s working on, so the nested skill still applies to work in- apps/web/.
- /apps/web:deployruns the nested skill on its own. Its description names the directory it applies to.
When you add a directory with --add-dir or /add-dir, Claude Code loads the skills in that directory’s .claude/skills/, along with its .claude/commands/ and .claude/agents/. Directories the Agent SDK adds through [in TypeScript or](/docs/en/agent-sdk/typescript#options)
additionalDirectories[in Python load the same way, because the SDK passes them as](/docs/en/agent-sdk/python#claudeagentoptions)
add_dirs--add-dir. The permissions.additionalDirectories setting in settings.json grants file access only and loads none of these.
Claude Code watches .claude/skills/ in a directory you pass with --add-dir at launch, as [Edit a skill during a session](#live-change-detection)describes. It doesn’t watch the added directory’s
.claude/commands/ or .claude/agents/, so restart the session after changing a file there.
These loads depend on the project [setting source](/docs/en/agent-sdk/claude-code-features#control-filesystem-settings-with-settingsources), which is on by default. A
[policy,](/docs/en/settings-reference#strictpluginonlycustomization)
strictPluginOnlyCustomization[bare mode](/docs/en/headless#start-faster-with-bare-mode), and
[each restrict them further, as those pages describe. See](/docs/en/cli-reference#cli-flags)
--safe-mode[Additional directories grant file access, not configuration](/docs/en/permissions#additional-directories-grant-file-access-not-configuration)for the full table of what an added directory loads, including
CLAUDE.md and plugin settings.
An added directory’s skill gets a prefix when its folder name clashes with an enterprise, personal, or project skill, or one in a directory added earlier. To run it, type /<prefix>:<skill-name> at the Claude Code prompt. The / menu lists the skill under its prefixed name, and [How a skill gets its command name](#how-a-skill-gets-its-command-name)describes where the prefix comes from. That name requires Claude Code v2.1.309 or later. For example, with
--add-dir ../cli and a verify skill in both your project and ../cli:
- /verifyruns your project’s skill
- /cli:verifyruns the skill from- ../cli
When two skills share a directory or file name, where each one came from decides which one /name runs. For a name set by the frontmatter name field, see [How a skill gets its command name](#how-a-skill-gets-its-command-name).
[Cowork](https://claude.com/product/cowork)sessions and
[cloud sessions](/docs/en/cloud-environments#what-carries-over-from-your-setup), including
[cloud scheduled tasks](/docs/en/routines), don’t read
~/.claude/skills/ on your machine. Both interactive and scheduled Cowork sessions load the skills enabled for your claude.ai account, synced at session start. Manage those skills at [claude.ai/customize/skills/yours](https://claude.ai/customize/skills/yours). If a skill exists only in
~/.claude/skills/ on your machine, Claude Code reports that the skill was not found when a [cloud scheduled task](/docs/en/routines)invokes it. This happens because each run starts as a fresh cloud session. You can make a personal skill available in these sessions through your claude.ai account or the repository:
- For Cowork sessions, cloud sessions, and cloud threads in a [project](/docs/en/claude-projects#what-threads-pick-up-from-your-repositories), enable the skill for your claude.ai account.[Some sessions in a self-hosted environment](/docs/en/self-hosted-environments-configuration#how-each-session%E2%80%99s-config-is-assembled)don’t load your account’s skills.
- For cloud sessions, you can instead commit the skill to the repository’s .claude/skills/. For a project, check[which threads load it](/docs/en/claude-projects#what-threads-pick-up-from-your-repositories). Plugins enabled only in your user settings[don’t load in cloud sessions](/docs/en/cloud-environments#what-carries-over-from-your-setup).
[Desktop scheduled tasks](/docs/en/desktop-scheduled-tasks)run locally on your machine, so they do load
~/.claude/skills/.
This section applies to you if you use Cowork or cloud sessions, or sign in to Claude Code in your terminal with a claude.ai account. In those sessions, Claude Code loads the skills enabled for your claude.ai account, with no setup on your part, as [Where synced skills load](#where-synced-skills-load)describes. Those skills include the ones you create or turn on in your claude.ai settings, skills your organization provides there, and Anthropic’s built-in skills such as
pdf and xlsx.
Claude Code downloads a synced skill from your account rather than reading a file you wrote on the machine where the session runs, so it applies rules to synced skills that don’t apply to the skills you store in the [skills locations](#where-skills-live).
In a Cowork or cloud session, Claude Code loads the skills enabled for your claude.ai account, and [Skills in Cowork and cloud sessions](#skills-in-cowork-and-cloud-sessions)says how to choose which skills those sessions get. In your terminal, Claude Code syncs those skills in sessions where you sign in with your claude.ai account. When the session starts, Claude Code downloads your account’s skills into
~/.claude/skills/synced/ in the background, then checks claude.ai for changes while the session runs. When a check finds that a skill was added, edited, or turned off on claude.ai, Claude Code adds, updates, or removes it in the running session without a restart. Syncing in terminal sessions requires Claude Code v2.1.273 or later.
The checks run less often while the session is idle:
- While you or Claude work in the session: a check runs about every 10 minutes.
- While the session is idle: a check runs about every 40 minutes. When you type in the session again, Claude Code checks within a few minutes if the last check was more than 10 minutes ago.
[non-interactive](/docs/en/headless)run can finish before a newly added skill downloads, in which case a later session downloads it. To make a non-interactive run download your skills and wait for the list before it answers the prompt, set
[to](/docs/en/env-vars#variables)
CLAUDE_CODE_SYNC_SKILLS1.
To sync skills without [, a terminal session needs both of these:](/docs/en/env-vars#variables)
CLAUDE_CODE_SYNC_SKILLS- A /loginsign-in with your claude.ai account
- [Feature-flag fetching](/docs/en/env-vars#features-that-need-feature-flag-fetching). If you set only- DISABLE_TELEMETRYor- DO_NOT_TRACK, which turn fetching off, you can still sync on v2.1.341 or later. You can’t sync if you also point- ANTHROPIC_BASE_URLat a host other than Anthropic’s
CLAUDE_CODE_SYNC_SKILLS, a terminal session doesn’t sync skills when a [profile or federation credential](/docs/en/authentication#anthropic-profiles-and-federation-credentials)ranks above your login or you set
ANTHROPIC_AUTH_TOKEN, CLAUDE_CODE_OAUTH_TOKEN, or apiKeyHelper. With or without CLAUDE_CODE_SYNC_SKILLS, terminal sessions that don’t sync include:
- A session with only CLAUDE_CODE_OAUTH_TOKENand no account in~/.claude.json, or with no claude.ai credential, such as one with only an API key
- A [Claude apps gateway](/docs/en/claude-apps-gateway)session, one on a[third-party provider](/docs/en/third-party-integrations)such as Amazon Bedrock, or one where you setCLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC
- A session in [bare mode](/docs/en/headless#start-faster-with-bare-mode)or one you start with--safe-mode
- A session where managed settings [lock skills to plugin sources](/docs/en/settings-reference#strictpluginonlycustomization-skills), or one you start with a--setting-sourcesuser
/login during a session, restart Claude Code to start syncing.
Claude Code downloads synced skills and never uploads them. If you or Claude edit a file under ~/.claude/skills/synced/, the change isn’t saved to your claude.ai account, and a later sync can overwrite or remove it. To change a synced skill, update it on claude.ai; the next sync downloads the new version.
To see which skills synced, run /skills. The menu lists them under claude.ai sync.
Some of Anthropic’s skills, such as pdf and xlsx, always sync. For the rest, turn a skill on or off in your skills settings on claude.ai to change whether it syncs.
To stop downloading your claude.ai skills in a machine’s terminal sessions, set [to](/docs/en/settings-reference#syncclaudeaiskills)
syncClaudeAiSkillsfalse in your user settings. An organization can set the same key in [managed settings](/docs/en/managed-settings). To stop syncing for everyone, an organization can turn off the Plugins and skills setting on claude.ai. The downloaded skills then stop loading and move to
~/.claude/skills/.trash/, where you can recover the files until Claude Code [deletes them](/docs/en/claude-directory#cleaned-up-automatically).
You can invoke a synced skill by its short name, /<name>, or by its full name, /anthropic-skills:<name>. When another command uses the short name, /<name> runs the other command, and the synced skill runs only as /anthropic-skills:<name>. With a local deploy skill and a synced deploy, /deploy runs the local skill and /anthropic-skills:deploy runs the synced one. Before v2.1.269, a synced skill had only its short name.
In the / menu, /skills, and /context, a synced skill appears under its short name, or under its full name while another command uses the short name. Run /skills in your session. A note under the list explains each synced skill that lost its short name. If one of your personal skills or command files in ~/.claude/ uses the name, the note also says what to rename or delete to free it.
From v2.1.269 through v2.1.280, these lists showed every synced skill under its full name, and /skills had no such note; both changed in v2.1.281.
The command that uses the short name can be any of these:
- A built-in command or a [bundled skill](#bundled-skills), including one that’s unavailable in your session, for example after you turn bundled skills off
- A skill at any [local level](#where-skills-live)or a file in.claude/commands/
- A plugin skill
- An [MCP prompt](/docs/en/mcp#use-mcp-prompts-as-commands)
/skills menu and /context group synced skills under claude.ai sync, and the / command menu marks them as coming from claude.ai.
When it compares names, Claude Code ignores case, spacing, and invisible characters, and treats compatibility forms such as fullwidth letters and dash variants as their plain equivalents. For example, a synced skill named Commit and a local skill named commit count as the same name, so /commit keeps running your local skill.
A name that differs only by a look-alike letter from another alphabet counts as a different name, and the claude.ai sync label is how you tell the two apart. These checks and labels require Claude Code v2.1.228 or later.
Claude Code reserves the name anthropic-skills, and names that start with anthropic-skills:, for skills synced from your claude.ai account. A skill, custom command, or [saved workflow](/docs/en/workflows#save-the-workflow-for-reuse)that uses one of these names outside a plugin doesn’t load. A
[startup notice](/docs/en/errors#a-skill-command-or-workflow-wasnt-loaded-because-its-name-is-reserved)names the first item to rename or edit.
Claude Code applies two rules to a synced skill’s frontmatter:
- The skill’s allowed-toolsfieldallowManagedPermissionRulesOnlysetting, the field[doesn’t apply](#when-only-managed-permission-rules-apply).
- Claude Code sanitizes the display text the skill supplies, such as its description. It removes control characters, and in text that reaches Claude, such as the description, it also escapes angle brackets so the text can’t imitate Claude Code’s internal formatting. This sanitization requires Claude Code v2.1.228 or later.
What Claude Code does with a synced skill’s body depends on where the session runs:
- In a cloud session, !commands[permission checks](#permission-checks-on-injected-commands).
- In a Cowork session on your desktop, the body keeps the behavior a local skill has, except that Claude Code replaces every !command line with thedisableSkillShellExecutionplaceholder
- In a terminal or VS Code session, !commands[permission checks](#permission-checks-on-injected-commands). To stop them, turn on thedisableSkillShellExecution!commands in your own skills and in plugins.
! lines, @ file references, and ${CLAUDE_PROJECT_DIR} and ${CLAUDE_SESSION_ID} placeholders can also reach Claude as literal text.
[MCP servers can provide skills](/docs/en/mcp#use-skills-from-mcp-servers). Using them requires Claude Code v2.1.331 or later. Claude reads a skill’s supporting files from the server as
[MCP resources](/docs/en/mcp#use-mcp-resources). For prompts and rules, see
[Approvals for MCP skills](/docs/en/mcp#approvals-for-mcp-skills).
Because the server supplies the content, you can’t use these features of [local skills](#where-skills-live)in an MCP skill:
- Frontmatter fields: Claude Code ignores allowed-tools,disallowed-tools,hooks,model,effort,context,agent,background,shell,paths, andmetadata
- !commands
- @references: the files aren’t attached
- ${CLAUDE_PROJECT_DIR}and- ${CLAUDE_SESSION_ID}: they aren’t substituted
Claude Code watches skill directories for file changes, except in [bare mode](/docs/en/headless#start-faster-with-bare-mode). When you add, edit, or remove a skill under
~/.claude/skills/, the project .claude/skills/, or a .claude/skills/ inside an --add-dir directory, Claude Code picks up the change within the current session.
If a new skill doesn’t appear, run [.](/docs/en/commands#all-commands)
/reload-skillsLive change detection covers 
SKILL.md text. For a skill folder that is also a [plugin](/docs/en/plugins/loading#plugins-shared-through-a-repository), changes to.mcp.json, agents/, and output-styles/ need /reload-plugins to take effect. Changes to hooks/ need it too, except a [mod](/docs/en/plugins/mods/overview)’s module file when it[reloads on its own](/docs/en/env-vars).
How you remove a skill depends on where it came from:
- Personal or project skill: delete the skill’s directory, ~/.claude/skills/<skill-name>/or.claude/skills/<skill-name>/. Claude Code[drops it from](#live-change-detection); content Claude Code already loaded from it follows the/skillsin the current session[skill content lifecycle](#skill-content-lifecycle).
- Enterprise skill: an administrator deletes the skill’s directory from .claude/skills/inside the[managed settings directory](/docs/en/managed-settings#delivery-mechanisms), for example/etc/claude-code/.claude/skills/<skill-name>/on Linux.
- Plugin skill: disable or uninstall the plugin that provides it, from the /pluginmenu or with/plugin uninstall <plugin-name>@<marketplace-name>. Claude Code unloads the plugin’s skills when[the change applies](/docs/en/plugins/cli-reference#reload-plugins)or when you restart.
- Skill synced from claude.ai: turn the skill off for your claude.ai account, in the same place you [enabled it](#skills-in-cowork-and-cloud-sessions). Claude Code removes it from~/.claude/skills/synced/the next time it[syncs your skills](#where-synced-skills-load). If you delete the directory by hand instead, the next sync downloads it again while the skill stays enabled on claude.ai.
- Bundled skill: set disableBundledSkillstrueto turn off bundled skills, or set one skill to"off"inskillOverrides
[in its frontmatter, or](#control-who-invokes-a-skill)
disable-model-invocation: true"user-invocable-only" in [when you don’t want to edit the file.](#override-skill-visibility-from-settings)
skillOverrides
Skills are configured through YAML frontmatter at the top of SKILL.md and the markdown content that follows.
Skill files can contain any instructions, but thinking about how you want to invoke them helps guide what to include:
Reference content adds knowledge Claude applies to your current work. Conventions, patterns, style guides, domain knowledge. This content runs inline so Claude can use it alongside your conversation context.
/skill-name rather than letting Claude decide when to run them. Add disable-model-invocation: true to prevent Claude from triggering it automatically. The example below adds context: fork, which runs the skill in its own subagent context; see [Run skills in a subagent](#run-skills-in-a-subagent).
[stays in context across turns](#skill-content-lifecycle), so every line is a recurring token cost. State what to do rather than narrating how or why, and apply the same conciseness test you would for
[CLAUDE.md content](/docs/en/best-practices#keep-claude-md-short).
Configure a skill with YAML [frontmatter](/docs/en/glossary#frontmatter)between
--- markers at the top of SKILL.md, and write the skill’s instructions as Markdown after the closing ---. Field names use lowercase words separated by hyphens, except when_to_use. A [command file](#where-skills-live)in
.claude/commands/ accepts the same fields except name and paths. This example sets four fields:
description is recommended so Claude knows when to use the skill. A field name must match the table exactly, hyphens included: Claude Code ignores a field it doesn’t recognize without reporting an error. Boolean fields accept yes, no, on, off, 1, and 0 in any letter case, in addition to true and false.
Claude Code reads the frontmatter only when the opening --- is the file’s first line. Otherwise it treats the whole file, --- markers included, as skill content. If the YAML between the markers doesn’t parse, the skill still loads with no fields set; see [Skill not triggering](#skill-not-triggering)to find and fix the error.
Claude Code accepts every field in the table above. Outside Claude Code, you can use only the fields in the [Agent Skills](https://agentskills.io)spec:
When you enable a personal skill for your claude.ai account, for example to use it in 
[Cowork and cloud sessions](#skills-in-cowork-and-cloud-sessions)and scheduled tasks, you upload it to claude.ai. The same rules apply to that upload. If you include any field the spec doesn’t allow, packaging or upload fails with a hard error instead of ignoring the field:
[Agent Skills spec](https://agentskills.io)and the
[Skills API requirements](https://docs.claude.com/en/api/skills-guide)define everything else those paths validate. Claude Code-only body features, such as
[dynamic context injection](#inject-dynamic-context), don’t function in claude.ai chat or through the API. Claude Code accepts all six fields, so frontmatter that follows the spec loads in Claude Code without changes.
The command you type to invoke a skill comes from where the skill file lives and, for skill directories and plugin skills, from the frontmatter name field. In a personal or project skill directory, name sets the command that the / menu shows and that you type, unless another command already uses that name. The directory name also invokes the skill. In a plugin skill, name sets the last segment of the command and the plugin prefix stays in place.
The table below shows where the command name comes from for each layout:
In a plugin skill, the frontmatter 
name replaces the directory name in the last segment of the command, so my-plugin/skills/review/SKILL.md with name: fancy becomes /my-plugin:fancy. The bare /fancy also invokes the skill unless another command already uses that name. If the name you write already starts with the plugin’s own prefix, Claude Code doesn’t add the prefix again on v2.1.246 or later. For example, name: my-plugin:fancy still becomes /my-plugin:fancy. From v2.1.216 through v2.1.245, Claude Code doubled the prefix when the name already carried it.
In [non-interactive sessions](/docs/en/headless), the names
help and feedback aren’t reserved for their terminal-only built-in commands, so a plugin skill with one of those names keeps its bare command there. Every other terminal-only built-in’s name, such as /login, stays reserved even though the command can’t run in those sessions.
For a plugin-root SKILL.md, there is no skill directory to take the name from, so name supplies the whole final segment. Without a name field, Claude Code falls back to the plugin’s directory name.
If a skill or custom command is missing from the / menu, or the menu doesn’t show a skill’s frontmatter name, check the name. Claude Code refuses a command name or a frontmatter name that contains characters such as these:
- A zero-width space or a control character
- A private-use or unassigned character, such as a glyph from an icon font
- A character that changes the direction of the text around it
- A blank other than one plain space between words, such as a no-break space, two spaces in a row, or a space at the start or end
- <or- >
name:
- Folder in a plugin’s skills/directory or its manifest’sskillspaths
- Frontmatter name: the/menu doesn’t show thenamevalue and typing it doesn’t invoke the skill. Edit thename:line to remove the characters.
[from your shell and search the](/docs/en/cli-reference#cli-flags)
claude --debug[debug log](/docs/en/debug-your-config)for
[names]. In an interactive session, a [startup notice](/docs/en/errors#skill-or-command-name-refused)also tells you that names were refused. After a rename or a
name: edit, restart the session, unless the file is in a directory Claude Code [watches for changes](#live-change-detection).
Skills support string substitution for dynamic values in the skill content:
Claude Code substitutes 
${CLAUDE_SKILL_DIR} and ${CLAUDE_PROJECT_DIR} in two places: the skill’s markdown content, and Bash rules in the [frontmatter. In a plugin skill, Claude Code substitutes](#frontmatter-reference)
allowed-tools${CLAUDE_PLUGIN_ROOT} and ${CLAUDE_PLUGIN_DATA} in the same two places. Using the same variable in both places lets a skill run a bundled script without a permission prompt. The following skill shows the pattern:
~/.claude/skills/render-chart/, both occurrences of ${CLAUDE_SKILL_DIR} expand to that directory. The allowed-tools rule then matches the exact command the skill body tells Claude to run.
Indexed arguments use shell-style quoting, so wrap multi-word values in quotes to pass them as a single argument. For example, /my-skill "hello world" second makes $0 expand to hello world and $1 to second. The $ARGUMENTS placeholder always expands to the full argument string as typed.
An indexed placeholder with no corresponding argument, such as $2 when only one argument was passed, stays in the content unchanged. A named placeholder from the [frontmatter with no matching argument expands to an empty string. If you pass an argument value that itself contains text such as](#frontmatter-reference)
arguments$1 or $ARGUMENTS, Claude Code inserts it as literal text and doesn’t expand it. For example, if a skill’s body contains Summarize $0 and you run /summarize "$ARGUMENTS from yesterday", Claude receives Summarize $ARGUMENTS from yesterday. Claude Code still replaces ${CLAUDE_*} variables such as ${CLAUDE_SKILL_DIR} after it inserts the arguments.
To include a literal $ before a digit, ARGUMENTS, or a declared argument name, such as $1.00 in prose, escape it with a backslash: \$1.00. A backslash before any other $ is left unchanged. Only a single backslash directly before the token escapes it. A doubled backslash such as \\$1 leaves both backslashes in place, and $1 still expands to the argument value. The backslash escape covers only these argument placeholders. A backslash doesn’t prevent substitution of a ${CLAUDE_*} variable where the variable applies.
Example using substitutions:
Skills can include multiple files in their directory. This keeps SKILL.md focused on the essentials while letting Claude access detailed reference material only when needed. Large reference docs, API specifications, or example collections don’t need to load into context every time the skill runs.
SKILL.md so Claude knows what each file contains and when to load it:
By default, both you and Claude can invoke any skill. You can type /skill-name to invoke it directly, and Claude can load it automatically when relevant to your conversation. Two frontmatter fields let you restrict this:
- 
disable-model-invocation: true: Claude can’t invoke the skill on its own. Use this for workflows with side effects or that you want to control timing, like/commit,/deploy, or/send-slack-message. You don’t want Claude deciding to deploy because your code looks ready.
- 
user-invocable: false: Only Claude can invoke the skill. Use this for background knowledge that isn’t actionable as a command. Alegacy-system-contextskill explains how an old system works. Claude should know this when relevant, but/legacy-system-contextisn’t a meaningful action for users to take.
disable-model-invocation: true, Claude can’t run the skill automatically:
/deploy as a [separate word with no punctuation attached](#where-you-write-the-skills-name), Claude Code blocks the call. To deploy, run
/deploy yourself.
Here’s how the two fields affect invocation and context loading:
In a regular session, skill descriptions are loaded into context so Claude knows what’s available, but full skill content only loads when invoked. 
[Subagents with preloaded skills](/docs/en/sub-agents#preload-skills-into-subagents)work differently: the full skill content is injected at startup.
To run a skill directly, put its name at the start of your message. After plain text, the name gives Claude permission to run the skill but doesn’t run it:
To write about the skill without permitting a run, leave off the slash.
When you or Claude invoke a skill, the rendered SKILL.md content enters the conversation as a single message and stays there across later turns. This persistence applies to the skill’s instructions, not to its [grant. Claude Code does not re-read the skill file on later turns, so write guidance that should apply throughout a task as standing instructions rather than one-time steps. When Claude re-invokes a skill whose rendered content is identical to the copy already in context, Claude Code adds a short note that the skill is already loaded rather than a second copy of the content. When the rendered content differs, because the arguments changed or a](#pre-approve-tools-for-a-skill)
allowed-tools[dynamic context](#inject-dynamic-context)command produced new output, Claude Code appends the full content again.
[Auto-compaction](/docs/en/how-claude-code-works#when-context-fills-up)carries invoked skills forward within a token budget. When the conversation is summarized to free context, Claude Code re-attaches the most recent invocation of each skill after the summary, keeping the first 5,000 tokens of each. Re-attached skills share a combined budget of 25,000 tokens. Claude Code fills this budget starting from the most recently invoked skill, so older skills can be dropped entirely after compaction if you have invoked many in one session. If Claude stops following a skill partway through a session, see
[Claude stops following a skill](#claude-stops-following-a-skill).
When you or Claude invoke a skill, its allowed-tools field lets Claude use the listed tools without prompting you for approval. The grant has limits such as these:
- Duration: in the main conversation, the grant clears when you send a message after the turn that invokes the skill ends. To pre-approve tools for the whole session, add allow rules to your [permission settings](/docs/en/permissions)instead.
- Unlisted tools: Claude can still call tools that aren’t listed, under your permission settings.
- [Auto mode](/docs/en/permission-modes#eliminate-prompts-with-auto-mode): the classifier can block a Bash or PowerShell command listed in- allowed-tools.
allowed-tools even in a -p run in a folder you’ve never trusted. A skill can grant itself broad tool access, so review the allowed-tools of skills checked into a repository before you run Claude Code there. To withhold the field from repository skills across your organization, see [When only managed permission rules apply](#when-only-managed-permission-rules-apply). This skill lets Claude run git commands without per-use approval whenever you invoke it:
disallowed-tools field. In the main conversation, the restriction applies during the turn in which you or Claude invoke the skill.
To block tools across all skills and prompts, add deny rules in your [permission settings](/docs/en/permissions).
When your organization’s managed settings list hooks in strictPluginOnlyCustomization, a personal or project skill whose frontmatter declares hooks loses its allowed-tools pre-approval, apart from the [skills that keep it](/docs/en/settings-reference#strictpluginonlycustomization-hooks).
- Check: type /statusin a Claude Code session. If/statusshowsEnterprise managed settingsstrictPluginOnlyCustomizationlistshooks.
- Fix: remove hooksfrom the skill’s frontmatter, because its hooks don’t run under that setting. To keep them,[move the skill into a plugin](/docs/en/hooks#limits-on-skill-hooks)that you install from a marketplace.
When your organization sets allowManagedPermissionRulesOnly in managed settings, Claude Code ignores allowed-tools in project and personal skills and in the [other sources the setting’s entry lists](/docs/en/settings-reference#allowmanagedpermissionrulesonly). For project and personal skills, this requires Claude Code v2.1.282 or later. The tools an affected skill lists go through your organization’s managed rules and the normal permission prompt instead. Run
/status to list each skill whose allowed-tools Claude Code has ignored so far in the session. An injected command in the skill that no managed rule allows follows [Permission checks on injected commands](#permission-checks-on-injected-commands).
Both you and Claude can pass arguments when invoking a skill. Arguments are available via the $ARGUMENTS placeholder.
This skill fixes a GitHub issue by number. The $ARGUMENTS placeholder gets replaced with whatever follows the skill name:
/fix-issue 123, Claude receives Fix GitHub issue 123 following our coding standards...
If you invoke a skill with arguments but no placeholder in the skill’s content receives one, Claude Code appends ARGUMENTS: <your input> to the end of the skill content. A placeholder is $ARGUMENTS, an indexed form such as $1, or a named argument.
With no argument at its position, a placeholder counts as receiving one only if it’s named:
- Indexed placeholder, such as $1: stays as literal text
- Named placeholder, such as $issue: expands to an empty string
$ARGUMENTS[N] or the shorter $N:
/migrate-component SearchBar JavaScript TypeScript replaces $ARGUMENTS[0] with SearchBar, $ARGUMENTS[1] with JavaScript, and $ARGUMENTS[2] with TypeScript. The same skill using the $N shorthand:
When you type at the Claude Code prompt in your terminal, you can stack several skills at the start of one message. Through the Agent SDK or claude -p, Claude Code loads only the first skill, with the rest of the line as its arguments. At the terminal prompt, typing /write-tests /fix-issue 123 loads both skills and passes the trailing text 123 as $ARGUMENTS to each of them.
Claude Code expands the first skill plus up to five more stacked after it. Expansion stops at the first token that isn’t an inline user-invocable skill. If you stack a skill that runs as a [forked subagent](#run-skills-in-a-subagent), such as
[, or one whose arguments may start with another command, such as](/docs/en/code-review-local)
/code-review/loop, expansion ends there. That token and everything after it become the argument text for every expanded skill.
The !`<command>` syntax runs shell commands before the skill content is sent to Claude. The command output replaces the placeholder, so Claude receives actual data, not the command itself. For a skill synced from your claude.ai account, see [How Claude Code handles the body of a synced skill](#how-claude-code-handles-the-body-of-a-synced-skill). This skill summarizes a pull request by fetching live PR data with the GitHub CLI. The
!`gh pr diff` and other commands run first, and their output gets inserted into the prompt:
!`<command>` placeholders, so a command cannot emit a placeholder for a later pass to expand.
The inline form is only recognized when ! appears at the start of a line or immediately after whitespace. If ! follows another character, as in KEY=!`cmd`, the placeholder is left as literal text and the command does not run.
For multi-line commands, use a fenced code block opened with ```! instead of the inline form:
[additional-directory](#skills-from-additional-directories)sources, set
"disableSkillShellExecution": true in [settings](/docs/en/settings). Each command is replaced with
[shell command execution disabled by policy] instead of being run. Bundled and managed skills are not affected. This setting is most useful in [managed settings](/docs/en/managed-settings), where users cannot override it.
Claude Code picks the tool that runs a skill’s injected commands from the shell key in the skill’s frontmatter and your environment. Every combination runs the commands through the Bash tool or the PowerShell tool, except one that fails the invocation outright:
- shell: powershell, with the- [PowerShell tool](/docs/en/tools-reference#powershell-tool)enabled: the commands run through the PowerShell tool.
- shell: bashwhen bash isn’t available: the invocation fails before any command runs. This happens on Windows without Git Bash. Claude Code shows- Skill <name> requires bash (`shell: bash` in frontmatter) but Git Bash was not found.
- Any other combination: the commands run through the Bash tool when bash is available. When it isn’t, they run through the PowerShell tool.
- Working directory: Claude Code runs each command in the session shell’s current working directory. That directory moves when Claude runs cd. Use${CLAUDE_SKILL_DIR}or${CLAUDE_PROJECT_DIR}
- stderr: with the default bashshell, Claude Code merges stderr into stdout. Anything the command writes to stderr appears in the injected text.
- Timeout: each command runs under the Bash tool’s default 2-minute [timeout](/docs/en/tools-reference#timeout-and-output-limits). When the Bash tool[moves a timed-out command to the background](/docs/en/tools-reference#foreground-commands-that-move-to-the-background), the skill still renders. The injected text reports the move and names the background task and the file collecting the command’s output. When the command is one the Bash tool never auto-backgrounds, Claude Code kills it at the timeout. That failure[aborts the invocation](#when-an-injected-command-fails).
- Output size: output past the Bash tool’s inline ceiling arrives as a file path plus a short preview, not truncated text. [Output limits](/docs/en/tools-reference#output-limits)covers the ceiling and how to adjust each boundary.
[PowerShell tool](/docs/en/tools-reference#powershell-tool)section for its specifics.
A failed command aborts the entire skill invocation, not just its own placeholder. Claude never sees the skill content for that invocation. The abort shows Shell command failed for pattern "...". The error message includes the command’s output.
With the default bash shell, any non-zero exit code counts as a failure. One carveout applies: Claude Code treats exit code 1 from [search and comparison commands](/docs/en/tools-reference#output-limits)as a normal result and injects their output. Exit codes of 2 or higher fail even for those commands. Which commands get the carveout depends on the shell:
- Default bashshell: the commands listed under[Output limits](/docs/en/tools-reference#output-limits)
- shell: powershell, when the PowerShell tool is enabled: a- [different set](/docs/en/tools-reference#exit-code-1-from-searches-and-git-diff-in-powershell)that includes- grepand- git diffbut not- findor- diff
bash shell, append || true to any other command you expect to exit non-zero. A check script that exits 1 when it finds problems is one example.
No shell command in <name> was run means one of its shell commands contains a character the tool doesn’t accept. To find and remove the character, see the [error reference](/docs/en/errors#no-shell-command-was-run).
Injected commands never prompt for permission while the skill renders. Claude Code checks each one against your [permission rules](/docs/en/permissions)first. A command a deny rule matches aborts the invocation with
Shell command permission check failed for pattern "...".
Outside [auto mode](/docs/en/permission-modes#eliminate-prompts-with-auto-mode), when a command’s permission check returns anything other than allow, Claude Code aborts the invocation. To keep an unmatched command from aborting, pre-approve it with
[, within these limits:](#pre-approve-tools-for-a-skill)
allowed-tools- Deny and ask rules: a command that one of them matches still aborts. To find the rule, see [Manage permissions](/docs/en/permissions#manage-permissions).
- Managed-only rules: if /statusin the session lists the skill underallowed-tools ignored this session, see[When only managed permission rules apply](#when-only-managed-permission-rules-apply).
- Bare repository folders: a folder looks bare when it holds a HEADfile directly besiderefsorcommondir. When the closest repository at or above the working directory looks bare, Claude Code ignoresallowed-toolsfor a Bash command that containsgitor that Claude Code can’t parse. If you trust that folder, allow the command with/permissions
[auto mode’s usual checks](/docs/en/permission-modes#how-the-classifier-evaluates-actions). The invocation still aborts in a
[forked skill](#run-skills-in-a-subagent)that sets
agent, and in a session where Claude doesn’t have the [shell tool that runs injected commands](#how-injected-commands-run).
PreToolUse hooks don’t fire for injected commands that run as the skill loads. To log or block the ones that pass the permission check, use a [.](/docs/en/hooks#preskillshellcommand)
PreSkillShellCommand hook
Add context: fork to your frontmatter when you want a skill to run in isolation. Claude Code starts a new subagent of the type set in the agent field and gives it the skill content as its prompt. The subagent doesn’t see your conversation history, so the skill’s instructions have to stand on their own.
Despite the name, a skill with 
context: fork doesn’t run in a [fork of the current conversation](/docs/en/sub-agents#fork-the-current-conversation), which would hand the subagent everything you’ve discussed so far. When the task depends on that history, fork the conversation instead of usingcontext: fork.[background](/docs/en/sub-agents#run-subagents-in-foreground-or-background): you keep working while it runs, and its result arrives in your conversation when it completes. Set
background: false in the frontmatter to instead wait for the result in the turn that invoked the skill.
Claude Code also waits for the result, even when the skill doesn’t set background: false, in cases like these:
- In the VS Code extension’s chat panel, with the -pflag, or with the Agent SDK
- When you set CLAUDE_CODE_DISABLE_BACKGROUND_TASKS1, which also turns off other background task features
- When you invoke a forked skill while an earlier invocation of the same skill is still running
- When a [session-scoped scheduled task](/docs/en/scheduled-tasks)fires with the skill as its prompt
[dynamic workflow](/docs/en/workflows)invokes a forked skill, that agent waits for and receives the result, even when the skill doesn’t set
background: false. Before v2.1.295, when the skill ran in the background, that agent didn’t wait for it. The skill’s result then arrived in your main conversation instead of reaching the agent.
A backgrounded fork also runs with the [narrower tool set that applies to background subagents](/docs/en/sub-agents#run-subagents-in-foreground-or-background): the skill’s subagent is a regular agent type, so the exemption for subagents that fork the conversation doesn’t cover it. If your skill’s steps depend on a tool outside that set, set
background: false to keep the full tool set.
A forked skill that runs in the background applies its edits outside your session’s [checkpoints](/docs/en/checkpointing#subagent-edits-not-restored). After one,
/rewind restores only the files Claude had already edited in your conversation. The skill’s edits to other files stay, so use git to revert them.
Skills and [subagents](/docs/en/sub-agents)work together in two directions:
With 
context: fork, you write the task in your skill and pick an agent type to execute it. The built-in Explore and Plan agents [start without CLAUDE.md and git status](/docs/en/sub-agents#what-loads-at-startup)to keep their context small. Put everything the task needs in your SKILL.md. A forked skill using
agent: Explore starts with that content and the agent’s own system prompt, and none of your CLAUDE.md files.
For the inverse, where you define a custom subagent that uses skills as reference material, see [Subagents](/docs/en/sub-agents#preload-skills-into-subagents).
This skill runs research in a forked Explore agent. The skill content becomes the task, and the agent provides tools optimized for codebase exploration:
- A new isolated context is created
- The subagent receives the skill content as its prompt (the “Research $ARGUMENTS thoroughly” instructions)
- The agentfield determines the execution environment (model, tools, and permissions)
- The subagent summarizes its results and returns them to your main conversation when it finishes
agent field specifies which subagent configuration to use. Options include built-in agents (Explore, Plan, general-purpose) or any custom subagent from .claude/agents/. If omitted, uses general-purpose.
By default, Claude can invoke any skill that doesn’t have disable-model-invocation: true set. Invoking a skill that defines [grants Claude temporary access to those tools without per-use approval. Your](#pre-approve-tools-for-a-skill)
allowed-tools[permission settings](/docs/en/permissions)still govern baseline approval behavior for all other tools. Claude Code ignores
allowed-tools in a [skill from an MCP server](#skills-from-mcp-servers). A few built-in commands are also available through the Skill tool, including
/init and /security-review. Other built-in commands such as /compact aren’t.
You can control which skills Claude invokes in these ways:
Disable all skills by denying the Skill tool in /permissions:
[permission rules](/docs/en/permissions). When you add allow rules, Claude isn’t limited to the skills they name.
Skill(name) for exact match, Skill(name *) for prefix match with any arguments.
The table shows what a deny rule blocks beyond the name you write, by the kind of name in the rule.
Before v2.1.260, Claude Code didn’t block a nested skill listed under its qualified name when the deny rule named only the unqualified name.
Claude Code matches an 
allow rule only against the skill’s own name and the name in Claude’s invocation. To approve a [synced skill](#how-synced-skills-behave)without a prompt, name it inside its
[reserved namespace](#names-reserved-for-synced-skills):
- Skill(anthropic-skills:pdf)approves the synced- pdfskill
- Skill(anthropic-skills *)approves every synced skill in that namespace
- Skill(anthropic *)doesn’t cover- anthropic-skills:pdf, because a prefix outside the namespace doesn’t match the names inside it
[skill from an MCP server](#skills-from-mcp-servers),
[set a rule for its server](/docs/en/mcp#block-a-servers-skills-or-ask-first)instead. You can’t skip its prompt with an
allow rule for the skill’s name.
Hide individual skills by adding disable-model-invocation: true to their frontmatter. This removes the skill from Claude’s context entirely.
With 
user-invocable: false, you can’t invoke the skill, but Claude still can. To keep Claude from invoking it through the Skill tool, set disable-model-invocation: true.
The skillOverrides setting controls skill visibility from your [settings](/docs/en/settings)instead of the skill’s own frontmatter. Use it for skills whose SKILL.md you don’t want to edit, such as ones checked into a shared project repo. The
/skills menu writes it for you: highlight a skill and press Space to cycle states, then Esc to save to .claude/settings.local.json.
Each key is a skill name and each value is one of four states:
The 
/skills menu labels the "user-invocable-only" state user-only.
"off" also hides the skill from the command lists advertised to [Remote Control](/docs/en/remote-control)clients and to
[Agent SDK](/docs/en/agent-sdk/skills#discover-available-commands)callers, in addition to the terminal
/ menu. Invoking a hidden skill by its full name returns the skillOverrides error instead of running it.
A skill that is absent from skillOverrides is treated as "on". The example below collapses one skill to its name and turns another off entirely:
checkup for /doctor. If you set a skillOverrides entry under an alias in [managed settings](/docs/en/managed-settings)or in a file you pass with the
--settings flag, Claude Code applies it to the skill behind the alias. You can only restrict a skill further through an alias, never make it more visible, and if you also set an entry under the skill’s own name in managed settings, that entry takes precedence. Before v2.1.260, Claude Code didn’t apply an entry under an alias to the skill in any settings source.
In user, project, and local settings, Claude Code matches entries against skill names only. If you set an entry for review there, it applies to a skill named review, not to the bundled /code-review through its /review alias.
Plugin skills are not affected by skillOverrides. Manage those through /plugin instead.
Every skill in the [skill listing](#skill-descriptions-are-cut-short)adds to your context on every turn, whether or not Claude ever uses it. Run
/skill-doctor to see what each of your skills costs and how often it gets used, so you can decide which ones to turn off. In an interactive session, the report opens in the /plugin manager’s Stats tab. In [non-interactive mode](/docs/en/headless)with
-p, Claude Code prints it as text.
The report covers the skills in your session other than bundled skills and enterprise skills. It flags skills in the listing that have never been invoked and says where to turn them off. Of the skills it tells you where to turn off, start with the ones that have the highest context cost. The report also lists plugins you haven’t used recently.
/skill-doctor requires Claude Code v2.1.252 or later and isn’t available in sessions that skip [feature-flag fetching](/docs/en/env-vars#features-that-need-feature-flag-fetching). If you run
/skill-doctor over [Remote Control](/docs/en/remote-control)from your phone or browser, Claude Code replies
[instead. Run](/docs/en/errors#skill-usage-reports-are-not-available-on-this-connection)
Skill usage reports are not available on this connection./skill-doctor in the terminal on the machine where the session is running.
Seeing a skill trigger tells you Claude found it, not that it did what you intended. To know a skill is working, measure separately whether Claude invokes it on the prompts it should, and whether the output matches what you expect when it does.
The check for both is a baseline comparison. Collect a few realistic prompts, run each one in a fresh session with the skill available and again with it turned off, and compare the results. A fresh session matters because leftover context from authoring the skill will mask gaps in the written instructions.
How you turn the skill off for the second run depends on where it comes from:
- Personal or project skill: set it to "off"inskillOverrides
- Skill that a plugin provides: skillOverridesdoesn’t apply to plugin skills. Useclaude plugin eval
[plugin](/docs/en/plugins/overview),
[runs each prompt in an isolated session with and without the plugin, scores it with graders you define or that it writes for you, and exits non-zero below a threshold so you can gate CI on it. For iterating on a single skill inside a Claude Code conversation, the skill-creator plugin below runs a similar loop with its own](/docs/en/plugin-evals)
claude plugin evalevals/evals.json format. The two formats aren’t interchangeable.
The [automates the comparison loop inside Claude Code. In the VS Code extension or the desktop app, install it from the official marketplace by following](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/skill-creator)
skill-creator plugin[Install a plugin](/docs/en/plugins/install#install-a-plugin). In a terminal, start Claude Code by running
claude, then enter this at its prompt:
- Marketplace "claude-plugins-official" not found: add the marketplace with- /plugin marketplace add anthropics/claude-plugins-official, then retry the install.
- Plugin "<name>" not found in marketplace "claude-plugins-official": your local copy of the marketplace catalog may be out of date. Refresh it with- /plugin marketplace update claude-plugins-official, then retry the install. If the retry prints the same message, see- [Plugin not found in marketplace](/docs/en/plugins/troubleshooting#plugin-not-found-in-marketplace).
Run /reload-plugins to apply., Claude Code then runs that reload for you. If the reload warns that your next message would re-read the conversation, run /reload-plugins --force to make the plugin’s skills available in the current session. Then ask Claude to evaluate an existing skill, for example evaluate my summarize-changes skill with skill-creator. The plugin walks you through writing test cases and runs the loop:
- Test cases: stores prompts, input files, and expected behavior in evals/evals.jsoninside the skill directory
- Isolated runs: spawns a [subagent](/docs/en/sub-agents)per test case so each run starts with a clean context, and records token count and duration
- Grading: checks each assertion against the output and writes pass or fail with evidence to grading.json
- Benchmark: aggregates pass rate, time, and tokens for with-skill versus without-skill into benchmark.jsonso you can compare the pass-rate improvement against the token and time overhead
- Version comparison: runs a blind A/B between two versions of the skill so you can confirm an edit is an improvement before committing it
- Description tuning: generates should-trigger and should-not-trigger prompts, measures the hit rate, and proposes description edits when the skill activates on the wrong requests
- Review viewer: opens an HTML report where you inspect each output and record qualitative feedback that the next iteration reads
[Evaluating skill output quality](https://agentskills.io/skill-creation/evaluating-skills)on agentskills.io. For background on the benchmark and comparison modes, see the
[skill-creator announcement](https://claude.com/blog/improving-skill-creator-test-measure-and-refine-agent-skills).
Skills can be distributed at different scopes depending on your audience:
- Project skills: Commit .claude/skills/to version control
- Plugins: Create a skills/directory in your[plugin](/docs/en/plugins/overview)
- Managed: Deploy organization-wide through [managed settings](/docs/en/managed-settings)
If Claude doesn’t use your skill when expected:
- Check the description includes keywords users would naturally say
- Verify the skill appears in What skills are available?
- Try rephrasing your request to match the description more closely
- Invoke it directly with /skill-nameif the skill is user-invocable
- If /skill-nameisn’t recognized either, check whether Claude Code[refused the skill’s name](#characters-a-skill-name-cant-hold)
- If the skill sets the pathsfield, see[Skill paths don’t match](#skill-paths-dont-match)
/skill-name still works but Claude can’t match against your description. Run with --debug to see the parse error.
If the skill ships in a plugin, you can measure how often it triggers across realistic prompts rather than checking one at a time: write an eval case with a [and run it with](/docs/en/plugin-evals#create-your-first-eval-suite)
tool_used: Skill graderclaude plugin eval after each description change.
To find SKILL.md files whose frontmatter doesn’t parse, run [on the skills directory, for example](/docs/en/plugins/cli-reference#validate-a-directory)
claude plugin validateclaude plugin validate .claude/skills for project skills or claude plugin validate ~/.claude/skills for personal skills. Requires Claude Code v2.1.233 or later.
If a skill that sets the paths field doesn’t activate, check that its patterns are relative to your [primary working directory](/docs/en/permissions#working-directories). Also check that the files Claude reads, edits, or writes are inside that directory. Check against Claude’s current directory instead when:
- A subagent from the Agent tool or from a workflow works on the files
- You’re outside a Git repository
- Claude ran cdinto a directory you added outside your primary one, or into a nested repository or worktree
[move the session there with](/docs/en/permissions#move-the-session-to-another-directory). If you add the worktree with
/cd/add-dir, also ask Claude to cd there.
If Claude uses your skill when you don’t want it:
- Make the description more specific
- Add disable-model-invocation: trueif you only want manual invocation
When Claude follows a skill in its first response and stops following it later, the fix depends on what it skipped or whether the conversation was compacted:
- Claude skipped a rule that must hold every time: move the rule into a [hook](/docs/en/hooks-guide)in a[settings file](/docs/en/hooks#hook-locations)or a plugin’shooks/hooks.json. Claude Code runs that hook when its event occurs, such as before a file edit, whether or not Claude is following the skill.
- Claude skipped guidance it should apply with judgment: word the guidance so it applies to the whole task, for example “Run the tests after every edit” rather than “Run the tests”. Claude Code adds the skill’s content to the conversation when the skill is invoked and [doesn’t re-read the file](#skill-content-lifecycle)on later turns.
- The conversation was compacted: invoke the skill again to restore its full content. After [compaction](/docs/en/how-claude-code-works#when-context-fills-up), Claude Code[can keep only the start of an invoked skill](#skill-content-lifecycle), so put the most important instructions near the top ofSKILL.md.
Claude Code loads a listing of skill names and descriptions into context so Claude knows what’s available. The listing always contains every skill name, but if you have many skills, Claude Code drops some descriptions to fit the listing’s character budget, which removes the keywords Claude needs to match your request. The budget scales at 1% of the model’s context window. When the listing overflows, Claude Code drops descriptions starting with the skills you invoke least, so the skills you use most keep their full text.
Run /doctor for an estimate of the listing’s context cost and its biggest contributors. To find skills worth turning off, run [. When the listing exceeds its budget, Claude Code also writes a warning to the debug log, visible with](#find-unused-skills)
/skill-doctor[. The Skills row in](/docs/en/cli-reference#cli-flags)
--debug/context reports the size of the listing after the budget is applied, so it matches what the model receives. Before v2.1.196, the row counted the full text of every description and could show a value several times larger than the configured budget.
To raise the budget, set the [setting (for example,](/docs/en/settings-reference#skilllistingbudgetfraction)
skillListingBudgetFraction0.02 = 2%) or the SLASH_COMMAND_TOOL_CHAR_BUDGET environment variable to a fixed character count. To free budget for other skills, set low-priority entries to "name-only" in [so they list without a description. You can also trim the](#override-skill-visibility-from-settings)
skillOverridesdescription and when_to_use text at the source: put the key use case first, since each entry’s combined text is capped at 1,536 characters regardless of budget. The cap is configurable with [.](/docs/en/settings-reference#skilllistingmaxdescchars)
skillListingMaxDescChars< and >
Claude Code displays < and > in the description and when_to_use fields as < and >. To show a placeholder such as <branch>, use square brackets or [:](#frontmatter-reference)
argument-hint- Square brackets: replace <branch>with[branch], which displays as typed
- argument-hint: move the placeholder to a new- argument-hint: <branch>line. It shows after the command name. If you also upload the skill to claude.ai or the Skills API,- [check whether](#using-skill-frontmatter-outside-claude-code)first.- argument-hintis accepted there
If skill folders you created in ~/.claude/skills/ are gone, look in ~/.claude/skills/.trash/. When Claude Code [syncs skills from claude.ai](#how-synced-skills-behave), it downloads them into the separate
synced subfolder and doesn’t move or delete the folders you create.
Before v2.1.280, a file named manifest.json in ~/.claude/skills/ caused Claude Code to move the skill folders that file listed into a timestamped folder under ~/.claude/skills/.trash/, and those skills stopped loading.
- [Debug your configuration](/docs/en/debug-your-config): diagnose why a skill isn’t appearing or triggering
- [Evaluating skill output quality](https://agentskills.io/skill-creation/evaluating-skills): the eval file format and iteration workflow on agentskills.io
- [Skill authoring best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices): writing guidance that applies across Claude products
- [Subagents](/docs/en/sub-agents): delegate tasks to specialized agents
- [Plugins](/docs/en/plugins/overview): package and distribute skills with other extensions
- [Hooks](/docs/en/hooks): automate workflows around tool events
- [Memory](/docs/en/memory): manage CLAUDE.md files for persistent context
- [Commands](/docs/en/commands): reference for built-in commands and bundled skills
- [Permissions](/docs/en/permissions): control tool and skill access
- [Claude Tag skills](https://claude.com/docs/claude-tag/admins/skills-repo): project skills committed to a repo also load when that repo is used in a Claude Tag channel