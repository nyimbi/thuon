# Deep Research: `financial_accountant`

**Question:** What does SOTA open-source accounting model that Thuon's
`FinancialAccountant` does not, and what should it adopt?

**Date:** 2026-12-12 · **Protocol:** [../../PROTOCOL.md](../../PROTOCOL.md) ·
**Sources:** [`sources/INDEX.md`](sources/INDEX.md)

## Sub-questions

1. Is an invoice a document or a ledger entry?
2. How is tax represented?
3. What lifecycle does an invoice have?
4. Where does the money invariant live?

## Findings

**1. Double-entry is the invariant, and the ledger is the source of truth.**
Beancount is explicitly "Double-Entry Accounting from Text Files": every
transaction is a set of postings that must balance, and the immutable text
ledger is authoritative. Our invoice recomputes totals with `Decimal` (good)
but emits no postings at all, so there is nothing to post to a ledger.
[`01-beancount-repo.html`]

**2. An invoice is a lifecycle document with payments applied.** Invoice Ninja
covers quotes, invoices, payments, recurring invoices, project/time tracking and
a client portal. That means an invoice carries a status and an amount paid; the
balance is derived, not asserted. Our `invoice_status` is free text with no
transitions and no payment state. [`02-invoiceninja-readme.md`]

**3. Accounting is modular: documents link to coded accounts.** Akaunting is
"online accounting software ... modular structure ... RESTful API", i.e. the
invoice is one module whose amounts flow into account codes and reports. Our
`accounting_codes` is a model-written list with only a warning when it does not
sum to the total. [`03-akaunting-readme.md`]

**4. Tax is per rate, not one lump.** With line-level tax rates, the correct
posting splits tax payable by rate; a single `tax_amount` cannot be reconciled
against a tax return. (Derived from finding 1 + the line-item model already in
the capability.)

## Gap analysis

| Gap | Evidence | Severity |
|---|---|---|
| No journal postings, no balance check | finding 1 | High |
| No invoice lifecycle or payment state | finding 2 | High |
| Tax not broken down by rate | finding 4 | Medium |
| Accounting codes only warned about | finding 3 | Medium |

## Decisions

1. Emit a deterministic, balanced journal entry per invoice
   (`JE-<invoice number>`): debit Accounts Receivable for the total, debit
   Discounts for the discount, credit Revenue for the subtotal, credit Tax
   Payable for the tax. The capability asserts `debits == credits`.
2. Group `tax_lines` by rate: `{rate, taxable_base, tax_amount}`.
3. Model the invoice lifecycle explicitly: `draft | sent | paid | void`, a
   whitelist (unknown → `draft` with a warning), and `allowed_transitions`.
   Parse `amount_paid` (clamped to `[0, total]`), derive `balance_due` and
   `payment_status` (`unpaid | partial | paid`).
4. Warn when `due_date` does not equal `invoice_date + Net N` from the payment
   terms.
5. Keep the existing rule that the model writes prose only: every number is
   recomputed from the input line items with `Decimal`.

## Rejected options

- **Posting to a real ledger database from this capability.** The journal entry
  is emitted as data; persistence belongs to the accounting system.
- **Trusting the model's `accounting_codes`.** They are kept for reference but
  the journal uses Thuon's own account mapping, so the invariant cannot be
  broken by a hallucinated code.
- **Deriving `paid` status from the model's `invoice_status`.** Payment state
  comes from `amount_paid` against the total.

## Open questions / next pass

- Whether the account mapping should be configurable per company (chart of
  accounts).
- Run the same protocol on `project_task_manager` next.
