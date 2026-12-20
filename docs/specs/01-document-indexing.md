# 01 · Stage 1: document processing and indexing

Paper section: *Stage 1, document processing and indexing*. This stage turns an
uploaded treaty PDF into retrievable chunks. Each chunk knows exactly where it
sits in the treaty, and indexing refuses to proceed if any text was lost.

## Modules

| Module | Responsibility |
|--------|----------------|
| `utils/treaty_structure.py` | Reads the PDF as one continuous heading stream and builds the treaty outline |
| `utils/pdf_parser.py` | Turns the outline into one LangChain `Document` per provision |
| `rag/chunker.py` | Splits provisions into chunks (`hierarchical` is now a real strategy) |
| `rag/chunk_coverage.py` | Proves the chunks keep every non-whitespace character of every provision |
| `rag/evidence_scope.py` | Attaches location metadata to chunks (`attach_chunk_locations`). Its scope-check helpers are used from stage 3 onward |
| `rag/bm25.py` | Keyword tokenizer that keeps legal identifiers intact |
| `rag/embeddings.py` | Loads the embedding model from the local cache first |
| `rag/pipeline.py`, `rag/enhanced_pipeline.py` | Indexing gate, candidate pool size, retriever rebuild |
| `backend/routes/databases.py` | Upload endpoint: keeps PDFs and returns 422 on coverage failure |

## 1. Treaty outline (`treaty_structure.parse_pages`)

* Headings are matched by `HEADING`: `TITLE | PART | CHAPTER | MODULE | SECTION |
  ANNEX | SCHEDULE | ARTICLE` followed by a number. Numbers may be arabic with
  dots or dashes (`4.2`, `13-1`), roman, a single letter, or carry `bis/ter/quater`.
* Levels: `TITLE/PART/ANNEX/SCHEDULE = 0`, `CHAPTER/MODULE = 1`, `SECTION = 2`,
  `ARTICLE = 3`. A heading stays active until the next heading, **across page
  breaks**. A paragraph at the top of page *n + 1* still belongs to the Article
  that started on page *n*.
* A heading split over a page break (`CHAPTER` at the end of one page, `3` at the
  top of the next) is rejoined. Page furniture (page numbers, running headers) is
  dropped.
* Bare numbered chapters such as `12 ELECTRONIC COMMERCE` are recognised by
  `BARE_CHAPTER` when the context supports it.
* Each node is a `TreatySection` with:
  * `section_id = "outline:<sha256(source + LOCATION_METADATA_VERSION)[:12]>:<ordinal>"`.
    Bumping the location version can therefore never alias an old node.
  * `page_num`, `page_end`, `section_path`, `hierarchy` (the ancestors) and
    `parent_node_id`.
  * `source_start` / `source_end`: character offsets in the cleaned line stream.
  * `location_status`: `verified`, `uncertain` (a structure review was recorded)
    or `unresolved`.
  * `related_scopes`: links from an Annex or Schedule to the chapter it applies to.
* `read_outline(path)` caches by `(path, mtime, size)`.
  `read_source_health(path)` reports pages whose extraction looks empty or
  corrupted. It does not certify that the legal text is complete.

`LOCATION_METADATA_VERSION = "1127-location-v4-contextual-structure"`.

## 2. Parsing (`PDFParser.parse`)

When `detect_structure` is on, the parser returns one `Document` per outline node,
with `page_content = body` and the node metadata plus `document_title`. If no
heading is found it falls back to a single document. The per-page heading
patterns now also cover numbered Articles and Chapters, Annex, Schedule, Title,
Part and Module. Numbered paragraphs (`1.`, `2.`) are no longer treated as
headings. A short line following `Article N` becomes the `article_title`.

## 3. Chunking (`DocumentChunker`)

Every strategy first runs `prepare_sections`. This assigns each section a
`section_id` (from the outline, or a content hash) and a coverage span that
records where the section's text lives.

| Strategy | Behaviour |
|----------|-----------|
| `hierarchical` (default) | Builds a section tree from `section_level`. Each node is emitted at its own boundary. A short parent whose children are all leaves without Article headings is merged with them while the result fits in `chunk_size`. A node is split only when it is longer than `chunk_size`, using `RecursiveCharacterTextSplitter` with separators `["\n\n", "\n", ". ", " "]`. |
| `hybrid` | Section-aware recursive splitting over the filtered sections |
| `semantic` | Recursive splitting over the merged document |
| `fixed_size` | Character windows of `chunk_size` with `chunk_overlap` over the merged document |

* The section title is prepended to a chunk when it is not already in the first
  200 characters, so headings are searchable.
* Empty sections are skipped, but short sections are no longer dropped. `main`
  discarded sections below `min_chunk_size / 4` words.
* Each chunk records `source_spans`. `attach_chunk_locations` then copies the
  outline location onto the chunk: hierarchy, path, headings, pages and
  `section_id`. A chunk that spans more than one section gets an empty hierarchy
  and `location_status = "mixed"`, so it never claims a single parent it does not
  have.

### Coverage gate (`chunk_coverage.audit_chunks`)

After chunking, every declared span is checked to be present in its chunk, with
whitespace ignored. Every non-whitespace character of every section must be
covered by some span. The report holds `complete`, `missing_spans`, `errors`,
section counts and `preprocessing_version = "1013-chunking-v1"`. If `complete` is
false, `chunk_document` raises `ChunkCoverageError` and no embedding happens. A
PDF with no extractable text fails with `No extracted text`.

## 4. Indexing (`RAGPipeline.index_documents`)

* A PDF is accepted only when the chunker's coverage report for it is complete.
  Reports are appended to `stats["coverage_checks"]`.
* If any PDF in the batch fails, **nothing in the batch is embedded** and no
  source is marked as indexed.
* After embedding, BM25 and the vector retriever are rebuilt from the whole
  persisted Chroma store rather than from the new batch alone, and the query
  cache is cleared.
* The candidate pool is `max(30, 4 × top_k)` for the vector, BM25 and hybrid
  retrievers, applied on every chain call (`_configure_retriever_k`). `main` used
  a fixed `k = 8`.

### Upload endpoint

* `POST /api/databases/{id}/documents` returns **422** with the coverage errors
  when indexing stops. It previously reported success.
* Uploaded PDFs are **kept** in `data/uploads/`, because stage 3 re-reads the
  original PDF referenced by each chunk. Cached agents and pipelines for the
  database are dropped after a successful upload.
* Listing databases reads the document count directly from Chroma metadata and
  never builds an embedding model.

## 5. Keyword search and embeddings

* The BM25 tokenizer keeps `4.2`, `e-commerce` and `cross-border` as tokens. It
  also emits their parts and the joined form (`4`, `2`, `42`, `e`, `commerce`,
  `ecommerce`), plus the old punctuation-stripped tokens. Duplicates are removed
  and order is kept.
* `EmbeddingModel` tries `local_files_only=True` first and downloads only on
  `OSError`, so cached models work offline.
* Retrieval results expose `final_score` when present (`routes/retrieval.py`).

## Divergence from the paper

| Paper | Implementation | Why kept |
|-------|----------------|----------|
| Chunk size 700, overlap 120 | Code defaults are 512 / 50 (`chunker.py`, `pipeline.py`, `backend/schemas.py`, `database_manager.py`, `Home.vue`). The paper's runs set 700 / 120 per database from the UI. | Per-database settings decide what is used. Changing the defaults would not change stored databases. |
| Overlap of 120 characters | In `hierarchical` and `hybrid`, overlap is applied twice: `chunk_overlap` characters by the splitter, then `chunk_overlap` **words** by `_apply_word_overlap` | The paper's results were produced with this behaviour |

## Tests

* `test_indexing_chunk_coverage.py`: coverage holds for every strategy and
  overlap; a dropped descendant or lost body text is detected; failure blocks
  embedding and makes the API return 422. The real-agreement case is
  `private_data`.
* `test_indexing_regressions.py`: BM25 tokens, short sections kept, title
  included, word overlap, heading patterns, article titles.
* `test_indexing_database_loading.py`: document counts without building a
  pipeline; offline embedding cache.
