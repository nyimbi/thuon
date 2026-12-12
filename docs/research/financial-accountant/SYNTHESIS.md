# Deep Research: `financial_accountant` — Synthesis

**Date:** 2026-12-12 · **Audit trail:** [`README.md`](README.md) ·
**Sources:** [`sources/INDEX.md`](sources/INDEX.md) · **Claims:** `F-FIN-*` in `../findings.yaml`

## Executive synthesis

Double-entry is the invariant: every invoice must post a balanced journal, tax
splits by rate, and payment state is derived from amounts paid. Thuon's
accountant now recomputes every number with `Decimal` and emits a balanced
journal entry `JE-<invoice>`. Confidence: high on the invariant (Beancount is
primary), medium on product lifecycle shapes (vendor READMEs).

## Problem framing

Question: what does SOTA accounting model that a prompt-only invoice generator
does not? Rejected framings: (1) evaluate full ERPs — the capability emits one
document plus its postings; (2) trust LLM arithmetic — the core defect this
research exists to remove.

## Historical context and evolution

| Period | Development | Why it mattered |
|---|---|---|
| 1494 | Pacioli's double-entry formulation | Debits = credits as a checkable invariant |
| 2013–2016 | Beancount text ledgers (Beguin) | Immutable, diffable, scriptable accounting |
| 2010s–2020s | Invoice Ninja / Akaunting SaaS+self-host | Invoice lifecycle, payments, tax handling |

## Theoretical underpinnings

Balance invariant: `Σ debits = Σ credits` per transaction. For an invoice:
`AR = total`, `Revenue = subtotal`, `TaxPayable = tax`, `Discounts = discount`,
and `total = subtotal + tax − discount` makes the identity close by
construction. `balance_due = total − amount_paid` with `amount_paid ∈ [0, total]`
is a derived quantity, never an asserted one.

## SOTA synthesis

| Frontier practice | Common practice | Vendor claim | Thuon now |
|---|---|---|---|
| Text ledger, balance-checked (Beancount) | DB double-entry (Akaunting) | "AI accounting" | balanced `journal_entry` per invoice |
| Invoice lifecycle + payments (Invoice Ninja) | status fields | smart invoicing | whitelist + `allowed_transitions`, derived payment state |
| Tax per rate, coded accounts | lump tax | auto-tax | `tax_lines` by rate |
| Money in Decimal/exact arithmetic | float | — | `Decimal`, ROUND_HALF_UP to cents |

## Contested and open questions

- Chart-of-accounts configurability — the mapping is fixed (1200/4000/2200/
  4900); per-company charts are an open design question.

## Implications for design

From F-FIN-01: emit postings, assert balance. From F-FIN-02: lifecycle and
payment state are derived, never model-asserted. From F-FIN-03: the model's
`accounting_codes` are reference only; the journal uses Thuon's own mapping.

## Gaps and next research

- Configurable chart of accounts; posting to a real ledger. Re-review trigger:
  a ledger/ERP integration is wired.
