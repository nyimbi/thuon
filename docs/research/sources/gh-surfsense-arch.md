# gh-surfsense-arch

- title: SurfSense search architecture
- publisher: SurfSense
- url: https://raw.githubusercontent.com/MODSetter/SurfSense/main/docs/architecture/search.md
- raw_sha256: f3789580781457b53d79aa4986a95de2020805858f963bdf0690c6d2c943270a

## Passage 1
- locator: "How it ranks"

> 1. **Embed the query** with the active embedding index's model, the one ingest wrote with, adding the spec's query prefix if it has one (bge-small has none). The import is lazy, so onnxruntime and the model load on the first query rather than when the API starts. With no index chosen yet, `retrieve()` raises the same `embedding_not_chosen` error the routes answer `409` with. 2. **Keyword leg.** The query is split into terms by the index's own tokenizer, each quoted against FTS5's query grammar and joined with `OR` to keep recall wide. `chunks_fts` is matched, joined to `chunks` and `documents` for the workspace and document filters, and the best 20 by BM25 are kept. Each candidate then scores the fraction of the query's distinct terms it matched, one further lookup per term. 3. **Vector leg.** A sqlite-vec nearest-neighbour search over the active index's vector table, `chunk_vectors`, takes the 20 closest chunks of the workspace or the scope. It sits in its own CTE, as vec0 requires, with `rowid IN (the chunks of the workspace or scope)` beside `MATCH` and `k`: sqlite-vec 0.1.9 applies that filter before it takes `k`, so another workspace or an unticked folder can never crowd a scope's chunks out. It proposes those chunks and does not score them. 4. **Blend.** `w × semantic + (1 − w) × keyword` over the union, where `w` is the active spec's `semantic_weight`, 0.65 for bge-small, cut to `top_k` with cosine breaking a tie. Semantic strength is each candidate's own cosine similarity, floored at zero, measured here for the whole union rather than taken from the vector leg ([ADR 0033](../adr/0033-every-candidate-is-scored-on-its-own-cosine.md)). A candidate the keyword leg is missing contributes nothing from it, that absence being a measurement.

## Passage 2
- locator: "Known gaps"

> - A question in one language does not find its answer in another. Cosine alone puts the answering passage in the top 5 for 1 of 8 such queries, and the blend for 2 of 8: bge-small is English-only, so no ranking recovers it. Same-language retrieval is unaffected, at 100% in all four non-English slices. A multilingual embedder is the fix, designed in the [retrieval proposal](../proposals/retrieval.md). - FTS5's tokenizer keeps a Japanese or Chinese clause as one token, so the keyword leg finds nothing in those scripts and the blend runs on meaning alone there. `trigram` would segment them at the cost of what BM25 means everywhere else ([ADR 0032](../adr/0032-one-tokenizer-for-index-and-question.md)).

## Passage 3
- locator: "How it ranks"

> Both legs decide the order, and both score on a scale that means the same thing from one query to the next, so a leg with nothing to say adds nothing. That is what keeps a keyword match honest: a chunk matching one term of five is weak whatever BM25 says about it, so no stopword list is needed. It holds because a term is a word: [`shared/tokenizer.py`](../../surfsense_local/backend/shared/tokenizer.py) states the one rule that splits both the index and the question, and keeps a combining mark inside its word so Devanagari is not cut into letters ([ADR 0032](../adr/0032-one-tokenizer-for-index-and-question.md)). A paraphrase that shares no words with its passage still arrives through the vector leg. There is no reranker.

## Claim

SurfSense search blends BM25 top-20 and sqlite-vec top-20 with no reranker; semantic weight 0.65 for bge-small.

## Stop

Covers only what the passages above state; anything beyond the quoted text is not established by this source.
