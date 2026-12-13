---
name: capture-plan
description: |
  Plan a demo/capture shot list: reviewer, route, initial state, each visible
  action and pause point, expected result. Text-only; produces the plan the
  capture-demo skill executes. Use when the user asks to "plan a demo",
  "outline a walkthrough", or before any capture of consequence.
when_to_use: |
  Before recording anything whose audience/tooling needs agreement, and for
  PR-demo offers after a visible change lands.
argument-hint: "change to show + audience"
arguments:
  - name: change
    description: "The visible change/workflow to prove"
    required: true
  - name: audience
    description: "PR reviewer | bug report | onboarding | changelog"
    required: false
    default: "PR reviewer"
metadata:
  author: thuon
  version: "1.0.0"
  tags: [capture, plan, storyboard, demo]

thuon:
  model_tier: fast
  capability: demo_capture
  method: plan
  deps: []
  output_format: markdown
  category: dev
  tier: 2
---

# Plan a demo

Find the live change, the reviewer who needs to see it, and the smallest
interaction that proves it. Confirm route, initial state, test data. Choose:
one still (fixed state), matched pair (comparison), or short video (actions
or timing). Write the sequence: starting view → each visible action → expected
result → where to pause. Keep control and result on screen together. Describe
evidence as a *plan* until it has actually been captured.
