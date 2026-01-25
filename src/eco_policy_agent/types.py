"""
Type definitions and aliases for eco-policy-agent.

This module provides type hints for better IDE support and type checking.
"""

from pathlib import Path
from typing import (
    Any,
    Dict,
    List,
    Optional,
    Protocol,
    TypeVar,
    Union,
)
from collections.abc import Callable

# ============================================================================
# Basic Types
# ============================================================================

# File system paths
FilePath = Union[str, Path]
FilePaths = list[FilePath]

# Document types
DocumentID = str
Content = str
Metadata = dict[str, Any]

# Search types
Query = str
TopK = int
Score = float
Alpha = float  # Hybrid search parameter (0-1)

# Chunking types
ChunkSize = int
ChunkOverlap = int
ChunkingStrategy = str  # "hierarchical", "fixed_size", "semantic", "hybrid"

# Search methods
SearchMethod = str  # "hybrid", "vector", "keyword", "bm25"

# ============================================================================
# Result Types
# ============================================================================

class SearchResult(Protocol):
    """Protocol for search results."""

    id: str
    content: str
    metadata: Metadata
    score: float | None

    def get(self, key: str, default: Any = None) -> Any:
        """Get value from result."""
        ...


SearchResults = list[SearchResult]

# ============================================================================
# Statistics Types
# ============================================================================

class IndexingStats(Protocol):
    """Protocol for indexing statistics."""

    total_docs: int
    parsed: int
    chunked: int
    embedded: int
    errors: list[str]


class PipelineStats(Protocol):
    """Protocol for pipeline statistics."""

    documents_indexed: int
    chunks_indexed: int
    collection_name: str
    vector_db_path: str


class CacheStats(Protocol):
    """Protocol for cache statistics."""

    hits: int
    misses: int
    hit_rate: float
    total_entries: int
    evictions: int
    expirations: int


# ============================================================================
# Configuration Types
# ============================================================================

class PipelineConfig(Protocol):
    """Protocol for pipeline configuration."""

    embedding_model: str
    vector_db_path: str
    collection_name: str
    chunking_strategy: ChunkingStrategy
    chunk_size: ChunkSize
    chunk_overlap: ChunkOverlap
    hybrid_alpha: Alpha


class CacheConfig(Protocol):
    """Protocol for cache configuration."""

    cache_dir: str
    ttl_hours: int
    max_size: int
    use_semantic: bool
    similarity_threshold: float


# ============================================================================
# Filter Types
# ============================================================================

FilterDict = dict[str, Any]
FilterCallable = Callable[[Metadata], bool]

# ============================================================================
# Evaluation Types
# ============================================================================

class EvaluationMetrics(Protocol):
    """Protocol for evaluation metrics."""

    precision_at_k: dict[int, float]
    recall_at_k: dict[int, float]
    f1_at_k: dict[int, float]
    mrr: float
    map: float
    ndcg: dict[int, float] | None


class BenchmarkResult(Protocol):
    """Protocol for benchmark results."""

    name: str
    iterations: int
    mean_time: float
    median_time: float
    min_time: float
    max_time: float
    std_dev: float
    throughput: float


# ============================================================================
# Pipeline Protocols
# ============================================================================

class RAGPipelineProtocol(Protocol):
    """Protocol for RAG pipelines."""

    def index_documents(
        self,
        pdf_paths: FilePaths,
        force_reindex: bool = False,
    ) -> IndexingStats:
        """Index documents into the pipeline."""
        ...

    def query(
        self,
        query_text: Query,
        top_k: TopK = 5,
        method: SearchMethod = "hybrid",
    ) -> SearchResults:
        """Query the pipeline."""
        ...

    def get_context(
        self,
        query: Query,
        top_k: TopK = 3,
        max_length: int = 2000,
    ) -> str:
        """Get formatted context for a query."""
        ...

    def get_stats(self) -> PipelineStats:
        """Get pipeline statistics."""
        ...


class EnhancedRAGPipelineProtocol(RAGPipelineProtocol, Protocol):
    """Protocol for enhanced RAG pipelines."""

    def query(  # type: ignore[override]
        self,
        query_text: Query,
        top_k: TopK = 5,
        use_cache: bool = True,
        use_query_expansion: bool = False,
        use_multi_query: bool = False,
        use_reranking: bool = False,
        explain: bool = False,
        **kwargs: Any
    ) -> SearchResults:
        """Query with enhanced features."""
        ...


# ============================================================================
# Callable Types
# ============================================================================

QueryFunction = Callable[[Query, TopK], SearchResults]
EmbeddingFunction = Callable[[list[Content]], list[list[float]]]
FilterFunction = Callable[[SearchResults], SearchResults]
ValidationFunction = Callable[[Any], bool]

# ============================================================================
# Generic Types
# ============================================================================

T = TypeVar('T')
T_co = TypeVar('T_co', covariant=True)
T_contra = TypeVar('T_contra', contravariant=True)

# ============================================================================
# Common Data Structures
# ============================================================================

class DocumentChunk(Protocol):
    """Protocol for document chunks."""

    chunk_id: str
    content: Content
    metadata: Metadata

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        ...


DocumentChunks = list[DocumentChunk]

class ParsedDocument(Protocol):
    """Protocol for parsed documents."""

    source_path: str
    title: str
    sections: list[Any]
    full_text: str
    metadata: Metadata


class QueryExplanation(Protocol):
    """Protocol for query explanations."""

    query: str
    method: SearchMethod
    results: SearchResults
    cached: bool
    expansion_used: bool
    reranking_used: bool
    duration_ms: float


# ============================================================================
# Error Types
# ============================================================================

class ErrorDetails(Protocol):
    """Protocol for error details."""

    message: str
    error_type: str
    context: dict[str, Any] | None


# ============================================================================
# API Types
# ============================================================================

class APIResponse(Protocol):
    """Protocol for API responses."""

    status: str
    data: dict[str, Any] | None
    error: str | None


class QueryRequest(Protocol):
    """Protocol for query requests."""

    query: Query
    top_k: TopK
    search_method: SearchMethod
    alpha: Alpha | None


class IndexRequest(Protocol):
    """Protocol for index requests."""

    file_paths: FilePaths
    chunking_strategy: ChunkingStrategy
    chunk_size: ChunkSize
    chunk_overlap: ChunkOverlap


# ============================================================================
# Monitoring Types
# ============================================================================

class MetricValue(Protocol):
    """Protocol for metric values."""

    name: str
    value: float
    labels: dict[str, str]
    timestamp: float


class HealthCheck(Protocol):
    """Protocol for health checks."""

    status: str  # "healthy", "degraded", "unhealthy"
    checks: dict[str, str]
    uptime_seconds: float


# ============================================================================
# Export All Types
# ============================================================================

__all__ = [
    # Basic Types
    "FilePath",
    "FilePaths",
    "DocumentID",
    "Content",
    "Metadata",
    "Query",
    "TopK",
    "Score",
    "Alpha",
    "ChunkSize",
    "ChunkOverlap",
    "ChunkingStrategy",
    "SearchMethod",
    # Result Types
    "SearchResult",
    "SearchResults",
    "IndexingStats",
    "PipelineStats",
    "CacheStats",
    # Configuration Types
    "PipelineConfig",
    "CacheConfig",
    # Filter Types
    "FilterDict",
    "FilterCallable",
    # Evaluation Types
    "EvaluationMetrics",
    "BenchmarkResult",
    # Pipeline Protocols
    "RAGPipelineProtocol",
    "EnhancedRAGPipelineProtocol",
    # Callable Types
    "QueryFunction",
    "EmbeddingFunction",
    "FilterFunction",
    "ValidationFunction",
    # Data Structures
    "DocumentChunk",
    "DocumentChunks",
    "ParsedDocument",
    "QueryExplanation",
    # Error Types
    "ErrorDetails",
    # API Types
    "APIResponse",
    "QueryRequest",
    "IndexRequest",
    # Monitoring Types
    "MetricValue",
    "HealthCheck",
]
