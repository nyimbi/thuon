---
name: capture-screenshot
description: |
  Take annotated screenshots, or a matched before/after pair on the same
  route/state, for PR reviews, bug reports, and guides. Use when the user
  asks for "a screenshot", "before and after", or visual proof of a fixed
  state with no interaction/timing involved.
when_to_use: |
  Fixed-state evidence: layout fixes, empty states, regression comparisons.
argument-hint: "route/window and what to highlight"
arguments:
  - name: target
    description: "URL/route or window"
    required: true
  - name: pair
    description: "before/after pair instead of a single shot"
    required: false
    default: "false"
metadata:
  author: thuon
  version: "1.0.0"
  tags: [capture, screenshot, before-after, pr]

thuon:
  model_tier: fast
  capability: demo_capture
  method: screenshot
  deps: []
  output_format: markdown
  category: dev
  tier: 2
---

# Capture screenshots

Prefer a still for a fixed state. For a comparison, capture matched pairs:
same route, same fixture data, same viewport — before on the base state,
after on the changed state. Annotate the changed element; mask anything
sensitive deterministically before the file leaves the machine.
