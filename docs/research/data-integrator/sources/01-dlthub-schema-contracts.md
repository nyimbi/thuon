# Extract — 01-dlthub-schema-contracts.html

- source id: `dlthub-com-docs-general-usage-schema-contracts`
- raw sha256: `5f68fcf39f04e01b1c4cb057ea4aeeac80feddd045ed978c21467671b71c4594`
- conversion: trafilatura
- provenance: generated mechanically during the 2026-12-12 protocol restructure; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "body"

> [View Markdown](/docs/general-usage/schema-contracts.md)
Schema contract
dlt will evolve the schema at the destination by following the structure and data types of the extracted data. There are several modes
that you can use to control this automatic schema evolution, from the default modes where all changes to the schema are accepted to
a frozen schema that does not change at all.
Consider this example:
@dlt.resource(schema_contract={"tables": "evolve", "columns": "freeze"})
def items():
    ...
This resource will allow new tables (both nested tables and [tables with dynamic names](/docs/gene

## Passage 2
- locator: "body"

> [View Markdown](/docs/general-usage/schema-contracts.md)
Schema contract
dlt will evolve the schema at the destination by following the structure and data types of the extracted data. There are several modes
that you can use to control this automatic schema evolution, from the default modes where all changes to the schema are accepted to
a frozen schema that does not change at all.
Consider this example:
@dlt.resource(schema_contract={"tables": "evolve", "columns": "freeze"})
def items():
    ...
This resource will allow new tables (both nested tables and [tables with dynamic names](/docs/gene

## Claim

Supports the claims in `../findings.yaml` that cite `dlthub-com-docs-general-usage-schema-contracts`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
