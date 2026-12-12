# Deep Research: `human_resource_manager` — Synthesis

**Date:** 2026-12-12 · **Audit trail:** [`README.md`](README.md) ·
**Sources:** [`sources/INDEX.md`](sources/INDEX.md) · **Claims:** `F-HR-*` in `../findings.yaml`

## Executive synthesis

SOTA HRMSs treat onboarding as one stage of an employee lifecycle, access as
role-based provisioning with least-privilege defaults, and goals as measurable
commitments on an appraisal cycle. The capability now emits exactly that record.
Confidence: medium-high (primary repo docs; lifecycle claims are marketing-shaped
in Frappe HR's README and treated accordingly).

## Problem framing

Question: what does a SOTA HRMS model for onboarding? Rejected framings:
(1) build an HRMS inside the capability — Frappe HR/OrangeHRM are systems of
record; (2) treat onboarding as a document — loses lifecycle, dates and
provisioning state.

## Historical context and evolution

| Period | Development | Why it mattered |
|---|---|---|
| 2000s | OrangeHRM modular HRIS | Employee records, access, compliance |
| 2010s | Frappe HR inside ERPNext, then standalone (v14) | Lifecycle modules matured into a product |
| 2020s | Role-based permission frameworks (Frappe) | Access as an authorisation decision |

## Theoretical underpinnings

Least privilege: grant `min(scope)` such that `scope ⊇ job_requirements` and
nothing more; unknown levels degrade to `read`. A goal is measurable only as
`(goal, measure, due_date)` — a tuple, not a sentence. Probation end is a
derivable invariant: `start + 90 days`.

## SOTA synthesis

| Frontier practice | Common practice | Vendor claim | Thuon now |
|---|---|---|---|
| Lifecycle state machine (onboarding → exit) | employee CRUD | "full HRMS" | `lifecycle` block with probation end |
| Role-based provisioning | per-app accounts | SSO everywhere | access requests, least-privilege default |
| KRA-aligned goals, appraisal cycles | annual reviews | performance AI | measurable 30/60/90 goals with due dates |
| Compliance records with retention | folders of scans | audit-ready | jurisdiction + retention-years records |

## Contested and open questions

- Persisting access requests with approval state — deferred; the record is
  emitted, the store is somebody else's job.

## Implications for design

From F-HR-01: onboarding output is a lifecycle record a suite can ingest.
From F-HR-02: default access is `read`, owner `IT`, request date = start date.
From F-HR-03: goals carry measures and due dates or they do not ship.

## Gaps and next research

- Approval workflow for access requests (Frappe's role-permission manager is
  the reference). Re-review trigger: an HRMS integration is actually wired.
