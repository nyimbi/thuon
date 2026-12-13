# gh-shubhamsaboo-open-capture

- title: open-capture (MIT clean-room Codex Capture implementation)
- publisher: Shubham Saboo
- url: https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/plugins/open-capture
- raw_sha256: 234c3501d1d3a3de4143860a1c1120a8b8726d6630fec4ecee16a145a7a1ab4b
## Passage 1
- locator: "Path B: Native OS Display or Window Capture"

> 1. Enumerate displays and windows with `capture_list_sources` (or `open-capture record --list --json`). 2. **OS-Specific Prerequisites & Caveats**: - **macOS**: - Requires Screen Recording permission and `/usr/bin/swiftc` (Xcode Command Line Tools) for window enumeration. If `status` is `"permission_required"` or `permission_granted` is `false`, call `capture_list_sources` with `request_permission: true` (or `open-capture record --list --request-permission`) once, then ask the user to enable **Screen & System Audio Recording** in **System Settings -> Privacy & Security** and restart the host app if prompted. - `--window` video capture crops the display (`avfoundation`) at the window's initia

## Passage 2
- locator: "`edit`"

> - `clips` (`Clip[]`, required, `minItems: 1`): Sorted, non-overlapping half-open source intervals `{ start_ms, end_ms, speed?: number }` with `0 <= start_ms < end_ms <= video.duration_ms`, `prev.end_ms <= next.start_ms`, and `speed` in `[0.1, 100]` (default `1.0`). - Total story duration must produce `>= 1` story frame (`Math.round((story_duration_ms * render.fps) / 1000) >= 1`) and `<= 108,000` **story frames** (`<= 108,001` total frames including frame 0 cover, equivalent to 1 hour at 30 fps). - `cover` (`{ at_ms }`, required): Integer timestamp in the half-open interval `[0, story_duration_ms)` (`0 <= at_ms < story_duration_ms`). Encoded as frame 0 (silent when audio is enabled). - `crop`

## Claim

open-capture is a zero-dependency MIT Node implementation of the Capture workflow: CDP/native recording, declarative Screenplay v1 edits (clips/captions/camera/masks in dual time domains), two-pass privacy redaction, webm/mp4/gif export, before/after stitching, MCP server + CLI for Claude Code/Codex/Cursor/Antigravity.

## Stop

Covers only what the passages above state; runtime behaviour on this machine was verified separately (doctor/validate/render).
