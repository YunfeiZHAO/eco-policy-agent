"""
Test utilities and helpers for eco-policy-agent tests.

This module provides common helper functions for testing.
"""

import time
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Callable, Optional
from contextlib import contextmanager
from unittest.mock import Mock, patch
import numpy as np


def create_test_document(
    content: str,
    title: str = "Test Document",
    metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Create a test document dictionary.

    Args:
        content: Document content
        title: Document title
        metadata: Optional metadata

    Returns:
        Document dictionary
    """
    return {
        "content": content,
        "title": title,
        "metadata": metadata or {},
        "word_count": len(content.split()),
    }


def create_test_chunks(
    num_chunks: int = 5,
    chunk_size: int = 100,
) -> List[Dict[str, Any]]:
    """
    Create test document chunks.

    Args:
        num_chunks: Number of chunks to create
        chunk_size: Size of each chunk

    Returns:
        List of chunk dictionaries
    """
    chunks = []
    for i in range(num_chunks):
        chunks.append({
            "id": f"chunk_{i}",
            "content": f"Test content for chunk {i}. " * (chunk_size // 20),
            "metadata": {
                "source": "test.txt",
                "page_num": i + 1,
                "chunk_index": i,
            },
        })
    return chunks


def create_mock_embeddings(
    num_embeddings: int,
    dimension: int = 384,
) -> List[List[float]]:
    """
    Create mock embedding vectors.

    Args:
        num_embeddings: Number of embeddings to create
        dimension: Embedding dimension

    Returns:
        List of embedding vectors
    """
    return [
        np.random.rand(dimension).tolist()
        for _ in range(num_embeddings)
    ]


def assert_search_results_valid(
    results: List[Dict[str, Any]],
    min_count: int = 1,
    max_count: Optional[int] = None,
) -> None:
    """
    Assert that search results are valid.

    Args:
        results: Search results to validate
        min_count: Minimum number of results
        max_count: Maximum number of results (optional)

    Raises:
        AssertionError: If results are invalid
    """
    assert isinstance(results, list), "Results must be a list"
    assert len(results) >= min_count, f"Expected at least {min_count} results"

    if max_count is not None:
        assert len(results) <= max_count, f"Expected at most {max_count} results"

    for i, result in enumerate(results):
        assert isinstance(result, dict), f"Result {i} must be a dict"
        assert "content" in result, f"Result {i} missing 'content'"
        assert "metadata" in result, f"Result {i} missing 'metadata'"
        assert isinstance(result["content"], str), f"Result {i} content must be string"
        assert len(result["content"]) > 0, f"Result {i} content is empty"


def assert_indexing_stats_valid(
    stats: Dict[str, Any],
    expected_docs: Optional[int] = None,
) -> None:
    """
    Assert that indexing stats are valid.

    Args:
        stats: Indexing statistics
        expected_docs: Expected number of documents (optional)

    Raises:
        AssertionError: If stats are invalid
    """
    assert "total_docs" in stats, "Missing 'total_docs'"
    assert "parsed" in stats, "Missing 'parsed'"
    assert "chunked" in stats, "Missing 'chunked'"
    assert "embedded" in stats, "Missing 'embedded'"
    assert "errors" in stats, "Missing 'errors'"

    assert stats["parsed"] <= stats["total_docs"], "Parsed > Total"
    assert stats["chunked"] >= stats["parsed"], "Chunked < Parsed"
    assert stats["embedded"] <= stats["chunked"], "Embedded > Chunked"
    assert isinstance(stats["errors"], list), "Errors must be list"

    if expected_docs is not None:
        assert stats["total_docs"] == expected_docs, \
            f"Expected {expected_docs} docs, got {stats['total_docs']}"


def time_it(func: Callable, *args, **kwargs) -> tuple[Any, float]:
    """
    Time a function execution.

    Args:
        func: Function to time
        *args: Function arguments
        **kwargs: Function keyword arguments

    Returns:
        Tuple of (result, duration_seconds)
    """
    start = time.time()
    result = func(*args, **kwargs)
    duration = time.time() - start
    return result, duration


def retry_on_failure(
    func: Callable,
    max_retries: int = 3,
    delay: float = 0.1,
    exceptions: tuple = (Exception,),
) -> Any:
    """
    Retry a function on failure.

    Args:
        func: Function to retry
        max_retries: Maximum number of retries
        delay: Delay between retries in seconds
        exceptions: Exception types to catch

    Returns:
        Function result

    Raises:
        Last exception if all retries fail
    """
    last_exception = None

    for attempt in range(max_retries):
        try:
            return func()
        except exceptions as e:
            last_exception = e
            if attempt < max_retries - 1:
                time.sleep(delay)

    raise last_exception


@contextmanager
def temp_directory():
    """
    Context manager for temporary directory.

    Yields:
        Path to temporary directory
    """
    temp_dir = tempfile.mkdtemp()
    yield Path(temp_dir)
    # Cleanup
    import shutil
    shutil.rmtree(temp_dir, ignore_errors=True)


@contextmanager
def temp_file(content: str, suffix: str = ".txt"):
    """
    Context manager for temporary file.

    Args:
        content: File content
        suffix: File suffix

    Yields:
        Path to temporary file
    """
    import tempfile

    fd, path = tempfile.mkstemp(suffix=suffix)
    try:
        with open(fd, 'w') as f:
            f.write(content)
        yield Path(path)
    finally:
        Path(path).unlink(missing_ok=True)


def mock_vector_store(
    count: int = 100,
    query_results: Optional[List[Dict]] = None,
) -> Mock:
    """
    Create a mock vector store.

    Args:
        count: Number of documents in store
        query_results: Optional query results to return

    Returns:
        Mock vector store
    """
    store = Mock()
    store.count.return_value = count

    if query_results is None:
        query_results = [
            {
                "id": f"chunk_{i}",
                "content": f"Content {i}",
                "metadata": {},
                "score": 0.9 - (i * 0.1),
            }
            for i in range(5)
        ]

    store.query.return_value = query_results
    return store


def mock_embedding_model(
    dimension: int = 384,
    query_vector: Optional[List[float]] = None,
) -> Mock:
    """
    Create a mock embedding model.

    Args:
        dimension: Embedding dimension
        query_vector: Optional query vector to return

    Returns:
        Mock embedding model
    """
    model = Mock()

    if query_vector is None:
        query_vector = np.random.rand(dimension).tolist()

    model.embed_query.return_value = query_vector
    model.embed_batch.return_value = [
        np.random.rand(dimension).tolist() for _ in range(10)
    ]

    return model


def mock_cache(
    hits: int = 10,
    misses: int = 5,
    cached_result: Optional[Any] = None,
) -> Mock:
    """
    Create a mock cache.

    Args:
        hits: Number of cache hits
        misses: Number of cache misses
        cached_result: Optional result to return on hit

    Returns:
        Mock cache
    """
    cache = Mock()
    cache.get.return_value = cached_result
    cache.get_stats.return_value = {
        "hits": hits,
        "misses": misses,
        "hit_rate": hits / (hits + misses) if (hits + misses) > 0 else 0,
        "total_entries": 100,
        "evictions": 0,
        "expirations": 0,
    }
    return cache


def generate_test_queries(
    count: int = 10,
    topic: str = "trade",
) -> List[str]:
    """
    Generate test queries.

    Args:
        count: Number of queries to generate
        topic: Topic for queries

    Returns:
        List of test queries
    """
    templates = [
        f"What are the {topic} provisions?",
        f"Explain {topic} regulations",
        f"How does {topic} work?",
        f"{topic} requirements and procedures",
        f"Tell me about {topic}",
        f"Describe the {topic} framework",
        f"What are the rules for {topic}?",
        f"How is {topic} implemented?",
        f"{topic} guidelines and standards",
        f"Overview of {topic} policies",
    ]

    return templates[:count]


def compare_search_results(
    results1: List[Dict[str, Any]],
    results2: List[Dict[str, Any]],
) -> float:
    """
    Compare two sets of search results.

    Args:
        results1: First set of results
        results2: Second set of results

    Returns:
        Jaccard similarity (0-1)
    """
    ids1 = {r.get("id", r.get("chunk_id")) for r in results1}
    ids2 = {r.get("id", r.get("chunk_id")) for r in results2}

    intersection = len(ids1 & ids2)
    union = len(ids1 | ids2)

    return intersection / union if union > 0 else 0.0


def wait_for_condition(
    condition: Callable[[], bool],
    timeout: float = 5.0,
    poll_interval: float = 0.1,
) -> bool:
    """
    Wait for a condition to become true.

    Args:
        condition: Function that returns boolean
        timeout: Maximum time to wait in seconds
        poll_interval: Time between checks in seconds

    Returns:
        True if condition became true, False if timeout
    """
    start = time.time()

    while time.time() - start < timeout:
        if condition():
            return True
        time.sleep(poll_interval)

    return False


def create_test_pdf(
    content: str,
    output_path: Path,
) -> None:
    """
    Create a test PDF file (simplified as text file for testing).

    Args:
        content: PDF content
        output_path: Path to save PDF
    """
    output_path.write_text(content)


def assert_performance_within_threshold(
    duration: float,
    threshold: float,
    operation: str = "operation",
) -> None:
    """
    Assert that performance is within threshold.

    Args:
        duration: Actual duration in seconds
        threshold: Threshold duration in seconds
        operation: Operation name for error message

    Raises:
        AssertionError: If duration exceeds threshold
    """
    assert duration <= threshold, \
        f"{operation} took {duration:.2f}s, exceeds threshold of {threshold:.2f}s"


def calculate_hit_rate(
    cache_hits: int,
    cache_misses: int,
) -> float:
    """
    Calculate cache hit rate.

    Args:
        cache_hits: Number of cache hits
        cache_misses: Number of cache misses

    Returns:
        Hit rate (0-1)
    """
    total = cache_hits + cache_misses
    return cache_hits / total if total > 0 else 0.0


def create_test_collection_name() -> str:
    """
    Create a unique test collection name.

    Returns:
        Unique collection name
    """
    import uuid
    return f"test_collection_{uuid.uuid4().hex[:8]}"


def cleanup_test_collection(
    pipeline,
    collection_name: str,
) -> None:
    """
    Cleanup a test collection.

    Args:
        pipeline: RAG pipeline instance
        collection_name: Collection name to cleanup
    """
    try:
        # Delete the collection if possible
        if hasattr(pipeline.vector_store, 'client'):
            pipeline.vector_store.client.delete_collection(collection_name)
    except Exception:
        # Ignore cleanup errors
        pass


class Timer:
    """Simple timer for measuring execution time."""

    def __init__(self):
        """Initialize timer."""
        self.start_time = None
        self.end_time = None
        self.duration = None

    def __enter__(self):
        """Start timer."""
        self.start_time = time.time()
        return self

    def __exit__(self, *args):
        """Stop timer."""
        self.end_time = time.time()
        self.duration = self.end_time - self.start_time

    def elapsed(self) -> float:
        """
        Get elapsed time.

        Returns:
            Elapsed time in seconds
        """
        if self.duration is not None:
            return self.duration
        elif self.start_time is not None:
            return time.time() - self.start_time
        else:
            return 0.0
