# Examples

This directory contains example code and clients for interacting with the Eco-Policy-Agent REST API.

## API Clients

### Python Client (`api_client_example.py`)

Complete Python client for the REST API.

**Features**:
- Full API coverage
- Error handling
- Type hints
- Example usage

**Requirements**:
```bash
pip install requests
```

**Usage**:
```bash
python api_client_example.py
```

**Code Example**:
```python
from api_client_example import EcoPolicyAgentClient

client = EcoPolicyAgentClient("http://localhost:8000")

# Query
results = client.query("tariff elimination", top_k=5)

# Index
client.index(["data/raw/document.pdf"])

# Status
status = client.status()
```

### JavaScript Client (`api_client_example.js`)

Node.js client for the REST API.

**Features**:
- Full API coverage
- Async/await
- Error handling
- Example usage

**Requirements**:
```bash
npm install
```

**Usage**:
```bash
node api_client_example.js
```

**Code Example**:
```javascript
const EcoPolicyAgentClient = require('./api_client_example.js');

const client = new EcoPolicyAgentClient('http://localhost:8000');

// Query
const results = await client.query('tariff elimination', { topK: 5 });

// Index
await client.index(['data/raw/document.pdf']);

// Status
const status = await client.status();
```

### cURL Examples (`api_examples.sh`)

cURL scripts demonstrating API usage.

**Usage**:
```bash
bash api_examples.sh
```

**Requires**:
- `curl`
- `jq` (for JSON formatting)

## Other Examples

### Complete Workflow (`complete_workflow.py`)

Demonstrates the full RAG workflow:
1. Document parsing
2. Chunking
3. Embeddings
4. Vector search
5. BM25 search
6. Hybrid search
7. Query execution

**Usage**:
```bash
python complete_workflow.py
```

### Enhanced Features Demo (`enhanced_features_demo.py`)

Demonstrates enhanced features:
- Query expansion
- Multi-query retrieval
- Result reranking
- Semantic caching
- Performance comparison

**Usage**:
```bash
python enhanced_features_demo.py
```

## Load Testing

### Load Test Suite (`../tests/load_test.py`)

Locust-based load testing for the REST API.

**Requirements**:
```bash
pip install locust
```

**Usage**:
```bash
# Web UI mode
locust -f ../tests/load_test.py

# Headless mode
locust -f ../tests/load_test.py --headless --users 100 --spawn-rate 10 --run-time 5m

# Stress test
locust -f ../tests/load_test.py --users 500 --spawn-rate 50 -t 3m
```

Open http://localhost:8089 for the web UI.

## Testing

Before running examples, ensure the API server is running:

```bash
# Start API server
uv run eco-policy-agent-api

# In another terminal, run example
python api_client_example.py
```

## Support

For help:
- [API Reference](../docs/API_REFERENCE.md)
- [Deployment Guide](../docs/DEPLOYMENT.md)
- [GitHub Issues](https://github.com/YunfeiZHAO/eco-policy-agent/issues)
