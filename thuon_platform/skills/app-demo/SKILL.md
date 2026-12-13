---
name: app-demo
description: |
  Produce a full autonomous app demo: explore the repo/platform, identify the
  moat, plan scenes, record them driving the real UI, narrate with a local
  TTS engine, and ship a captioned video + guide. Use when the user asks to
  "make a demo video of this app", "create a walkthrough", or "show what X
  does" end to end.
when_to_use: |
  Any request for a complete product demo/walkthrough video of a running app.
argument-hint: "goal + base URL of the running app"
arguments:
  - name: goal
    description: "What the demo should prove"
    required: false
    default: ""
  - name: base_url
    description: "Running app base URL"
    required: false
    default: "http://127.0.0.1:5111"
  - name: tts_engine
    description: "edge-tts|gtts|pyttsx3|say|espeak-ng|espeak (auto-detected)"
    required: false
    default: ""
metadata:
  author: thuon
  version: "1.0.0"
  tags: [demo, video, narration, tts, walkthrough, app-demo]

thuon:
  model_tier: standard
  capability: app_demo
  method: execute
  deps: []
  output_format: markdown
  category: dev
  tier: 2
---

# Autonomous app demo

1. **Explore** (`app_demo.explore`): inventory capabilities, skills, pages,
   connectors, pipelines, research corpus.
2. **Moat** (`identify_moat`): rank differentiator signals; the top moat
   becomes the demo's headline claim.
3. **Plan** (`plan`): opening scene, capability highlights mapped to real
   routes, connectors close — each with actions, caption and voiceover lines.
   Dry-run this before recording anything.
4. **Execute** (`execute`): records each scene driving the real UI, narrates
   with the best available TTS engine (check `/api/tts/engines`), stitches a
   captioned+narrated MP4, and builds a guide artifact in the project.
