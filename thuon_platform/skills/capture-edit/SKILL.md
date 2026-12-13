---
name: capture-edit
description: |
  Edit captured footage into a demo: timed captions, camera zooms, privacy
  masks, cursor/input badges, dead-time cuts; validate and preview frames
  before sharing. Use when the user asks to "edit a recording", "add captions
  or zooms", or to polish a raw capture. Authors a Screenplay v1 `screenplay.json` rendered by Thuon's native engine
  (validate → render → frame-check), with deterministic two-pass redaction.
when_to_use: |
  Any raw recording being prepared for a reviewer, PR, or guide.
argument-hint: "recording path + what to caption/mask"
arguments:
  - name: recording
    description: "Path to the raw recording (+ input journal if present)"
    required: true
  - name: notes
    description: "Captions/masks/zooms to apply"
    required: false
    default: ""
metadata:
  author: thuon
  version: "1.0.0"
  tags: [capture, edit, captions, masks, video]

thuon:
  model_tier: standard
  capability: demo_capture
  method: edit
  deps: []
  output_format: markdown
  category: dev
  tier: 2
---

# Edit a demo

Work from the recording + its input journal. Reference clips in source
milliseconds; time captions, camera moves and masks against the edited
sequence. Pointer animation only from real, aligned inputs (cursor-free
footage + journal); skip it when alignment is uncertain. Validate the
screenplay/render, sample preview frames at key moments, then watch the
final cut for timing, labels and mask coverage before sharing.
