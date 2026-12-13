# sdk-meltano-discovery-docs

- title: Meltano SDK — Catalog Discovery
- publisher: Meltano
- url: https://sdk.meltano.com/en/latest/implementation/discovery.html
- raw_sha256: 2b3ef6e9d3c2912c70d59473d7bf1efe025d0da58826c1829fef2bdd438b3b5f

## Passage 1
- locator: "(top)"

> - <a href="../reference.html" class="reference internal">Classes Reference</a>☐ <span class="icon">![](data:image/svg+xml;base64,PHN2Zz48dXNlIGhyZWY9IiNzdmctYXJyb3ctcmlnaHQiIC8+PC9zdmc+)</span> - <a href="../classes/singer_sdk.Tap.html" class="reference internal">singer_sdk.Tap</a> - <a href="../classes/singer_sdk.Target.html" class="reference internal">singer_sdk.Target</a> - <a href="../classes/singer_sdk.InlineMapper.html" class="reference internal">singer_sdk.InlineMapper</a> - <a href="../classes/singer_sdk.sql.SQLTap.html" class="reference internal">singer_sdk.sql.SQLTap</a> - <a href="../classes/singer_sdk.sql.SQLTarget.html" class="reference internal">singer_sdk.sql.SQLTarget</a> - <

## Passage 2
- locator: "Catalog Discovery<a href="#catalog-discovery" class="headerlink" title="Link to "

> - <span class="pre">`Stream.schema`</span> - The JSON Schema definition of each stream, provided either directly as a Python <span class="pre">`dict`</span>, or through a <a href="../guides/schema-sources.html" class="reference internal"><span class="std std-doc"><span class="pre"><code class="docutils literal notranslate">StreamSchema</code></span></span></a> descriptor with a schema source.

## Claim

In the Meltano SDK, discovery emits a catalog built from Tap.discover_streams() and each Stream's JSON schema — the two developer inputs that drive sync.

## Stop

Covers only what the passages above state; pricing, maintenance cadence and completeness beyond the quoted text are not established by this source.
