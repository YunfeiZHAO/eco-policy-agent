# Demo Datasets Guide

Guide for preparing and using demo datasets with Eco-Policy-Agent.

## Overview

Eco-Policy-Agent includes sample data for testing and demonstration. This guide explains how to use the included demo data and prepare your own datasets.

## Included Demo Data

### Sample Policy Document

**Location**: `data/raw/sample_policy_document.txt`

**Content**: Complete text of the South Asian Free Trade Area (SAFTA) agreement

**Topics**:
- Tariff elimination schedules
- Rules of origin
- Customs cooperation
- Dispute settlement
- Trade facilitation

**Size**: ~48 lines, 2,000+ words

**Use Cases**:
- Quick testing
- Feature demonstration
- Tutorial examples
- Benchmarking

## Preparing Your Own Data

### Supported Formats

#### PDF Documents (Recommended)

**Best For**:
- Official government documents
- Trade agreements
- Legal contracts
- Policy papers

**Requirements**:
- Text-based PDFs (not scanned images)
- Structured content (articles, sections, chapters)
- Clear typography

**Preparation**:
```bash
# Place PDFs in data/raw/
cp /path/to/document.pdf data/raw/

# Index documents
uv run eco-policy-agent index data/raw/document.pdf
```

#### Text Documents

**Best For**:
- Plain text agreements
- HTML-to-Text converted documents
- ASCII exports from PDF

**Requirements**:
- UTF-8 encoding
- Plain text format
- Structured with clear section headers

**Preparation**:
```bash
# Convert HTML to text
pandoc -f html -t plain document.html -o data/raw/document.txt

# Or use echo
cat > data/raw/document.txt << EOF
DOCUMENT CONTENT HERE
EOF
```

### Document Structure

#### Optimal Structure

For best results, documents should have:

1. **Clear Hierarchy**:
   ```
   AGREEMENT NAME
   Chapter I: TITLE
     Article 1: Subject Matter
     Article 2: Definitions
   ```

2. **Section Numbers**:
   - Article 1, Article 2, etc.
   - Section 1.1, 1.2, etc.
   - Chapter headings

3. **Cross-References**:
   - "As defined in Article 15..."
   - "Pursuant to Section 3.2..."
   - "Under Chapter IV..."

#### Example Well-Structured Document

```markdown
# AGREEMENT ON TRADE IN GOODS

## Chapter I: General Principles

### Article 1: Objectives

The objectives of this Agreement are to:

(a) Liberalize trade in goods between the Parties;

(b) Promote economic development;

### Article 2: Definitions

For the purposes of this Agreement:

"Customs Duty" means any customs duty...

## Chapter II: Tariff Elimination

### Article 3: Tariff Reduction

Each Party shall progressively eliminate...
```

### Metadata Extraction

The system automatically extracts:

- **File Name**: Document source
- **Page Numbers**: From PDF (if available)
- **Section Headers**: From structure detection
- **Chunk Index**: Sequential chunk numbers

**Custom Metadata** (advanced):
```python
from eco_policy_agent.rag.pipeline import RAGPipeline

pipeline = RAGPipeline()

# Add custom metadata
documents = [
    {
        "content": "document text...",
        "metadata": {
            "source": "agreement.pdf",
            "type": "trade_agreement",
            "year": 2025,
            "parties": ["USA", "EU"],
            "language": "en"
        }
    }
]

pipeline.index_documents(documents)
```

## Demo Datasets by Use Case

### Trade Agreements

**Recommended Sources**:
1. WTO Regional Trade Agreements Database
2. UNCTAD Training Materials
3. Government Trade Portals

**Example Queries**:
- "What are the tariff elimination provisions?"
- "How are disputes resolved?"
- "What are the rules of origin?"

### Legal Documents

**Recommended Sources**:
- Court decisions (text format)
- Legal contracts
- Regulations and statutes

**Example Queries**:
- "What are the termination clauses?"
- "What liability provisions exist?"
- "How is jurisdiction determined?"

### Policy Papers

**Recommended Sources**:
- Think tank publications
- Government white papers
- Academic working papers

**Example Queries**:
- "What are the policy recommendations?"
- "What data sources are cited?"
- "What economic models are used?"

## Creating a Demo Dataset

### Step 1: Collect Documents

```bash
# Create demo directory
mkdir -p data/demo

# Download or copy documents
cp ~/Documents/agreement1.pdf data/demo/
cp ~/Documents/agreement2.pdf data/demo/
cp ~/Documents/policy.pdf data/demo/
```

### Step 2: Validate Documents

```bash
# Check PDF is text-based (not scanned)
pdftotext data/demo/agreement1.pdf - | head -20

# Should show text, not empty or garbled output
```

### Step 3: Organize by Category

```bash
# Organize into subdirectories
mkdir -p data/demo/trade_agreements
mkdir -p data/demo/policy_papers
mkdir -p data/demo/legal_documents

mv trade_*.pdf data/demo/trade_agreements/
mv policy_*.pdf data/demo/policy_papers/
```

### Step 4: Index with Configuration

```python
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline

# Initialize with optimal settings
pipeline = EnhancedRAGPipeline(
    embedding_model="all-MiniLM-L6-v2",
    chunk_size=1000,
    chunk_overlap=200,
    use_cache=True,
    use_query_expansion=True,
    use_multi_query=True,
    use_reranking=True,
)

# Index by category
import glob

for category in ["trade_agreements", "policy_papers", "legal_documents"]:
    files = glob.glob(f"data/demo/{category}/*.pdf")
    pipeline.index_documents(files)
    print(f"Indexed {len(files)} documents from {category}")
```

## Public Domain Demo Datasets

### 1. SAFTA Agreement

**Included**: Yes (`data/raw/sample_policy_document.txt`)

**Source**: South Asian Free Trade Area Agreement
**Topics**: Tariff elimination, rules of origin, dispute settlement
**Size**: 2,000+ words
**License**: Public domain (government document)

### 2. Model Treaty

**Location**: Can be downloaded from UNCITRAL

**Source**: United Nations Commission on International Trade Law
**Topics**: International trade law, dispute resolution
**Format**: PDF available from UN website

### 3. WTO Agreements

**Location**: WTO website

**Source**: World Trade Organization
**Topics**: International trade, tariffs, subsidies
**Format**: Multiple PDFs available

## Data Quality Guidelines

### Best Practices ✅

1. **Use Original Documents**:
   - Official government sources
   - Authoritative legal databases
   - Original treaty texts

2. **Check Encoding**:
   - UTF-8 for international characters
   - Proper special characters
   - Accurate formatting

3. **Verify Structure**:
   - Clear section headers
   - Logical article numbering
   - Consistent formatting

4. **Remove Noise**:
   - Watermarks
   - Page numbers (if automated)
   - Headers/footers (if repetitive)

### Common Issues to Avoid ❌

1. **Scanned PDFs**:
   - Cannot extract text automatically
   - Solution: Use OCR or find text-based version

2. **Poor Formatting**:
   - Inconsistent headers
   - Missing section breaks
   - Solution: Clean up formatting

3. **Multiple Languages**:
   - Mixed language documents
   - Solution: Separate by language or use multilingual model

4. **Large Files** (>100MB):
   - Slow indexing
   - Memory issues
   - Solution: Split into smaller documents

## Benchmark Dataset

### Purpose

Create a standard benchmark dataset for testing and comparison.

### Recommended Structure

```
benchmark/
├── trade_agreements/
│   ├── bilateral/
│   │   ├── us_mca.pdf
│   │   ├── eu_ukraine.pdf
│   │   └── ...
│   └── regional/
│       ├── safta.pdf
│       ├── eac.pdf
│       └── ...
├── queries/
│   ├── tariff_queries.json
│   ├── dispute_queries.json
│   └── ...
└── ground_truth/
    ├── tariff_labels.json
    ├── dispute_labels.json
    └── ...
```

### Query Set Examples

**tariff_queries.json**:
```json
[
  {
    "query": "What are the tariff elimination schedules?",
    "relevant_articles": ["Article 3", "Chapter II"],
    "expected_results": 5
  },
  {
    "query": "How are exceptions handled?",
    "relevant_articles": ["Article 8"],
    "expected_results": 3
  }
]
```

## Next Steps

1. **Use Sample Data**:
   ```bash
   uv run eco-policy-agent stats
   ```

2. **Index Your Data**:
   ```bash
   cp /path/to/your.pdf data/raw/
   uv run eco-policy-agent index data/raw/your.pdf
   ```

3. **Query and Explore**:
   ```bash
   uv run eco-policy-agent interactive
   ```

4. **Export Results**:
   ```python
   pipeline = EnhancedRAGPipeline()
   pipeline.index_documents(['data/raw/document.pdf'])
   results = pipeline.query('your query', top_k=10)
   ```

## Support

For help with data preparation:
- [SUPPORT.md](SUPPORT.md) - Troubleshooting
- [GETTING_STARTED.md](docs/GETTING_STARTED.md) - Quick start
- [Discussions](https://github.com/YunfeiZHAO/eco-policy-agent/discussions) - Community

---

**Last Updated**: 2026-01-23
**Version**: 0.1.0
