# Extract — 03-platform-claude-com-docs-en-api-skills-guide.html

- source id: `platform-claude-com-docs-en-api-skills-guide`
- raw sha256: `43e9c7a15947bdb64abee6ab9d64ec08d32b69a0bf16199258d510f9afcaea25`
- conversion: trafilatura
- provenance: generated mechanically during the 2026-12-12 protocol restructure; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "body"

> [Messages](/docs/en/get-started)Skills
Using Agent Skills with the API
Learn how to use Agent Skills to extend Claude’s capabilities through the API.
Agent Skills extend Claude’s capabilities through organized folders of instructions, scripts, and resources. This guide shows you how to use pre-built and custom Skills through the API and how to create and manage custom Skills.
Quick links
Learn how to use Agent Skills to create documents with the Claude API in under 10 minutes.
Learn how to write effective Skills that Claude can discover and use successfully.
Overview
Skills integrate with the 

## Passage 2
- locator: "Step 1: Use a Skill to create a file"

> response = client.messages.create(
    model="claude-opus-5-5",
    max_tokens=4096,
    container={
        "skills": [{"type": "anthropic", "skill_id": "xlsx", "version": "latest"}]
    },
    messages=[
        {
            "role": "user",
            "content": "Create an Excel file with a simple budget spreadsheet",
        }
    ],
    tools=[{"type": "code_execution_20250825", "name": "code_execution"}],
)

## Claim

Supports the claims in `../findings.yaml` that cite `platform-claude-com-docs-en-api-skills-guide`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
