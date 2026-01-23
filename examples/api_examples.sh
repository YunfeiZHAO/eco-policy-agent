#!/bin/bash
#
# cURL examples for Eco-Policy-Agent REST API
#
# Demonstrates how to use the REST API via cURL.

BASE_URL="http://localhost:8000"

echo "=========================================="
echo "Eco-Policy-Agent API cURL Examples"
echo "=========================================="

# 1. Health Check
echo ""
echo "1. Health Check"
echo "--------------------"
curl -s "${BASE_URL}/health" | jq '.'

# 2. System Status
echo ""
echo "2. System Status"
echo "--------------------"
curl -s "${BASE_URL}/api/v1/status" | jq '.'

# 3. Configuration
echo ""
echo "3. Configuration"
echo "--------------------"
curl -s "${BASE_URL}/api/v1/config" | jq '.'

# 4. Query
echo ""
echo "4. Query Example"
echo "--------------------"
curl -s -X POST "${BASE_URL}/api/v1/query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "tariff elimination",
    "top_k": 3,
    "search_method": "hybrid"
  }' | jq '.'

# 5. Query with Explanation
echo ""
echo "5. Query with Explanation"
echo "--------------------"
curl -s -X POST "${BASE_URL}/api/v1/query" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "dispute resolution",
    "top_k": 5,
    "explain": true
  }' | jq '.'

# 6. Index Documents (if files exist)
echo ""
echo "6. Index Documents"
echo "--------------------"

# Check if sample documents exist
if [ -f "data/raw/sample_policy_document.txt" ]; then
  curl -s -X POST "${BASE_URL}/api/v1/index" \
    -H "Content-Type: application/json" \
    -d '{
      "file_paths": ["data/raw/sample_policy_document.txt"],
      "chunking_strategy": "recursive",
      "chunk_size": 1000,
      "chunk_overlap": 200
    }' | jq '.'
else
  echo "No sample documents found in data/raw/"
fi

# 7. Upload Document (if file exists)
echo ""
echo "7. Upload Document"
echo "--------------------"

if [ -f "data/raw/sample_policy_document.txt" ]; then
  curl -s -X POST "${BASE_URL}/api/v1/upload" \
    -F "file=@data/raw/sample_policy_document.txt" | jq '.'
else
  echo "No sample documents found in data/raw/"
fi

# 8. Metrics
echo ""
echo "8. Metrics (Prometheus format)"
echo "--------------------"
curl -s "${BASE_URL}/metrics" | head -20

echo ""
echo "=========================================="
echo "Examples complete!"
echo "=========================================="
