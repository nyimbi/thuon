# Synthesis: Anthropic Agent Skills — Thuon Integration

**Date range:** original 2026-06-13; reviewed 2026-12-12 ·
**Audit trail:** [`../anthropic-skills-thuon-integration.md`](../anthropic-skills-thuon-integration.md) ·
**Sources:** [`sources/INDEX.md`](sources/INDEX.md) · **Claims:** `F-SKILLS-*` in `../findings.yaml`

## Executive synthesis

The SKILL.md format (YAML frontmatter + markdown body, three-tier progressive
disclosure) became an open standard with ~40 supporting clients. Thuon adopted
it: 26 skill packs live in `thuon_platform/skills/`, parsed by `SkillRegistry`,
routed by `skill_router`, executed by `SkillRunner`, and exposed as MCP tools.
What is still missing is a `/api/skills` route — skills are reached through
capability endpoints instead. Confidence: high (adopted and implemented).

## Problem framing

Original question: how should Thuon integrate Anthropic Agent Skills? Chosen
framing: adopt the file format as Thuon's own capability manifest (replacing
two hardcoded registries with filesystem discovery) rather than treating
SKILLS.md as prompt templates only. Rejected: skills as pure prompts with no
registry (loses routing), and a rewrite of the capability layer (unnecessary).

## Historical context and evolution

| Date | Development | Why it mattered |
|---|---|---|
| Dec 2025 | Anthropic launches Agent Skills (directory-based prompt bundles) | Capability packaging becomes file-based |
| 2026 | agentskills.io open standard, ~40 clients | Interoperability beyond one vendor |
| 2026-06 | This research; Thuon adopts SKILL.md + SkillRegistry | Single discovery mechanism |
| 2026-12 | Upstream repo reorganised under `skills/<name>/`; 11 paths cited here are now 404 | Cited paths rot; archive exceptions recorded |

## Theoretical underpinnings

Progressive disclosure is a context-cost identity: loading all skill bodies
costs `Σ |body_i|`; tiered loading costs `Σ |metadata_i| + |body_selected|`,
which is smaller whenever the selection is sparse. Metadata must therefore be
sufficient to select without the body — the frontmatter contract.

## SOTA synthesis

| Practice | Evidence | Thuon today |
|---|---|---|
| Open SKILL.md standard, multi-client | specification + clients list (archived) | 26 packs, `SkillRegistry` discovery |
| Three-tier progressive disclosure | best-practices doc (archived) | metadata always loaded, body on demand |
| Skills as runnable units via MCP | MCP server in this repo | `POST /mcp` exposes all capabilities |

## Contested and open questions

- Whether a dedicated `/api/skills` route is needed, or capability endpoints
  suffice — unresolved; the registry already serves listing (`skills_list`).

## Implications for design

From F-SKILLS-01: keep the frontmatter contract stable (name, description,
`thuon:` block, `model_tier`). From F-SKILLS-02: bodies stay instructions, not
code. From F-SKILLS-03: cite skills by path at capture time and expect churn.

## Gaps and next research

- `/api/skills` route. Re-review trigger: a client integration needs it.
- 11 cited upstream paths are gone; replacements noted in `sources.yaml`
  archive exceptions.
