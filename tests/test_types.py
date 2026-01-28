"""
Tests for type definitions and protocols.

Tests type aliases and Protocol classes in the types module.
"""

from pathlib import Path

from eco_policy_agent.types import (
    Alpha,
    ChunkingStrategy,
    FilePath,
    FilePaths,
    Metadata,
    Query,
    Score,
    SearchResult,
    SearchResults,
    TopK,
)


class TestTypeAliases:
    """Test type aliases for better type checking."""

    def test_file_path_alias(self):
        """Test FilePath type alias accepts str and Path."""
        # String file path
        str_path: FilePath = "/path/to/document.pdf"
        assert isinstance(str_path, str)

        # Path object
        path_obj: FilePath = Path("/path/to/document.pdf")
        assert isinstance(path_obj, Path)

    def test_file_paths_alias(self):
        """Test FilePaths type alias accepts list of paths."""
        # List of strings
        str_paths: FilePaths = ["/path/doc1.pdf", "/path/doc2.pdf"]
        assert len(str_paths) == 2
        assert all(isinstance(p, str) for p in str_paths)

        # List of Path objects
        path_objs: FilePaths = [
            Path("/path/doc1.pdf"),
            Path("/path/doc2.pdf")
        ]
        assert len(path_objs) == 2
        assert all(isinstance(p, Path) for p in path_objs)

        # Mixed list (though not recommended)
        mixed_paths: FilePaths = [
            "/path/doc1.pdf",
            Path("/path/doc2.pdf")
        ]
        assert len(mixed_paths) == 2

    def test_metadata_alias(self):
        """Test Metadata type alias."""
        metadata: Metadata = {
            "source": "document.pdf",
            "page": 5,
            "author": "Test Author",
            "tags": ["tag1", "tag2"],
            "confidence": 0.95
        }
        assert "source" in metadata
        assert metadata["page"] == 5
        assert isinstance(metadata["tags"], list)

    def test_query_alias(self):
        """Test Query type alias."""
        query: Query = "What are the environmental regulations?"
        assert isinstance(query, str)
        assert len(query) > 0

    def test_top_k_alias(self):
        """Test TopK type alias."""
        top_k: TopK = 10
        assert isinstance(top_k, int)
        assert top_k > 0

    def test_score_alias(self):
        """Test Score type alias."""
        score: Score = 0.95
        assert isinstance(score, float)
        assert 0.0 <= score <= 1.0

    def test_alpha_alias(self):
        """Test Alpha type alias for hybrid search."""
        alpha: Alpha = 0.7
        assert isinstance(alpha, float)
        assert 0.0 <= alpha <= 1.0

    def test_chunking_strategy_alias(self):
        """Test ChunkingStrategy type alias."""
        strategy: ChunkingStrategy = "hierarchical"
        assert isinstance(strategy, str)
        assert strategy in ["hierarchical", "fixed_size", "semantic", "hybrid"]


class TestSearchResultProtocol:
    """Test SearchResult protocol implementation."""

    def test_search_result_implementation(self):
        """Test that a class can implement SearchResult protocol."""

        class DocumentResult:
            """Implementation of SearchResult protocol."""

            def __init__(self, id: str, content: str, metadata: dict, score: float):
                self.id = id
                self.content = content
                self.metadata = metadata
                self.score = score

            def get(self, key: str, default=None):
                """Get value from result."""
                return self.metadata.get(key, default)

        # Create instance
        result = DocumentResult(
            id="doc123",
            content="Sample content",
            metadata={"source": "test.pdf", "page": 1},
            score=0.95
        )

        # Test protocol attributes
        assert result.id == "doc123"
        assert result.content == "Sample content"
        assert result.metadata["source"] == "test.pdf"
        assert result.score == 0.95

        # Test get method
        assert result.get("source") == "test.pdf"
        assert result.get("missing", "default") == "default"

        # Test type checking with SearchResult
        search_result: SearchResult = result
        assert search_result.id == "doc123"
        assert search_result.content == "Sample content"

    def test_search_results_list(self):
        """Test SearchResults type alias."""

        class SimpleResult:
            """Simple result implementation."""

            def __init__(self, id: str, content: str, score: float):
                self.id = id
                self.content = content
                self.metadata = {}
                self.score = score

            def get(self, key: str, default=None):
                return default

        results: SearchResults = [
            SimpleResult("doc1", "Content 1", 0.9),
            SimpleResult("doc2", "Content 2", 0.8),
            SimpleResult("doc3", "Content 3", 0.7),
        ]

        assert len(results) == 3
        assert results[0].id == "doc1"
        assert results[2].score == 0.7


class TestTypeCompatibility:
    """Test type compatibility and conversions."""

    def test_metadata_construction(self):
        """Test various ways to construct Metadata."""
        # Empty metadata
        empty: Metadata = {}
        assert len(empty) == 0

        # Simple metadata
        simple: Metadata = {"source": "test.pdf"}
        assert simple["source"] == "test.pdf"

        # Complex metadata with nested structures
        complex_meta: Metadata = {
            "source": "test.pdf",
            "page": 5,
            "authors": ["Author 1", "Author 2"],
            "nested": {"key": "value"},
            "null_value": None
        }
        assert complex_meta["nested"]["key"] == "value"
        assert complex_meta["null_value"] is None

    def test_search_score_ranges(self):
        """Test typical score ranges."""
        # Perfect score
        perfect: Score = 1.0

        # Good score
        good: Score = 0.8

        # Medium score
        medium: Score = 0.5

        # Low score
        low: Score = 0.2

        # Zero score
        zero: Score = 0.0

        assert perfect >= good >= medium >= low >= zero

    def test_alpha_parameter_values(self):
        """Test alpha parameter for hybrid search."""
        # Pure BM25
        alpha_bm25: Alpha = 0.0

        # Balanced
        alpha_balanced: Alpha = 0.5

        # Pure semantic
        alpha_semantic: Alpha = 1.0

        # Custom weighting
        alpha_custom: Alpha = 0.7

        assert alpha_bm25 == 0.0
        assert alpha_balanced == 0.5
        assert alpha_semantic == 1.0
        assert alpha_custom == 0.7

    def test_top_k_typical_values(self):
        """Test typical top_k values."""
        small: TopK = 5
        medium: TopK = 10
        large: TopK = 50
        very_large: TopK = 100

        assert small < medium < large < very_large

    def test_chunking_strategy_values(self):
        """Test valid chunking strategy values."""
        strategies = [
            "hierarchical",
            "fixed_size",
            "semantic",
            "hybrid"
        ]

        for strategy in strategies:
            chunking_strategy: ChunkingStrategy = strategy
            assert chunking_strategy in strategies
