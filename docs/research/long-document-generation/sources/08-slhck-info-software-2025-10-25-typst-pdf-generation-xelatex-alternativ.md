# Extract — 08-slhck-info-software-2025-10-25-typst-pdf-generation-xelatex-alternativ.html

- source id: `slhck-info-software-2025-10-25-typst-pdf-generation-xelatex-`
- raw sha256: `def122306d33957065fb8fcdc7aa5a119398e669f0a485070de1acbfae9a6c88`
- conversion: trafilatura
- provenance: generated mechanically during the 2026-12-12 protocol restructure; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "body"

> Typst with Pandoc: A Modern, Fast Alternative to (Xe)LaTeX for PDF Generation
For years, I’ve been using XeLaTeX to generate professionally formatted PDFs. Either for scientific papers, or from Markdown sources using [Pandoc](https://pandoc.org/) for things like technical documentation or company-internal notes. I like XeLaTeX over “plain” LaTEx in particular for its native support of system fonts. But I’ve always been frustrated with LaTeX’s compilation speed. Even for medium-sized documents, waiting several seconds for each rebuild adds up quickly, especially when iterating on content where 

## Passage 2
- locator: "Windows"

> winget install --id=Typst.Typst
Linux users will have to decide whether they use:
- A [packaged source](https://repology.org/project/typst/versions)(notably it does not include Debian/Ubuntu)
- A [snap source](https://snapcraft.io/typst)
- cargo install --locked typst-cli(requires Rust toolchain, e.g.- apt install cargoon Debian/Ubuntu)
- Or a standalone binary from the [GitHub release page](https://github.com/typst/typst/releases)
Using Typst with Pandoc
The beauty of Pandoc’s Typst support is how simple the migration is. Instead of generating LaTeX and compiling with XeLaTeX, Pandoc generate

## Claim

Supports the claims in `../findings.yaml` that cite `slhck-info-software-2025-10-25-typst-pdf-generation-xelatex-`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
