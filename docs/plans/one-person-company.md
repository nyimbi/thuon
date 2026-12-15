# The user is a One Person Company (OPC)

Standing design lens for everything Thuon builds (adopted 2026-12-15).

Thuon's user is not an enterprise employee with a role, a team, and
handoffs. They are a **one-person company**: CEO, CFO, COO, head of
sales, support desk, ops, researcher, and janitor — in one head, on
one calendar, with one attention budget. Every capability, decision
flow, and UI surface must be judged through that lens.

## Implications

1. **Role compression is the product.** A feature earns its place by
   letting one person do work that normally needs several specialists
   (framework-grounded strategy in place of a strategy consultant,
   ledger + budgets in place of an accountant, supervisor + critic in
   place of a review board). Depth-per-capability beats breadth of
   shallow tools.
2. **Attention is the scarcest resource.** The user cannot attend
   standups about their own software. Everything proactive must
   triage: summary first, detail on demand (`situation_picture`,
   inbox, digest patterns). A notification that requires reading is a
   failed notification; quiet windows and thresholds are features.
3. **No handoffs, one approver.** Approval chains, assignees and
   multi-party workflows collapse to: the user decides, Thuon
   executes and tracks. Standing approvals scoped to a decision
   replace committee process. Separation of duties is expressed as
   *roles Thuon plays against itself* (supervisor vs critic,
   pre-mortem vs recommendation), not as other people.
4. **Decision velocity with memory.** An OPC cannot afford either
   analysis paralysis or unrecorded gut calls repeated quarterly.
   Frameworks (right-sized: recommend → run → decide), forecasts with
   calibration, and review dates exist so intuition compounds instead
   of resetting. Reversibility is a first-class frame: reversible
   decisions should be fast and light; irreversible ones get the full
   ceremony.
5. **Life and company share one calendar, one wallet, one brain.**
   Personal and business are not separate tenants: the same deadlines
   store serves passport expiry and contract renewal; the same ledger
   serves groceries and SaaS subscriptions; health is capacity
   planning. Never design a "work mode" that assumes a separate life.
6. **Degrade gracefully to one-user reality.** Single-user auth,
   local-first storage, no multi-tenancy — and every autonomous loop
   (watch, supervisor, scheduler) must be pausable by the one person
   it serves, with a visible off switch.
7. **Leverage is measured in hours returned.** When prioritising,
   ask: how many specialist-hours does this save per week, at what
   attention cost to set up and monitor? A capability that needs
   babysitting fails the OPC test even if it's technically impressive.

## Applying it

- Strategic decisions: `docs/plans/strategic-thinking-core.md`
  (frameworks + decision lifecycle sized for one decision-maker).
- Capability gaps: `docs/plans/everyday-life-capabilities.md`
  (life-shaped jobs are company-shaped jobs for an OPC).
- Proactive agents: `docs/plans/proactive-agents-duet-dots-lessons.md`
  (watches/responsibilities sized to one attention budget).
- Architecture: `docs/plans/architecture-for-growth.md`
  (shared core entities serve both life and business caps).
