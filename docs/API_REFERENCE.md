# REST API Reference

Complete reference for the Eco-Policy-Agent REST API.

## Base URL

```
http://localhost:8000
```

## Authentication

Currently, the API does not require authentication. For production use, implement one of:
- API Key authentication
- OAuth2 / JWT tokens
- Reverse proxy authentication

## Content Type

All requests use `Content-Type: application/json` except where noted.

## Response Format

All responses are JSON unless otherwise specified.

Error responses:
```json
{
  "detail": "Error message"
}
```

---

## Endpoints

### Root

#### GET /

Returns API information and available endpoints.

**Response**:
```json
{
  "name": "Eco-Policy-Agent API",
  "version": "0.1.0",
  "description": "REST API for querying and analyzing policy documents",
  "endpoints": {
    "query": "/api/v1/query",
    "index": "/api/v1/index",
    "status": "/api/v1/status",
    "health": "/health",
    "metrics": "/metrics"
  }
}
```

**cURL**:
```bash
curl http://localhost:8000/
```

---

### Health Check

#### GET /health

Check API and system health.

**Response**:
```json
{
  "status": "healthy",
  "checks": {
    "api": "healthy",
    "pipeline": "ready",
    "imports": "ok"
  }
}
```

**Status Codes**:
- `200` - Healthy
- `503` - Degraded or unhealthy

**cURL**:
```bash
curl http://localhost:8000/health
```

---

### Metrics

#### GET /metrics

Get metrics in Prometheus format.

**Response**: Text/Prometheus format

```
# TYPE queries_total counter
queries_total{method="hybrid",status="success"} 42.0

# TYPE query_duration_seconds histogram
query_duration_seconds_count 42.0
query_duration_seconds_sum 12.34
query_duration_seconds_avg 0.29
```

**cURL**:
```bash
curl http://localhost:8000/metrics
```

---

### System Status

#### GET /api/v1/status

Get system status and statistics.

**Response**:
```json
{
  "status": "running",
  "version": "0.1.0",
  "documents_indexed": 10,
  "chunks_indexed": 1250,
  "uptime_seconds": 3600.5
}
```

**cURL**:
```bash
curl http://localhost:8000/api/v1/status
```

---

### Query Documents

#### POST /api/v1/query

Execute a query against indexed documents.

**Request Body**:
```json
{
  "query": "What are the tariff elimination provisions?",
  "top_k": 5,
  "search_method": "hybrid",
  "alpha": 0.5,
  "use_cache": true,
  "explain": false
}
```

**Parameters**:
- `query` (string, required): The query text
- `top_k` (integer, default: 5): Number of results to return
- `search_method` (string, default: "hybrid"): Search method
  - `vector` - Semantic search
  - `bm25` - Keyword search
  - `hybrid` - Combined search (recommended)
- `alpha` (float, optional): Balance for hybrid search (0.0 = pure BM25, 1.0 = pure vector)
- `use_cache` (boolean, default: true): Enable semantic caching
- `explain` (boolean, default: false): Return search explanation instead of results

**Response**:
```json
{
  "query": "What are the tariff elimination provisions?",
  "results": [
    {
      "content": "The parties agree to eliminate all tariffs...",
      "metadata": {
        "source": "agreement.pdf",
        "page": 15,
        "chunk_index": 42
      },
      "score": 0.89
    }
  ],
  "count": 5,
  "duration_seconds": 0.234,
  "cached": false
}
```

**Status Codes**:
- `200` - Success
- `400` - Invalid request
- `500` - Server error

**cURL**:
```bash
curl -X POST http://localhost:8000/api/v1/query \
  -H "Content-Type: application/json" \
  -d '{
    "query": "tariff elimination",
    "top_k": 5,
    "search_method": "hybrid"
  }'
```

**Python**:
```python
import requests

response = requests.post(
    "http://localhost:8000/api/v1/query",
    json={
        "query": "tariff elimination",
        "top_k": 5,
        "search_method": "hybrid"
    }
)
results = response.json()
```

**JavaScript**:
```javascript
const response = await fetch('http://localhost:8000/api/v1/query', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
  },
  body: JSON.stringify({
    query: 'tariff elimination',
    top_k: 5,
    search_method: 'hybrid'
  })
});
const results = await response.json();
```

---

### Index Documents

#### POST /api/v1/index

Index documents from file paths.

**Request Body**:
```json
{
  "file_paths": [
    "data/raw/agreement.pdf",
    "data/raw/policy.txt"
  ],
  "chunking_strategy": "recursive",
  "chunk_size": 1000,
  "chunk_overlap": 200
}
```

**Parameters**:
- `file_paths` (array of strings, required): Paths to documents
- `chunking_strategy` (string, default: "recursive"): Chunking strategy
  - `recursive` - Preserves document structure
  - `fixed_size` - Fixed-size chunks
  - `semantic` - Sentence/paragraph boundaries
- `chunk_size` (integer, default: 1000): Chunk size in characters
- `chunk_overlap` (integer, default: 200): Overlap between chunks

**Response**:
```json
{
  "message": "Successfully indexed 2 documents",
  "documents_indexed": 2,
  "chunks_created": 250,
  "duration_seconds": 45.2
}
```

**Status Codes**:
- `200` - Success
- `400` - Invalid request
- `500` - Indexing error

**cURL**:
```bash
curl -X POST http://localhost:8000/api/v1/index \
  -H "Content-Type: application/json" \
  -d '{
    "file_paths": ["data/raw/document.pdf"],
    "chunking_strategy": "recursive"
  }'
```

---

### Upload Document

#### POST /api/v1/upload

Upload and index a single document.

**Request**: Multipart/form-data

**Parameters**:
- `file` (file, required): Document file (PDF or TXT)

**Response**:
```json
{
  "message": "Document uploaded and indexed successfully",
  "filename": "document.pdf",
  "documents_indexed": 1
}
```

**Status Codes**:
- `200` - Success
- `400` - Invalid file
- `500` - Upload/indexing error

**cURL**:
```bash
curl -X POST http://localhost:8000/api/v1/upload \
  -F "file=@data/raw/document.pdf"
```

**Python**:
```python
import requests

with open('data/raw/document.pdf', 'rb') as f:
    response = requests.post(
        "http://localhost:8000/api/v1/upload",
        files={'file': f}
    )
result = response.json()
```

**JavaScript**:
```javascript
const formData = new FormData();
formData.append('file', fileInput.files[0]);

const response = await fetch('http://localhost:8000/api/v1/upload', {
  method: 'POST',
  body: formData
});
const result = await response.json();
```

---

### Clear Index

#### DELETE /api/v1/index

Clear all indexed documents.

**Response**:
```json
{
  "message": "Index cleared successfully"
}
```

**Status Codes**:
- `200` - Success
- `500` - Clear error

**cURL**:
```bash
curl -X DELETE http://localhost:8000/api/v1/index
```

---

### Get Configuration

#### GET /api/v1/config

Get current configuration.

**Response**:
```json
{
  "embedding_model": "all-MiniLM-L6-v2",
  "chunk_size": 1000,
  "chunk_overlap": 200,
  "use_cache": true,
  "use_query_expansion": true,
  "use_multi_query": true,
  "use_reranking": true
}
```

**cURL**:
```bash
curl http://localhost:8000/api/v1/config
```

---

## Rate Limiting

Currently not implemented. For production, consider:
- 100 requests/minute per IP
- 1000 requests/hour per IP
- Token bucket algorithm

## Error Handling

All errors return JSON with `detail` field:

```json
{
  "detail": "Error message here"
}
```

Common HTTP status codes:
- `200` - Success
- `400` - Bad Request
- `404` - Not Found
- `500` - Internal Server Error
- `503` - Service Unavailable

## SDKs and Libraries

### Python Client

```python
from eco_policy_agent import APIClient

client = APIClient(base_url="http://localhost:8000")

# Query
results = client.query("tariff elimination", top_k=5)

# Index
client.index(["document.pdf"])

# Upload
client.upload("document.pdf")

# Status
status = client.status()
```

### JavaScript Client

```javascript
import { EcoPolicyAgentClient } from 'eco-policy-agent-js';

const client = new EcoPolicyAgentClient('http://localhost:8000');

// Query
const results = await client.query('tariff elimination', { topK: 5 });

// Index
await client.index(['document.pdf']);

// Upload
await client.upload(file);

// Status
const status = await client.status();
```

## Examples

See the `examples/` directory for complete examples:
- `api_client_example.py` - Python client
- `api_client_example.js` - JavaScript client
- `api_examples.sh` - cURL examples

## Support

For help:
- [API Documentation](docs/API.md)
- [GitHub Issues](https://github.com/YunfeiZHAO/eco-policy-agent/issues)
- [Discussions](https://github.com/YunfeiZHAO/eco-policy-agent/discussions)
