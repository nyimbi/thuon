---
name: google-workspace
description: |
  Two-way Google Workspace operations via the google_workspace capability:
  search/read/send Gmail, manage labels, trash, and full Google Calendar
  CRUD. Use when the user asks to "check my Gmail", "send an email to...",
  "add a calendar event", or move mail between labels. Credentials come
  from THUON_GOOGLE_* env vars; unconfigured calls return a setup error.
when_to_use: |
  Any Gmail or Google Calendar task. Prefer gmail_list with a query over
  fetching everything; confirm before sending or deleting.
argument-hint: "query / recipient / event details"
arguments:
  - name: action
    description: "gmail_list | gmail_get | gmail_send | gmail_modify | gmail_trash | calendar_list | calendar_create | calendar_update | calendar_delete"
    required: true
metadata:
  author: thuon
  version: "1.0.0"
  tags: [google, gmail, calendar, email, connector]

thuon:
  model_tier: standard
  capability: google_workspace
  method: gmail_list
  deps: []
  output_format: markdown
  category: data
  tier: 2
---

# Google Workspace (two-way)

- Read: `gmail_list` with a Gmail query (`invoices after:2026/12/01`), then
  `gmail_get` for full bodies. Calendar: `calendar_list` with ISO timeMin/timeMax.
- Write: `gmail_send` (confirm recipient+subject first), `gmail_modify`
  for label moves, `calendar_create/update/delete` for events.
- Quota errors (429) surface with Retry-After — back off, don't hammer.
- Never print or log the OAuth tokens; they live only in the server env.
