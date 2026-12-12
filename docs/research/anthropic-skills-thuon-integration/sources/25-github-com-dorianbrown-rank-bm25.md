# Extract — 25-github-com-dorianbrown-rank-bm25.html

- source id: `github-com-dorianbrown-rank-bm25`
- raw sha256: `051ce8ef6502e61706816f73876b21a87eed65999706d659d4b6e0fea7c958d7`
- conversion: trafilatura
- provenance: generated mechanically during the 2026-12-12 protocol restructure; passages are verbatim from the stored markdown conversion.

## Passage 1
- locator: "body"

> A collection of algorithms for querying a set of documents and returning the ones most relevant to the query. The most common use case for these algorithms is, as you might have guessed, to create search engines.
So far the algorithms that have been implemented are:
- Okapi BM25
- BM25L
- BM25+
- BM25-Adpt
- BM25T
These algorithms were taken from [this paper](http://www.cs.otago.ac.nz/homepages/andrew/papers/2014-2.pdf), which gives a nice overview of each method, and also benchmarks them against each other. A nice inclusion is that they compare different kinds of preprocessing like stemming v

## Passage 2
- locator: "<rank_bm25.BM25Okapi at 0x1047881d0>Note that this package doesn't do any text p"

> The only requirements is that the class receives a list of lists of strings, which are the document tokens.
Now that we've created our document indexes, we can give it queries and see which documents are the most relevant:
query = "windy London"
tokenized_query = query.split(" ")
doc_scores = bm25.get_scores(tokenized_query)

## Claim

Supports the claims in `../findings.yaml` that cite `github-com-dorianbrown-rank-bm25`.

## Stop

This extract covers only the quoted passages; it does not attest to the rest of the document.
