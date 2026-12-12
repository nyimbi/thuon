# Extract — 05-agentskills-io-client-implementation-adding-skills-support-md.md

- source id: `agentskills-io-client-implementation-adding-skills-support-m`
- raw sha256: `255a29445ed9742a227cfa8ae6979c428f5e7c21868f42c9dae628fe02523b92`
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
- locator: "Trust considerations"

> Project-level skills come from the repository being worked on, which may be untrusted (e.g., a freshly cloned open-source project). Consider gating project-level skill loading on a trust check — only load them if the user has marked the project folder as trusted. This prevents untrusted repositories from silently injecting instructions into the agent's context.

## Claim

Supports the claims in `../findings.yaml` that cite `agentskills-io-client-implementation-adding-skills-support-m`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
