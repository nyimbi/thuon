# Extract - 03-zellij-session-resurrection.html

- source id: `zellij-dev-session-resurrection`
- raw sha256: `bca94c84fe49f4b75880a634b1f1af3d84943fb47e3099f2d0fdccd51adf01c4`
- conversion: trafilatura (markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "Session Resurrection"

> Zellij includes built-in session resurrection capabilities. This means that by default, each Zellij session is serialized and kept in the user's cache folder waiting to be recreated after an intentional quit or an unintentional crash.

These exited resurrectable sessions can be listed through the CLI or the built-in `session-manager`. They can be resurrected through the CLI by attaching to them or through the `session-manager` by selecting them in the `EXITED` section.

## What is Resurrected and how to Configure

By default, Zellij serializes the session layout (panes and tabs) and the command running in each pane (it will re-run them in command panes). Through configuration it's possible to have Zellij also serialize and resurrect the pane viewport and scrollback.

## Passage 2
- locator: "Session files in the cache"

> Zellij serializes the session data into a layout and saves it to the system's cache folder. By default this happens every 60 seconds; the interval can be changed with the `serialization_interval` option. These layouts can later be examined, altered and even shared as is across machines. They can be loaded with `zellij --layout session-layout.kdl` just like any other layout. They are intentionally Human readable to facilitate their re-use.

A `$` in a saved path or command is written as `$$`, since `$NAME` in a layout is replaced with the value of the environment variable `NAME`.

Each session's folder in the cache (and its socket) is named after a short id of 12 hexadecimal characters (eg. `3f9a1c07b2de`), rather than after the session's name. The saved layout of a session is at `contract_version_1/session_info/<id>/session-layout.kdl` inside Zellij's cache folder. Zellij keeps a list matching names to ids in the `session_index.sqlite` file next to the `session_info` folder, so renaming a session does not rename anything on disk. Sessions created by earlier versions keep their name as their id.

## Claim

Supports the claims in `../findings.yaml` that cite `zellij-dev-session-resurrection`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
