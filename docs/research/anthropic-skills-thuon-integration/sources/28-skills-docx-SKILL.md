# Extract - 28-skills-docx-SKILL.md

- source id: `skills-docx-skill`
- raw sha256: `895d5aa6c4cd98e4aed4c995d846f056f3549086e79bcd6617afea6014f82288`

## Passage 1
- locator: "body"

> ---
name: docx
description: "Use this skill whenever the user wants to create, read, edit, or manipulate Word documents (.docx files) or Word templates (.dotx files). Triggers include: any mention of 'Word doc', 'word document', '.docx', '.dotx', or requests to produce professional documents with formatting like tables of contents, headings, page numbers, or letterheads. Also use when extracting or reorganizing content from .docx or .dotx files, inserting or replacing images in documents, performing find-and-replace in Word files, working with tracked changes or comments, or converting content

## Passage 2
- locator: "body"

> | Task | Approach |
|---|---|
| **Create** a new document | Write a `docx` (npm) script — see gotchas below |
| **Edit** an existing document | unpack → edit `word/document.xml` → `zip` (docx-js cannot open existing files) |
| **Read** content | `pandoc -t markdown file.docx` |

## Claim

Supports the claims in `../findings.yaml` that cite `skills-docx-skill`.

## Stop

This extract covers only the quoted passages.
