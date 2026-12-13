# OpenAI's Capture Plugin Turns Codex Sessions Into Pull Request Videos

OpenAI's new Capture plugin lets Codex record, edit, and annotate demo videos of your app from a single chat prompt.

## Takeaways

- OpenAI released Capture, a Codex plugin that records and edits demo videos of your app.
- You trigger it by mentioning @Capture in a Codex chat and describing the demo in plain English.
- Codex drives the interactions, handles framing and timing, then returns a shareable video or annotated screenshots.
- Tight integration with the Code Review plugin lets you record demos directly from a GitHub pull request.
- Skills include Demo Video, Screenshot, and Auto Capture, currently shipping at version 0.2.1.
- Still early, OpenAI warns to scrub captures for private data before posting to reviewers.

OpenAI has released the Capture plugin for Codex. It operates an app, records the screen, and edits the footage into a short demo based on a written prompt.

Developers can use Capture to document changes that a diff cannot show clearly, including interaction flows, animations, empty states, and bug reproductions. Codex can use the context from an active coding session or pull request to identify the relevant screens and actions.

## From prompt to pull request

Capture runs through the Codex plugin system, with no separate recorder configuration required. A typical workflow has five steps:

- Add Capture from the Plugins panel.
- Mention `@Capture`in a Codex conversation.
- Describe the flow, states, and output you want recorded.
- Review the generated video or screenshots and request edits.
- Attach the approved artifact to a pull request or other project documentation.

The code review docs provide this example:

```
@Capture Record a short demo of the new filters on the issue board.
Switch from Open to Closed. Let me review the video before posting.
```
When a GitHub pull request's Summary view displays **Record a demo**, selecting it installs Capture and opens a new chat for the recording. Codex can attach the resulting clip to the pull request after review.

## Three ways to capture

The plugin listing identifies three skills, each suited to a different type of engineering evidence:

| Skill | Output | Useful for | 
|---|---|---|
| Demo Video | A recorded walkthrough with agent-controlled interactions | Feature flows, animations, and bug reproductions | 
| Screenshot | An annotated still image | UI diffs, documentation, and isolated states | 
| Auto Capture | Footage collected during a longer agent run | Workflows where Codex determines when visual evidence is useful | 

The listing names OpenAI as the developer, categorizes Capture under Productivity, and advertises Read/Write capabilities. It lists version 0.2.1, which suggests that behavior and integration details may continue to change.

## Codex drives the demo

CLI wrappers around `screencapture` and `ffmpeg`, along with community tools such as the Memoriant skill, can invoke operating-system recording commands. Capture adds agent-controlled interaction: Codex plans the sequence, operates the interface, frames the result, and adjusts the timing.

The plugin listing leaves its internal implementation unspecified. OpenAI's related Record and Replay docs show how Codex handles reusable interface workflows on macOS. That system uses Screen Recording and Accessibility APIs to capture actions and window content, then stores the workflow as JSON with semantic instructions such as clicking a named button. During replay, Codex resolves those instructions against the current interface instead of relying only on fixed screen coordinates.

Semantic actions can survive modest layout changes that would break coordinate-based automation. Capture brings that agent-driven approach to the production of videos and screenshots, with Codex responsible for performing the workflow being documented.

## The cases worth recording

UI behavior that depends on timing, navigation, or state changes benefits most from visual evidence. Strong candidates include:

- New onboarding and checkout flows
- Animations, transitions, and responsive layouts
- Loading, empty, error, and permission states
- Bug reproductions and regression fixes
- Multi-step interactions that are difficult to infer from code

Static screenshots remain more efficient for copy changes, spacing adjustments, and isolated component states. Capture's screenshot skill can annotate those changes without producing a full video.

## Review the recorder's view

Screen recordings can expose credentials, tokens, customer records, notifications, browser tabs, and other material visible during capture. OpenAI recommends using realistic, non-sensitive test data and checking every generated artifact before sharing it.

- Use test accounts and sanitized datasets.
- Close unrelated windows and disable notifications.
- Keep secrets, tokens, and customer information off-screen.
- Inspect the full video, including transitions and idle frames.
- Verify annotations and confirm the destination before attaching files.

The plugin's Read/Write designation also warrants a permissions check before use. Teams should confirm what Capture can access, where it can save output, and whether generated media follows repository and data-handling policies. Version 0.2.1 also makes a trial run prudent for timing, cursor movement, and applications with unusual interface toolkits.

## Capture's place in Codex

Capture adds visual review artifacts to Codex's existing coding, code review, security, and workflow-automation features. The result can shorten the path from implementing a UI change to giving reviewers evidence that the change works.

Teams with access can evaluate the plugin on a small pull request by checking three outcomes: whether Codex records the correct flow, whether the output contains only safe information, and whether the clip requires less editing than a manual recording.

## Sign up to read this story

Sign in or create a free account to keep reading.