# Extract - 43-bwrap-manpage.html

- source id: `man-archlinux-org-bwrap-1`
- raw sha256: `708f56eed930f9a0b524fd79b8d9db92c4c35eb246646c4b0fab0812d7e68de7`
- conversion: trafilatura (markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "DESCRIPTION"

> **bwrap** is an unprivileged low-level sandboxing tool. You are
    unlikely to use it directly from the commandline, although that is
  possible.

It works by creating a new, completely empty, filesystem namespace where the root is on a tmpfs that is invisible from the host, and which will be automatically cleaned up when the last process exits. You can then use commandline options to construct the root filesystem and process environment for the command to run in the namespace.

By default, **bwrap** creates a new mount namespace for the
    sandbox. Optionally it also sets up new user, ipc, pid, network and uts
    namespaces (but note the user namespace is required if bwrap is not run as
    root). The application in the sandbox can be made to run with a different

## Passage 2
- locator: "DESCRIPTION"

> If needed (e.g. when using a PID namespace) **bwrap** is
    running a minimal pid 1 process in the sandbox that is responsible for
    reaping zombies. It also detects when the initial application process (pid
    2) dies and reports its exit status back to the original spawner. The pid 1
    process exits to clean up the sandbox when there are no other processes in
    the sandbox left.

# OPTIONS

When options are used multiple times, the last option wins, unless otherwise specified.

An empty string is not a valid path, so options that take a path reject it with an error.

General options:

## Claim

Supports the claims in `../findings.yaml` that cite this source.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
