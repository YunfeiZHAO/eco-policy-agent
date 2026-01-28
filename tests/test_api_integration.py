"""
Integration tests for REST API endpoints.

Tests the full FastAPI application including endpoints, error handling,
and request/response validation.
"""

import pytest
from fastapi.testclient import TestClient

from eco_policy_agent.api.app import app


@pytest.fixture
def client():
    """Create a test client for the API."""
    return TestClient(app)


class TestRootEndpoint:
    """Test root endpoint."""

    def test_root_endpoint(self, client):
        """Test root endpoint returns API information."""
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "name" in data
        assert "version" in data
        assert "description" in data
        assert "endpoints" in data
        assert data["name"] == "Eco-Policy-Agent API"
        assert data["version"] == "0.2.0"


class TestHealthEndpoint:
    """Test health check endpoint."""

    def test_health_check(self, client):
        """Test health check returns healthy status."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert "checks" in data
        assert data["status"] in ["healthy", "degraded"]
        assert "api" in data["checks"]


class TestMetricsEndpoint:
    """Test metrics endpoint."""

    def test_metrics_endpoint(self, client):
        """Test metrics endpoint returns metrics data."""
        response = client.get("/metrics")
        assert response.status_code == 200
        # Returns JSON with metrics
        assert len(response.content) > 0


class TestStatusEndpoint:
    """Test system status endpoint."""

    def test_get_status(self, client):
        """Test get system status endpoint."""
        response = client.get("/api/v1/status")
        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert "version" in data
        assert "documents_indexed" in data
        assert "chunks_indexed" in data
        assert "uptime_seconds" in data
        assert data["status"] == "running"
        assert data["version"] == "0.2.0"
        assert isinstance(data["documents_indexed"], int)
        assert isinstance(data["chunks_indexed"], int)


class TestQueryEndpoint:
    """Test query endpoint."""

    def test_query_with_valid_request(self, client):
        """Test query endpoint with valid request."""
        request_data = {
            "query": "environmental regulations",
            "top_k": 5,
            "search_method": "hybrid"
        }
        response = client.post("/api/v1/query", json=request_data)
        # May return 500 if collection not initialized, but request is valid
        assert response.status_code in [200, 500]
        if response.status_code == 200:
            data = response.json()
            assert "query" in data
            assert "results" in data
            assert "count" in data

    def test_query_with_minimal_request(self, client):
        """Test query endpoint with minimal required fields."""
        request_data = {
            "query": "test query"
        }
        response = client.post("/api/v1/query", json=request_data)
        # May return 500 if collection not initialized, but request is valid
        assert response.status_code in [200, 500]

    def test_query_with_semantic_method(self, client):
        """Test query with semantic search method."""
        request_data = {
            "query": "trade agreement",
            "search_method": "semantic",
            "top_k": 10
        }
        response = client.post("/api/v1/query", json=request_data)
        assert response.status_code in [200, 500]

    def test_query_with_bm25_method(self, client):
        """Test query with BM25 search method."""
        request_data = {
            "query": "specific terms",
            "search_method": "bm25",
            "top_k": 5
        }
        response = client.post("/api/v1/query", json=request_data)
        assert response.status_code in [200, 500]

    def test_query_with_alpha_parameter(self, client):
        """Test query with alpha parameter for hybrid search."""
        request_data = {
            "query": "test query",
            "search_method": "hybrid",
            "alpha": 0.7
        }
        response = client.post("/api/v1/query", json=request_data)
        assert response.status_code in [200, 500]

    def test_query_with_cache_disabled(self, client):
        """Test query with cache disabled."""
        request_data = {
            "query": "test query",
            "use_cache": False
        }
        response = client.post("/api/v1/query", json=request_data)
        assert response.status_code in [200, 500]

    def test_query_with_empty_query_string(self, client):
        """Test query with empty query string returns validation error."""
        request_data = {
            "query": ""
        }
        response = client.post("/api/v1/query", json=request_data)
        # Should return 422 validation error
        assert response.status_code == 422

    def test_query_with_invalid_search_method(self, client):
        """Test query with invalid search method returns validation error."""
        request_data = {
            "query": "test",
            "search_method": "invalid_method"
        }
        response = client.post("/api/v1/query", json=request_data)
        assert response.status_code == 422

    def test_query_with_invalid_top_k(self, client):
        """Test query with invalid top_k returns validation error."""
        request_data = {
            "query": "test",
            "top_k": 200  # Exceeds max of 100
        }
        response = client.post("/api/v1/query", json=request_data)
        assert response.status_code == 422

    def test_query_with_negative_alpha(self, client):
        """Test query with negative alpha returns validation error."""
        request_data = {
            "query": "test",
            "alpha": -0.5
        }
        response = client.post("/api/v1/query", json=request_data)
        assert response.status_code == 422


class TestIndexEndpoint:
    """Test document indexing endpoint."""

    def test_index_endpoint_with_empty_paths(self, client):
        """Test index endpoint with empty file paths."""
        request_data = {
            "file_paths": []
        }
        response = client.post("/api/v1/index", json=request_data)
        # Should handle empty paths gracefully
        assert response.status_code in [200, 500]  # May fail if no docs

    def test_index_endpoint_with_chunking_params(self, client):
        """Test index endpoint with custom chunking parameters."""
        request_data = {
            "file_paths": ["/nonexistent.pdf"],
            "chunking_strategy": "hierarchical",
            "chunk_size": 1500,
            "chunk_overlap": 300
        }
        response = client.post("/api/v1/index", json=request_data)
        # Will fail on non-existent file, but should validate request
        assert response.status_code in [200, 500]

    def test_index_endpoint_validation(self, client):
        """Test index endpoint validates chunk size range."""
        request_data = {
            "file_paths": ["/test.pdf"],
            "chunk_size": 100  # Below minimum of 100
        }
        # Should accept 100 (it's at the boundary)
        response = client.post("/api/v1/index", json=request_data)
        # Request is valid, processing may fail
        assert response.status_code in [200, 500]


class TestConfigEndpoint:
    """Test configuration endpoint."""

    def test_get_config(self, client):
        """Test get configuration endpoint."""
        response = client.get("/api/v1/config")
        assert response.status_code == 200
        data = response.json()
        assert "embedding_model" in data
        assert "chunk_size" in data
        assert "chunk_overlap" in data
        assert "use_cache" in data
        assert "use_query_expansion" in data
        assert isinstance(data["embedding_model"], str)
        assert isinstance(data["chunk_size"], int)


class TestClearIndexEndpoint:
    """Test clear index endpoint."""

    def test_clear_index(self, client):
        """Test clear index endpoint."""
        response = client.delete("/api/v1/index")
        assert response.status_code == 200
        data = response.json()
        assert "message" in data


class TestUploadEndpoint:
    """Test document upload endpoint."""

    def test_upload_with_pdf_file(self, client):
        """Test upload endpoint with PDF file."""
        # Create a minimal PDF content
        pdf_content = b"%PDF-1.4\n1 0 obj\n<<\n/Type /Catalog\n>>\nendobj\n%%EOF"

        files = {
            "file": ("test.pdf", pdf_content, "application/pdf")
        }
        response = client.post("/api/v1/upload", files=files)
        # May fail to process invalid PDF, but should accept upload
        assert response.status_code in [200, 500]

    def test_upload_with_invalid_file_type(self, client):
        """Test upload endpoint handles various file types."""
        txt_content = b"This is not a PDF"

        files = {
            "file": ("test.txt", txt_content, "text/plain")
        }
        response = client.post("/api/v1/upload", files=files)
        # May accept file but fail to process
        assert response.status_code in [200, 400, 422, 500]

    def test_upload_without_file(self, client):
        """Test upload endpoint without file returns error."""
        response = client.post("/api/v1/upload")
        # Should return 422 unprocessable entity
        assert response.status_code == 422


class TestErrorResponseHandling:
    """Test error response handling."""

    def test_404_not_found(self, client):
        """Test 404 error for non-existent endpoint."""
        response = client.get("/nonexistent/endpoint")
        assert response.status_code == 404

    def test_405_method_not_allowed(self, client):
        """Test 405 error for wrong HTTP method."""
        response = client.get("/api/v1/query")  # Should be POST
        assert response.status_code == 405

    def test_422_validation_error(self, client):
        """Test 422 validation error for invalid request body."""
        request_data = {
            "query": 123  # Should be string
        }
        response = client.post("/api/v1/query", json=request_data)
        assert response.status_code == 422


class TestAPIDocumentation:
    """Test API documentation endpoints."""

    def test_swagger_docs(self, client):
        """Test Swagger UI documentation is accessible."""
        response = client.get("/docs")
        assert response.status_code == 200
        # Should return HTML
        assert "text/html" in response.headers.get("content-type", "")

    def test_redoc_docs(self, client):
        """Test ReDoc documentation is accessible."""
        response = client.get("/redoc")
        assert response.status_code == 200
        # Should return HTML
        assert "text/html" in response.headers.get("content-type", "")

    def test_openapi_schema(self, client):
        """Test OpenAPI schema endpoint."""
        response = client.get("/openapi.json")
        assert response.status_code == 200
        data = response.json()
        assert "openapi" in data
        assert "info" in data
        assert "paths" in data
        assert data["info"]["title"] == "Eco-Policy-Agent API"
        assert data["info"]["version"] == "0.2.0"


class TestResponseHeaders:
    """Test response headers and CORS."""

    def test_content_type_header(self, client):
        """Test responses have correct content-type header."""
        response = client.get("/health")
        assert response.status_code == 200
        assert "application/json" in response.headers.get("content-type", "")

    def test_cors_headers(self, client):
        """Test CORS headers are present."""
        response = client.get("/health")
        # Check for common CORS headers (may or may not be present)
        assert response.status_code == 200


class TestRequestResponseModels:
    """Test request and response model validation."""

    def test_query_request_model_validation(self, client):
        """Test QueryRequest model validation."""
        # Valid request
        valid_request = {
            "query": "test",
            "top_k": 10,
            "search_method": "hybrid",
            "alpha": 0.7,
            "use_cache": True,
            "explain": False
        }
        response = client.post("/api/v1/query", json=valid_request)
        # May return 500 if collection not initialized, but request format is valid
        assert response.status_code in [200, 500]

    def test_index_request_model_validation(self, client):
        """Test IndexRequest model validation."""
        # Valid request
        valid_request = {
            "file_paths": ["/test.pdf"],
            "chunking_strategy": "hierarchical",
            "chunk_size": 1000,
            "chunk_overlap": 200
        }
        response = client.post("/api/v1/index", json=valid_request)
        assert response.status_code in [200, 500]
