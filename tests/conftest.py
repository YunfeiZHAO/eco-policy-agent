"""
Pytest configuration and shared fixtures.

This module provides common fixtures for all tests.
"""

import pytest
import tempfile
import shutil
from pathlib import Path
from typing import Dict, Any, List
from unittest.mock import Mock, MagicMock

from eco_policy_agent.rag.pipeline import RAGPipeline
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline
from eco_policy_agent.rag.chunker import DocumentChunk
from eco_policy_agent.utils.pdf_parser import ParsedDocument, DocumentSection


# ============================================================================
# Path Fixtures
# ============================================================================

@pytest.fixture
def project_root() -> Path:
    """Get project root directory."""
    return Path(__file__).parent.parent


@pytest.fixture
def data_dir(project_root) -> Path:
    """Get data directory."""
    return project_root / "data"


@pytest.fixture
def sample_data_dir(data_dir) -> Path:
    """Get sample data directory."""
    return data_dir / "raw"


@pytest.fixture
def temp_dir():
    """Create a temporary directory for testing."""
    temp_dir = tempfile.mkdtemp()
    yield Path(temp_dir)
    # Cleanup
    shutil.rmtree(temp_dir, ignore_errors=True)


@pytest.fixture
def temp_vector_db(temp_dir):
    """Create a temporary vector database."""
    db_path = temp_dir / "test_chroma_db"
    yield db_path
    # Cleanup
    if db_path.exists():
        shutil.rmtree(db_path)


# ============================================================================
# Sample Document Fixtures
# ============================================================================

@pytest.fixture
def sample_text() -> str:
    """Sample text for testing."""
    return """
    Chapter 1: Introduction

    This document outlines the trade agreement provisions between
    the two nations. It covers various aspects of international
    trade including tariffs, quotas, and regulatory frameworks.

    Section 1.1: Tariffs

    Tariffs on imported goods shall be reduced by 10% annually
    over a period of five years. This gradual reduction allows
    domestic industries to adapt to increased competition.

    Chapter 2: Trade in Goods

    This chapter establishes the framework for trade in goods
    between the parties. It includes provisions for customs
    procedures, rules of origin, and trade facilitation.

    Section 2.1: Customs Procedures

    Each party shall ensure that its customs procedures are
    transparent and predictable. Import and export requirements
    shall be clearly documented and made publicly available.
    """


@pytest.fixture
def sample_document(sample_text) -> ParsedDocument:
    """Create a sample parsed document."""
    sections = [
        DocumentSection(
            level=1,
            title="Chapter 1: Introduction",
            content="This document outlines the trade agreement provisions.",
            page_num=1,
            metadata={"chapter": "1"},
        ),
        DocumentSection(
            level=2,
            title="Section 1.1: Tariffs",
            content="Tariffs on imported goods shall be reduced by 10%.",
            page_num=1,
            metadata={"section": "1.1"},
        ),
        DocumentSection(
            level=1,
            title="Chapter 2: Trade in Goods",
            content="This chapter establishes the framework for trade in goods.",
            page_num=2,
            metadata={"chapter": "2"},
        ),
    ]

    return ParsedDocument(
        source_path="test_document.txt",
        title="Sample Trade Agreement",
        sections=sections,
        full_text=sample_text,
        metadata={
            "author": "Test Author",
            "date": "2024-01-01",
            "pages": 2,
        },
    )


@pytest.fixture
def sample_chunks() -> List[DocumentChunk]:
    """Create sample document chunks."""
    return [
        DocumentChunk(
            chunk_id="chunk_1",
            content="Tariffs on imported goods shall be reduced by 10% annually.",
            metadata={
                "source": "test.txt",
                "page_num": 1,
                "section_title": "Section 1.1: Tariffs",
                "section_level": 2,
                "chunk_type": "section",
            },
        ),
        DocumentChunk(
            chunk_id="chunk_2",
            content="Each party shall ensure that its customs procedures are transparent.",
            metadata={
                "source": "test.txt",
                "page_num": 2,
                "section_title": "Section 2.1: Customs Procedures",
                "section_level": 2,
                "chunk_type": "section",
            },
        ),
        DocumentChunk(
            chunk_id="chunk_3",
            content="Import and export requirements shall be clearly documented.",
            metadata={
                "source": "test.txt",
                "page_num": 2,
                "section_title": "Section 2.1: Customs Procedures",
                "section_level": 2,
                "chunk_type": "section",
            },
        ),
    ]


@pytest.fixture
def sample_queries() -> List[str]:
    """Sample queries for testing."""
    return [
        "What are the tariff provisions?",
        "How are customs procedures regulated?",
        "What is the framework for trade in goods?",
        "Tell me about import requirements",
        "Explain the tariff reduction schedule",
    ]


# ============================================================================
# Pipeline Fixtures
# ============================================================================

@pytest.fixture
def basic_pipeline(temp_vector_db):
    """Create a basic RAG pipeline for testing."""
    pipeline = RAGPipeline(
        vector_db_path=str(temp_vector_db),
        collection_name="test_collection",
    )
    yield pipeline
    # Cleanup
    if temp_vector_db.exists():
        shutil.rmtree(temp_vector_db)


@pytest.fixture
def enhanced_pipeline(temp_vector_db):
    """Create an enhanced RAG pipeline for testing."""
    pipeline = EnhancedRAGPipeline(
        vector_db_path=str(temp_vector_db),
        collection_name="test_enhanced_collection",
        use_cache=True,
    )
    yield pipeline
    # Cleanup
    if temp_vector_db.exists():
        shutil.rmtree(temp_vector_db)


@pytest.fixture
def indexed_pipeline(basic_pipeline, sample_document):
    """Create a pipeline with indexed documents."""
    # Create a temporary file with sample content
    import tempfile

    with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False) as f:
        f.write(sample_document.full_text)
        temp_file = f.name

    try:
        # Index the document
        basic_pipeline.index_documents([temp_file])
        yield basic_pipeline
    finally:
        # Cleanup
        Path(temp_file).unlink(missing_ok=True)


# ============================================================================
# Mock Fixtures
# ============================================================================

@pytest.fixture
def mock_vector_store():
    """Create a mock vector store."""
    store = Mock()
    store.count.return_value = 100
    store.query.return_value = [
        {
            "id": "chunk_1",
            "content": "Test content",
            "metadata": {},
            "score": 0.9,
        }
    ]
    return store


@pytest.fixture
def mock_embedding_model():
    """Create a mock embedding model."""
    model = Mock()
    model.embed_query.return_value = [0.1] * 384
    model.embed_batch.return_value = [[0.1] * 384, [0.2] * 384]
    return model


@pytest.fixture
def mock_cache():
    """Create a mock cache."""
    cache = Mock()
    cache.get.return_value = None  # Cache miss by default
    cache.get_stats.return_value = {
        "hits": 10,
        "misses": 5,
        "hit_rate": 0.667,
        "total_entries": 100,
    }
    return cache


# ============================================================================
# Test Data Fixtures
# ============================================================================

@pytest.fixture
def embedding_vectors():
    """Sample embedding vectors."""
    import numpy as np

    return [
        np.random.rand(384).tolist() for _ in range(10)
    ]


@pytest.fixture
def search_results():
    """Sample search results."""
    return [
        {
            "id": f"chunk_{i}",
            "content": f"Content {i}",
            "metadata": {
                "source": f"doc_{i}.txt",
                "page_num": i,
                "score": 0.9 - (i * 0.1),
            },
        }
        for i in range(1, 6)
    ]


# ============================================================================
# Configuration Fixtures
# ============================================================================

@pytest.fixture
def test_config():
    """Test configuration."""
    return {
        "vector_store": {
            "path": "data/test_chroma_db",
            "collection_name": "test_documents",
            "embedding_model": "all-MiniLM-L6-v2",
        },
        "chunking": {
            "strategy": "fixed_size",
            "chunk_size": 256,
            "chunk_overlap": 25,
        },
        "search": {
            "default_top_k": 3,
            "default_method": "hybrid",
            "hybrid_alpha": 0.5,
        },
    }


# ============================================================================
# Performance Testing Fixtures
# ============================================================================

@pytest.fixture
def benchmark_queries():
    """Queries for benchmarking."""
    return [
        "tariff provisions",
        "customs procedures",
        "trade facilitation",
        "rules of origin",
        "import requirements",
        "export regulations",
        "trade agreements",
        "market access",
        "dispute settlement",
        "intellectual property",
    ]


@pytest.fixture
def performance_thresholds():
    """Performance thresholds for testing."""
    return {
        "max_query_time_ms": 1000,  # Max query time
        "max_index_time_s": 300,     # Max indexing time
        "min_cache_hit_rate": 0.3,   # Minimum cache hit rate
        "max_memory_mb": 512,        # Max memory usage
    }


# ============================================================================
# Helper Functions
# ============================================================================

@pytest.fixture
def create_temp_file(temp_dir):
    """Factory function to create temporary files."""
    def _create_file(content: str, suffix: str = ".txt") -> Path:
        file_path = temp_dir / f"test_{id(content)}{suffix}"
        file_path.write_text(content)
        return file_path

    return _create_file


@pytest.fixture
def create_temp_pdf(temp_dir):
    """Factory function to create temporary PDF files."""
    def _create_pdf(content: str) -> Path:
        # Create a simple text file (PDF creation requires more dependencies)
        file_path = temp_dir / f"test_{id(content)}.txt"
        file_path.write_text(content)
        return file_path

    return _create_pdf


# ============================================================================
# Test Helpers
# ============================================================================

@pytest.fixture
def assert_valid_search_result():
    """Helper to assert search result is valid."""
    def _assert(result: Dict[str, Any]) -> None:
        assert "id" in result or "chunk_id" in result
        assert "content" in result
        assert "metadata" in result
        assert isinstance(result["content"], str)
        assert len(result["content"]) > 0
        assert isinstance(result["metadata"], dict)

    return _assert


@pytest.fixture
def assert_valid_stats():
    """Helper to assert indexing stats are valid."""
    def _assert(stats: Dict[str, Any]) -> None:
        assert "total_docs" in stats
        assert "parsed" in stats
        assert "chunked" in stats
        assert "embedded" in stats
        assert "errors" in stats
        assert isinstance(stats["total_docs"], int)
        assert isinstance(stats["parsed"], int)
        assert isinstance(stats["chunked"], int)
        assert isinstance(stats["embedded"], int)
        assert isinstance(stats["errors"], list)
        assert stats["parsed"] <= stats["total_docs"]

    return _assert


# ============================================================================
# Pytest Configuration
# ============================================================================

def pytest_configure(config):
    """Configure pytest with custom markers."""
    config.addinivalue_line(
        "markers",
        "unit: Unit tests (fast, isolated)"
    )
    config.addinivalue_line(
        "markers",
        "integration: Integration tests (slower, may require external services)"
    )
    config.addinivalue_line(
        "markers",
        "slow: Slow tests (performance tests, load tests)"
    )
    config.addinivalue_line(
        "markers",
        "benchmark: Benchmark tests (measure performance)"
    )


@pytest.fixture(autouse=True)
def reset_singletons():
    """Reset singletons before each test."""
    # Import and reset any singletons
    from eco_policy_agent.config import settings
    settings.reset_config()

    yield

    # Reset after test
    settings.reset_config()
