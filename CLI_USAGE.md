# ✅ System Working! Quick Usage Guide

## 🎉 Good News!

The CLI has been **fixed** and now works perfectly! The BM25 index is automatically rebuilt when you query, so you don't need to worry about it.

---

## 🚀 How to Use

### Method 1: Command Line Interface (CLI)

```bash
# Single query
uv run eco-policy-agent query "What are the data protection requirements?"

# Another query
uv run eco-policy-agent query "What are the dispute resolution mechanisms?"

# Interactive mode (for multiple questions)
uv run eco-policy-agent interactive
```

### Method 2: Simple Query Script

```bash
uv run python simple_query.py
```

Edit the `question` variable in the file to ask different questions.

---

## 📋 CLI Commands

### Query Documents
```bash
# Basic query (uses GLM-4-Air by default)
uv run eco-policy-agent query "your question here"

# Get more context
uv run eco-policy-agent query "your question" --top-k 5

# Use different model
uv run eco-policy-agent query "your question" --model-type GLM_4

# Show explanation (no LLM, just retrieved context)
uv run eco-policy-agent query "your question" --explain
```

### Interactive Mode
```bash
uv run eco-policy-agent interactive
```

**Available commands in interactive mode:**
- Type any question to query
- `/stats` - Show system statistics
- `/alpha <value>` - Adjust hybrid search weight (0-1)
- `/compare` - Compare search methods
- `/quit` or `/exit` - Exit

### Index New Documents
```bash
# Index specific file
uv run eco-policy-agent index -i document.pdf

# Index all PDFs in data/raw
uv run eco-policy-agent index

# Custom chunking
uv run eco-policy-agent index --chunking-strategy semantic --chunk-size 512
```

### System Statistics
```bash
uv run eco-policy-agent stats
```

---

## 🎯 Example Questions to Try

```bash
# Data protection
uv run eco-policy-agent query "What are the data protection requirements?"

# Dispute resolution
uv run eco-policy-agent query "How are disputes resolved?"

# Customs duties
uv run eco-policy-agent query "What are the customs duties provisions?"

# Digital trade
uv run eco-policy-agent query "Explain the digital trade framework"

# Cross-border data
uv run eco-policy-agent query "What are the rules for cross-border data transfers?"

# Encryption
uv run eco-policy-agent query "What are the encryption requirements?"
```

---

## 🤖 Available Models

```bash
# GLM-4-Air (default) - Fast & cost-effective
uv run eco-policy-agent query "question" --model-type GLM_4_AIR

# GLM-4 - Standard quality
uv run eco-policy-agent query "question" --model-type GLM_4

# GLM-3-Turbo - Fastest
uv run eco-policy-agent query "question" --model-type GLM_3_TURBO

# GLM-4-Plus - Best quality
uv run eco-policy-agent query "question" --model-type GLM_4_PLUS
```

---

## 🔍 Search Methods

```bash
# Hybrid (default) - Combines vector + keyword
uv run eco-policy-agent query "question" --search-method hybrid

# Vector only - Semantic search
uv run eco-policy-agent query "question" --search-method vector

# BM25 only - Keyword search
uv run eco-policy-agent query "question" --search-method bm25
```

---

## 📊 What's Working

✅ **CLI Query Command** - Fixed! Now automatically rebuilds BM25 index
✅ **Interactive Mode** - Fixed! Now works seamlessly
✅ **Document Indexing** - 107 chunks from Australia-Singapore agreement
✅ **Vector Search** - Semantic search using all-MiniLM-L6-v2
✅ **BM25 Search** - Keyword search (auto-rebuilt on query)
✅ **Hybrid Search** - Combines both methods
✅ **GLM-4-Air Model** - Default model working perfectly
✅ **Citations** - Proper source attribution
✅ **Multiple Questions** - Works in interactive mode

---

## 💡 Tips

1. **First query of a session** takes ~2-3 seconds (rebuilds BM25 index)
2. **Subsequent queries** in interactive mode are faster
3. **Use `/stats`** to see what's indexed
4. **Use `/alpha`** to adjust search behavior:
   - `0.0` = keyword search only
   - `0.5` = balanced (default)
   - `1.0` = semantic search only
5. **Add more PDFs** to data/raw and run `uv run eco-policy-agent index`

---

## 🐛 What Was Fixed

**Problem**: CLI commands were failing with "No documents indexed" error because BM25 index wasn't persisted.

**Solution**: Added automatic BM25 index rebuilding when loading the pipeline. The index is now rebuilt from the vector store data on every query/interactive session startup.

**Files Modified**:
- `src/eco_policy_agent/cli.py` - Added BM25 rebuilding to `query_command` and `interactive_command`

---

## 🚀 Quick Start

```bash
# 1. Navigate to project
cd /Users/inoki/Builds/srcs/eco-policy-agent

# 2. Ask a question
uv run eco-policy-agent query "What are the data protection requirements?"

# 3. Try interactive mode
uv run eco-policy-agent interactive
```

That's it! The system is ready to use! 🎉
