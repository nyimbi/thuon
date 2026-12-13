# Capture plugin clone (fcakyon/claude-codex-settings, Apache-2.0) — all files


## .claude-plugin/plugin.json

{
  "name": "capture",
  "version": "1.0.0",
  "description": "Record, edit, and share demos and annotated screenshots.",
  "license": "Apache-2.0",
  "homepage": "https://claudesettings.com/plugins/capture/",
  "repository": "https://github.com/fcakyon/claude-codex-settings"
}


## .codex-plugin/plugin.json

{
  "name": "capture",
  "version": "1.0.0",
  "description": "Record, edit, and share demos and annotated screenshots.",
  "license": "Apache-2.0",
  "homepage": "https://claudesettings.com/plugins/capture/",
  "repository": "https://github.com/fcakyon/claude-codex-settings"
}


## skills/capture-demo-video/SKILL.md

---
name: capture-demo-video
description: This skill should be used when the user asks to "record a demo", "capture a walkthrough video", or "record a visual bug reproduction" in a running product.
---

# Capture Demo Video

Record the actual product flow. Identify what the reviewer needs to see with [Plan a Demo](../plan-demo/SKILL.md), then prepare the recorder with [Cirro Setup](../cirro-setup/SKILL.md).

For a single-skill ZIP install, get the companion instructions and lock from [Cirro Setup](https://github.com/fcakyon/claude-codex-settings/tree/main/plugins/capture/skills/cirro-setup).

- For browser work, prefer the available browser recorder. Record real pointer and click events with timestamps when the recorder supports them. Keep the viewport and scale steady. Save the original recording and its event journal together.
- For a native app, run `cirro record --list --json`, then `cirro record --window ID --duration-ms 12000 --output recording.webm`. Use `--screen ID` for a requested full-screen capture. Linux native recording needs X11. On macOS, use `record --list --request-permission` in the recording host if permission is required.
- Test a few seconds first. Check that the requested app fills the frame and the pointer looks normal at the recorded scale. Record with the original pointer if it looks right. For Cirro's animated arrow, record cursor-free footage and use a synchronized input journal. On the native recorder, choose `--cursor hidden`.
- Move to each target before clicking, then pause on the result. Use fixture data in the actual app and scope recording to the relevant window or tab. Check the full take for missing states, unexpected overlays, awkward pointer behavior, and sensitive material before sharing.

Run `cirro inspect recording.webm --json` and pass the recording and usable input journal to [Create Demo Video](../create-demo-video/SKILL.md).


## skills/capture-screenshot/SKILL.md

---
name: capture-screenshot
description: This skill should be used when the user asks to "capture a screenshot", "annotate a screenshot", or "show a before-and-after screenshot" of a UI change.
---

# Capture Screenshot

Open the actual screen that shows the state in question. Use the browser's screenshot tool for a browser tab. For a native window, follow [Cirro Setup](../cirro-setup/SKILL.md), run `cirro record --list --json`, then run `cirro screenshot --window ID --output screenshot.png`.

For a single-skill ZIP install, get the companion instructions and lock from [Cirro Setup](https://github.com/fcakyon/claude-codex-settings/tree/main/plugins/capture/skills/cirro-setup).

For a comparison, match the initial state, input, viewport, and theme across both revisions. Show the frames at the same scale. Inspect them for legibility and sensitive information. For highlights, captions, or redactions, use [Cirro Setup](../cirro-setup/SKILL.md) even if a browser took the screenshot. Read the [annotation format](references/annotations.md) and run `annotate screenshot.png annotations.json --output annotated.png` with the cached Cirro executable.

Keep the source capture and return the reviewed result through [Share Demo Video](../share-demo-video/SKILL.md) when sharing is requested.


## skills/capture-screenshot/references/annotations.md

# Screenshot annotations

Cirro accepts a JSON object. Omit fields you do not need.

```json
{
  "caption": "The Open filter now hides closed issues",
  "highlights": [{"x": 24, "y": 40, "width": 160, "height": 48}],
  "redactions": [{"x": 240, "y": 20, "width": 120, "height": 30}],
  "accent": "#4a8fff"
}
```

Use whole pixels measured from the top-left of the input PNG. Rectangles must fit inside its bounds. A highlight dims the area outside the selected rectangles. Redactions cover pixels with black. Captions add a footer beneath the image.


## skills/check-auto-capture/SKILL.md

---
name: check-auto-capture
description: This skill should be used when the user asks to "check auto capture", "change my PR demo preference", or "stop offering PR demos".
---

# Check Auto Capture

Read the single-word setting `auto-capture` in the `ccs-capture` directory under `${XDG_CONFIG_HOME:-$HOME/.config}` on Linux, `~/Library/Application Support` on macOS, or `$env:APPDATA` on Windows.

| Value | Behavior after opening a PR with a visible change |
| --- | --- |
| `ask` | Offer a demo when one would help review. |
| `always` | Prepare a local demo and show it to the user. |
| `never` | Skip automatic offers. |

Use `ask` if the file is absent. For any other value, report that the setting is invalid and use `ask`. Write a new value only when the user explicitly chooses a persistent preference. A one-time acceptance or decline leaves the setting alone. The value is local to this account on this machine. A direct request to record or attach something still applies.


## skills/cirro-setup/SKILL.md

---
name: cirro-setup
description: This skill should be used when the user asks to "set up Cirro", "install the capture recorder", or "check whether Cirro runs", and before a Capture workflow needs the executable.
---

# Set up Cirro once

On the host that will run Cirro, read [the release lock](cirro-release.lock). Its first line is the OpenAI release ID. The remaining lines pin the SHA-256 for each archive.

| Host | Archive |
| --- | --- |
| macOS 13 or newer | `cirro-macos-x64.zip` or `cirro-macos-arm64.zip` |
| Ubuntu 24.04-compatible Linux | `cirro-linux-x64.zip` or `cirro-linux-arm64.zip` |
| Windows 11 | `cirro-windows-x64.zip` or `cirro-windows-arm64.zip` |

Use `uname -sm` on Linux or macOS. On macOS, `sysctl -in hw.optional.arm64` returning `1` identifies Apple silicon even when the shell runs under Rosetta. On Windows, use `[System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture` in PowerShell. Select x64 for Intel or AMD x86-64 and ARM64 for AArch64.

1. Look for the executable in a per-user cache under `ccs-capture/<release-id>/<archive-name-without-.zip>/`. Use `${XDG_CACHE_HOME:-$HOME/.cache}` on Linux, `~/Library/Caches` on macOS, or `$env:LOCALAPPDATA` on Windows. Reuse it when present.
2. Download only the matching archive from `https://persistent.oaistatic.com/cirro/<release-id>/<archive>` into a temporary directory. Use `curl -fSLo` on macOS or Linux, or `Invoke-WebRequest -UseBasicParsing -OutFile` on Windows. An already downloaded copy can be used offline.
3. Check the archive against the lock with `sha256sum <archive>` on Linux, `shasum -a 256 <archive>` on macOS, or `Get-FileHash -Algorithm SHA256 <archive>` on Windows. Extract with `unzip` or `Expand-Archive` only after the hashes match. Move the entire extracted platform directory into the versioned cache so Cirro can find its libraries. Reuse a copy if another run has already populated the cache.
4. Run the cached `cirro` or `cirro.exe` by absolute path. Use `doctor --json` to check the installation and then continue the requested workflow. Internet access is only needed to obtain the archive.

For source, use `cirro-source.tar.gz` from the same OpenAI release URL and check its checksum in the lock. It contains Cirro and its media library sources.


## skills/cirro-setup/cirro-release.lock

0.4.0-751e388d8b24
814e3e6575b8dd4a6db03047393946c7963209a5764554322134f4cc8700ec19  cirro-linux-x64.zip
965d863d2cd37f02b811cfbca9ca6e1c1f19c67d28d6171f9d8aa887587c8446  cirro-linux-arm64.zip
c4ca0c7dd2c4c86f796e22d3f83f47c45ff3bb49f67e8c64f3c18cd446baece5  cirro-macos-x64.zip
54aad985661da1fee7447b3a7d628769f1e1d59703dc96686f41fa4587b478e9  cirro-macos-arm64.zip
8c389d99fce87e0d9e21d8dba95a7007a52d775380f05b0153d9969e46b8313e  cirro-windows-x64.zip
865c1631ce60148758ae68b96bc47c5433fb7cc27676de079203933879f6d9d6  cirro-windows-arm64.zip
4051409c0b466b15bab8125e3fec1bfe95f60959f2f77775131ac664348ea21a  cirro-source.tar.gz


## skills/create-demo-video/SKILL.md

---
name: create-demo-video
description: This skill should be used when the user asks to "edit a screen recording", "create a demo video", or "add captions or zooms to a recording".
---

# Create Demo Video

Use the footage from [Capture Demo Video](../capture-demo-video/SKILL.md), or inspect the user's existing recording. Set up [Cirro](../cirro-setup/SKILL.md) and run `cirro schema` for the current screenplay contract. Use `cirro inspect <recording> --json` to get the dimensions and duration.

For a single-skill ZIP install, get the companion instructions and lock from [Cirro Setup](https://github.com/fcakyon/claude-codex-settings/tree/main/plugins/capture/skills/cirro-setup).

- Reference the source path relative to the screenplay. Choose clips in source milliseconds. Time captions, camera moves, masks, and the cover frame against the edited sequence.
- Use short captions when they add information. Keep each action in view through its result. Remove dead time between actions and keep meaningful transitions at a readable speed.
- Add `recording.events` only from real inputs aligned to the first frame, with coordinates in recorded pixels. For pointer animation use cursor-free footage. Check a visible input near the start and another later to confirm the alignment. Leave pointer animation out if timing is uncertain or the source already shows its own pointer.
- Use `validate screenplay.json`, render with `render screenplay.json --output demo.webm`, and inspect the result. Sample important moments with `frame screenplay.json --at-ms 2000 --output preview.png`, then watch the final cut to verify timing, pointer shape, labels, and masks.

Pass the reviewed video to [Share Demo Video](../share-demo-video/SKILL.md).


## skills/offer-pr-demo/SKILL.md

---
name: offer-pr-demo
description: This skill should be used when the user asks to "offer a PR demo" or GitHub Dev reaches its post-create demo handoff for a visible change.
---

# Offer a PR Demo

If you installed just this skill ZIP, use the companion workflows in the [Capture plugin](https://github.com/fcakyon/claude-codex-settings/tree/main/plugins/capture).

After a pull request is published, check if a reviewer can see the changed behavior and if the current description already has sufficient visual evidence. Prefer a screenshot for a fixed state and a video for interaction or timing. Skip offers for changes with no observable UI change or when a suitable demo is already attached.

Read [Check Auto Capture](../check-auto-capture/SKILL.md). With `ask`, offer one specific view or interaction to record. With `always`, capture it locally. With `never`, finish without an offer. Use [Capture Screenshot](../capture-screenshot/SKILL.md) or [Capture Demo Video](../capture-demo-video/SKILL.md). Use [Share Demo Video](../share-demo-video/SKILL.md) after the user approves the attachment or has already requested it.


## skills/plan-demo/SKILL.md

---
name: plan-demo
description: This skill should be used when the user asks to "plan a demo", "outline a product walkthrough", or "write a shot list" for a visible change.
---

# Plan a Demo

Find the live change, the reviewer who needs to see it, and the smallest interaction that proves it. Confirm the relevant route, initial state, and test data. Use one still for a fixed state, a matched pair for a comparison, or a short video when actions or timing matter.

Write a short sequence with the starting view, each visible action, the expected result, and where to pause. Keep the control and its result on screen. Describe the evidence as a recording plan until it has actually been captured.


## skills/share-demo-video/SKILL.md

---
name: share-demo-video
description: This skill should be used when the user asks to "attach a demo video", "share a screenshot", or "publish a reviewed recording" to a pull request or issue.
---

# Share Demo Video

Confirm the intended destination and review the final media at its actual size. Use local file links when the user asks for a draft.

If the user asks to attach media to GitHub, use the GitHub Dev creation or update workflow when available. To append to an existing destination, use `gh pr edit <url> --attach <file>` or `gh issue edit <url> --attach <file>` with GitHub CLI 2.99.0 or later. For a specific position, read the latest body and use `--body-file` with the matching local media path. Put the video on a line of its own so GitHub can play it inline. Read back the body and open the uploaded asset. Keep the local file if the attachment cannot be uploaded.

For another destination, use its available sharing workflow only when the user requests that destination. Report the local file or the published link and what was verified.

