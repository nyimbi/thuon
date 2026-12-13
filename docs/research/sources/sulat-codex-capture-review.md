# sulat-codex-capture-review

- title: OpenAI Capture plugin for Codex, tested (Sulat hands-on review)
- publisher: Sulat
- url: https://news.sulat.com/2026/12/08/codex-capture/
- raw_sha256: 004e0c0bde40a57dd4ddd0c1e98b17fa3db9c2dfe0be3cacfc33e6a62f54513e

## Passage 1
- locator: "What Capture is"

> - **capture-demo-video:**records an app or screen for a demo. - **capture-screenshot:**takes, annotates and shares screenshots, or a matched before-and-after pair. - **create-demo-video:**turns new or existing footage into a demo with captions, zooms, privacy masks, cursor animations and input badges. - **plan-demo:**drafts a text-only walkthrough or shot list. - **offer-pr-demo:**assesses a pull request after Codex opens it and offers a screenshot or video if the change shows on screen. - **check-auto-capture:**reads your saved pull request preference. - **share-demo-video:**puts the demo on GitHub, GitLab or wherever you point it. - **cirro-setup:**checks the bundled recorder is ready.

## Passage 2
- locator: "How I tested it"

> ``` $capture:capture-demo-video Record a short demo of the new filters on the issue board. Switch from All to Open to Closed. Let me review the video before posting. The board is already open in a Chromium window on the X11 display :99. The app source is in this folder. Save outputs in /tmp/cx/out2. ``` Codex called the skill, ran Cirro against the display, cropped the clip to the board and saved an 8-second silent MP4. It kept the file local, as I’d asked, and finished with a link to review it.

## Claim

Sulat hands-on: Capture ships eight skills (capture-demo-video, capture-screenshot, create-demo-video, plan-demo, offer-pr-demo, check-auto-capture, share-demo-video, cirro-setup) around the Cirro recorder; a raw recording cost 33K tokens and an edited demo+screenshot 43K in their test.

## Stop

Covers only what the passages above state; pricing, GA status and undocumented internals are not established by this source.
