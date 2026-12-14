# gh-lilbee-arch

- title: Lilbee engine architecture
- publisher: Lilbee
- url: https://raw.githubusercontent.com/tobocop2/lilbee/main/docs/architecture.md
- raw_sha256: 9dfd8362e68b4c6b5d09c4a93aa178d4fc74f88f9544ec7e2e0186a6079888b0

## Passage 1
- locator: "System overview"

> subgraph Core INGEST[Ingestion Engine] VISION[Vision OCR] CONCEPT[Concept Graph] SEARCH[Search Pipeline] WIKI[Wiki Layer] GEN[LLM Generation] PROV[Provider Abstraction] end

## Passage 2
- locator: "System overview"

> subgraph Storage LANCE[(LanceDB: chunks + wiki + concepts)] DOCS[documents/] WIKIDIR[wiki/] CONF[config.toml] end

## Passage 3
- locator: "System overview"

> INGEST --> LANCE & DOCS INGEST --> VISION INGEST --> CONCEPT CONCEPT --> LANCE VISION --> PROV SEARCH --> LANCE SEARCH --> CONCEPT SEARCH --> GEN WIKI --> LANCE & WIKIDIR WIKI --> GEN GEN --> PROV PROV --> FLEET & SDK INGEST --> HF ```

## Claim

Lilbee engine architecture places reranking after hybrid retrieval in its local inference fleet.

## Stop

Covers only what the passages above state; anything beyond the quoted text is not established by this source.
