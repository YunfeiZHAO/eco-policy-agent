#!/usr/bin/env python3
"""
Python client example for Eco-Policy-Agent REST API.

Demonstrates how to use the REST API from Python.
"""

import requests
import time
from pathlib import Path
from typing import List, Dict, Any, Optional


class EcoPolicyAgentClient:
    """Python client for Eco-Policy-Agent REST API."""

    def __init__(self, base_url: str = "http://localhost:8000", timeout: int = 300):
        """Initialize the client.

        Args:
            base_url: Base URL of the API server
            timeout: Request timeout in seconds
        """
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()

    def _request(
        self,
        method: str,
        endpoint: str,
        **kwargs
    ) -> Dict[str, Any]:
        """Make an API request.

        Args:
            method: HTTP method
            endpoint: API endpoint
            **kwargs: Additional arguments for requests

        Returns:
            Response JSON

        Raises:
            requests.HTTPError: On HTTP errors
        """
        url = f"{self.base_url}{endpoint}"

        response = self.session.request(
            method,
            url,
            timeout=self.timeout,
            **kwargs
        )

        response.raise_for_status()
        return response.json()

    def health(self) -> Dict[str, Any]:
        """Check API health.

        Returns:
            Health check response
        """
        return self._request("GET", "/health")

    def status(self) -> Dict[str, Any]:
        """Get system status.

        Returns:
            System status
        """
        return self._request("GET", "/api/v1/status")

    def config(self) -> Dict[str, Any]:
        """Get current configuration.

        Returns:
            Configuration
        """
        return self._request("GET", "/api/v1/config")

    def query(
        self,
        query: str,
        top_k: int = 5,
        search_method: str = "hybrid",
        alpha: Optional[float] = None,
        use_cache: bool = True,
        explain: bool = False
    ) -> Dict[str, Any]:
        """Execute a query.

        Args:
            query: Query text
            top_k: Number of results
            search_method: Search method (vector, bm25, hybrid)
            alpha: Alpha for hybrid search
            use_cache: Enable caching
            explain: Return explanation

        Returns:
            Query results
        """
        payload = {
            "query": query,
            "top_k": top_k,
            "search_method": search_method,
            "use_cache": use_cache,
            "explain": explain,
        }

        if alpha is not None:
            payload["alpha"] = alpha

        return self._request("POST", "/api/v1/query", json=payload)

    def index(
        self,
        file_paths: List[str],
        chunking_strategy: str = "recursive",
        chunk_size: int = 1000,
        chunk_overlap: int = 200
    ) -> Dict[str, Any]:
        """Index documents.

        Args:
            file_paths: List of file paths
            chunking_strategy: Chunking strategy
            chunk_size: Chunk size
            chunk_overlap: Chunk overlap

        Returns:
            Indexing result
        """
        payload = {
            "file_paths": file_paths,
            "chunking_strategy": chunking_strategy,
            "chunk_size": chunk_size,
            "chunk_overlap": chunk_overlap,
        }

        return self._request("POST", "/api/v1/index", json=payload)

    def upload(self, file_path: str) -> Dict[str, Any]:
        """Upload and index a document.

        Args:
            file_path: Path to file

        Returns:
            Upload result
        """
        with open(file_path, "rb") as f:
            files = {"file": f}
            return self._request("POST", "/api/v1/upload", files=files)

    def clear_index(self) -> Dict[str, Any]:
        """Clear all indexed documents.

        Returns:
            Clear result
        """
        return self._request("DELETE", "/api/v1/index")

    def metrics(self) -> str:
        """Get metrics in Prometheus format.

        Returns:
            Metrics text
        """
        response = self.session.get(
            f"{self.base_url}/metrics",
            timeout=self.timeout
        )
        response.raise_for_status()
        return response.text


def main():
    """Example usage of the client."""
    # Initialize client
    client = EcoPolicyAgentClient(base_url="http://localhost:8000")

    print("=" * 70)
    print("Eco-Policy-Agent Python Client Example")
    print("=" * 70)

    # Health check
    print("\n1. Health Check")
    print("-" * 70)
    health = client.health()
    print(f"Status: {health['status']}")
    print(f"Checks: {health['checks']}")

    # System status
    print("\n2. System Status")
    print("-" * 70)
    status = client.status()
    print(f"Status: {status['status']}")
    print(f"Version: {status['version']}")
    print(f"Documents indexed: {status['documents_indexed']}")
    print(f"Chunks indexed: {status['chunks_indexed']}")
    print(f"Uptime: {status['uptime_seconds']:.2f} seconds")

    # Configuration
    print("\n3. Configuration")
    print("-" * 70)
    config = client.config()
    print(f"Embedding model: {config['embedding_model']}")
    print(f"Chunk size: {config['chunk_size']}")
    print(f"Cache enabled: {config['use_cache']}")

    # Check if documents are indexed
    if status['documents_indexed'] == 0:
        print("\n⚠️  No documents indexed.")
        print("   Please index documents first using:")
        print("   client.index(['data/raw/document.pdf'])")
        return

    # Query examples
    print("\n4. Query Examples")
    print("-" * 70)

    queries = [
        "tariff elimination",
        "dispute resolution",
        "intellectual property",
    ]

    for query_text in queries:
        print(f"\nQuery: {query_text}")

        start = time.time()
        results = client.query(query_text, top_k=3)
        elapsed = time.time() - start

        print(f"Results: {results['count']}")
        print(f"Duration: {results['duration_seconds']:.3f}s")
        print(f"Cached: {results.get('cached', False)}")

        if results['results']:
            print("\nTop result:")
            top = results['results'][0]
            print(f"  Score: {top['score']:.3f}")
            print(f"  Source: {top['metadata'].get('source', 'N/A')}")
            print(f"  Preview: {top['content'][:100]}...")

    # Metrics
    print("\n5. Metrics (Prometheus format)")
    print("-" * 70)
    metrics = client.metrics()
    print(metrics[:500] + "..." if len(metrics) > 500 else metrics)

    print("\n" + "=" * 70)
    print("✅ Example complete!")
    print("=" * 70)


if __name__ == "__main__":
    main()
