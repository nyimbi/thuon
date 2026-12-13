---
name: capture-demo
description: |
  Record a short demo video (or annotated screenshots) of a running web app
  or desktop window: plan the shot, record with pointer/input journal,
  edit with captions/zooms/masks, and share. Use when the user asks to
  "record a demo", "capture a walkthrough", "show the UI change", or wants
  a before/after visual proof for a PR, bug, or guide. Modelled on OpenAI's
  Codex Capture plugin workflow (proprietary); the open workflow mirrors the
  Apache-2.0 community clone (fcakyon/claude-codex-settings, plugins/capture).
when_to_use: |
  Invoke when a visible change needs visual evidence: PR demo, bug repro clip,
  before/after comparison, onboarding walkthrough, or changelog clip.
argument-hint: "what to show + where (route/window)"
arguments:
  - name: goal
    description: "What the reviewer must see, in one sentence"
    required: true
  - name: target
    description: "URL/route (web) or window/app (native)"
    required: true
  - name: mode
    description: "video | screenshot | before_after"
    required: false
    default: "video"
  - name: mask
    description: "Sensitive regions/fields to mask, comma-separated selectors or labels"
    required: false
    default: ""
metadata:
  author: thuon
  version: "1.0.0"
  tags: [capture, demo, video, screenshot, pr, review]

thuon:
  model_tier: standard
  capability: demo_capture
  method: record
  deps: []
  output_format: markdown
  category: dev
  tier: 2
---

**One-shot ("just say so"):** call `demo_capture.flow` with `goal`, `url`,
`actions` (JSON list of click/fill/press/wait/scroll steps you derive from
the request), and optionally `start_command` + `cwd` to boot the repo's dev
server first. It records, edits with captions, and packages the result.

# Capture a demo (Thuon-native, Codex-Capture-class workflow)

1. **Plan first** (skill `capture-plan`): smallest interaction that proves the
   change; route, initial state, fixture data; still vs pair vs video.
2. **Record**: call the `demo_capture` capability (`record` method). Web
   targets use Playwright (real pointer events + input journal kept with the
   recording). Native windows record via the native ffmpeg engine; never
   invent a recording when no recorder is available — say so and fall
   back to screenshots.
3. **Edit** (skill `capture-edit`): captions timed to actions, zooms on the
   control being used, privacy masks over anything sensitive, dead time cut.
   With the native engine this is a Screenplay v1 `screenplay.json` (validate → render → frame-check), captions and deterministic redactions applied in two passes.
4. **Share**: attach the artifact to the current project/PR description the
   user names; keep before/after pairs state-matched (same route, data,
   viewport).
