# KB structure: Semantica + NVIDIA Auto Ontology — utility review

Question (2026-12-15): how should the KB be structured so a punter's
scattered material — emails, messages, web clips from the extension,
documents, invoices — connects up and becomes understandable? Two
reference implementations reviewed by cloning: `semantica-agi/semantica`
and `NVIDIA/auto-ontology`.

## What they are

**Semantica** (MIT, Python ≥3.11.5, ~233k LOC in-package): enterprise
graph-native semantic infrastructure. Pipeline: ingest (files/web/DBs/
cloud/streams/repos/email/MCP) → parse → normalize → split
(entity/relation/graph-aware chunkers) → extract (NER, relations,
events, triplets, coreference) → conflict detection → dedup/entity
resolution/merging → KG construction with **bi-temporal facts** →
ontology (OWL/SHACL/SKOS gen+validate) → reasoning (Rete/Datalog/SPARQL)
→ provenance (W3C PROV-O) → context graphs/decision recorder/policy.
Polyglot storage (RDF + LPG), MCP server, explorer UI, PyPI available.
Dependencies are heavy (pandas, scikit-learn, rdflib, networkx, grpc…).

**NVIDIA Auto Ontology** (Apache-2.0, Python ≥3.12, ~188k LOC):
drafts an ontology from *structured-data metadata* (schemas, query
history), reconciles business definitions across systems (metrics,
entities, relationships, calculations, provenance, trust), certifies
via expert edits, serves context via MCP/CLI/API, and is judged on
text-to-SQL eval lift (BEAVER/BIRD-Interact #1). Ships as a
Docker/Postgres/FastAPI stack aimed at data teams; first use case is
structured analytics, unstructured explicitly a future expansion.

## Fit to Thuon

Thuon's KB is the opposite corpus shape from Auto Ontology's target:
unstructured, messy, single-user documents — not governed schemas.
Its pipeline ideas transfer; its platform doesn't (Python 3.12 floor
vs Thuon's 3.11, Postgres/Docker stack, NVIDIA-key assumptions,
text-to-SQL core). Semantica *is* built for exactly Thuon's corpus
shape, but at 233k LOC it's a second platform inside the first:
wholesale adoption would import its dependency weight and storage
model wholesale, against the lean-store architecture just enacted.
**Both: adopt designs clean-room (MIT/Apache permit reuse with
attribution; coupling is the blocker, not licence), port algorithms
only where deterministic.** Neither gets imported as a dependency.

## Target KB structure (what "connected" should mean here)

```
sources (email/message/clip/doc/invoice)
  → chunks        [have: text, lines, sha, ingested_at+origin, superseded]
  → entities      [have: typed mentions]  + aliases/resolution  ← Semantica dedup
  → events        [missing: issued/paid/meeting/deadline linking entities+dates+chunk]
  → relations     [have: extracted + conflicts]  + certification ← Auto-Ontology
  → temporal      [transaction time have; valid/doc-date missing] ← Semantica bitemporal
  → context       [chat retrieves chunks; missing: entity-neighbourhood assembly]
```

The punter's real questions are connective: *"the invoice in my email —
did I pay it, and what's it for?"*, *"everything mentioning Dr. X
across clinic letters, messages and the invoice"*, *"what did this
contract say in March vs now"*. Chunk-similarity retrieval alone
answers none of these well; entities+events+dates do.

## Selective adoptions (ranked by utility ÷ cost for Thuon)

1. **Entity resolution / alias merging** (Semantica deduplication) — the
   highest-value gap. Same person/org appears as Gmail display name,
   invoice header, WhatsApp handle, email address. Today mentions key
   on exact name string. Add `entity_aliases` (alias → canonical id),
   deterministic matchers (shared email/phone, name-similarity above
   threshold), `merge_entities` + suggested-merges surfacing in
   `knowledge_graph` cap. Without this the graph fragments per source.
2. **Bi-temporal doc dates** (Semantica BiTemporalFact): extract
   document date (email Date header, invoice date, message timestamp —
   mostly already present as source metadata at ingest) into chunk
   `valid_from`; `as_of(date)` query mode returning the chunk versions
   + events current at that date. Superseded already gives transaction
   time; this adds valid time.
3. **Event extraction + cross-source linking** (Semantica
   semantic_extract events; Auto-Ontology concept grounding): events
   table linking entities + date + chunk for issued/paid/meeting/
   deadline patterns; specifically invoice-email ↔ `finance_ledger`
   transaction matching by amount+date+counterparty (the punter's
   canonical "did I pay it?" join). Deterministic patterns first.
4. **Sentence-aware chunking upgrade** (Semantica split): current
   windows cut by word offset mid-sentence/list. Bound windows at
   sentence boundaries (entity/relation-aware splitting is overkill;
   sentence-boundary is the 80% win and protects relation extraction).
5. **Certified relations** (Auto-Ontology certification loop):
   relation extraction confidence exists; add `certified` flag +
   user confirm/reject via cap method; chat context assembly prefers
   certified relations. Cheap, and turns the graph from extracted
   exhaust into trusted substrate.
6. **Context assembly upgrade** (Semantica context graph idea, scoped):
   notebook chat context gains a compact "entity neighbourhood" block
   (key certified relations for entities in retrieved chunks) beside
   the chunk excerpts. Measure with a small golden-question eval set
   (Auto-Ontology's eval-lift discipline, pocket-sized): ~20 questions
   with expected sources, run before/after, keep the gain.
7. **Definition glossary** (Auto-Ontology's reconciled definitions,
   notebook-scale): canonical definitions for recurring terms/metrics
   ("runway", "active client") stored once, injected into finance/
   strategy prompts. Small table + cap methods; prevents the same
   concept meaning three things across caps.

Explicitly not adopted: Semantica wholesale (storage/reasoning/OWL
stack, dependency weight), its graph DBs/Kafka/cloud ingestors,
Auto-Ontology's Postgres/FastAPI/text-to-SQL stack and Python 3.12
floor, SHACL/Rete/Datalog reasoning (conflict surfacing + human
certification covers the single-user need), PROV-O export (nice-to-have
portability, no consumer yet).

## Sequencing

1. Entity aliases + merge suggestions (S–M) — unblocks graph coherence.
2. Doc-date extraction + `as_of` (S) — mostly metadata threading.
3. Events + invoice↔ledger linking (M) — the punter's killer join.
4. Sentence-boundary chunking (S) — do before next bulk import.
5. Certified relations + context assembly + golden eval set (M).
6. Glossary (S) — fold into finance/strategy prompts opportunistically.
