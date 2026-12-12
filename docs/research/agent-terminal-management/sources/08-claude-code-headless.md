# Extract - 08-claude-code-headless.html

- source id: `code-claude-com-headless`
- raw sha256: `54c39d5343c83daff949c1136b3f1e7623ab525751a29c4a0665aa693de14c0e`
- conversion: trafilatura (markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "Start faster with bare mode"

> - **Pending wakeups**: in a run whose prompt you passed as text rather than with- `--input-format stream-json`, when Claude has scheduled a self-paced- `/loop`wakeup, the run waits for each wakeup to fire and runs its iteration until the loop ends, even past the 10-minute cap.

`Waiting for background work to finish` and names the work. With `json` or `stream-json` output, the line prints only when stdout isn’t a terminal, so the JSON your script reads never carries it.
Background work can stop before it finishes or times out, for example:
- **Closed stdout**: if your program passes the- `--input-format stream-json`flag and closes both stdin and stdout, background commands and Monitor watches can stop, with- `Nothing reads the output any more`on stderr. To let them finish, keep reading stdout until the run exits.

## Passage 2
- locator: "Pipe data through Claude"

> Non-interactive mode reads stdin, so you can pipe data in and redirect the response out. This example pipes a build log into Claude and writes the explanation to a file:`--output-format json`, the response payload includes `total_cost_usd` and a per-model cost breakdown, so scripted callers can track spend without consulting the usage dashboard. When you continue an earlier conversation with `--continue` or `--resume`, the run reports the conversation’s whole total, earlier runs’ spend included. Both figures are client-side estimates and can differ from your actual bill.
Piped stdin is capped at 10MB. If you exceed the cap, Claude Code exits with a clear error and a non-zero status. To work with larger inputs, write the content to a file and reference the file path in your prompt instead of piping it.

## Claim

Supports the claims in `../findings.yaml` that cite `code-claude-com-headless`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
