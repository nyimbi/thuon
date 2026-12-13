# gh-fcakyon-capture-plugin

- title: Capture plugin clone — all skill files + manifests (tarball)
- publisher: fcakyon
- url: https://github.com/fcakyon/claude-codex-settings/tree/main/plugins/capture
- raw_sha256: 643d965d9824d241a2dcea7b79014851fd00494d24b1b4488a67acede67c850c

## Passage 1
- locator: "Create Demo Video"

> - Reference the source path relative to the screenplay. Choose clips in source milliseconds. Time captions, camera moves, masks, and the cover frame against the edited sequence. - Use short captions when they add information. Keep each action in view through its result. Remove dead time between actions and keep meaningful transitions at a readable speed. - Add `recording.events` only from real inputs aligned to the first frame, with coordinates in recorded pixels. For pointer animation use cursor-free footage. Check a visible input near the start and another later to confirm the alignment. Leave pointer animation out if timing is uncertain or the source already shows its own pointer. - Use `

## Passage 2
- locator: "Create Demo Video"

> Use the footage from [Capture Demo Video](../capture-demo-video/SKILL.md), or inspect the user's existing recording. Set up [Cirro](../cirro-setup/SKILL.md) and run `cirro schema` for the current screenplay contract. Use `cirro inspect <recording> --json` to get the dimensions and duration.

## Claim

The clone's skills drive Cirro as a CLI: record (--list/--window/--screen, cursor modes, input journal), inspect, schema, validate screenplay.json, render to webm, frame previews — clips/captions/camera/masks are timed in source milliseconds against a synchronized input journal.

## Stop

Covers only what the passages above state.
