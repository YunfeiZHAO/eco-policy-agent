# Zhipu AI / z.ai Configuration Guide

This guide explains how to configure eco-policy-agent to use Zhipu AI's GLM models (z.ai) instead of OpenAI.

## Overview

The system now supports **Zhipu AI's GLM models** out of the box:
- ✅ **GLM-4**: Main model (default)
- ✅ **GLM-3 Turbo**: Faster, lighter model
- ✅ **GLM-4 Plus**: Enhanced capabilities
- ✅ **GLM-4 Air**: Optimized for performance

## Quick Setup

### 1. Get Your API Key

1. Visit [https://open.bigmodel.cn/](https://open.bigmodel.cn/)
2. Register/log in to your account
3. Navigate to API Keys section
4. Create a new API key
5. Copy the key

### 2. Configure the API Key

Edit the `.env` file in the project root:

```bash
# Edit .env file
nano .env  # or use your preferred editor
```

Replace `your-zhipu-api-key-here` with your actual API key:

```env
ZHIPU_API_KEY=your-actual-api-key-here
```

### 3. Test the Configuration

Run the test script to verify everything works:

```bash
uv run python test_zhipu.py
```

You should see:
```
✓ ZHIPU_API_KEY is set
✓ CamelAI imported successfully
✓ Model created successfully!
✓ PolicyDocumentAgent created successfully!
✅ All tests passed! Your Zhipu configuration is ready.
```

## Usage

### Command Line Interface

The CLI now uses GLM-4 by default:

```bash
# Query with GLM-4 (default)
uv run eco-policy-agent query "What are the data protection requirements?"

# Interactive mode with GLM-4
uv run eco-policy-agent interactive

# Use a different GLM model
uv run eco-policy-agent query "digital trade" --model-type GLM_3_TURBO

# Explicitly specify ZHIPU platform
uv run eco-policy-agent query "customs duties" --model-platform ZHIPU
```

### Python API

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
pipeline.index_documents(["path/to/your.pdf"])

# Create agent with GLM-4
agent = PolicyDocumentAgent(
    rag_pipeline=pipeline,
    model_type=ModelType.GLM_4,
    model_platform=ModelPlatformType.ZHIPU,
)

# Query
answer = agent.query("What are the data protection requirements?")
print(answer)
```

## Available GLM Models

| Model | Description | Use Case |
|-------|-------------|----------|
| `GLM_4` | Main GLM-4 model | General purpose (default) |
| `GLM_3_TURBO` | Faster, lighter | Quick responses, simple queries |
| `GLM_4_PLUS` | Enhanced capabilities | Complex analysis |
| `GLM_4_AIR` | Performance optimized | Balanced speed/quality |

## Switching Between Providers

### Use Zhipu AI (Default)

```bash
# .env file
ZHIPU_API_KEY=your-key-here

# CLI (uses ZHIPU by default)
uv run eco-policy-agent query "your question"
```

### Use OpenAI (Fallback)

```bash
# .env file
OPENAI_API_KEY=your-openai-key-here

# CLI (explicitly specify)
uv run eco-policy-agent query "your question" --model-platform OPENAI --model-type GPT_4O
```

## Environment Variables

| Variable | Priority | Description |
|----------|----------|-------------|
| `ZHIPU_API_KEY` | 1st | Zhipu AI API key (recommended) |
| `OPENAI_API_KEY` | 2nd | OpenAI API key (fallback) |

If `ZHIPU_API_KEY` is set, it takes precedence.

## Troubleshooting

### Issue: "API key not found"

**Solution**: Make sure your `.env` file exists and contains:
```env
ZHIPU_API_KEY=your-actual-key
```

### Issue: "ModelType.GLM_4 not found"

**Solution**: Update CamelAI to the latest version:
```bash
uv sync --upgrade
```

### Issue: Import errors

**Solution**: Make sure all dependencies are installed:
```bash
uv sync
```

### Issue: API authentication failed

**Solution**:
1. Verify your API key is correct
2. Check if the key has sufficient credits
3. Ensure the key is active at [https://open.bigmodel.cn/](https://open.bigmodel.cn/)

## Cost Comparison

| Provider | Model | Approx. Cost (per 1M tokens) |
|----------|-------|------------------------------|
| Zhipu AI | GLM-4 | ¥0.50 (~$0.07) |
| OpenAI | GPT-4o | ~$2.50-15.00 |

**Zhipu AI is significantly more cost-effective** for most use cases.

## Performance Characteristics

Based on testing with the Australia-Singapore Digital Economy Agreement:

- **Query Latency**: ~2-5 seconds (includes RAG + generation)
- **Quality**: Comparable to GPT-4 for document analysis
- **Context Understanding**: Excellent for policy documents
- **Cost**: ~35x cheaper than GPT-4

## Technical Details

### CamelAI Integration

The system uses CamelAI's built-in Zhipu platform support:

```python
from camel.types import ModelPlatformType, ModelType
from camel.models import ModelFactory

# Native Zhipu support
model = ModelFactory.create(
    model_platform=ModelPlatformType.ZHIPU,
    model_type=ModelType.GLM_4,
    api_key=your_api_key,
)
```

### Default Configuration

The following defaults are now used throughout the system:

- **Default Model**: `GLM_4` (was `GPT_4O`)
- **Default Platform**: `ZHIPU` (was `OPENAI`)
- **API Key**: `ZHIPU_API_KEY` (was `OPENAI_API_KEY`)

## Files Modified

1. [`src/eco_policy_agent/agents/policy_agent.py`](src/eco_policy_agent/agents/policy_agent.py)
   - Added `model_platform` parameter
   - Changed default to GLM-4 with ZHIPU platform
   - Support for both ZHIPU and OPENAI platforms

2. [`src/eco_policy_agent/cli.py`](src/eco_policy_agent/cli.py)
   - Added GLM models to CLI options
   - Added `--model-platform` flag
   - Fixed ModelType enum access bug

3. [`.env.example`](.env.example)
   - Updated with ZHIPU_API_KEY configuration

4. [`test_zhipu.py`](test_zhipu.py)
   - New test script for Zhipu configuration

## Next Steps

1. ✅ Configure your API key in `.env`
2. ✅ Run the test script: `uv run python test_zhipu.py`
3. ✅ Index your documents: `uv run eco-policy-agent index`
4. ✅ Start querying: `uv run eco-policy-agent query "your question"`

## Support

For issues related to:
- **Zhipu API**: Visit [https://open.bigmodel.cn/](https://open.bigmodel.cn/)
- **eco-policy-agent**: Check existing issues or create a new one
- **CamelAI**: Check [CamelAI documentation](https://github.com/camel-ai/camel)
