# n8n-merge-node

- title: n8n Merge node
- publisher: n8n
- url: https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.merge
- raw_sha256: adab1f06d816d833a1de79423a1ed7713e9702349027c713c72b41349975144f

## Passage 1
- locator: "Clash Handling"

> - **When Field Values Clash**: Choose which input to prioritize, or choose- **Always Add Input Number to Field Names**to keep all fields and values, with the input number appended to the field name to show which input it came from. - **Merging Nested Fields**- **Deep Merge**: Merge properties at all levels of the items, including nested objects. This is useful when dealing with complex, nested data structures where you need to ensure the merging of all levels of nested properties. - **Shallow Merge**: Merge properties at the top level of the items only, without merging nested objects. This is useful when you have flat data structures or when you only need to merge top-level properties without worrying about nested properties.

## Passage 2
- locator: "Node version 2"

> - **Breaking**: n8n redesigned the node. Most node version 1 modes don't exist in node version 2. - **Added**:- **Combine**mode, with merge by fields, by position, and all possible combinations, and- **Choose Branch**mode. - **Added**:- **Options**, with- **Clash Handling**,- **Fuzzy Compare**,- **Disable Dot Notation**,- **Multiple Matches**, and- **Include Any Unpaired Items**. - **Removed**: the modes- **Keep Key Matches**,- **Merge By Index**,- **Merge By Key**,- **Multiplex**,- **Pass-Through**,- **Remove Key Matches**, and- **Wait**.

## Passage 3
- locator: "Combine"

> Combine data from two inputs. Select an option in **Combine By** to determine how you want to merge the input data. From node version 3, **Position** can combine up to 10 inputs.

## Claim

The Merge node waits for all inputs and combines streams by append or field matching.

## Stop

Covers only what the passages above state; pricing, current limits and anything beyond the quoted text are not established by this source.
