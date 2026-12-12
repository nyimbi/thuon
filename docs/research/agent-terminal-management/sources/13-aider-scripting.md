# Extract - 13-aider-scripting.html

- source id: `aider-chat-scripting`
- raw sha256: `674663a6c4c155a1d061ad522d970e45b0ce98774d9bb22a624d3bb6e7eb59d6`
- conversion: trafilatura (markdown)
- provenance: generated during the 2026-12-12 protocol capture; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "..."

> The python scripting API is not officially supported or documented, and could change in future releases without providing backwards compatibility.

## Passage 2
- locator: "Command line"

> Aider takes a `--message` argument, where you can give it a natural language instruction.
It will do that one thing, apply the edits to the files and then exit.
So you could do:

```
aider --message "make a script that prints hello" hello.js
```
Or you can write simple shell scripts to apply the same instruction to many files:

```
for FILE in *.py ; do
    aider --message "add descriptive docstrings to all the functions" $FILE
done
```

## Claim

Supports the claims in `../findings.yaml` that cite `aider-chat-scripting`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
