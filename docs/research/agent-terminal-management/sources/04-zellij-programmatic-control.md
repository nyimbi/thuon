# Extract - 04-zellij-programmatic-control.html

- source id: `zellij-dev-programmatic-control`
- raw sha256: `8d0122e17ec0c0406db6582140e1dd7c1015b6329dd72655f9c1e83494c9824c`
- conversion: trafilatura (markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "The Control Surface at a Glance"

> Zellij exposes its entire control surface through `zellij action` subcommands and the `zellij subscribe` and `zellij events` commands. No socket, HTTP API, or library binding is required - all interaction occurs through subprocess invocation, and structured data is available as JSON on stdout.

The surface divides into four categories:

### Query (read state)

| Command | Output | 
|---|---|
| `list-panes --json` | All panes: ID, type, title, command, cwd, focus, geometry, tab, exit status | 
| `list-tabs --json` | All tabs: ID, position, name, active state, layout, viewport dimensions | 
| `current-tab-info --json` | Active tab details | 
| `list-clients` | Connected clients and their focused panes | 
| `query-tab-names` | All tab names (plain text) |

## Passage 2
- locator: "Query (read state)"

> | `dump-screen` | Point-in-time viewport/scrollback content | 
| `dump-layout` | Current session layout as KDL | 

### Mutate (change state)

| Category | Key Commands | 
|---|---|
| Create | `new-pane`,`new-tab`,`edit`,`launch-plugin`- all return the created ID | 
| Close | `close-pane`,`close-tab` | 
| Input | `write-chars`,`write`,`paste`,`send-keys`- all accept`--pane-id` | 
| Layout | `override-layout`,`next-swap-layout`,`apply-tiled-swap-layout`,`apply-floating-swap-layout` | 
| Appearance | `rename-pane`,`rename-tab`,`set-pane-color`,`set-pane-borderless`,`set-pane-border-style`,`hide-bars`,`show-bars` | 
| Positioning | `change-floating-pane-coordinates`,`toggle-pane-embed-or-floating`,`toggle-pane-pinned` |

## Claim

Supports the claims in `../findings.yaml` that cite `zellij-dev-programmatic-control`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
