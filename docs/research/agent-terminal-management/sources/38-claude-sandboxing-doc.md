# Extract - 38-claude-sandboxing-doc.md

- source id: `code-claude-com-sandboxing-md`
- raw sha256: `ccacf06155dac96047c842dfd6e344c72f3b85c2dd6ae36d3bdee3e99b67b606`
- conversion: verbatim (already markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "When to use Bash sandboxing"

> > Bash sandboxing isn't a security boundary. Anyone who can choose the commands Claude runs, for example through a malicious repository, can get around it. One way is to have Claude rerun a command outside the sandbox. To limit what Claude Code itself can reach, run it in a [container or virtual machine](https://code.claude.com/docs/en/sandbox-environments.md).

Bash sandboxing runs on macOS, Linux, and WSL2. On Windows, run Claude Code in [WSL2](https://code.claude.com/docs/en/setup.md#install-in-wsl) to use it. To require sandboxing for a team, see [Require Bash sandboxing for your organization](https://code.claude.com/docs/en/sandbox-admin-config.md).

## Commands that Bash sandboxing covers

Claude acts through [tools](https://code.claude.com/docs/en/tools-reference.md), and three of them run shell commands. Sandboxing covers commands from these three tools:

## Passage 2
- locator: "Bash sandboxing overview"

> > Understand what Bash sandboxing is, which commands it limits, how it works with permissions, and whether it fits your work.

Claude runs shell commands on your computer to do things like install packages and run tests. By default, these commands can change any file you can edit and connect to any website or server you can reach.

Bash sandboxing runs Claude's shell commands in a sandbox. A sandbox is a set of limits that your operating system puts on a running program. Sandboxing is off until you [turn it on](https://code.claude.com/docs/en/sandbox-setup.md).

With sandboxing on, Claude's shell commands have the following access by default:

* **Writing files**: commands can write to the folder you started Claude Code in and to a temporary folder that Claude Code creates. Writes anywhere else, such as directly in your home folder, can fail.

## Claim

Supports the claims in `../findings.yaml` that cite `code-claude-com-sandboxing-md`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
