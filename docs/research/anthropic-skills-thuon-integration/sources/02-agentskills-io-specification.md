# Extract — 02-agentskills-io-specification.html

- source id: `agentskills-io-specification`
- raw sha256: `2d2ca1364773e6799dcd50dcef8a79b10c397c4bd121d8e8b2745a691a730cac`
- conversion: trafilatura
- provenance: generated mechanically during the 2026-12-12 protocol restructure; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "body"

> A skill is a directory containing, at minimum, a SKILL.md file:
SKILL.md format
The SKILL.md file must contain YAML frontmatter followed by Markdown content.
Minimal example:Example with optional fields:
SKILL.md
SKILL.md
name field
The required name field:
- Must be 1-64 characters
- May only contain unicode lowercase alphanumeric characters (a-z,0-9) and hyphens (-)
- Must not start or end with a hyphen (-)
- Must not contain consecutive hyphens (--)
- Must match the parent directory name
Valid examples:Invalid examples:
description field
The required description field:
- Must be 1-1024 char

## Claim

Supports the claims in `../findings.yaml` that cite `agentskills-io-specification`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
