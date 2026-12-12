# Extract - 06-conpty-devblog.html

- source id: `devblogs-microsoft-com-conpty`
- raw sha256: `60c0eaee93cd539b1b16e5599e6e88608361658801f46258fc6d17339097ce19`
- conversion: trafilatura (markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "The ConPTY API and how to use it"

> VOID WINAPI ClosePseudoConsole(_In_ HPCON hPC);
```
The ConPTY API above essentially exposes three new functions:

- `CreatePseudoConsole(size, hInput, hOutput, dwFlags, phPC)`- Creates a pty with dimensions of `w`columns and`h`rows of characters using pipes created by the caller:- `size`: Width and Height (in chars) of the ConPTY buffer
- `hInput`: For writing input to the PTY, encoded as UTF-8, text/VT sequences
- `hOutput`: For reading the output from the PTY, encoded as UTF-8, text/VT sequences
- `dwFlags`: Possible values:- `PSEUDOCONSOLE_INHERIT_CURSOR`: The created ConPTY will attempt to inherit the cursor position of the parent Terminal application
 
- `phPC`: handle to a Console reference for the cerated ConPty

## Passage 2
- locator: "The ConPTY API and how to use it"

> HRESULT WINAPI CreatePseudoConsole(
                                _In_ COORD size,        // ConPty Dimensions
                                _In_ HANDLE hInput,     // ConPty Input
                                _In_ HANDLE hOutput,    // ConPty Output
                                _In_ DWORD dwFlags,     // ConPty Flags
                                _Out_ HPCON* phPC);     // ConPty Reference
// Resizes the given ConPTY to the specified size, in characters.
HRESULT WINAPI ResizePseudoConsole(_In_ HPCON hPC, _In_ COORD size);
// Closes the ConPTY and all associated handles. Client applications attached 
// to the ConPTY will also terminated. 
VOID WINAPI ClosePseudoConsole(_In_ HPCON hPC);
```
The ConPTY API above essentially exposes three new functions:

## Claim

Supports the claims in `../findings.yaml` that cite `devblogs-microsoft-com-conpty`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
