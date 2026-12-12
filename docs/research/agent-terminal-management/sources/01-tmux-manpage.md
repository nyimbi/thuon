# Extract - 01-tmux-manpage.html

- source id: `man7-org-tmux-1`
- raw sha256: `920e6b7fcee79d2767250fc1b4d99647a442e0ea8087eda87416769046da348d`
- conversion: trafilatura (markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "document body"

> **-C            **Start in control mode (see the “CONTROL MODE”
                     section).  Given twice (**-CC**) disables echo.
       **-c ***shell-command*
                     Execute *shell-command* using the default shell.  If
                     necessary, the **tmux **server will be started to
                     retrieve the **default-shell **option.  This option is
                     for compatibility with *sh*(1) when **tmux **is used as a
                     login shell.
       **-D            **Do not start the **tmux **server as a daemon.  This also
                     turns the **exit-empty **option off.  With **-D**, *command*
                     may not be specified.
       **-f ***file*       Specify an alternative configuration file.  By

## Passage 2
- locator: "document body"

> **capture-pane **[**-aeFHLpPRqCJMN**] [**-b ***buffer-name*] [**-E ***end-line*] [**-S**
               *start-line*] [**-t ***target-pane*]
                     (alias: **capturep**)
               Capture the contents of a pane.  If **-p **is given, the
               output goes to stdout, otherwise to the buffer specified
               with **-b **or a new buffer if omitted.  If **-a **is given, the
               alternate screen is used, and the history is not
               accessible.  If no alternate screen exists, an error will
               be returned unless **-q **is given.  Similarly, if the pane is
               in a mode, **-M **uses the screen for the mode.  If **-e **is
               given, the output includes escape sequences for text and

## Claim

Supports the claims in `../findings.yaml` that cite `man7-org-tmux-1`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
