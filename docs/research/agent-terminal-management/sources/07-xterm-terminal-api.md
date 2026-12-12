# Extract - 07-xterm-terminal-api.html

- source id: `xtermjs-org-terminal-api`
- raw sha256: `65835d20557b468678b96d18088ecdd0eeaa0c5b61d3b3b238366a5a70b24bea`
- conversion: trafilatura (markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "onBell"

> `IDisposable` to stop listening.### onData

• **onData**: *IEvent‹string›*

*Defined in xterm.d.ts:943*

Adds an event listener for when a data event fires. This happens for
example when the user types or pastes into the terminal. The event value
is whatever `string` results, in a typical setup, this should be passed
on to the backing pty.

** returns** an 

`IDisposable` to stop listening.### onKey

## Passage 2
- locator: "onBell"

> `IDisposable` to stop listening.### onResize

• **onResize**: *IEvent‹object›*

*Defined in xterm.d.ts:983*

Adds an event listener for when the terminal is resized. The event value contains the new size.

** returns** an 

`IDisposable` to stop listening.### onScroll

• **onScroll**: *IEvent‹number›*

## Claim

Supports the claims in `../findings.yaml` that cite `xtermjs-org-terminal-api`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
