# Extract - 44-tmux-resurrect-readme.md

- source id: `raw-githubusercontent-com-tmux-plugins-tmux-resurrect-master-readme-md`
- raw sha256: `42728ce8ad65105631fcaac0d31f804f7d81adfd75b1445f56b7899eada0be1c`
- conversion: verbatim (already markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "Tmux Resurrect"

> Restore `tmux` environment after system restart.

Tmux is great, except when you have to restart the computer. You lose all the
running programs, working directories, pane layouts etc.
There are helpful management tools out there, but they require initial
configuration and continuous updates as your workflow evolves or you start new
projects.

`tmux-resurrect` saves all the little details from your tmux environment so it
can be completely restored after a system restart (or when you feel like it).
No configuration is required. You should feel like you never quit tmux.

It even (optionally)
[restores vim and neovim sessions](docs/restoring_vim_and_neovim_sessions.md)!

## Passage 2
- locator: "About"

> - [restoring pane contents](docs/restoring_pane_contents.md)
- [restoring a previously saved environment](docs/restoring_previously_saved_environment.md)

Requirements / dependencies: `tmux 1.9` or higher, `bash`.

Tested and working on Linux, OSX and Cygwin.

`tmux-resurrect` is idempotent! It will not try to restore panes or windows that
already exist.<br/>
The single exception to this is when tmux is started with only 1 pane in order
to restore previous tmux env. Only in this case will this single pane be
overwritten.

### Installation with [Tmux Plugin Manager](https://github.com/tmux-plugins/tpm) (recommended)

## Claim

Supports the claims in `../findings.yaml` that cite `raw-githubusercontent-com-tmux-plugins-tmux-resurrect-master-readme-md`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
