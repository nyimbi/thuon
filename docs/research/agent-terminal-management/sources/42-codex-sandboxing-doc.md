# Extract - 42-codex-sandboxing-doc.html

- source id: `developers-openai-com-codex-sandboxing`
- raw sha256: `692e42b2e0eefebcfe97e3b0f476269fb09f3b2ae8b2fcfc5c983d5bd7d01e3a`
- conversion: trafilatura (markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "Approve for me"

> Approve for me keeps the same workspace-write sandbox as Ask for approval, but eligible approval requests are routed through automatic review instead of showing a prompt for manual approval. More details about automatic review.

- Sandbox
- `workspace-write`
- Approvals policy
- `on-request`
- Reviewer
- `auto_review`

In the CLI, enter
`/permissions`
to open the permissions picker and change the active permissions profile.

In the IDE extension, use the permissions control beneath the composer.

## Passage 2
- locator: "Prerequisites"

> On **macOS**, sandboxing works out of the box using the built-in Seatbelt
framework.

On **Windows**, Codex uses the native Windows
sandbox when you run in PowerShell and the
Linux sandbox implementation when you run in WSL2.

On **Linux and WSL2**, install `bubblewrap` with your package manager first:

`sudo apt install bubblewrap``sudo dnf install bubblewrap`Codex uses the first `bwrap` executable it finds on `PATH`. If no `bwrap`
executable is available, Codex falls back to a bundled helper, but that helper
requires support for unprivileged user namespace creation. Installing the
distribution package that provides `bwrap` keeps this setup reliable.

## Claim

Supports the claims in `../findings.yaml` that cite `developers-openai-com-codex-sandboxing`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
