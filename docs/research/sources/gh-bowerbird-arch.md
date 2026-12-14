# gh-bowerbird-arch

- title: Bowerbird ARCHITECTURE.md
- publisher: Bowerbird
- url: https://raw.githubusercontent.com/jolovicdev/bowerbird/main/ARCHITECTURE.md
- raw_sha256: b4a5186bf33390b574716a046501d1f0df97c9b00ad1e1f95d767c8ac247c6e1

## Passage 1
- locator: "Answering a question"

> 1. `retrieve::rank` searches by keyword (FTS5, BM25) and, once vectors exist, by meaning (EmbeddingGemma vectors, scored against every stored vector), and fuses the two lists by weighted reciprocal rank. The best hit of each source among the candidates is kept even outside the top 8. 2. `retrieve::gather` picks passages within a character budget: the hits, then their neighbors in the same section. When no keyword matches, an overview of every source fills the room the nearest passages by meaning leave, which serves both "Summarize the key points" and questions worded unlike the sources. Deep search lets the model pick whole sections from the outline first (`ask::pick_sections`). 3. `ask::prompt` labels each passage with its source letter and position (`B12`) and asks the model, through `genai`, to cite as `[[B12|exact words]]`. Any provider genai supports works; nothing in the prompt or the checks depends on one. 4. The answer streams to the browser over server-sent events. `cite::Parser` pulls citation markers out of the stream, and `ask::resolve` checks each quote with `cite::verify` against the cited passage, then the rest of the same source. The check compares letters and digits only, since PDF text layers split words unpredictably, and limits how much an ellipsis may skip.

## Passage 2
- locator: "Adding a source"

> 1. The file, link or text is checked (`notebook::check_file`) and stored in `sources/`. Links are fetched once by `web::fetch`; a YouTube link becomes its caption track (`youtube`), a link to a PDF becomes the PDF. 2. `Notebook::extract` turns it into a `Doc`: text with page boundaries and a heading tree. PDFs go through PDFium (`pdf`), Word and EPUB through their zip packages (`zipdoc`), web pages through a readability pass (`web`), recordings through their transcript (`transcript`). 3. `chunk` splits the text into passages that never cross a section boundary, and `index` stores them in SQLite with an FTS5 index. The source is searchable as soon as this finishes. 4. Background jobs in the server fill in what takes longer: vectors for search by meaning (`server::embedding`, `embed`), OCR for scanned PDFs (`server::scans`, `ocr`), transcripts for recordings (`server::speech`, `speech::listen`). OCR text and transcripts are written beside the source in `sources/`, so they survive an index rebuild; vectors live in the index and are filled in again after one.

## Passage 3
- locator: "Notebooks are folders"

> A notebook is a folder of plain files (layout in the README). `notebook.toml` lists the sources with their letters; the originals sit in `sources/`, notes are Markdown, conversations are JSON lines. `.bowerbird/index.sqlite` is a cache built from those files and rebuilt when it is missing or from another version (`index::VERSION`).

## Claim

Bowerbird architecture: notebooks as plain folders with an FTS5+vector index and citation verification.

## Stop

Covers only what the passages above state; anything beyond the quoted text is not established by this source.
