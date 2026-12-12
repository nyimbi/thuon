# Extract - 45-tmux-continuum-readme.md

- source id: `raw-githubusercontent-com-tmux-plugins-tmux-continuum-master-readme-md`
- raw sha256: `b546ed0c6d5636c3cfd50c64d8a14aacd8d839846b81f2dee1717bc75aba25bf`
- conversion: verbatim (already markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "tmux-continuum"

> - automatic tmux start when computer/server is turned on
- automatic restore when tmux is started

Together, these features enable uninterrupted tmux usage. No matter the computer
or server restarts, if the machine is on, tmux will be there how you left it off
the last time it was used.

Tested and working on Linux, OSX and Cygwin.

#### Continuous saving

Tmux environment will be saved at an interval of 15 minutes. All the saving
happens in the background without impact to your workflow.

## Passage 2
- locator: "Continuous saving"

> Tmux environment will be saved at an interval of 15 minutes. All the saving
happens in the background without impact to your workflow.

This action starts automatically when the plugin is installed. Note it requires
the status line to be `on` to run (since it uses a hook in status-right to run).

#### Automatic tmux start

Tmux is automatically started after the computer/server is turned on.

See the [instructions](docs/automatic_start.md) on how to enable this for your
system.

#### Automatic restore

## Claim

Supports the claims in `../findings.yaml` that cite this source.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
