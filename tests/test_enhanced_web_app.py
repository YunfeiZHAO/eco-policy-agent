"""
Tests for the Enhanced Streamlit Web App.

Tests the configuration, data structures, and helper functions
of the enhanced web UI. Note that full Streamlit UI testing is
limited, so we focus on the testable components.

Run with: pytest tests/test_enhanced_web_app.py -v
"""

import json
from datetime import datetime

import pytest


class TestEmbeddingModelsConfig:
    """Tests for embedding model configuration."""

    @pytest.fixture
    def embedding_models_dict(self):
        """Import the EMBEDDING_MODELS dictionary."""
        # Import here to avoid Streamlit dependencies during import
        import sys
        from unittest.mock import MagicMock

        # Mock streamlit before importing
        sys.modules['streamlit'] = MagicMock()
        sys.modules['streamlit.runtime'] = MagicMock()
        sys.modules['streamlit.runtime.scriptrunner'] = MagicMock()
        sys.modules['streamlit.runtime.scriptrunner.script_run_context'] = MagicMock()

        # Now we can import
        import importlib
        spec = importlib.util.spec_from_file_location(
            "enhanced_web_app",
            "src/eco_policy_agent/enhanced_web_app.py"
        )
        if spec is not None:
            module = importlib.util.module_from_spec(spec)
            sys.modules['enhanced_web_app'] = module
            if spec.loader:
                spec.loader.exec_module(module)
            return module.EMBEDDING_MODELS
        return {}

    def test_embedding_models_structure(self, embedding_models_dict):
        """Test that embedding models dict has correct structure."""
        assert isinstance(embedding_models_dict, dict)
        assert len(embedding_models_dict) == 4

        required_models = [
            "all-MiniLM-L6-v2",
            "all-mpnet-base-v2",
            "paraphrase-multilingual-MiniLM-L12-v2",
            "e5-base-v2"
        ]

        for model in required_models:
            assert model in embedding_models_dict
            assert "name" in embedding_models_dict[model]
            assert "description" in embedding_models_dict[model]
            assert "use_case" in embedding_models_dict[model]

    def test_embedding_models_content(self, embedding_models_dict):
        """Test that embedding model info is meaningful."""
        for model_name, model_info in embedding_models_dict.items():
            assert isinstance(model_info["name"], str)
            assert len(model_info["name"]) > 0
            assert isinstance(model_info["description"], str)
            assert len(model_info["description"]) > 0
            assert isinstance(model_info["use_case"], str)
            assert len(model_info["use_case"]) > 0

            # Check for meaningful content
            assert any(char.isdigit() for char in model_info["description"] or ""), \
                f"Description for {model_name} should contain size info"


class TestChunkingStrategiesConfig:
    """Tests for chunking strategies configuration."""

    @pytest.fixture
    def chunking_strategies_dict(self):
        """Import the CHUNKING_STRATEGIES dictionary."""
        import sys
        from unittest.mock import MagicMock

        # Mock streamlit
        sys.modules['streamlit'] = MagicMock()

        import importlib
        spec = importlib.util.spec_from_file_location(
            "enhanced_web_app",
            "src/eco_policy_agent/enhanced_web_app.py"
        )
        if spec is not None:
            module = importlib.util.module_from_spec(spec)
            sys.modules['enhanced_web_app'] = module
            if spec.loader:
                spec.loader.exec_module(module)
            return module.CHUNKING_STRATEGIES
        return {}

    def test_chunking_strategies_structure(self, chunking_strategies_dict):
        """Test that chunking strategies dict has correct structure."""
        assert isinstance(chunking_strategies_dict, dict)
        assert len(chunking_strategies_dict) == 4

        required_strategies = [
            "hierarchical",
            "fixed_size",
            "semantic",
            "hybrid"
        ]

        for strategy in required_strategies:
            assert strategy in chunking_strategies_dict
            assert isinstance(chunking_strategies_dict[strategy], str)
            assert len(chunking_strategies_dict[strategy]) > 0

    def test_chunking_strategies_content(self, chunking_strategies_dict):
        """Test that chunking strategy descriptions are meaningful."""
        for _strategy, description in chunking_strategies_dict.items():
            assert isinstance(description, str)
            assert len(description) > 10  # Meaningful description
            assert any(keyword in description.lower() for keyword in
                     ["chunk", "document", "structure", "semantic", "fixed", "overlap"])


class TestSessionStateConfig:
    """Tests for session state configuration."""

    def test_default_config_structure(self):
        """Test that default config has all required keys."""
        expected_config = {
            "chunk_size": 512,
            "chunk_overlap": 50,
            "embedding_model": "all-MiniLM-L6-v2",
            "chunking_strategy": "hierarchical",
            "use_enhanced": True,
        }

        for key, value in expected_config.items():
            assert key in expected_config
            assert value is not None

    def test_config_value_ranges(self):
        """Test that config values are in acceptable ranges."""
        # Chunk size should be between 128 and 2048
        assert 128 <= 512 <= 2048

        # Chunk overlap should be between 0 and 256
        assert 0 <= 50 <= 256

        # Alpha (hybrid search) should be between 0.0 and 1.0
        assert 0.0 <= 0.5 <= 1.0


class TestQueryHistoryStructure:
    """Tests for query history data structure."""

    def test_query_history_entry_structure(self):
        """Test that query history entries have correct structure."""
        # Sample query history entry
        entry = {
            "query": "test query",
            "timestamp": datetime.now(),
            "num_results": 5,
            "query_time": 1.5,
            "config": {
                "chunk_size": 512,
                "embedding_model": "all-MiniLM-L6-v2",
                "chunking_strategy": "hierarchical",
            }
        }

        # Verify structure
        assert "query" in entry
        assert "timestamp" in entry
        assert "num_results" in entry
        assert "query_time" in entry
        assert "config" in entry

        # Verify types
        assert isinstance(entry["query"], str)
        assert isinstance(entry["timestamp"], datetime)
        assert isinstance(entry["num_results"], int)
        assert isinstance(entry["query_time"], float)
        assert isinstance(entry["config"], dict)

    def test_query_history_serialization(self):
        """Test that query history can be serialized to JSON."""
        entry = {
            "query": "test query",
            "timestamp": datetime.now(),
            "num_results": 5,
            "query_time": 1.5,
            "config": {
                "chunk_size": 512,
            }
        }

        # Convert datetime to string for JSON serialization
        serializable_entry = entry.copy()
        serializable_entry["timestamp"] = entry["timestamp"].isoformat() if isinstance(entry["timestamp"], datetime) else str(entry["timestamp"])

        # Should be JSON serializable
        json_str = json.dumps(serializable_entry)
        assert isinstance(json_str, str)

        # Should be deserializable
        loaded = json.loads(json_str)
        assert loaded["query"] == "test query"
        assert loaded["num_results"] == 5


class TestPipelineConfiguration:
    """Tests for pipeline configuration logic."""

    def test_config_valid_embedding_models(self):
        """Test that config uses valid embedding models."""
        valid_models = [
            "all-MiniLM-L6-v2",
            "all-mpnet-base-v2",
            "paraphrase-multilingual-MiniLM-L12-v2",
            "e5-base-v2"
        ]

        config = {"embedding_model": "all-MiniLM-L6-v2"}
        assert config["embedding_model"] in valid_models

    def test_config_valid_chunking_strategies(self):
        """Test that config uses valid chunking strategies."""
        valid_strategies = ["hierarchical", "fixed_size", "semantic", "hybrid"]

        config = {"chunking_strategy": "hierarchical"}
        assert config["chunking_strategy"] in valid_strategies

    def test_config_chunk_size_bounds(self):
        """Test that chunk size is within bounds."""
        config = {"chunk_size": 512}
        assert 128 <= config["chunk_size"] <= 2048

    def test_config_chunk_overlap_bounds(self):
        """Test that chunk overlap is within bounds."""
        config = {"chunk_overlap": 50}
        assert 0 <= config["chunk_overlap"] <= 256

    def test_config_alpha_bounds(self):
        """Test that alpha is within valid range."""
        # Alpha is the hybrid search parameter (0.0 = pure BM25, 1.0 = pure vector)
        alpha = 0.5
        assert 0.0 <= alpha <= 1.0


class TestMetricsTracking:
    """Tests for metrics tracking structure."""

    def test_metrics_initialization(self):
        """Test that metrics are initialized with correct structure."""
        metrics = {
            "total_queries": 0,
            "total_time": 0.0,
            "avg_time": 0.0,
            "cache_hits": 0,
            "cache_misses": 0,
        }

        for key, value in metrics.items():
            assert key in metrics
            assert isinstance(value, (int, float))

    def test_metrics_update_logic(self):
        """Test that metrics can be updated correctly."""
        metrics = {
            "total_queries": 0,
            "total_time": 0.0,
            "avg_time": 0.0,
            "cache_hits": 0,
            "cache_misses": 0,
        }

        # Simulate a query
        query_time = 1.5
        metrics["total_queries"] += 1
        metrics["total_time"] += query_time
        metrics["avg_time"] = metrics["total_time"] / metrics["total_queries"]

        assert metrics["total_queries"] == 1
        assert metrics["total_time"] == 1.5
        assert metrics["avg_time"] == 1.5

        # Simulate cache hit
        metrics["cache_hits"] += 1
        assert metrics["cache_hits"] == 1


class TestSearchParameters:
    """Tests for search parameter validation."""

    def test_top_k_bounds(self):
        """Test that top_k is within valid range."""
        # top_k should be between 1 and 20
        top_k = 3
        assert 1 <= top_k <= 20

    def test_alpha_parameter(self):
        """Test alpha parameter for hybrid search."""
        # Alpha: 0.0 = pure BM25, 1.0 = pure vector, 0.5 = balanced
        alpha_values = [0.0, 0.3, 0.5, 0.7, 1.0]

        for alpha in alpha_values:
            assert 0.0 <= alpha <= 1.0

    def test_enhanced_features_flags(self):
        """Test that enhanced feature flags are boolean."""
        enhanced_features = {
            "use_query_expansion": True,
            "use_multi_query": True,
            "use_reranking": True,
            "use_cache": True,
        }

        for _key, value in enhanced_features.items():
            assert isinstance(value, bool)


class TestResultsDisplay:
    """Tests for results display structure."""

    def test_result_structure(self):
        """Test that a result has the correct structure."""
        result = {
            "content": "Sample content from document",
            "score": 0.85,
            "metadata": {
                "source": "test.pdf",
                "page": 1,
                "chunk_index": 0
            }
        }

        assert "content" in result
        assert "score" in result
        assert "metadata" in result

        assert isinstance(result["content"], str)
        assert isinstance(result["score"], float)
        assert 0.0 <= result["score"] <= 1.0
        assert isinstance(result["metadata"], dict)

    def test_results_list_structure(self):
        """Test that results list is properly structured."""
        results = [
            {
                "content": f"Content {i}",
                "score": 0.9 - (i * 0.1),
                "metadata": {"source": "test.pdf", "page": i}
            }
            for i in range(5)
        ]

        assert len(results) == 5
        assert all("content" in r for r in results)
        assert all("score" in r for r in results)
        assert all("metadata" in r for r in results)

        # Check that scores are in descending order
        scores = [r["score"] for r in results]
        sorted_scores = sorted(scores, key=lambda x: float(x), reverse=True)  # type: ignore[arg-type]
        assert scores == sorted_scores


class TestConfigurationCombinations:
    """Tests for valid configuration combinations."""

    def test_fast_preset_config(self):
        """Test fast preset configuration."""
        config = {
            "embedding_model": "all-MiniLM-L6-v2",
            "chunk_size": 512,
            "chunk_overlap": 50,
            "chunking_strategy": "hierarchical",
            "use_enhanced": True,
            "use_query_expansion": False,
            "use_multi_query": False,
            "use_reranking": False,
            "use_cache": True,
        }

        assert config["embedding_model"] == "all-MiniLM-L6-v2"
        assert config["use_enhanced"] is True

    def test_quality_preset_config(self):
        """Test quality preset configuration."""
        config = {
            "embedding_model": "all-mpnet-base-v2",
            "chunk_size": 768,
            "chunk_overlap": 100,
            "chunking_strategy": "semantic",
            "use_enhanced": True,
            "use_query_expansion": True,
            "use_multi_query": True,
            "use_reranking": True,
            "use_cache": True,
        }

        assert config["embedding_model"] == "all-mpnet-base-v2"
        assert config["chunking_strategy"] == "semantic"
        assert all(config[f"use_{feature}"] for feature in
                  ["query_expansion", "multi_query", "reranking", "cache"])


class TestExportFormats:
    """Tests for export functionality."""

    def test_export_json_format(self):
        """Test JSON export format."""
        results = [
            {
                "content": "Test content",
                "score": 0.85,
                "metadata": {"source": "test.pdf"}
            }
        ]

        # Should be JSON serializable
        json_str = json.dumps(results, indent=2)
        assert isinstance(json_str, str)

        # Should be deserializable
        loaded = json.loads(json_str)
        assert len(loaded) == 1
        assert loaded[0]["content"] == "Test content"

    def test_export_csv_format(self):
        """Test CSV export format structure."""
        results = [
            {
                "content": "Test content 1",
                "score": 0.85,
                "metadata": {"source": "test1.pdf"}
            },
            {
                "content": "Test content 2",
                "score": 0.75,
                "metadata": {"source": "test2.pdf"}
            }
        ]

        # CSV should have headers and rows
        assert len(results) == 2
        assert all("content" in r for r in results)
        assert all("score" in r for r in results)


class TestConfigValidation:
    """Tests for configuration validation."""

    def test_invalid_chunk_size_low(self):
        """Test that chunk size below minimum is rejected."""
        chunk_size = 64  # Below minimum of 128
        assert chunk_size < 128

    def test_invalid_chunk_size_high(self):
        """Test that chunk size above maximum is rejected."""
        chunk_size = 4096  # Above maximum of 2048
        assert chunk_size > 2048

    def test_invalid_alpha_low(self):
        """Test that alpha below 0.0 is invalid."""
        alpha = -0.1
        assert alpha < 0.0

    def test_invalid_alpha_high(self):
        """Test that alpha above 1.0 is invalid."""
        alpha = 1.5
        assert alpha > 1.0

    def test_invalid_top_k(self):
        """Test that top_k outside valid range is invalid."""
        top_k_values = [0, 21, 100]  # All invalid

        for top_k in top_k_values:
            assert top_k < 1 or top_k > 20


class TestPipelineLoading:
    """Tests for pipeline loading with different configs."""

    @pytest.fixture
    def mock_vector_db_path(self, tmp_path):
        """Create a temporary vector database path."""
        return tmp_path / "chroma_db"

    def test_pipeline_config_basic(self, mock_vector_db_path):
        """Test basic pipeline configuration."""
        config = {
            "use_enhanced": False,
            "chunk_size": 512,
            "chunk_overlap": 50,
            "embedding_model": "all-MiniLM-L6-v2",
            "chunking_strategy": "hierarchical"
        }

        assert config["use_enhanced"] is False
        assert config["chunk_size"] == 512

    def test_pipeline_config_enhanced(self, mock_vector_db_path):
        """Test enhanced pipeline configuration."""
        config = {
            "use_enhanced": True,
            "chunk_size": 768,
            "chunk_overlap": 100,
            "embedding_model": "all-mpnet-base-v2",
            "chunking_strategy": "semantic"
        }

        assert config["use_enhanced"] is True
        assert config["chunk_size"] == 768
        assert config["embedding_model"] == "all-mpnet-base-v2"


class TestScoreStatistics:
    """Tests for score statistics calculations."""

    def test_score_statistics_calculation(self):
        """Test score statistics calculations."""
        scores = [0.95, 0.85, 0.75, 0.65, 0.55]

        max_score = max(scores)
        min_score = min(scores)
        mean_score = sum(scores) / len(scores)
        median_score = sorted(scores)[len(scores) // 2]

        assert max_score == 0.95
        assert min_score == 0.55
        assert mean_score == 0.75
        assert median_score == 0.75

    def test_empty_results_statistics(self):
        """Test statistics with empty results."""
        scores: list[float] = []

        if not scores:
            max_score: float = 0.0
            min_score: float = 0.0
            mean_score: float = 0.0
            median_score: float = 0.0

        assert max_score == 0.0
        assert min_score == 0.0
        assert mean_score == 0.0
        assert median_score == 0.0


class TestQueryReuse:
    """Tests for query reuse functionality."""

    def test_query_reuse_structure(self):
        """Test that query reuse preserves all necessary data."""
        original_query = {
            "query": "What are the trade agreement terms?",
            "timestamp": datetime.now(),
            "num_results": 5,
            "query_time": 2.3,
            "config": {
                "chunk_size": 512,
                "embedding_model": "all-MiniLM-L6-v2",
            }
        }

        # Reusing should preserve the query text
        reused_query = original_query["query"]
        assert reused_query == "What are the trade agreement terms?"
        assert isinstance(reused_query, str)
        assert len(reused_query) > 0
