# Deep Research: `human_resource_manager`

**Question:** What does a SOTA HRMS model for onboarding that Thuon's
`HumanResourceManager` does not, and what should it adopt?

**Date:** 2026-12-12 · **Protocol:** [../../PROTOCOL.md](../../PROTOCOL.md) ·
**Sources:** [`sources/INDEX.md`](sources/INDEX.md)

## Sub-questions

1. Is onboarding a one-off plan or part of a lifecycle?
2. How are access and permissions handled?
3. How are goals and performance represented?
4. What records must onboarding hand off (documents, compliance)?

## Findings

**1. Onboarding is one stage of an employee lifecycle.** Frappe HR describes a
lifecycle "from onboarding employees, managing promotions and transfers, all the
way to documenting feedback with exit interviews". Our output is a single
onboarding plan with no lifecycle state, stage, probation period, manager or
employment type. [`01-frappe-hr-readme.md`]

**2. Access is role-based and permissioned.** The Frappe framework ships
"role-based permissions" as a core subsystem; employee systems access is an
authorization decision, not a free-text wish list. Our
`systems_access_needed` passes the model's list through unchanged. More
importantly, a first-day account should default to **least privilege**.
[`04-frappe-framework-readme.md`]

**3. Goals are aligned to KRAs and appraised on a cycle.** Frappe HR tracks
goals, aligns them with key result areas and runs appraisal cycles. Our
30/60/90 goals are plain strings with no due date and no success measure.
[`01-frappe-hr-readme.md`]

**4. An HRMS is a suite, not a prompt.** Frappe HR has 13+ modules (employee
management, onboarding, leave, payroll, taxation, performance, expenses,
attendance). Odoo likewise treats Human Resources as an app within a larger
ERP. Our capability must emit a *structured record* that such a suite can
ingest, not try to be the suite. [`01-frappe-hr-readme.md`, `03-odoo-readme.md`]

**5. Compliance and retention belong to the record.** Payroll, taxation and
exit handling imply documents with retention obligations. Our
`compliance_requirements` is an unnormalised model list.
[`01-frappe-hr-readme.md`, `02-orangehrm-readme.md`]

## Gap analysis

| Gap | Evidence | Severity |
|---|---|---|
| No lifecycle state, probation, manager, employment type | finding 1 | High |
| Access list unnormalised, no least-privilege default | finding 2 | High |
| Goals have no due date or measure | finding 3 | Medium |
| Compliance records unnormalised (no jurisdiction/retention) | finding 5 | Medium |
| Schedule offsets are not calendar dates | finding 1 | Medium |

## Decisions

1. **Lifecycle block:** `{stage: 'onboarding', probation_end_date:
   start_date + 90 days, manager, employment_type}`.
2. **Calendar-aware schedule:** each onboarding item keeps its `day` offset and
   gains a computed ISO `date` (`start_date + day`), sorted by day.
3. **Measurable goals:** each 30/60/90 goal becomes
   `{goal, measure, due_date}` with `due_date = start_date + 30/60/90`.
4. **Access provisioning:** `{system, access_level: read|write|admin,
   request_date (defaults to start date), owner (default IT),
   sla_days (1–30, default 2), status: 'requested'}`, with least privilege
   (`read`) as the fallback for unknown levels.
5. **Compliance records:** `{name, jurisdiction, retention_years (default 7),
   status}`.

## Rejected options

- **Building a full HRMS inside the capability.** Frappe HR / OrangeHRM are the
  systems of record; Thuon emits an ingestible onboarding record.
- **Granting `admin` by default.** Least privilege is the safe default; higher
  levels must be explicit.
- **Guessing a manager.** The manager comes from the model or stays empty; it
  is not invented from the department.

## Open questions / next pass

- Whether access requests should be persisted to a dedicated store with
  approval state (Frappe's role-permission workflow is the reference).
- Run the same protocol on `financial_accountant` next.

## Review log

**Reviewed:** 2026-12-12 · **Status:** decisions implemented.

All five decisions are implemented in
`thuon_platform/capabilities/HumanResourceManager.py` (lifecycle block,
calendar-aware schedule, measurable goals, least-privilege access
provisioning, normalised compliance records) and covered by
`tests/ci/test_hr_sota.py`. The open questions above (persisting access
requests with approval state) remain.
