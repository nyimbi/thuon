# Deep Research: `customer_relationship_manager`

**Question:** What do SOTA open-source CRMs model that Thuon's
`CustomerRelationshipManager` does not, and what should it adopt?

**Date:** 2026-12-12 · **Protocol:** [../../PROTOCOL.md](../../PROTOCOL.md) ·
**Sources:** [`sources/INDEX.md`](sources/INDEX.md)

## Sub-questions

1. What is the CRM data model?
2. How are records identified and de-duplicated?
3. How are activities and pipeline stages represented?
4. What is extensible, and what is fixed?

## Findings

**1. A CRM is an object graph, not a profile blob.** Twenty describes itself as
"objects, views, workflows, and agents" that you can extend as code; EspoCRM
stores leads, contacts, opportunities, campaigns and support cases and lets you
create custom entities, fields and relationships. Our capability emits a single
flat profile with no relationships to other records.
[`01-twenty-readme.md`, `02-espocrm-readme.md`]

**2. Identity resolution is a first-class CRM concern.** Both platforms are
record-centric: a contact or company is an entity with an identity, referenced
by other objects. Our `customer_id` is a slug of the name alone, so
"Acme Corp" and "Acme, Inc." create different customers and there is no
dedupe key at all.
[`01-twenty-readme.md`, `02-espocrm-readme.md`]

**3. The pipeline is staged, and stage implies probability.** CRM stages
(lead → opportunity → proposal → negotiation → won/lost) drive forecasting.
We whitelist the stage but attach no probability or forecast value.
[`02-espocrm-readme.md`, `03-suitecrm-readme.md`]

**4. Activity history is part of the record.** CRMs keep the timeline of
interactions around a record, not just a next action. We emit
`next_activities` with an empty owner and a default date, and no history.
[`01-twenty-readme.md`]

**5. Headless API is the integration surface.** EspoCRM exposes a REST API
backend with an SPA frontend; our capability is already callable through the
Flask API and MCP, so this is aligned.

## Gap analysis

| Gap | Evidence | Severity |
|---|---|---|
| No identity/dedupe key, no duplicate detection | finding 2 | High |
| No stage probability / forecast value | finding 3 | Medium |
| No activity history entry | finding 4 | Medium |
| No relationship fields to other records | finding 1 | Low (out of scope for one capability) |

## Decisions

1. Add an `identity` block: `normalized_name`, `email_domain` (from contact
   details), and `dedupe_key` (`<slug>:<domain>` when a domain exists). The
   `customer_id` remains the stable name slug for compatibility.
2. Look for possible duplicates through `core.crm_store.search_contacts` by
   organization; return `possible_duplicates` and report lookup failures as
   warnings (never silently).
3. Map the pipeline stage to a numeric `stage_probability`
   (prospect 0.1, qualified 0.25, proposal 0.5, negotiation 0.75, won 1.0,
   lost/churned 0.0) and derive `forecast_weighted_value` when an opportunity
   value is present.
4. Record an `activity_timeline` entry (`profile_created`, ISO timestamp,
   summary) so the record has history from day one.

## Rejected options

- **Adopting the full object graph in this capability.** Relationships belong
  in `crm_store`/the web layer; the capability should emit stable keys the
  store can join on.
- **Using the email domain as the customer id.** Shared domains (gmail.com)
  would collapse unrelated people; it is a dedupe hint, not an identity.

## Open questions / next pass

- Whether `possible_duplicates` should merge or only flag (currently flags).
- Run the same protocol on `human_resource_manager` next.
