# Extract - 19-t3code-terminal-manager-ts.ts

- source id: `raw-githubusercontent-com-pingdotgg-t3code-main-apps-server-src-terminal-manager-ts`
- raw sha256: `052acf2b37a8ae74b6839362daaa7384ac5e8bc4bf318e20bfc198c9ba5de25f`
- conversion: trafilatura (markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "document body"

> // flags. A 1049 round trip preserves the main cursor, text, and scrollback.
const INHERITED_INPUT_RESET =
  "\u001b[?1049h\u001b[<100u\u001b[=0;1u\u001b[?1049l" +
  "\u001b[?1;9;66;67;1000;1002;1003;1004;1005;1006;1015;2004l" +
  "\u001b[?25;1035;1036h\u001b[<100u\u001b[=0;1u\u001b[>4m";

function neutralizeInheritedHistory(history: string, maxLines: number, maxBytes: number): string {
  // Scan exactly the cold replay window, reserving the entire longest reset so
  // neither the server nor the client can trim away the entry after we choose its exit.
  const resetBytes = history.includes("\u001b")
    ? Buffer.byteLength(INHERITED_INPUT_RESET + "\u001b7\u001b[?1049l")
    : 0;
  history = new BoundedTerminalHistory(

## Passage 2
- locator: "document body"

> // Interactive shells ignore SIGTERM but pass SIGHUP to their background jobs, skipping nohup'd and disowned ones.
      // Windows ignores the signal and node-pty kills the whole tree there.
      if (platform !== "win32") {
        yield* Effect.sync(() => {
          try {
            process.kill("SIGHUP");
          } catch {
            // The SIGTERM below reports a shell that can no longer be signalled.
          }
        });
      }
      const terminated = yield* Effect.try({
        try: () => process.kill("SIGTERM"),
        catch: (cause) =>

## Claim

Supports the claims in `../findings.yaml` that cite `raw-githubusercontent-com-pingdotgg-t3code-main-apps-server-src-terminal-manager-ts`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
