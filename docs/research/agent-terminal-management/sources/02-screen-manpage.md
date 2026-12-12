# Extract - 02-screen-manpage.html

- source id: `man7-org-screen-1`
- raw sha256: `fb5e0e5dd68c228ea1729248c4596cc5c46563b93bbb90d5569ef808355b672a`
- conversion: trafilatura (markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "document body"

> terminate *screen* and all the processes it contains. Autodetach is
       on by default.
       **autonuke [ on | off ]**
       Sets whether a clear screen sequence should nuke all the output
       that has not been written to the terminal. See also obuflimit.
       **backtick ***id lifespan autorefresh cmd args...*
       **backtick ***id*
       Program the backtick command with the numerical id *id*.  The output
       of such a command is used for substitution of the %` string
       escape. The specified *lifespan* is the number of seconds the output
       is considered valid. After this time, the command is run again if
       a corresponding string escape is encountered.  The *autorefresh*

## Passage 2
- locator: "document body"

> **C-a h              **(hardcopy)        Write a hardcopy
                                            of the current
                                            window to the file
                                            hardcopy.*n*.
       ────────────────────────────────────────────────────────
       **C-a H              **(log)             Begins/ends
                                            logging of the
                                            current window to
                                            the file
                                            screenlog.*n*.
       ────────────────────────────────────────────────────────
       **C-a i,             **(info)            Show info about

## Claim

Supports the claims in `../findings.yaml` that cite `man7-org-screen-1`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
