# Extract - 36-git-worktree-doc.adoc

- source id: `raw-githubusercontent-com-git-git-master-documentation-git-worktree-adoc`
- raw sha256: `d3d1197049cd18cb7812a329b1fa9824071d96e80b51769c881d1119c0377cdc`
- conversion: trafilatura (markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Claim

Supports the claims in `../findings.yaml` that cite this source.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
## Passage 1
- locator: "NAME"

> git-worktree - Manage multiple working trees


SYNOPSIS
--------
[synopsis]
git worktree add [-f] [--detach] [--checkout] [--lock [--reason
]]
		 [--orphan] [(-b | -B)
]
[
]
git worktree list [-v | --porcelain [-z]]
git worktree lock [--reason

## Passage 2
- locator: "DESCRIPTION"

> Manage multiple working trees attached to the same repository.

A git repository can support multiple working trees, allowing you to check
out more than one branch at a time.  With `git worktree add` a new working
tree is associated with the repository, along with additional metadata
that differentiates that working tree from others in the same repository.
The working tree, along with this metadata, is called a "worktree".

This new worktree is called a "linked worktree" as opposed to the "main
worktree" prepared by linkgit:git-init[1] or linkgit:git-clone[1].
A repository has one main worktree (if it's not a bare repository) and
zero or more linked worktrees. When you are done with a linked worktree,
remove it with `git worktree remove`.

## Claim

Supports the claims in `../findings.yaml` that cite this source.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
