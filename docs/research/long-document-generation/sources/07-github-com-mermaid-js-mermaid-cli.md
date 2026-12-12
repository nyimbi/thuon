# Extract — 07-github-com-mermaid-js-mermaid-cli.html

- source id: `github-com-mermaid-js-mermaid-cli`
- raw sha256: `0475daeb1e99e8e6a998f4e9a5daff2a8f6587e4b926927ec606ceaf8b1e3df7`
- conversion: trafilatura
- provenance: generated mechanically during the 2026-12-12 protocol restructure; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "body"

> This is a command-line interface (CLI) for [mermaid](https://mermaid.js.org/). It takes a mermaid definition file as input and generates an SVG/PNG/PDF file as output. There's basic support for converting mermaid code blocks embedded within Markdown files.
npm install -g @mermaid-js/mermaid-cliConvert Mermaid mmd Diagram File To SVG
mmdc -i input.mmd -o output.svgNote
See
[Alternative installations](#alternative-installations)if you don't want to install the package globally.Locate how to call the mmdc executable for your preferred method i.e. Docker, Yarn, NPM, local install, etc.
mmdc -i inp

## Passage 2
- locator: "Mermaid with custom title/desc"

> ![My description here](./readme-3.svg "My title here")You can easily pipe input from stdin. This example shows how to use a heredoc to send a diagram as stdin to mermaid-cli (mmdc).
cat << EOF  | mmdc --input -
    graph TD
    A[Client] --> B[Load Balancer]
EOFmmdc -hdocker pull minlag/mermaid-clior pull from Github Container Registry
docker pull ghcr.io/mermaid-js/mermaid-cli/mermaid-clior e.g. version 8.8.0
docker pull minlag/mermaid-cli:8.8.0The container looks for input files in /data. So for example, if you have a
diagram defined on your system in /path/to/diagrams/diagram.mmd, you can u

## Claim

Supports the claims in `../findings.yaml` that cite `github-com-mermaid-js-mermaid-cli`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
