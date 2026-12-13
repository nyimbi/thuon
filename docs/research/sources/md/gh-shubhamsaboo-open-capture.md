# open-capture (MIT, zero-dependency Node implementation)


## README.md

<div align="center">

<img src="./assets/logo.png" alt="" width="96" height="96" />

# Open Capture

**Turn UI changes into review-ready PR demos.**

</div>

Let your coding agent record what you built, edit it into a crisp demo video or Before/After comparison, and get it ready for your pull request — so reviewers see the change without pulling your branch.

`open-capture` is an open-source plugin for **Antigravity, Claude Code, Codex, and Cursor** (plus any MCP-capable coding agent). It records your desktop or browser, zooms into key interactions, speeds past waits, redacts sensitive data, and hands you a local draft to review before anything is posted to a PR.

## See It in Action

Recorded live on **ExcaliFlow** for [PR #1441 (`feat(excaliflow): optional arrow labels`)](https://github.com/Shubhamsaboo/awesome-llm-apps/pull/1441) and posted as a [live PR demo comment](https://github.com/Shubhamsaboo/awesome-llm-apps/pull/1441#issuecomment-7521812718):

[![Watch ExcaliFlow PR #1441 demo video rendered by open-capture](./assets/demo-preview.png)](./assets/demo.mp4)

▶ **[Watch full demo video (`assets/demo.mp4`)](./assets/demo.mp4)**

### Before (`main`) vs. After ([PR #1441](https://github.com/Shubhamsaboo/awesome-llm-apps/pull/1441#issuecomment-7521812718))

![ExcaliFlow Before and After comparison stitched by open-capture](./assets/before-after.png)

## Highlights

- **Zero npm dependencies**: Pure Node.js (`>= 22`) ESM + system `ffmpeg`/`ffprobe`, with built-in PNG codec, vector font renderer, and 2D RGBA compositor.
- **Declarative Screenplay v1**: Reproducible JSON edits with smooth zoom, synthetic cursor & click ripples, keyboard badges, `>>` speedups, captions, highlights, and cover frames.
- **Two-pass privacy redaction**: Opaque `#111318` masks applied before resampling and again after overlays — zero pixel bleed across zooms.
- **Multi-format export**: Render VP9 `.webm`, H.264 `.mp4`, or `.gif`, plus stitch Before/After PNGs or videos side by side.

## Prerequisites

- **Node.js** `>= 22`
- **FFmpeg** and **ffprobe** on `PATH` (`brew install ffmpeg` on macOS, `sudo apt install ffmpeg` on Linux)
- **Screen Recording permission** on macOS (for desktop/window capture)

```bash
node src/cli/index.mjs doctor --json
```

## Quick Start

```bash
cd /path/to/open-capture && npm link
```

### Antigravity

```bash
mkdir -p ~/.gemini/config/plugins
ln -s /path/to/open-capture ~/.gemini/config/plugins/open-capture
```

### Claude Code

```bash
claude mcp add open-capture -- open-capture mcp
# or load as a plugin (includes skills/):
claude --plugin-dir /path/to/open-capture
```

### Codex

```bash
codex mcp add open-capture -- open-capture mcp
```

### Cursor or Any MCP Client

```json
{
  "mcpServers": {
    "open-capture": {
      "command": "open-capture",
      "args": ["mcp"]
    }
  }
}
```

## Bundled Skills

| Skill | Purpose |
| :--- | :--- |
| [`capture-plan`](./skills/capture-plan/SKILL.md) | Drafts a 3-step shot list and checks for sensitive data. |
| [`capture-video`](./skills/capture-video/SKILL.md) | Native OS capture or Playwright CDP browser recording. |
| [`capture-edit`](./skills/capture-edit/SKILL.md) | `screenplay.json` authoring (zoom, speedups, captions, redactions) and frame review. |
| [`capture-screenshot`](./skills/capture-screenshot/SKILL.md) | Capture, annotate, redact, and stitch Before/After screenshots. |
| [`capture-share`](./skills/capture-share/SKILL.md) | Format and upload user-approved media to GitHub PRs and GitLab MRs. |
| [`capture-pr-offer`](./skills/capture-pr-offer/SKILL.md) | Local PR visual-change heuristics and `ask` / `always` / `never` preferences. |


## package.json

{
  "name": "open-capture",
  "version": "0.1.0",
  "description": "Zero-dependency open-source screen capture, declarative screenplay renderer, screenshot annotator, MCP server, and universal coding-agent plugin.",
  "license": "MIT",
  "author": "Shubham Saboo",
  "repository": {
    "type": "git",
    "url": "https://github.com/Shubhamsaboo/awesome-llm-apps.git",
    "directory": "plugins/open-capture"
  },
  "homepage": "https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/plugins/open-capture#readme",
  "bugs": {
    "url": "https://github.com/Shubhamsaboo/awesome-llm-apps/issues"
  },
  "type": "module",
  "exports": {
    ".": "./src/cli/index.mjs",
    "./cdp-recorder": "./src/helpers/cdp-recorder.mjs"
  },
  "bin": {
    "open-capture": "./src/cli/index.mjs"
  },
  "files": [
    "src/",
    "skills/",
    "assets/",
    "plugin.json",
    "mcp_config.json",
    ".mcp.json",
    ".claude-plugin/",
    ".cursor-plugin/",
    ".codex-plugin/",
    "README.md",
    "LICENSE"
  ],
  "scripts": {
    "test": "node --test tests/*.test.mjs"
  },
  "engines": {
    "node": ">=22.0.0"
  },
  "keywords": [
    "capture",
    "screen-recording",
    "screenplay",
    "demo-video",
    "ffmpeg",
    "mcp",
    "agent-skills",
    "claude-code",
    "codex",
    "cursor",
    "antigravity"
  ]
}


## skills/capture-video/SKILL.md

---
name: capture-video
description: >-
  Records raw demo footage from a desktop display/window or an automated
  Chromium browser session, capturing synchronized pointer and keyboard timing
  for screenplay editing. Use this skill when recording a feature walkthrough,
  bug reproduction, or interactive UI flow with open-capture.
---

# Record Raw Demo Footage

Choose between **browser Chrome DevTools Protocol (CDP) capture** (best for web apps — hidden OS cursor and
synchronized pointer/shortcut timing) and **native OS capture** (best for
desktop apps, simulators, terminals, or macOS system audio).

## 1. Check Toolchain Readiness

Run `capture_doctor` (or `open-capture doctor --json`) first:

- `capture_doctor` (`open-capture doctor`) reports `ready: true` when `ffmpeg`, `ffprobe`, `libvpx-vp9`, and `libopus` are available (Node.js `>= 22` is required by the package).
- `doctor` also reports optional `libx264` (used for `.mp4` encoding and for the intermediate `.mp4` written before 2-pass `.gif` palette conversion), `aac` (required for `.mp4` with audio), and OS native capture helpers.

## 2. Choose the Capture Path

### Path A: Automated Browser Capture (Playwright + CDP)

Preferred for local web servers and web apps because it runs without OS Screen
Recording prompts and captures exact pointer and keyboard coordinates:

1. Import `startCapture` from `<OPEN_CAPTURE_DIR>/src/helpers/cdp-recorder.mjs`
   (where `<OPEN_CAPTURE_DIR>` is the cloned or installed `open-capture`
   repository path) via `pathToFileURL` for zero-setup cross-repo imports, or
   use bare `import { startCapture } from "open-capture/cdp-recorder"` after
   running `npm link open-capture` in the target project. Write frames into a
   unique temporary directory:
   ```js
   import fs from "node:fs/promises";
   import os from "node:os";
   import path from "node:path";
   import { pathToFileURL } from "node:url";

   const { startCapture } = await import(
     pathToFileURL("<OPEN_CAPTURE_DIR>/src/helpers/cdp-recorder.mjs")
   );
   // Or, after `npm link open-capture` in the target project:
   // import { startCapture } from "open-capture/cdp-recorder";

   const captureDir = await fs.mkdtemp(path.join(os.tmpdir(), "open-capture-cdp-"));
   const session = await startCapture(page, captureDir, {
     protectAllTyping: false, // optional: set true to force {"mode":"protected"} on every input
   });

   // Drive interactions with trusted Playwright input (page.click, locator.click,
   // page.mouse, page.keyboard).
   const { manifestPath } = await session.stop("feature-demo", "passed");
   ```
   - **Defaults & optional parameters**: `startCapture` defaults to `hideCursor: true`, `captureKeyboard: true`, `maxWidth: 3200`, `maxHeight: 2000`, `everyNthFrame: 1`, and auto-detected `platform` (`"macos" | "windows" | "linux"`). `session.stop(task?, outcome?)` accepts optional `task` and `outcome` metadata strings stored in `manifest.json`.
   - **Trusted events only**: `cdp-recorder` ignores synthetic DOM events where `event.isTrusted !== true`. Always trigger actions via Playwright's `page.click()`, `locator.click()`, `page.mouse`, and `page.keyboard` APIs rather than `page.evaluate(() => el.click())`.
2. Encode the PNG frame sequence and `manifest.json` into a VP9 WebM video plus
   an adjacent `<output-stem>.json` metadata file (whose `.recording` object
   seeds `screenplay.json`) using `capture_encode_cdp`
   (`{ manifest_path, output, fps: 30 }`) or CLI
   `open-capture encode-capture <manifest.json> --fps 30 -o recording.webm --json`.

### Path B: Native OS Display or Window Capture

Use for native desktop apps, iOS/Android simulators, IDEs, or macOS audio-bearing demos:

1. Enumerate displays and windows with `capture_list_sources` (or
   `open-capture record --list --json`).
2. **OS-Specific Prerequisites & Caveats**:
   - **macOS**:
     - Requires Screen Recording permission and `/usr/bin/swiftc` (Xcode Command Line Tools) for window enumeration. If `status` is `"permission_required"` or `permission_granted` is `false`, call `capture_list_sources` with `request_permission: true` (or `open-capture record --list --request-permission`) once, then ask the user to enable **Screen & System Audio Recording** in **System Settings -> Privacy & Security** and restart the host app if prompted.
     - `--window` video capture crops the display (`avfoundation`) at the window's initial bounds — keep overlapping windows and notifications clear, and do not move or resize the window mid-take.
     - `--system-audio` (`system_audio: true`) requires a virtual audio loopback device (BlackHole, Loopback, or Soundflower); if none is installed, `open-capture` records video with `0` audio streams and emits a warning.
   - **Linux**: X11-only (`$DISPLAY` required; Wayland is not supported by `x11grab`). Uses `xrandr` and `xwininfo` to crop display or window regions; `--system-audio` is unsupported.
   - **Windows**: Uses FFmpeg `gdigrab` for desktop or window capture (`id` or window `title`); `--system-audio` is unsupported.
   - If running inside a sandboxed shell that blocks desktop capture, explain why unsandboxed execution is required and wait for user approval before retrying.
3. **Run a 1–2 Second Smoke Test First**:
   Record a short test clip (`duration_ms: 1500`) and inspect it with
   `capture_inspect_video` (or `open-capture inspect`) to confirm non-zero
   duration, expected dimensions, and non-blank frames before the full take.
4. **Record the Full Take (MCP vs. CLI Concurrency)**:
   - **MCP `capture_record`** (`{ output, screen | window, duration_ms, fps: 30, cursor: "visible" | "hidden", system_audio? }`) **requires** `duration_ms` (`100..300000`) and blocks until recording finishes. Use it when recording self-running animations or user-driven motion.
   - **Driving UI actions during native capture**: Because MCP tool calls block until completion, start the CLI in the background (`open-capture record --window <id> --fps 30 --duration-ms <ms> --cursor visible -o recording.webm --json`, or `node <OPEN_CAPTURE_DIR>/src/cli/index.mjs record ...`), execute the UI steps while it records, and wait for the background CLI process to exit. Interactive CLI users can omit `--duration-ms` (`>= 100` when set) and stop recording with `Ctrl+C` (`SIGINT`).
   - Each recording writes an adjacent `<output-stem>.json` metadata file (whose `.recording` object seeds `screenplay.json`).
   - Set `cursor: "hidden"` only when supplying pointer coordinates in `recording.events` for the synthetic cursor; otherwise keep `cursor: "visible"`.
   - Pass `system_audio: true` / `--system-audio` on macOS only when sound is part of the demo (audio edits require contiguous clips at `speed: 1`).

## 3. Align Event Coordinates & Timestamps

Every event in `recording.events` must use **full recording pixels** and integer
**`source_ms` anchored to frame 0** of the encoded video. Read
[action-timing.md](./references/action-timing.md) for clock anchoring, Retina/DPR
coordinate scaling, and privacy-safe input rules.

## 4. Hand Off to Editing

Verify the raw video with `capture_inspect_video`, then switch to
[`capture-edit`](../capture-edit/SKILL.md) to author `screenplay.json`, apply
zoom, captions, and two-pass redactions, and visually review preview frames. Keep
temporary raw unredacted frame directories (`open-capture-cdp-*`) intact while
iterating, and delete them once the user approves the final rendered output.


## skills/capture-edit/references/screenplay-contract.md

# Screenplay v1 Contract Reference

`open-capture` uses a declarative JSON format (**Screenplay v1**, JSON Schema
Draft 2020-12) to describe reproducible, non-destructive video edits. Unknown
keys are rejected at every level (`additionalProperties: false`).

Run `open-capture schema --json` (or MCP tool `capture_schema`) at any time to
fetch the live schema enforced by `src/schema/screenplay.mjs` and
`src/schema/timeline.mjs`.

## Top-Level Structure

| Field | Required | Type | Description |
| :--- | :---: | :--- | :--- |
| `version` | Yes | integer (`1`) | Contract version (must be `1`). |
| `recording` | Yes | `Recording` | Source video path, optional platform, optional dimensions assertion, and recorded interaction events. |
| `edit` | Yes | `Edit` | Clips, cover timestamp, optional crop, camera keyframes, captions, highlights, redactions, optional audio, and visual style. |
| `render` | Yes | `Render` | Output `width`, optional `height`, `fps`, and optional `format` (`"webm"`, `"mp4"`, or `"gif"`). |

## Dual Time Domains & Integer Millisecond Rule

1. **`source_ms` (Raw Recording Clock)**: Milliseconds from frame 0 of
   `recording.path`. Used by `recording.events[]` and `edit.clips[]`.
2. **`story_ms` (Edited Story Clock)**: Milliseconds from the start of the
   assembled story (after trimming and speed multipliers, **before** the cover
   frame is prepended as frame 0). Used by `edit.cover`, `edit.camera`,
   `edit.captions`, `edit.highlights`, and `edit.redactions`.
3. **Integer constraint**: Every timeline timestamp (`source_ms`, `start_ms`,
   `end_ms`, `at_ms`) must satisfy `Number.isSafeInteger`. (By contrast,
   `edit.style.camera_response_ms` accepts any positive finite number `> 0`,
   default `520`, typical editorial range `80..2500`.)

For each clip `{ start_ms, end_ms, speed }`, its story duration is:

```text
clip_story_ms = (end_ms - start_ms) / speed
```

## Section Reference & Exact Validation Rules

### `recording`

- `path` (string, required): Non-empty path relative to `screenplay.json` (or
  relative to the server working directory when passing an inline `{ screenplay }`
  object — prefer absolute paths for inline payloads).
- `platform` (`"macos" | "windows" | "linux" | null`, optional): Required
  **only** when at least one `shortcut` event falls inside a kept `edit.clips`
  interval (`[clip.start_ms, clip.end_ms)`). Trimmed-out shortcuts outside all
  clips do not require `platform`.
- `dimensions` (`{ width, height } | null`, optional): Positive integer
  assertion matching the probed source video `width × height`.
- `events` (`Event[]`, optional): Sorted in non-decreasing integer `source_ms`
  order within `[0, video.duration_ms]`. All points (`position`, `from`, `to`)
  are finite floats inside full uncropped recording bounds
  `[0, video.width] × [0, video.height]`:
  - `move`: `{ type: "move", source_ms, position: { x, y } }`
  - `click`: `{ type: "click", source_ms, position: { x, y }, button?: Button }`
  - `double_click`: `{ type: "double_click", source_ms, position: { x, y }, button?: Button }`
  - `scroll`: `{ type: "scroll", source_ms, position: { x, y } }`
  - `drag`: `{ type: "drag", source_ms, from: { x, y }, to: { x, y }, button?: Button }`
  - `shortcut`: `{ type: "shortcut", source_ms, key: string, modifiers?: string[] }`
    - Canonical `modifiers`: `CMD`, `CTRL`, `ALT`, `SHIFT`, `META` (accepted aliases: `COMMAND`, `CONTROL`, `OPT` / `OPTION`, `SUPER`).
  - `typing`: `{ type: "typing", source_ms, display }` where `display` is one of:
    - `{ mode: "protected" }` -> `"Protected input"`
    - `{ mode: "count", characters: <int >= 1> }` -> `"Typed N chars"`
    - `{ mode: "text", text: "<non-empty>" }` -> literal text (non-sensitive values only)
  - `Button` enum (optional on `click`, `double_click`, `drag`; default `"left"`):
    `"left" | "middle" | "right" | "back" | "forward"`.

### `edit`

- `clips` (`Clip[]`, required, `minItems: 1`): Sorted, non-overlapping half-open
  source intervals `{ start_ms, end_ms, speed?: number }` with
  `0 <= start_ms < end_ms <= video.duration_ms`, `prev.end_ms <= next.start_ms`,
  and `speed` in `[0.1, 100]` (default `1.0`).
  - Total story duration must produce `>= 1` story frame
    (`Math.round((story_duration_ms * render.fps) / 1000) >= 1`) and
    `<= 108,000` **story frames** (`<= 108,001` total frames including frame 0
    cover, equivalent to 1 hour at 30 fps).
- `cover` (`{ at_ms }`, required): Integer timestamp in the half-open interval
  `[0, story_duration_ms)` (`0 <= at_ms < story_duration_ms`). Encoded as frame
  0 (silent when audio is enabled).
- `crop` (`{ x, y, width, height } | null`, optional): **Integer** rectangle
  (`x >= 0`, `y >= 0`, `width >= 1`, `height >= 1`) fitting inside
  `[0, video.width] × [0, video.height]`. When `render.height` is omitted or
  `null`, output aspect ratio is derived from `edit.crop` (or full recording
  dimensions when `crop` is `null`).
- `camera` (`Camera[]`, optional): Sorted keyframes `{ at_ms, center: { x, y }, zoom }`:
  - First keyframe must have `at_ms === 0`.
  - Subsequent keyframes must have **strictly increasing** integer `at_ms`
    (`prev.at_ms < next.at_ms <= story_duration_ms`; duplicate timestamps are
    rejected).
  - `zoom` must be in `[1, 1000]` (recommended editorial range `1.2..2.2`).
  - `center` (`{ x, y }` float) uses **full uncropped recording pixel bounds**
    `[0, video.width] × [0, video.height]`.
- `captions` (`Caption[]`, optional): `{ start_ms, end_ms, text }` with integer
  `0 <= start_ms < end_ms <= Math.ceil(story_duration_ms)`, **non-overlapping**
  intervals (`prev.end_ms <= next.start_ms`), and non-empty trimmed text
  (`text.trim().length >= 1`).
  - Glyph coverage: built-in capsule-SDF vector font supports printable ASCII
    (`0x20–0x7E`) plus 20 UI symbols
    (`⌘ ⇧ ⌥ ⌃ ⏎ ⌫ ⇥ ↑ ↓ ← → » • · — – … × ✓ ␣`); unsupported codepoints render
    as `□`.
- `highlights` (`Overlay[]`, optional): `{ start_ms, end_ms, rect: { x, y, width, height } }`
  with integer `0 <= start_ms < end_ms <= Math.ceil(story_duration_ms)` and
  float `rect` (`x >= 0`, `y >= 0`, `width > 0`, `height > 0`) fitting
  completely inside **full uncropped recording bounds**
  `[0, video.width] × [0, video.height]`.
- `redactions` (`Overlay[]`, optional): Same interval and full-recording bounds
  rules as `highlights`. Opaque `#111318` masks are stamped twice in RGBA space:
  first onto source pixels before Catmull-Rom bicubic resampling, and again onto
  viewport pixels after overlays are drawn. Pad `rect` by `>= 4 px` around
  sensitive text (clamped to recording bounds) to account for `yuv420p` 2×2
  chroma subsampling at mask edges.
- `audio` (`{ source_track: <int >= 0> } | null`, optional): Preserves one
  source audio stream (`source_track < video.audio_streams`). Requires
  contiguous clips (`clips[i].start_ms === clips[i - 1].end_ms`) all at
  `speed === 1`. Omit or set `null` for silent output.
- `style` (optional):
  - `accent`: Hex `#RRGGBB` (default `"#4a8fff"`)
  - `camera_response_ms`: Positive finite number `> 0` (default `520`; typical editorial range `80..2500`)
  - `cursor_size`: Finite number `> 0` and `<= 20` (default `1.0`)
  - `reduced_motion`: Boolean (default `false`)

### `render`

- `width` (integer, required): Even integer in `[2, 16384]`.
- `height` (integer or `null`, optional): Even integer in `[2, 16384]`. Omit or
  pass `null` to derive proportionally from `width` and `edit.crop` (rounded to
  an even integer).
- **Maximum pixel budget**: `outWidth * outHeight <= 33,177,600` pixels (8K UHD
  `7680 × 4320`).
- `fps` (integer, required): Output frame rate in `[1, 240]` (e.g., `24` or `30`).
- `format` (`"webm" | "mp4" | "gif"`, optional): Output container format.
  - **Format resolution precedence**:
    1. Explicit CLI `--format` / MCP `format` argument (overrides both
       `render.format` and the output file extension).
    2. Output file extension (`.webm`, `.mp4`/`.m4v`, `.gif`) and/or
       `render.format` in `screenplay.json` — if both are specified, they must
       agree (conflicting values throw a validation error).
    3. Default `"webm"` when neither `render.format` nor a recognized output
       extension is present.

## Complete Example

Omitting `render.format` lets `-o demo.webm`, `-o demo.mp4`, or `-o demo.gif`
infer the output container without editing `screenplay.json`:

```json
{
  "version": 1,
  "recording": {
    "path": "recording.webm",
    "platform": "macos",
    "dimensions": { "width": 1280, "height": 720 },
    "events": [
      { "type": "move", "source_ms": 0, "position": { "x": 220, "y": 140 } },
      { "type": "shortcut", "source_ms": 600, "modifiers": ["CMD"], "key": "K" },
      { "type": "typing", "source_ms": 1100, "display": { "mode": "count", "characters": 8 } },
      { "type": "click", "source_ms": 1800, "position": { "x": 640, "y": 320 }, "button": "left" }
    ]
  },
  "edit": {
    "clips": [
      { "start_ms": 0, "end_ms": 2600, "speed": 1.0 },
      { "start_ms": 2600, "end_ms": 8600, "speed": 4.0 },
      { "start_ms": 8600, "end_ms": 11000, "speed": 1.0 }
    ],
    "cover": { "at_ms": 5800 },
    "camera": [
      { "at_ms": 0, "center": { "x": 640, "y": 360 }, "zoom": 1.0 },
      { "at_ms": 800, "center": { "x": 640, "y": 300 }, "zoom": 1.45 },
      { "at_ms": 3800, "center": { "x": 640, "y": 360 }, "zoom": 1.0 }
    ],
    "captions": [
      { "start_ms": 0, "end_ms": 2600, "text": "Open the command palette and filter active issues." },
      { "start_ms": 4100, "end_ms": 6400, "text": "Filtered results update without reloading the page." }
    ],
    "highlights": [
      { "start_ms": 1200, "end_ms": 2500, "rect": { "x": 420, "y": 270, "width": 440, "height": 96 } }
    ],
    "redactions": [
      { "start_ms": 0, "end_ms": 6500, "rect": { "x": 1020, "y": 18, "width": 230, "height": 34 } }
    ],
    "style": {
      "accent": "#4a8fff",
      "camera_response_ms": 520,
      "cursor_size": 1.0,
      "reduced_motion": false
    }
  },
  "render": {
    "width": 1280,
    "height": 720,
    "fps": 30
  }
}
```

