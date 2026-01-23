# User Guide

Complete guide for using the eco-policy-agent RAG system.

## Table of Contents

1. [Installation](#installation)
2. [Quick Start](#quick-start)
3. [Common Workflows](#common-workflows)
4. [Web UI Guide](#web-ui-guide)
5. [CLI Guide](#cli-guide)
6. [Python API Guide](#python-api-guide)
7. [Configuration](#configuration)
8. [Troubleshooting](#troubleshooting)
9. [Best Practices](#best-practices)
10. [FAQ](#faq)

---

## Installation

### Prerequisites

- Python 3.12 or higher
- (Optional) OpenAI API key for LLM features
- (Optional) Docker for containerized deployment

### Standard Installation

```bash
# Clone the repository
git clone https://github.com/YunfeiZHAO/eco-policy-agent.git
cd eco-policy-agent

# Install uv package manager (if not already installed)
pip install uv

# Install dependencies
uv sync
```

### Installation with Web UI

```bash
# Install with web dependencies
uv sync --extra web
```

### Installation with Development Tools

```bash
# Install with development tools
uv sync --extra dev

# Install pre-commit hooks
pre-commit install
```

### Docker Installation

```bash
# Build and run with Docker
docker-compose up

# Or build manually
docker build -t eco-policy-agent .
docker run -v $(pwd)/data:/app/data eco-policy-agent
```

---

## Quick Start

### 1. Prepare Your Documents

Place PDF documents in the `data/raw/` directory:

```bash
cp my_document.pdf data/raw/
```

### 2. Index Documents

```bash
# Index all PDFs in data/raw
uv run eco-policy-agent index

# Or index specific files
uv run eco-policy-agent index -i document1.pdf document2.pdf
```

### 3. Query Documents

```bash
# Single query
uv run eco-policy-agent query "What are the tariff elimination provisions?"

# Interactive mode
uv run eco-policy-agent interactive
```

### Expected Output

```
=== Answer ===

Based on the Singapore-Australia Free Trade Agreement, the tariff elimination
provisions are as follows:

[Detailed answer with citations]

**Citations**: Article 2.2, Chapter 2
```

---

## Common Workflows

### Workflow 1: Basic Document Analysis

**Use Case**: You have a policy document and want to ask questions about it.

```bash
# 1. Index document
uv run eco-policy-agent index -i SAFTA.pdf

# 2. Ask questions
uv run eco-policy-agent query "What are the main objectives?"
uv run eco-policy-agent query "How are disputes resolved?"
```

### Workflow 2: Comparative Analysis

**Use Case**: Compare provisions across multiple agreements.

```bash
# 1. Index multiple documents
uv run eco-policy-agent index -i agreement1.pdf agreement2.pdf agreement3.pdf

# 2. Query across all documents
uv run eco-policy-agent query "Compare dispute resolution mechanisms"
```

### Workflow 3: Specific Research

**Use Case**: Find specific articles, sections, or provisions.

```bash
# Use BM25 for exact matches
uv run eco-policy-agent query "Article 15.2" --search-method bm25

# Use interactive mode for follow-up questions
uv run eco-policy-agent interactive
```

### Workflow 4: Batch Analysis

**Use Case**: Analyze multiple queries at once.

```python
from eco_policy_agent.rag.pipeline import RAGPipeline

pipeline = RAGPipeline()
pipeline.index_documents(["data/raw/agreement.pdf"])

queries = [
    "tariff elimination",
    "dispute resolution",
    "intellectual property",
]

for query in queries:
    results = pipeline.query(query)
    print(f"\n{query}: {len(results)} results")
```

### Workflow 5: Enhanced Retrieval

**Use Case**: Need highest quality retrieval for important queries.

```python
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline

pipeline = EnhancedRAGPipeline(
    use_query_expansion=True,
    use_multi_query=True,
    use_reranking=True,
    use_cache=True,
)

pipeline.index_documents(["data/raw/agreement.pdf"])
results = pipeline.query("data protection requirements", top_k=10)
```

---

## Web UI Guide

### Launching the Web UI

```bash
uv run eco-policy-agent-web
```

The web UI will be available at http://localhost:8501

### Web UI Features

#### 1. Query Interface

**Main Features**:
- Text input for questions
- Real-time search results
- Score-based ranking
- Expandable result cards

**Usage**:
1. Enter your question in the text box
2. Click "🔍 Search" or press Enter
3. View results with relevance scores
4. Click on results to expand and see full content

#### 2. Configuration Panel

**Accessible via sidebar**

**Pipeline Type**:
- **Basic**: Faster, simpler retrieval
- **Enhanced**: Higher quality with more features

**Search Parameters**:
- **Number of Results**: 1-10 (default: 3)
- **Hybrid Alpha**: 0.0 (pure BM25) to 1.0 (pure vector)
  - 0.3-0.4: Best for specific terms (Article 15, Singapore)
  - 0.5: Balanced approach (default)
  - 0.6-0.8: Best for conceptual queries

**Enhanced Features** (Enhanced pipeline only):
- **Query Expansion**: Generate query variants
- **Multi-Query**: Search with multiple variants
- **Result Reranking**: Improve precision

#### 3. Statistics Panel

**Displays**:
- Number of indexed documents
- Total chunks stored
- Embedding model used

#### 4. Document Upload

**Features**:
- Upload PDF files directly in the browser
- Automatic indexing after upload
- Progress tracking

**Steps**:
1. Click "📥 Index New Documents" to expand
2. Click "Browse files"
3. Select PDF files
4. Click "Index Documents"
5. Wait for completion
6. Start querying!

#### 5. Result Display

**Each result shows**:
- Relevance score (0-1)
- Content preview
- Full content (expandable)
- Metadata (source, page, section)

**Actions**:
- Click result to expand
- View metadata for context
- Copy content for external use

---

## CLI Guide

### Index Command

**Purpose**: Index PDF documents for searching

**Basic Usage**:
```bash
eco-policy-agent index
```

**Advanced Usage**:
```bash
# Index specific files
eco-policy-agent index -i doc1.pdf doc2.pdf

# Custom chunking
eco-policy-agent index --chunking-strategy semantic --chunk-size 1024

# Force reindex
eco-policy-agent index --force-reindex
```

**Options**:
- `-i, --input`: Specific PDF files
- `--chunking-strategy`: hierarchical, fixed_size, semantic, hybrid
- `--chunk-size`: Target chunk size (default: 512)
- `--chunk-overlap`: Overlap between chunks (default: 50)
- `--force-reindex`: Reprocess already indexed documents

**Output**:
```
Found 3 PDF files
Indexed 3 documents
Created 127 chunks

=== Indexing Statistics ===
Total documents: 3
Successfully parsed: 3
Total chunks created: 127
```

### Query Command

**Purpose**: Query indexed documents

**Basic Usage**:
```bash
eco-policy-agent query "What are the tariff provisions?"
```

**Advanced Usage**:
```bash
# Get more results
eco-policy-agent query "dispute resolution" --top-k 5

# Use specific search method
eco-policy-agent query "Article 15" --search-method bm25

# Explain search without LLM
eco-policy-agent query "data protection" --explain
```

**Options**:
- `--top-k`: Number of results (default: 3)
- `--max-context-length`: Max context for LLM (default: 2000)
- `--search-method`: hybrid, vector, bm25
- `--model-type`: GLM_4_AIR, GPT_4O, etc.
- `--model-platform`: ZHIPU, OPENAI
- `--explain`: Show search results instead of answer

### Interactive Command

**Purpose**: Interactive chat-like interface

**Usage**:
```bash
eco-policy-agent interactive
```

**Interactive Commands**:
- `/stats` - Show system statistics
- `/alpha <value>` - Set hybrid alpha (0.0-1.0)
- `/compare <question>` - Compare search methods
- `/quit` - Exit

**Example Session**:
```
$ eco-policy-agent interactive

=== Interactive Mode ===
Question: What are the main objectives?

=== Answer ===
The main objectives are...

Question: /alpha 0.7
Current alpha set to 0.7

Question: /compare dispute resolution
=== Method Comparison ===
HYBRID: 5 results, avg score: 0.82
VECTOR: 5 results, avg score: 0.79
BM25: 3 results, avg score: 0.65

Question: /quit
Goodbye!
```

### Stats Command

**Purpose**: View system statistics

**Usage**:
```bash
eco-policy-agent stats
```

**Output**:
```
=== System Statistics ===

indexed_documents: 3
embedding_model: all-MiniLM-L6-v2

vector_store:
  count: 127
  collection: policy_documents

bm25:
  indexed: true
  num_documents: 127
```

---

## Python API Guide

### Basic Usage

```python
from eco_policy_agent.rag.pipeline import RAGPipeline

# Initialize
pipeline = RAGPipeline()

# Index documents
stats = pipeline.index_documents(["data/raw/agreement.pdf"])

# Query
results = pipeline.query("What are the tariff provisions?")

# Display results
for i, result in enumerate(results, 1):
    print(f"{i}. Score: {result['score']:.3f}")
    print(f"   {result['content'][:200]}...")
```

### Using the Agent

```python
from eco_policy_agent.rag.pipeline import RAGPipeline
from eco_policy_agent.agents.policy_agent import PolicyDocumentAgent

# Setup
pipeline = RAGPipeline()
pipeline.index_documents(["data/raw/agreement.pdf"])

agent = PolicyDocumentAgent(rag_pipeline=pipeline)

# Ask questions
answer = agent.query("What are the dispute resolution mechanisms?")
print(answer)
```

### Enhanced Pipeline

```python
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline

# Initialize with all features
pipeline = EnhancedRAGPipeline(
    use_query_expansion=True,
    use_multi_query=True,
    use_reranking=True,
    use_cache=True,
)

pipeline.index_documents(["data/raw/agreement.pdf"])

# Query with enhancements
results = pipeline.query("data protection requirements", top_k=10)

# Compare strategies
comparison = pipeline.compare_strategies("tariff elimination")
```

### Filtering

```python
# Filter by source
results = pipeline.query(
    "tariff provisions",
    filters={"source": "SAFTA.pdf"}
)

# Filter by page range
results = pipeline.query(
    "dispute settlement",
    filters={"page_range": "100-200"}
)

# Filter by section
results = pipeline.query(
    "intellectual property",
    filters={"section": "Chapter 8"}
)
```

---

## Configuration

### Environment Variables

Create a `.env` file in the project root:

```bash
# OpenAI API (for GPT models)
OPENAI_API_KEY=your-openai-api-key

# Zhipu API (for GLM models)
ZHIPU_API_KEY=your-zhipu-api-key

# Log level
LOG_LEVEL=INFO
```

### Configuration Presets

Use pre-configured settings for different use cases:

```python
from eco_policy_agent.rag.presets import get_preset

# High quality retrieval
config = get_preset("quality")
pipeline = EnhancedRAGPipeline(**config)

# Fast retrieval
config = get_preset("fast")
pipeline = EnhancedRAGPipeline(**config)
```

### Chunking Strategy Selection

**Hierarchical** (default):
- Best for: Structured documents with clear sections
- Preserves: Document structure
- Use when: Documents have chapters, articles, sections

**Fixed-size**:
- Best for: Fast processing
- Predictable: Chunk sizes
- Use when: Speed is more important than structure

**Semantic**:
- Best for: Readable chunks
- Respects: Sentence boundaries
- Use when: Content readability is important

**Hybrid**:
- Best for: Balance of structure and semantics
- Combines: Hierarchical + semantic
- Use when: Want both structure and readability

### Alpha Parameter Tuning

The alpha parameter controls the balance between vector and BM25 search:

- **0.0 - 0.3**: Pure BM25 to BM25-dominant
  - Best for: Specific terms, article references
  - Example: "Article 15.2", "Singapore"

- **0.4 - 0.5**: Balanced
  - Best for: General use
  - Example: "tariff provisions", "dispute resolution"

- **0.6 - 0.8**: Vector-dominant
  - Best for: Conceptual queries
  - Example: "What are the main objectives?"

- **0.9 - 1.0**: Pure vector
  - Best for: Thematic, conceptual questions
  - Example: "How does the agreement handle data protection?"

---

## Troubleshooting

### Issue: No documents indexed

**Symptom**: Query returns no results

**Solutions**:
1. Check if documents are indexed:
   ```bash
   eco-policy-agent stats
   ```
2. Index documents:
   ```bash
   eco-policy-agent index
   ```
3. Check if PDFs are in `data/raw/`

### Issue: "No documents indexed" error

**Symptom**: Error when querying

**Solutions**:
1. Verify indexing completed successfully
2. Check vector database path
3. Try rebuilding index:
   ```bash
   eco-policy-agent index --force-reindex
   ```

### Issue: Poor query results

**Symptom**: Results not relevant to query

**Solutions**:
1. Try different search method:
   ```bash
   eco-policy-agent query "your query" --search-method bm25
   ```
2. Adjust alpha:
   ```bash
   # In interactive mode
   /alpha 0.3  # for specific queries
   /alpha 0.7  # for conceptual queries
   ```
3. Use enhanced pipeline for better results
4. Check query phrasing - be specific

### Issue: Slow query performance

**Symptom**: Queries take too long

**Solutions**:
1. Enable caching:
   ```python
   pipeline = EnhancedRAGPipeline(use_cache=True)
   ```
2. Reduce top_k:
   ```bash
   eco-policy-agent query "your query" --top-k 3
   ```
3. Use basic pipeline instead of enhanced
4. Use faster embedding model (all-MiniLM-L6-v2)

### Issue: PDF parsing fails

**Symptom**: Error during indexing

**Solutions**:
1. Verify PDF is text-based (not scanned images)
2. Check PDF is not corrupted
3. Try converting PDF to text manually
4. Check file permissions

### Issue: LLM errors

**Symptom**: Error when getting answers

**Solutions**:
1. Check API key is set:
   ```bash
   echo $OPENAI_API_KEY
   ```
2. Verify API key is valid
3. Check API quota/credits
4. Try different model

### Issue: Docker container issues

**Symptom**: Docker build/run fails

**Solutions**:
1. Check Docker is running:
   ```bash
   docker ps
   ```
2. Rebuild image:
   ```bash
   docker-compose build --no-cache
   ```
3. Check volume mounts:
   ```bash
   docker-compose config
   ```
4. View logs:
   ```bash
   docker-compose logs
   ```

---

## Best Practices

### 1. Document Preparation

**Do**:
- Use text-based PDFs (not scanned images)
- Ensure PDFs have clear structure
- Use high-quality PDFs
- Organize documents by topic

**Don't**:
- Use password-protected PDFs
- Use corrupted PDFs
- Mix unrelated documents in same batch

### 2. Query Formulation

**Good Queries**:
- "What are the tariff elimination provisions?"
- "How are disputes resolved in Chapter 9?"
- "Compare the investment protection mechanisms"

**Poor Queries**:
- "tell me about it"
- "what does it say"
- Single words without context

### 3. Chunking Strategy

**For Legal Documents**:
```python
chunker = DocumentChunker(
    strategy=ChunkingStrategy.HIERARCHICAL,
    chunk_size=768,
)
```

**For General Documents**:
```python
chunker = DocumentChunker(
    strategy=ChunkingStrategy.SEMANTIC,
    chunk_size=512,
)
```

### 4. Search Method Selection

**Use BM25 for**:
- Article/chapter references (e.g., "Article 15")
- Specific terms (e.g., "Singapore", "tariff")
- Citations

**Use Vector for**:
- Conceptual queries
- Thematic questions
- Semantic similarity

**Use Hybrid for**:
- Most queries (default)
- Balancing precision and recall

### 5. Performance Optimization

**For Speed**:
```python
pipeline = EnhancedRAGPipeline(
    use_cache=True,
    cache_type="exact",
    chunk_size=256,
)
```

**For Quality**:
```python
pipeline = EnhancedRAGPipeline(
    use_query_expansion=True,
    use_multi_query=True,
    use_reranking=True,
    chunk_size=512,
)
```

### 6. Resource Management

```python
# Clear cache periodically
pipeline.clear_cache()

# Check statistics
stats = pipeline.get_stats()

# Handle errors gracefully
try:
    results = pipeline.query(query)
except SearchError as e:
    logger.error(f"Search failed: {e}")
```

---

## FAQ

### Q: What file formats are supported?

**A**: Currently only PDF files are supported. Future versions may support DOCX, TXT, and HTML.

### Q: Can I use this without an API key?

**A**: Yes! You can use the search functionality without an API key. The API key is only needed for the agent's answer generation.

### Q: How accurate is the retrieval?

**A**: The enhanced pipeline achieves ~82% precision@5 on policy documents. Results may vary based on document structure and query type.

### Q: Can I index multiple languages?

**A**: Yes, but performance is best in English. For other languages, use a multilingual embedding model like `paraphrase-multilingual-MiniLM-L12-v2`.

### Q: How much disk space is needed?

**A**: Approximately:
- 75-300KB per document for vectors
- 5-20MB per document for BM25 index
- Plus original PDF storage

### Q: Can I use this offline?

**A**: Yes! All components (embeddings, search) work offline. Only the LLM agent requires internet for API calls.

### Q: How do I improve retrieval quality?

**A**:
1. Use the enhanced pipeline
2. Enable query expansion and reranking
3. Tune the alpha parameter
4. Use appropriate chunking strategy
5. Formulate clear, specific queries

### Q: What's the maximum document size?

**A**: No hard limit, but very large documents (>100 pages) may take longer to index. Consider splitting large documents.

### Q: Can I export results?

**A**: Results are returned as Python dictionaries/lists that can be easily exported to CSV, JSON, or other formats.

### Q: How do I cite results?

**A**: Each result includes metadata with source, page, and section information. Use this for citations.

### Q: Is my data private?

**A**: Yes! All processing is done locally. Only the LLM API calls send data to OpenAI/Zhipu (if using the agent). You can use just the search functionality for complete privacy.

---

## Getting Help

### Documentation

- [API Documentation](API.md)
- [Architecture](ARCHITECTURE.md)
- [Enhancements](ENHANCEMENTS.md)

### Community

- GitHub Issues: https://github.com/YunfeiZHAO/eco-policy-agent/issues
- GitHub Discussions: https://github.com/YunfeiZHAO/eco-policy-agent/discussions

### Debug Mode

Enable debug logging for troubleshooting:

```bash
# Set log level
export LOG_LEVEL=DEBUG

# Or in Python
from eco_policy_agent.config import setup_logging
setup_logging(level="DEBUG")
```

### Version Information

Check your version:

```bash
uv run eco-policy-agent --version
```
