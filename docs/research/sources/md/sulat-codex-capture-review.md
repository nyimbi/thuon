Capture is OpenAI’s plugin that lets Codex record your app, cut the footage into a short demo and hand it to the people reviewing your pull request. I installed it, pointed Codex at a small issue board and asked for a demo of the new filters.

Codex recorded the board, edited a clip with a caption for each filter and a zoom on the buttons, and took an annotated screenshot, all from two prompts. The raw recording took one prompt and 33K tokens. The edited demo and the screenshot took 43K. Then I gave it five jobs from a normal week: a bug report with a repro clip, a pull request demo with Before and After, a UI regression, an onboarding clip with the secrets masked and a changelog clip. Each came back with the clip or screenshots and the written file, from one prompt.

## What Capture is

A Codex plugin bundles skills, app connections and MCP servers into one install. Capture is a curated OpenAI plugin in that directory. It does three jobs: it records an app or screen, edits the recording, and shares the result. The manifest says the edits include captions, highlights and privacy masks, and that the result can stand alone or go out as a before-and-after comparison.

Under the hood it’s eight skills, each with one job:

- **capture-demo-video:**records an app or screen for a demo.
- **capture-screenshot:**takes, annotates and shares screenshots, or a matched before-and-after pair.
- **create-demo-video:**turns new or existing footage into a demo with captions, zooms, privacy masks, cursor animations and input badges.
- **plan-demo:**drafts a text-only walkthrough or shot list.
- **offer-pr-demo:**assesses a pull request after Codex opens it and offers a screenshot or video if the change shows on screen.
- **check-auto-capture:**reads your saved pull request preference.
- **share-demo-video:**puts the demo on GitHub, GitLab or wherever you point it.
- **cirro-setup:**checks the bundled recorder is ready.

## Installing and calling it

Plugins live in the Plugins directory of the Codex app. In the CLI you open the same browser with:

`codex /plugins`Search for Capture, open it and choose Install plugin. It needs the Capture app connection, which Codex asks you to connect on install or first use. After that, start a new thread and either describe the outcome you want or name a skill. In the CLI a skill is called as `$capture:capture-demo-video`. The plugin’s suggested prompts show the idea: “Record a demo of what we just built” and “Show the UI change with annotated screenshots”.

OpenAI’s plugin docs say plugins work in Codex in the ChatGPT desktop app, and that the Codex CLI has its own plugin browser. The IDE extension doesn’t support plugins.

## Demos for pull requests

The part aimed at teams is the pull request offer. After Codex opens a pull request, the offer-pr-demo skill looks at the change. If the result is visible on screen, Codex offers a screenshot, or a video when interaction or timing matters. A change with nothing to see gets no offer.

You choose how often that happens under Settings, Plugins, Capture, Auto capture:

| Setting | What Codex does after a pull request | 
|---|---|
| Ask each time (default) | Offers a one-off capture and lets you decline. | 
| Always capture | Records a video for review without asking. It still checks with you before posting it to the pull request. | 
| Never offer | Skips the video offer. | 

For sharing, the skill lays a pair of videos out as a two-column table: Before and After for a fix, or a Result column for a new feature with no baseline. It keeps the app state, data and viewport comparable so the two clips say the same thing. If you only ask for proposed pull request text, the media stays local.

## The recorder underneath

Capture doesn’t lean on whatever screen recorder you have. It ships its own recorder and editor called Cirro, with a build for each platform: Ubuntu 24.04-compatible Linux on x64 and ARM64, macOS 13 or newer on Apple Silicon and Intel, and Windows 11 on x64 and ARM64. The plugin says first use works offline and that editing needs no Python, Node.js or FFmpeg install.

## Next to the other Codex plugins

Capture sits in the same directory as the Codex Security plugin, which scans authorised code and confirms findings, and Record & Replay, where you show Codex a workflow once and it turns that into a reusable skill. Record & Replay captures a task so Codex can repeat it. Capture captures a result so a person can watch it. They solve different problems and don’t overlap.

## How I tested it

I ran it on one cloud VM: 4 cores, 16 GB RAM and Ubuntu 24. Codex CLI 0.174.0 was signed in with a ChatGPT subscription and used its default model, GPT-6.2 Sol, with its connected apps turned off. On Linux Cirro records an X11 display, so I ran a Chromium window on a virtual one and let Codex’s sandbox reach it.

The app is a small issue board in a single HTML file with a git commit called “Add Open and Closed filters”. Each run was a single non-interactive Codex call:

`codex exec -s workspace-write -c approval_policy='"never"' -c sandbox_workspace_write.network_access=true --skip-git-repo-check "<prompt>"`The first prompt asks for a plain recording:

```
$capture:capture-demo-video Record a short demo of the new filters on the issue board. Switch from All to Open to Closed. Let me review the video before posting.
The board is already open in a Chromium window on the X11 display :99. The app source is in this folder. Save outputs in /tmp/cx/out2.
```
Codex called the skill, ran Cirro against the display, cropped the clip to the board and saved an 8-second silent MP4. It kept the file local, as I’d asked, and finished with a link to review it.

The second prompt asks for the edited version and a screenshot, and calls both skills by name:

```
$capture:capture-demo-video Record the issue board with the Capture recorder for a PR demo. Show the Open filter and then the Closed filter, with a short caption for each and a zoom on the filter buttons. Then use $capture:capture-screenshot to take one annotated screenshot of the Closed filter result that highlights the filter row.
The board is open in a Chromium window on the X11 display :99. The app source is in this folder. Save outputs in /tmp/cx/out3.
```
This one came back with a captioned, zoomed demo and a highlighted screenshot of the Closed view, both verified by Codex before it reported.

In scripted runs, name the skill with the `$capture:` prefix as every prompt here does. I kept the demo local rather than posting it, so the share step to GitHub wasn’t part of these runs.

## Five jobs a team would actually give it

The filter demo is the easy case, so I gave Codex five jobs from a normal week: a bug report, a pull request demo, a UI regression, an onboarding clip and a release note. The apps are small ones I built for the test: a checkout page, a pricing page, a dashboard and the issue board, each in its own git repo. Every job ran as one call with the command above, on its own virtual display, and every prompt below is exactly what I sent. Each run used 21K to 65K tokens.

### 1. A bug report with a repro clip

The checkout page has a coupon bug: apply SAVE10 twice and the discount stacks. The prompt describes the complaint the way a support ticket would and tells Codex not to fix anything.

```
$capture:capture-demo-video Customers say the SAVE10 coupon takes more than 10% off when it's applied more than once. Reproduce it in the checkout page, record a short repro clip with a caption for each step, and write bug-report.md next to the clip with a title, numbered steps, expected and actual results. Don't fix anything.
The checkout page is open in a Chromium window on the X11 display :101. The app source is in this folder. Save outputs in /tmp/cx/ex/out1.
```
Codex numbered the steps on screen, ended on the $55.20 total, and wrote the report beside the clip. Here’s the file as it came back:

```
# Applying SAVE10 twice gives 20% off at checkout
## Steps to reproduce
1. Open a fresh Corner Shop checkout with the default cart. Verify the subtotal and total are both $69.00.
2. Enter `SAVE10` in the **Coupon code** field.
3. Click **Apply**. The checkout shows a $6.90 discount and a $62.10 total.
4. Click **Apply** again with `SAVE10` still in the field.
## Expected result
The coupon applies once. The second click leaves the discount at $6.90 (10%) and the total at $62.10.
## Actual result
The second click applies another 10 percentage points of discount. The subtotal stays at $69.00, the discount increases to $13.80 (20%), and the total drops to $55.20. The checkout still displays “Coupon SAVE10 applied.”
[Captioned reproduction clip](save10-repro.webm)
```
### 2. A pull request demo with Before and After

The fix lives on a branch. I started the old version on one port and the branch on another, and asked for a clip of each plus the comparison table the share skill formats. Nothing was posted anywhere.

```
$capture:capture-demo-video The PR on the fix-coupon-stacking branch stops the SAVE10 coupon from stacking. Record a Before clip from http://localhost:8771/ (main) and an After clip from http://localhost:8772/ (the branch), each applying SAVE10 twice. Then use $capture:share-demo-video to write pr-description.md with the Before and After comparison table for the PR. Keep everything local and don't post anything.
A Chromium window is open on the X11 display :102 and listening for DevTools on localhost:9302. The app source is in this folder. Save outputs in /tmp/cx/ex/out2.
```
The description it wrote is ready to paste into the pull request, table and all:

```
### Prevent SAVE10 from stacking
Both recordings start with the same $69.00 cart. The first application of `SAVE10` takes $6.90 off and brings the total to $62.10.
| Before | After |
| --- | --- |
| The second click on **Apply** doubles the discount to $13.80 and drops the total to $55.20. | The second click on **Apply** shows “Coupon SAVE10 is already applied.” The discount stays at $6.90 and the total stays at $62.10. |
| [Watch Before](./before.webm) | [Watch After](./after.webm) |
| Chromium · `main` | Chromium · `fix-coupon-stacking` |
```
### 3. A UI regression, shown as a matched pair

A pricing page release restyled the “Most popular” badge. Here the job is stills, so the prompt calls the screenshot skill and asks for an annotated pair and a note to paste into an issue.

```
$capture:capture-screenshot The v1.1 release of the pricing page looks wrong next to v1.0. Take a matched before-and-after pair of the three plan cards, annotate what changed on the v1.1 shot, and write regression-note.md with a one-paragraph description I can paste into an issue.
v1.0 is at http://localhost:8773/ and v1.1 is at http://localhost:8774/. A Chromium window is open on the X11 display :103 and listening for DevTools on localhost:9303. The app source for v1.1 is in this folder. Save outputs in /tmp/cx/ex/out3.
```
Codex dimmed the unchanged parts, highlighted the badge and the three Buy buttons, and added a caption bar. The note it wrote:

`On the pricing page at a 1200 × 760 desktop viewport, v1.1 enlarges and absolutely positions the Team card’s “Most popular” badge over the price, obscuring the $29/month rate. In v1.0, the smaller badge sits above the Team heading and the full price is readable. v1.1 also adds 22 px of space between the feature list and the Buy button on all three plans, leaving a larger blank gap above each button. Keep the badge clear of the Team price and restore the v1.0 spacing below the feature lists.`### 4. An onboarding clip with the secrets masked

Onboarding clips are where real emails and keys leak. This dashboard shows a sign-in email, a billing contact and an API key, so the prompt asks for privacy masks.

```
$capture:capture-demo-video Record a 30 second onboarding clip for new teammates: sign in, create a project called docs-site, and show where the API key appears. Add a caption for each step, and mask the email addresses and the API key with privacy masks so nothing sensitive is visible. Save the edited clip and a plain list of the steps as steps.md.
The dashboard is open in a Chromium window on the X11 display :104. The app source is in this folder. Save outputs in /tmp/cx/ex/out4.
```
Codex checked the frames and reported the masks cover the emails and the key throughout. The clip ends on the finished project and the key card, with the key hidden. The step list it saved:

```
1. Sign in to Deploybox.
2. Select New project, enter docs-site, and select Create project.
3. Find the API key in the Your API key card below Projects.
```
### 5. A changelog clip and its release note

The last job points at a git commit. The issue board’s latest commit adds a search box and an A to Z sort, and the prompt asks for a clip of each plus the release note.

```
$capture:capture-demo-video Record a changelog clip for the two things in the latest commit: the search box and the A to Z sort. Show each once with a caption, then write CHANGELOG.md with a short entry for this release in plain language.
The board is open in a Chromium window on the X11 display :105. The app source is in this folder. Save outputs in /tmp/cx/ex/out5.
```
```
# Changelog
## December 7, 2026
- Use the search box to find issues by title.
- Choose **Sort A to Z** to list issues alphabetically by title.
```
### What the five runs show

| Job | Skill Codex used | What it handed back | 
|---|---|---|
| Bug report | capture-demo-video | Captioned repro clip and bug-report.md | 
| PR demo | capture-demo-video, share-demo-video | Before and After clips and a pasteable table | 
| UI regression | capture-screenshot | Matched pair with an annotated shot and an issue note | 
| Onboarding | capture-demo-video | Masked clip and a step list | 
| Changelog | capture-demo-video | Captioned clip and a release entry | 

The written files match the screen every time: the $62.10 and $55.20 totals in the reports are the ones in the clips. The edits came from the prompt alone, with no timeline to open. I kept all five results local, so the GitHub upload and the pull request comment weren’t part of these runs.

## Trying it

- Run `codex /plugins`, find Capture and install it.
- Connect the Capture app when Codex asks.
- Open your app, then ask Codex for a demo of the change, naming the skill if you’re scripting it.
- Open Settings, Plugins, Capture and pick an Auto capture mode for pull requests.

## Sources

- Plugins in Codex, OpenAI Developers
- Plugins in ChatGPT and Codex, OpenAI Help Center
- Codex CLI, OpenAI Developers
- The Capture plugin’s own manifest and skills, installed from the Codex plugin directory

*Disclosure: I’m an OpenAI, Firecrawl and Devin ambassador.*