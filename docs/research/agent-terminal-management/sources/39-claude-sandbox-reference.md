# Extract - 39-claude-sandbox-reference.md

- source id: `code-claude-com-sandbox-reference-md`
- raw sha256: `f2d6d924784979dd0369743c3b9095ce205063f1ff912f2b22e9dbdd50e4206e`
- conversion: verbatim (already markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "Default access for sandboxed commands"

> | Reading files | Most files you can read on the computer running Claude Code, including credential files such as `~/.npmrc` and `~/.kube/config`. Some [common credential locations are hidden](#credentials-hidden-by-default) |
| Environment variables | Claude Code's environment, including secrets such as `GITHUB_TOKEN` if you exported them |
| Network | Hosts on your [allowed list](https://code.claude.com/docs/en/sandbox-setup.md#network-isolation), which starts empty |

A host is a website or server, named by its domain, such as `example.com`. For other hosts, [your permission mode decides](#hosts-outside-your-allowed-domains) whether you're asked, the command connects, or it's blocked.

[Set up Bash sandboxing](https://code.claude.com/docs/en/sandbox-setup.md#configure-sandboxing) shows how to allow other folders and hosts, or deny credentials.

## Passage 2
- locator: "Bash sandboxing reference"

> Bash sandboxing is a Claude Code feature in which your operating system limits where the shell commands Claude runs can write files and which network hosts they can reach. This page lists what sandboxed commands can reach, what runs outside the sandbox, and which requests your permission mode still decides. The [Bash sandboxing overview](https://code.claude.com/docs/en/sandboxing.md) explains how sandboxing works, and the [settings reference](https://code.claude.com/docs/en/settings-reference.md#sandbox-settings) describes each setting.

## What sandboxed commands can reach

These sections list what a sandboxed command can write, read and connect to by default, and which permission settings change that access.

## Claim

Supports the claims in `../findings.yaml` that cite `code-claude-com-sandbox-reference-md`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
