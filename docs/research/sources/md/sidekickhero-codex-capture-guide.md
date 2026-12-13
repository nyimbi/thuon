Guides

Hugo

·

Codex Capture records PR demos for reviewers. Turn its screenshots and video into a help-center guide, and see how Sidekick’s masking compares.


In short:Codex Capture, a plugin OpenAI announced on 7 December, records your running app and attaches a screenshot or short video to the pull request so reviewers can see the change. Sidekick Hero complements it: it gives those videos and screenshots a home where your users will see them, as step-by-step guides in the help center, answers from the in-app agent, and in-app messages that reach users at the right moment. Both tools can hide sensitive data, in different ways: Codex masks parts of the video when it edits the capture, while Sidekick masks every text run, field and image as it records, the same way every time, with no AI model involved.

## What did OpenAI launch?

On 7 December, OpenAI Developers announced Capture, an optional Codex plugin. You mention `@Capture` in a Codex conversation and describe what to show. Codex opens the running app and records a screenshot, a before-and-after pair, or a short video, and the result attaches to a GitHub pull request or GitLab merge request (OpenAI help center).

Under the hood, a bundled recorder and editor called Cirro adds captions, zooms and privacy masks to the footage. In the CLI you call the demo skill as `$capture:capture-demo-video`, and it runs on macOS, Windows 11 and Linux (Sulat).

## What is Capture good at?

It’s genuinely useful, and it’s aimed at the right moment. A reviewer can see a UI change without checking out the branch. A bug repro becomes a ten-second clip instead of five paragraphs. A before-and-after pair settles “did the spacing actually change?” in one look. Codex can even offer a capture on its own after it opens a PR with a visible change. For code review, that’s a real improvement.

## Where does a PR video stop being useful?

At the merge. A PR video has one audience, a reviewer, and is usually watched once. After that it sits in a closed pull request.

Your customers need something different from the same moment: a step-by-step guide they can find in the help center, an answer inside the product when they ask “how do I…?”, and steps that stay current as the UI changes.

## Where does Sidekick Hero fit next to Capture?

Sidekick Hero doesn’t replace Capture. It complements it. Capture makes the video. Sidekick gives it a home where your users will actually see it:

- **In the help center,**at the top of a step-by-step guide.
- **In the in-app agent,**so when a user asks “how do I…?”, the answer comes with the steps and the clip.
- **In in-app messages,**shown to the right users at the right moment, so a new feature or a fixed flow reaches people while they’re using that part of the product.

## What can you do with Capture and Sidekick Hero together?

Sulat’s hands-on review walks through five jobs Capture does well. Here’s what each one looks like when Sidekick Hero picks up the output.

### 1. A bug fix becomes a working answer

Capture records the repro and the fix for the PR. Sidekick takes the “after” recording and updates the guide for that feature, so the in-app agent answers with the flow that works now. Users who hit the bug can get an in-app message the next time they open that screen.


“@Capture record the coupon checkout before and after the fix. Then use Sidekick Hero to update the ‘Apply a coupon’ guide with the fixed flow.”

### 2. A PR demo becomes an updated guide

A before-and-after demo tells reviewers what changed. The same change matters to customers. Sidekick updates the guide that shows those screens and puts the new video on top.


“@Capture record a before-and-after demo of the new invoice filters for the PR. Then use Sidekick Hero to update the ‘Filter invoices’ guide with the new flow and video.”

### 3. Matched screenshots keep guides current

Old-and-new screenshot pairs show exactly which screens moved. Re-record the guides that show those screens with `/sidekickhero:redo-flow`, so customers never follow a step that no longer exists.


“@Capture take matched screenshots of the pricing page on main and on this branch. Then use Sidekick Hero to re-record any guide that shows the pricing page.”

### 4. A team walkthrough becomes a getting-started guide

Capture can record an onboarding walkthrough for teammates with emails and keys masked. Sidekick turns the same flow into a getting-started guide for customers, masked as it records, and can show it as an in-app message on a user’s first visit.


“@Capture record the workspace setup flow. Then use Sidekick Hero to record it as a getting-started guide and show it as an in-app message to new users.”

### 5. A changelog clip becomes an announcement in the product

A short clip per new feature is a changelog entry for your team. With Sidekick, it becomes an in-app message for the users who’ll use that feature, plus a help article the agent can point to later.


“@Capture record a short clip of the new CSV export. Then use Sidekick Hero to publish a guide for it and an in-app message announcing it to admins.”

## How does Sidekick Hero turn Capture output into a guide?

With a new tool, `import_screenshots`. Here’s the run we did on our demo app.

**1. Point it at the Capture output folder and do a dry run.** It lists the steps it would create, the caption for each, and whether the folder looks like a Capture run, with the evidence it based that on. Capture’s output format isn’t documented, so detection is evidence-based and shown to you rather than assumed.

**2. Check the captions.** Each annotated screenshot becomes one step. Captions come from what Codex left beside the screenshots (a `steps.md`, the PR description), a manifest, or the image’s own metadata. Where none of those exist, the agent writes the caption from the screenshot itself. It doesn’t make up instructions.

**3. Save the flow.** If the folder holds a demo video, it can sit at the top of the guide.

**4. Publish.** The guide goes to your help center. An MP4 or WebM referenced in the guide’s Markdown becomes a playable video, both in the help center and in the in-app agent widget, so the agent can answer “how do I…?” with the steps and the clip.

## How is Sidekick’s masking different from Capture’s?

Both tools can hide sensitive data. Capture’s masks are applied when Codex edits the capture: it can mask sensitive parts of a video and crop screenshots, and OpenAI recommends reviewing the full capture for credentials or personal data before sharing it. Sidekick doesn’t re-mask screenshots you import. They keep whatever masks Capture applied.

When Sidekick records a flow, it masks sensitive data automatically. While recording, it measures every text run, field and image in the live page and replaces them with neutral placeholder bars. You pick one of three focus levels:

- *Original:*nothing replaced.
- *Highlight*(the default): text and field values replaced.
- *Focus:*text and pictures replaced. The layout and the step’s target stay.

Although the masking tries to remove all sensitive data we suggest to use demo accounts and review all content before publishig it.

So if you want Sidekick’s masking on every step of a customer guide, ask it to re-record the same steps with `/sidekickhero:redo-flow`. You get one masking level across the whole guide, and the same result every time you update it.

## How do I try it?

- **Add Sidekick to Codex.**Add this to- `~/.codex/config.toml`:
- **Restart Codex.**Save the file, then restart Codex. It only loads MCP servers when it starts, so the Sidekick tools won’t appear until you do.
- Run Codex with Capture on a feature and note the output folder. 
- In Codex, ask: “Import the screenshots in [folder] as a flow, dry run first.” 
- Review, save, publish. Then run - `/sidekickhero:redo-flow`for the masked version.

**Capture and Sidekick Hero in one shot.** Once Sidekick is added to Codex, a single prompt records a masked demo for your reviewer and hands it to Sidekick as a draft flow for your customers: *“Use @Capture to record a demo of the new export flow for the PR. Mask customer names, emails, phone numbers, photos and any other personal data. Then upload the finished video to a new unpublished flow in Sidekick Hero, in My workspace, and send me the flow link.”* One prompt, two outputs: a masked video for the PR, and an unpublished flow in Sidekick Hero that you review and then publish to your help center.

Full docs: [CONFIRM docs URL].

## What’s next?

This is direction, not a shipped feature. When a PR ships with a Capture demo, we want Sidekick to flag the help-center guides that change affects (`audit_docs`), so the docs move when the UI does.

## FAQ

**Does Sidekick Hero mask Capture screenshots?** No. Imported screenshots arrive as Capture drew them, with whatever masks Codex applied. For Sidekick’s masking, re-record the flow with `/sidekickhero:redo-flow`.

**Does it need Codex?** No. `import_screenshots` works on a folder of screenshots. Capture output is one source it recognises, and it tells you the evidence when it does. Sidekick can also record flows itself.

**What formats does it take?** Screenshots for steps, plus MP4 or WebM demo videos, which play in the help center and the in-app agent.

## Sources

*P.S. A politician used to say: “I’m never wrong and I rarely have doubts.” I’m the opposite. I’m often wrong, and I always have doubts. If you think I got this one wrong or something might be missing, tell me.*

TRY IT ON YOUR OWN APP