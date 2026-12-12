# Extract - 05-node-pty-readme.md

- source id: `raw-githubusercontent-com-microsoft-node-pty-main-readme-md`
- raw sha256: `e2be297b0919196300e637fd2efb0cd039ee7f994515f45a0dd8eac112ec1eaf`
- conversion: verbatim (already markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "node-pty"

> `forkpty(3)` bindings for node.js. This allows you to fork processes with pseudoterminal file descriptors. It returns a terminal object which allows reads and writes.

This is useful for:

- Writing a terminal emulator (eg. via [xterm.js](https://github.com/sourcelair/xterm.js)).
- Getting certain programs to *think* you're a terminal, such as when you need a program to send you control sequences.

`node-pty` supports Linux, macOS and Windows. Windows support is possible by utilizing the [Windows conpty API](https://blogs.msdn.microsoft.com/commandline/2018/08/02/windows-command-line-introducing-the-windows-pseudo-console-conpty/) on Windows 1809+.

> **Note:** Support for the `winpty` library has been removed. Windows 10 version 1809 (build 18309) or later is now required.

## Passage 2
- locator: "Example Usage"

> ptyProcess.onData((data) => {
  process.stdout.write(data);
});

ptyProcess.write('ls\r');
ptyProcess.resize(100, 40);
ptyProcess.write('ls\r');
```

## Real-world Uses

`node-pty` powers many different terminal emulators, including:

- [Microsoft Visual Studio Code](https://code.visualstudio.com)

## Claim

Supports the claims in `../findings.yaml` that cite this source.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
