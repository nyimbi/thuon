# Lessons from Claude Duet and OpenAI Dots (proactive agents, Oct–Dec 2026)

Sources: MacRumors/TechCrunch on Duet launch (2026-10-21/22); hands-on
deep dive on Dots (flaviocopes.com, updated 2026-12-09) + OpenAI DevDay
announcement (2026-09-29). Both products: Anthropic's answer to each
other and Meta's Muse. Duet targets professionals/small business;
Dots is general-purpose with a business slant.

## The shared pattern (what both converged on)

1. **Responsibility, not requests.** A long-lived named agent holds a
   standing brief: what should stay true, which sources to read, what
   deserves attention, what it must not do yet. Work continues between
   conversations; it pauses, wakes, and follows up on its own
   (Dots), or checks connected apps every few hours and alerts only
   when something needs attention (Duet).
2. **Its own computer.** A cloud VM with its own browser and files,
   persistent sessions, works while your laptop is off. Dots adds a
   "Take over" mode — you drive the browser, hand control back.
   Duet notably *can't* show its browser or do errands/tickets.
3. **Proactive, read-only discovery.** Dots' "proactive research"
   scans connected apps with restricted tools (cannot send, change,
   or control a browser) and surfaces suggestions/questions — the
   launch example: noticed an uninvoiced publication, prepared the
   invoice, waited for approval to send. Duet: short morning brief
   on items needing attention + periodic checks.
4. **Living notes, one ongoing thread.** Dots keeps its own notes
   (preferences, decisions, ongoing work) separate from transcript
   and account memory, updated as decisions change, carried across
   ChatGPT/Slack/Teams/voice/email. Duet: one ongoing thread instead
   of scattered conversations, memory+skills inherited from the
   Claude account.
5. **Scoped approvals + auto-review.** Sending a message, paying,
   signing, deleting → approval first (Duet). Dots layers: fixed
   always-you actions (password change, money transfer), per-action
   plugin permissions (read email ≠ send email), *scoped standing
   approvals* (approve "post feedback summary Fridays 17:00 in
   #team" — one channel, one message kind, one time; one-off approval
   never becomes ongoing permission), and an Auto-review pass — a
   separate reviewer checking each action against instructions,
   permissions and rules, deciding run / ask / block / do-it-yourself.
   Duet adds a leak classifier on every message and refuses card
   numbers / government IDs outright; purchases via Stripe Link /
   Shop Pay with approval; no trading or money movement.
6. **Coordinator, not worker.** Dots delegates heavy work (Codex
   cloud/local tasks from its repo environments), checks the result,
   sends follow-ups, reports back. The dot itself is the persistent
   handle; workers are ephemeral.
7. **Credential isolation.** Sign-in happens through a private form
   outside the conversation — the model never sees passwords/codes;
   saved logins need confirmation per use. Duet never sees passwords
   at all under its connector model.
8. **Scoped ingress as privacy primitive.** Dots' `@dotmail.com`
   address: forward only specific threads instead of connecting the
   whole mailbox. Connect-minimally-at-setup advice follows from it.
9. **Metered background.** Talking is free; delegated Work/Codex
   tasks and Duet's background checks count against plan limits.

## Thuon mapping (substrate exists; the abstraction doesn't)

| Pattern | Thuon today | Verdict |
|---|---|---|
| Standing responsibility | Pipelines (DAGs, schedules, `when:` gates, approvals) + job_scheduler — but the unit is a *task graph you build*, not a named mandate you state | **Missing abstraction** — see build #1 |
| Own computer | The host itself: agent_terminal tmux worktrees, browser_automation, desktop_automation, local files | **Stronger than both** (no cloud round-trip; local apps/screen) |
| Morning brief / periodic checks | `daily_brief`, `situation_picture` (approvals/runs/tasks fused), scheduled pipelines | Partial — briefs are on-demand digests; no diff-based alerting ("only tell me if >3 people / deadline at risk") |
| Proactive read-only scan | situation_picture reads Thuon-internal signals only | **Missing** — connector-wide read-only scan with write-tools withheld |
| Living notes per agent | `memory_consolidator` → USER.md/MEMORY.md (batch, global) | Partial — no per-responsibility working notes updated per interaction, no cross-channel identity (messaging caps are silos) |
| Approvals | Durable approval store, Telegram inline decisions, AI supervisor with destructive blocklist + hourly cap | Strong core; missing scoped standing approvals + always-you action classes beyond supervisor blocklist |
| Auto-review | AI supervisor reviews *terminal sessions only* | **Generalize** — same run/ask/block pre-action review for all side-effecting caps (this is the PersonalOS critic-role item, generalized) |
| Credential isolation | Connector tokens server-side 0600, env-wins, never echoed; OAuth refresh tokens walled | Already at parity; browser_automation lacks the credential-form + takeover UX |
| Coordinator + verified delegation | Home chat tool-dispatch → caps; pipelines chain steps | Partial — step outputs not semantically verified; no follow-up loop ("check result, send correction") |
| Scoped ingress | Gmail OAuth = whole mailbox | **Missing** — per-watch scoped filters/forwarding rules |
| Inspectable memory | Memory is plain files under data dir + vault_export | **Ahead** — Dots can't view/delete individual memories; keep this, add a viewer page |
| Cost-aware background | Model tiers per skill; local models ~free; ollama_usage tracked | Partial — background checks should run cheap/local and escalate on findings (ties to planned LLM budgets) |

## Build list (in dependency order)

1. **`watch` / responsibility entity** — the missing abstraction:
   `{name, mandate, sources[], cadence|self-paced, alert_threshold,
   prohibitions[], approval_scope}` persisted beside pipelines;
   runner = scheduled/event-triggered pipeline constrained to a
   read-only toolset for discovery + diff-vs-last-check state →
   notify only when the threshold trips. This one entity is the
   substrate under price_watch, expiry_radar, feedback watchers,
   bill_calendar and most everyday-life watchers already planned.
2. **`proactive_scan`** — scheduled read-only sweep over connectors +
   KB + inbox producing findings into /inbox/situation_picture;
   discovery permission structurally separated from action permission
   (no send/write tools in the scan's toolset, mirroring Dots).
3. **Agent notes** — per-responsibility living notes (decisions,
   preferences, open work) updated after each interaction, injected
   into context, shared across chat/voice/messaging channels;
   replaces batch-only consolidation for agent-scoped memory.
4. **Scoped standing approvals** — approval *rule* objects
   (channel + action-kind + window) in the approval store;
   one-off approvals never widen silently; always-you classes
   (credential changes, money movement) hard-blocked in the supervisor.
5. **Generalized auto-review** — pre-action run/ask/block review for
   side-effecting cap executions (the supervisor, generalized beyond
   terminals; includes the critic-role pattern).
6. **Browser takeover + credential form** for `browser_automation`:
   user drives, hands back; logins entered server-side, never in LLM
   context (Duet's invisible browser is the anti-pattern).
7. **Scoped email ingress** — per-watch Gmail filter rules / forward
   rules instead of whole-mailbox grants (dotmail lesson).
8. **Memory viewer** — page over MEMORY.md/USER.md/agent notes with
   per-fact edit/delete (the anti-Dots feature; cheap on Thuon substrate).

## What *not* to copy

- Cloud-VM isolation theatre: Thuon's agent already runs on the user's
  machine with the user's files — the privacy story is better local.
- Opaque memory (can't inspect/delete; disconnecting doesn't unlearn):
  Thuon's plain-file memory is a differentiator; keep it inspectable.
- Personality/avatar layer (named cute dots you dress up): Thuon's
  utilitarian register is right for its user; identity = name +
  mandate text only.
- Duet's professional-only narrowing (no errands, invisible browser):
  artifacts of its VM; Thuon's local browser_automation covers both.
- Whole-account harvesting as setup default: connect-minimally is
  Dots' own documented advice and Thuon's existing posture.
