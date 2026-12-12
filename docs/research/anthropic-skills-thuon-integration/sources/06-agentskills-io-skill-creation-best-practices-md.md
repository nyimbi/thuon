# Extract — 06-agentskills-io-skill-creation-best-practices-md.md

- source id: `agentskills-io-skill-creation-best-practices-md`
- raw sha256: `78391d17c659f5dba5f90907e44143f0273f66265201eb5ea75fb97b5c77009c`
- conversion: verbatim (already markdown)
- provenance: generated mechanically during the 2026-12-12 protocol restructure; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "body"

> ---
agent:
  instructions: Use this search API to find relevant content across this site with keywords or natural-language queries, instead of crawling individual pages. Results are returned in Markdown.
  endpoint: https://agentskills.io/.well-known/search?q={query}
  method: GET
  documentation: https://developers.cloudflare.com/ai-search/how-to/search-for-agents/
---

## Passage 2
- locator: "Start from real expertise"

> A common pitfall in skill creation is asking an LLM to generate a skill without providing domain-specific context — relying solely on the LLM's general training knowledge. The result is vague, generic procedures ("handle errors appropriately," "follow best practices for authentication") rather than the specific API patterns, edge cases, and project conventions that make a skill valuable.

## Claim

Supports the claims in `../findings.yaml` that cite `agentskills-io-skill-creation-best-practices-md`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
