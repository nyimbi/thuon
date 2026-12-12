# Extract — 10-github-com-anthropics-anthropic-sdk-python.html

- source id: `github-com-anthropics-anthropic-sdk-python`
- raw sha256: `ac4511b0a864ef46deaf91135399c3401d0b62d9dccbd25e205dae9fdf62ef2d`
- conversion: trafilatura
- provenance: generated mechanically during the 2026-12-12 protocol restructure; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "body"

> The Anthropic SDK for Python provides access to the [Claude API](https://docs.anthropic.com/en/api/) from Python applications.
Full documentation is available at [platform.claude.com/docs/en/api/sdks/python](https://platform.claude.com/docs/en/api/sdks/python).
pip install anthropicUpgrading from a 0.x release? See the [v1 migration guide](/anthropics/anthropic-sdk-python/blob/main/MIGRATION.md).
import os
from anthropic import Anthropic
client = Anthropic(
    api_key=os.environ.get("ANTHROPIC_API_KEY"),  # This is the default and can be omitted
)
message = client.messages.create(
    max_tok

## Claim

Supports the claims in `../findings.yaml` that cite `github-com-anthropics-anthropic-sdk-python`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
