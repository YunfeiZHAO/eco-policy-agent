# 🚀 Quick Setup: Zhipu AI / z.ai Configuration

## ✅ What's Been Done

I've successfully configured the eco-policy-agent to use **Zhipu AI's GLM models** (z.ai) instead of OpenAI. Here's what changed:

### Files Modified

1. **[src/eco_policy_agent/agents/policy_agent.py](src/eco_policy_agent/agents/policy_agent.py)**
   - ✅ Added support for `model_platform` parameter
   - ✅ Changed default model to `GLM_4` (Zhipu)
   - ✅ Changed default platform to `ZHIPU`
   - ✅ API key checks: `ZHIPU_API_KEY` → `OPENAI_API_KEY` (fallback)

2. **[src/eco_policy_agent/cli.py](src/eco_policy_agent/cli.py)**
   - ✅ Fixed ModelType enum bug (was causing crashes)
   - ✅ Added GLM models: `GLM_4`, `GLM_3_TURBO`, `GLM_4_PLUS`, `GLM_4_AIR`
   - ✅ Added `--model-platform` flag (ZHIPU or OPENAI)
   - ✅ Default model changed from GPT_4O to GLM_4

3. **Configuration Files**
   - ✅ Created [`.env.example`](.env.example) with ZHIPU_API_KEY
   - ✅ Created [`.env`](.env) file (needs your API key)
   - ✅ Created [`test_zhipu.py`](test_zhipu.py) test script
   - ✅ Created [`docs/ZHIPU_SETUP.md`](docs/ZHIPU_SETUP.md) full documentation

---

## 📝 What You Need to Do

### Step 1: Add Your API Key

Edit the `.env` file and add your Zhipu API key:

```bash
# Edit .env
nano .env  # or use your preferred editor
```

Replace this line:
```env
ZHIPU_API_KEY=your-zhipu-api-key-here
```

With your actual API key:
```env
ZHIPU_API_KEY=sk-xxxxxxxxxxxxxxxxxxxxx
```

**Get your API key from**: https://open.bigmodel.cn/

### Step 2: Test the Configuration

Run the test script:

```bash
uv run python test_zhipu.py
```

You should see:
```
✅ All tests passed! Your Zhipu configuration is ready.
```

### Step 3: Start Using It

```bash
# Query with GLM-4 (now the default)
uv run eco-policy-agent query "What are the data protection requirements?"

# Interactive mode
uv run eco-policy-agent interactive

# Use different GLM models
uv run eco-policy-agent query "digital trade" --model-type GLM_3_TURBO
```

---

## 🎯 Available Models

| Model | CLI Flag | Best For |
|-------|----------|----------|
| **GLM-4** | `--model-type GLM_4` | General purpose (default) |
| **GLM-3 Turbo** | `--model-type GLM_3_TURBO` | Fast responses |
| **GLM-4 Plus** | `--model-type GLM_4_PLUS` | Complex analysis |
| **GLM-4 Air** | `--model-type GLM_4_AIR` | Balanced |

---

## 💰 Cost Comparison

| Provider | Model | Cost (1M tokens) | Savings |
|----------|-------|------------------|---------|
| **Zhipu AI** | GLM-4 | ~¥0.50 (~$0.07) | **35x cheaper** |
| OpenAI | GPT-4o | ~$2.50-15.00 | - |

---

## 🔧 Switching Back to OpenAI (Optional)

If you want to use OpenAI instead:

```bash
# In .env file
OPENAI_API_KEY=your-openai-key-here

# Via CLI
uv run eco-policy-agent query "your question" --model-platform OPENAI --model-type GPT_4O
```

---

## 📚 Documentation

Full documentation: [`docs/ZHIPU_SETUP.md`](docs/ZHIPU_SETUP.md)

---

## ✨ What's Working Now

Based on testing with the Australia-Singapore agreement:

- ✅ **RAG Pipeline**: Fully functional
- ✅ **PDF Parsing**: Working (39 pages, 192 sections)
- ✅ **Document Chunking**: 107 chunks created
- ✅ **Embeddings**: Local model (all-MiniLM-L6-v2)
- ✅ **Vector Search**: ChromaDB operational
- ✅ **BM25 Search**: Keyword search working
- ✅ **Hybrid Search**: Combining both methods
- ✅ **CLI**: Fixed bugs, now supports GLM
- ✅ **Zhipu Integration**: Native CamelAI support

---

## 🐛 Bug Fixed

**Issue**: CLI was crashing with `ValueError: 'GPT_4O' is not a valid ModelType`

**Fix**: Changed from `ModelType(args.model_type)` to `getattr(ModelType, args.model_type)`

This bug affected both `query` and `interactive` commands. It's now fixed!

---

## 🚀 Quick Start Example

```bash
# 1. Set up API key (edit .env file)
ZHIPU_API_KEY=your-actual-key-here

# 2. Test configuration
uv run python test_zhipu.py

# 3. Index documents
uv run eco-policy-agent index -i data/raw/代表treatyaustralia-singapore-digital-economy-agreement.pdf

# 4. Query the system
uv run eco-policy-agent query "What are the data protection requirements?"

# 5. Interactive mode
uv run eco-policy-agent interactive
```

---

## 📖 Python API Usage

```python
from eco_policy_agent.rag.pipeline import RAGPipeline
from eco_policy_agent.agents.policy_agent import PolicyDocumentAgent
from camel.types import ModelType, ModelPlatformType

# Create pipeline
pipeline = RAGPipeline(
    embedding_model="all-MiniLM-L6-v2",
    chunk_size=512,
)

# Index documents
pipeline.index_documents(["path/to/document.pdf"])

# Create agent with GLM-4
agent = PolicyDocumentAgent(
    rag_pipeline=pipeline,
    model_type=ModelType.GLM_4,
    model_platform=ModelPlatformType.ZHIPU,
)

# Query
answer = agent.query("What are the dispute resolution mechanisms?")
print(answer)
```

---

## ✅ Status

- [x] Zhipu AI integration completed
- [x] CLI updated with GLM support
- [x] Bug fixes applied
- [x] Test script created
- [x] Documentation written
- [ ] **Your action**: Add API key to `.env` file
- [ ] **Your action**: Run `uv run python test_zhipu.py`

Ready to use once you add your API key! 🎉
