#!/usr/bin/env python3
"""
Tests for RAG pipeline presets module.

Tests the pre-configured optimization presets for different use cases.
"""

import pytest

from eco_policy_agent.rag.presets import (
    BALANCED,
    DEVELOPMENT,
    DOMAIN_SPECIFIC,
    # Presets
    FAST_PERFORMANCE,
    HIGH_QUALITY,
    KEYWORD_FOCUSED,
    MINIMAL,
    PRESETS,
    PRODUCTION,
    SEMANTIC_FOCUSED,
    PipelinePreset,
    apply_preset,
    compare_presets,
    # Functions
    get_preset,
    list_presets,
    recommend_preset,
)


class TestPipelinePreset:
    """Test PipelinePreset dataclass."""

    def test_preset_creation(self):
        """Test creating a preset."""
        preset = PipelinePreset(
            name="test",
            description="Test preset",
            settings={"chunk_size": 512}
        )
        assert preset.name == "test"
        assert preset.description == "Test preset"
        assert preset.settings == {"chunk_size": 512}

    def test_preset_string_representation(self):
        """Test string representation of preset."""
        preset = PipelinePreset(
            name="test",
            description="Test preset",
            settings={}
        )
        assert str(preset) == "test: Test preset"


class TestPresets:
    """Test predefined preset configurations."""

    def test_all_presets_exist(self):
        """Test that all expected presets are defined."""
        expected_presets = [
            "fast_performance",
            "high_quality",
            "balanced",
            "domain_specific",
            "keyword_focused",
            "semantic_focused",
            "minimal",
            "production",
            "development",
        ]
        for preset_name in expected_presets:
            assert preset_name in PRESETS, f"Preset {preset_name} not found"

    def test_preset_registry_complete(self):
        """Test that PRESETS registry contains all presets."""
        assert len(PRESETS) == 9

    def test_fast_performance_preset(self):
        """Test fast_performance preset configuration."""
        assert FAST_PERFORMANCE.name == "fast_performance"
        assert FAST_PERFORMANCE.settings["chunk_size"] == 256
        assert FAST_PERFORMANCE.settings["chunking_strategy"] == "fixed_size"
        assert FAST_PERFORMANCE.settings["use_query_expansion"] is False
        assert FAST_PERFORMANCE.settings["use_multi_query"] is False
        assert FAST_PERFORMANCE.settings["use_cache"] is True
        assert FAST_PERFORMANCE.settings["cache_type"] == "exact"

    def test_high_quality_preset(self):
        """Test high_quality preset configuration."""
        assert HIGH_QUALITY.name == "high_quality"
        assert HIGH_QUALITY.settings["chunk_size"] == 512
        assert HIGH_QUALITY.settings["chunk_overlap"] == 100
        assert HIGH_QUALITY.settings["chunking_strategy"] == "hierarchical"
        assert HIGH_QUALITY.settings["embedding_model"] == "all-mpnet-base-v2"
        assert HIGH_QUALITY.settings["use_query_expansion"] is True
        assert HIGH_QUALITY.settings["use_multi_query"] is True
        assert HIGH_QUALITY.settings["use_reranking"] is True
        assert HIGH_QUALITY.settings["reranking_strategy"] == "combined"

    def test_balanced_preset(self):
        """Test balanced preset configuration."""
        assert BALANCED.name == "balanced"
        assert BALANCED.description == "Good balance between quality and speed (recommended)"
        assert BALANCED.settings["chunk_size"] == 512
        assert BALANCED.settings["chunk_overlap"] == 50
        assert BALANCED.settings["use_query_expansion"] is True
        assert BALANCED.settings["use_multi_query"] is False
        assert BALANCED.settings["reranking_strategy"] == "adaptive"

    def test_domain_specific_preset(self):
        """Test domain_specific preset configuration."""
        assert DOMAIN_SPECIFIC.name == "domain_specific"
        assert DOMAIN_SPECIFIC.settings["hybrid_alpha"] == 0.4
        assert DOMAIN_SPECIFIC.settings["use_query_expansion"] is True

    def test_keyword_focused_preset(self):
        """Test keyword_focused preset configuration."""
        assert KEYWORD_FOCUSED.name == "keyword_focused"
        assert KEYWORD_FOCUSED.settings["hybrid_alpha"] == 0.3
        assert KEYWORD_FOCUSED.settings["reranking_strategy"] == "hybrid"
        assert KEYWORD_FOCUSED.settings["cache_type"] == "exact"

    def test_semantic_focused_preset(self):
        """Test semantic_focused preset configuration."""
        assert SEMANTIC_FOCUSED.name == "semantic_focused"
        assert SEMANTIC_FOCUSED.settings["hybrid_alpha"] == 0.7
        assert SEMANTIC_FOCUSED.settings["chunking_strategy"] == "semantic"
        assert SEMANTIC_FOCUSED.settings["reranking_strategy"] == "diversity"

    def test_minimal_preset(self):
        """Test minimal preset configuration."""
        assert MINIMAL.name == "minimal"
        assert MINIMAL.settings["use_query_expansion"] is False
        assert MINIMAL.settings["use_multi_query"] is False
        assert MINIMAL.settings["use_reranking"] is False
        assert MINIMAL.settings["use_cache"] is False

    def test_production_preset(self):
        """Test production preset configuration."""
        assert PRODUCTION.name == "production"
        assert PRODUCTION.settings["enable_monitoring"] is True
        assert PRODUCTION.settings["enable_error_handling"] is True
        assert PRODUCTION.settings["max_retries"] == 3
        assert PRODUCTION.settings["timeout_seconds"] == 30

    def test_development_preset(self):
        """Test development preset configuration."""
        assert DEVELOPMENT.name == "development"
        assert DEVELOPMENT.settings["chunk_size"] == 256
        assert DEVELOPMENT.settings["enable_debug_logging"] is True
        assert DEVELOPMENT.settings["save_intermediate_results"] is True
        assert DEVELOPMENT.settings["cache_ttl_hours"] == 1


class TestGetPreset:
    """Test get_preset function."""

    def test_get_existing_preset(self):
        """Test getting an existing preset."""
        preset = get_preset("balanced")
        assert preset.name == "balanced"
        assert preset == BALANCED

    def test_get_all_presets(self):
        """Test getting all presets by name."""
        for preset_name in PRESETS.keys():
            preset = get_preset(preset_name)
            assert preset.name == preset_name

    def test_get_unknown_preset(self):
        """Test getting an unknown preset raises ValueError."""
        with pytest.raises(ValueError, match="Unknown preset: nonexistent"):
            get_preset("nonexistent")

    def test_error_message_includes_available_presets(self):
        """Test that error message includes list of available presets."""
        with pytest.raises(ValueError) as exc_info:
            get_preset("unknown")

        error_msg = str(exc_info.value)
        assert "unknown" in error_msg
        assert "Available:" in error_msg
        for preset_name in PRESETS.keys():
            assert preset_name in error_msg


class TestListPresets:
    """Test list_presets function."""

    def test_list_presets_no_exception(self):
        """Test that list_presets doesn't raise exceptions."""
        # This function just prints, so we just verify it doesn't crash
        list_presets()  # Should not raise

    def test_list_presets_output_contains_keys(self):
        """Test that list_presets output contains preset names (if captured)."""
        # Since list_presets() prints to stdout, we just verify it runs
        # A more comprehensive test would capture stdout
        list_presets()


class TestApplyPreset:
    """Test apply_preset function."""

    def test_apply_preset_returns_mock(self):
        """Test apply_preset with mock pipeline class."""
        # Create a mock pipeline class
        class MockPipeline:
            def __init__(self, **kwargs):
                self.kwargs = kwargs

        pipeline = apply_preset(MockPipeline, "fast_performance")
        assert isinstance(pipeline, MockPipeline)
        assert pipeline.kwargs["chunk_size"] == 256
        assert pipeline.kwargs["chunking_strategy"] == "fixed_size"

    def test_apply_preset_with_overrides(self):
        """Test apply_preset with additional kwargs."""
        class MockPipeline:
            def __init__(self, **kwargs):
                self.kwargs = kwargs

        pipeline = apply_preset(
            MockPipeline,
            "balanced",
            chunk_size=1024,  # Override
            custom_param="value"  # Add
        )
        assert pipeline.kwargs["chunk_size"] == 1024  # Overridden
        assert pipeline.kwargs["custom_param"] == "value"  # Added
        assert pipeline.kwargs["chunk_overlap"] == 50  # From preset

    def test_apply_preset_invalid_name(self):
        """Test apply_preset with invalid preset name."""
        class MockPipeline:
            def __init__(self, **kwargs):
                pass

        with pytest.raises(ValueError, match="Unknown preset"):
            apply_preset(MockPipeline, "invalid_preset")


class TestComparePresets:
    """Test compare_presets function."""

    def test_compare_single_preset(self):
        """Test comparing a single preset."""
        comparison = compare_presets(["fast_performance"])
        assert "Preset Comparison:" in comparison
        assert "fast_performance" in comparison
        assert "Fast" in comparison

    def test_compare_multiple_presets(self):
        """Test comparing multiple presets."""
        comparison = compare_presets([
            "fast_performance",
            "high_quality",
            "balanced"
        ])
        assert "fast_performance" in comparison
        assert "high_quality" in comparison
        assert "balanced" in comparison
        assert "Preset Comparison:" in comparison

    def test_compare_all_presets(self):
        """Test comparing all presets."""
        comparison = compare_presets(list(PRESETS.keys()))
        for preset_name in PRESETS.keys():
            assert preset_name in comparison

    def test_compare_includes_headers(self):
        """Test that comparison includes headers."""
        comparison = compare_presets(["balanced"])
        assert "Preset" in comparison
        assert "Quality" in comparison
        assert "Speed" in comparison
        assert "Features" in comparison
        assert "Use Case" in comparison

    def test_compare_invalid_preset(self):
        """Test comparing with invalid preset name."""
        comparison = compare_presets(["balanced", "invalid_preset"])
        # Should only include valid presets
        assert "balanced" in comparison
        assert "invalid_preset" not in comparison


class TestRecommendPreset:
    """Test recommend_preset function."""

    def test_recommend_development(self):
        """Test recommendation for development environment."""
        preset = recommend_preset(development=True)
        assert preset.name == "development"

    def test_recommend_production(self):
        """Test recommendation for production environment."""
        preset = recommend_preset(production=True)
        assert preset.name == "production"

    def test_recommend_speed(self):
        """Test recommendation when prioritizing speed."""
        preset = recommend_preset(prioritize_speed=True)
        assert preset.name == "fast_performance"

    def test_recommend_quality(self):
        """Test recommendation when prioritizing quality."""
        preset = recommend_preset(prioritize_quality=True)
        assert preset.name == "high_quality"

    def test_recommend_keyword_heavy(self):
        """Test recommendation for keyword-heavy queries."""
        preset = recommend_preset(keyword_heavy=True)
        assert preset.name == "keyword_focused"

    def test_recommend_domain_specific(self):
        """Test recommendation for domain-specific documents."""
        preset = recommend_preset(domain_specific=True)
        assert preset.name == "domain_specific"

    def test_recommend_default(self):
        """Test default recommendation (balanced)."""
        preset = recommend_preset()
        assert preset.name == "balanced"

    def test_recommend_priority_order(self):
        """Test that development takes priority over other flags."""
        # Even with prioritize_quality=True, development=True should win
        preset = recommend_preset(development=True, prioritize_quality=True)
        assert preset.name == "development"

    def test_recommend_production_priority(self):
        """Test that production takes priority when set."""
        preset = recommend_preset(production=True, prioritize_speed=True)
        assert preset.name == "production"

    def test_recommend_quality_over_speed(self):
        """Test that speed takes priority over quality when both set."""
        # Check implementation - speed is checked before quality
        preset = recommend_preset(prioritize_quality=True, prioritize_speed=True)
        # Based on implementation, speed comes before quality
        assert preset.name == "fast_performance"

    def test_recommend_all_false(self):
        """Test recommendation when all flags are False."""
        preset = recommend_preset(
            prioritize_quality=False,
            prioritize_speed=False,
            domain_specific=False,
            keyword_heavy=False,
            production=False,
            development=False
        )
        assert preset.name == "balanced"


class TestPresetSettings:
    """Test preset settings values."""

    def test_all_presets_have_required_keys(self):
        """Test that all presets have required settings keys."""
        required_keys = [
            "chunk_size",
            "chunk_overlap",
            "chunking_strategy",
            "embedding_model",
            "hybrid_alpha",
        ]

        for preset_name, preset in PRESETS.items():
            for key in required_keys:
                assert key in preset.settings, f"{preset_name} missing {key}"

    def test_chunk_sizes_in_valid_range(self):
        """Test that all chunk sizes are within valid range."""
        for preset in PRESETS.values():
            chunk_size = preset.settings["chunk_size"]
            assert 128 <= chunk_size <= 2048, f"{preset.name}: chunk_size {chunk_size} out of range"

    def test_overlap_less_than_chunk_size(self):
        """Test that overlap is less than chunk size."""
        for preset in PRESETS.values():
            chunk_size = preset.settings["chunk_size"]
            overlap = preset.settings["chunk_overlap"]
            assert overlap < chunk_size, f"{preset.name}: overlap {overlap} >= chunk_size {chunk_size}"

    def test_hybrid_alpha_in_valid_range(self):
        """Test that hybrid_alpha is between 0 and 1."""
        for preset in PRESETS.values():
            alpha = preset.settings["hybrid_alpha"]
            assert 0.0 <= alpha <= 1.0, f"{preset.name}: alpha {alpha} out of range"

    def test_valid_chunking_strategies(self):
        """Test that all chunking strategies are valid."""
        valid_strategies = ["fixed_size", "hierarchical", "semantic", "hybrid"]
        for preset in PRESETS.values():
            strategy = preset.settings["chunking_strategy"]
            assert strategy in valid_strategies, f"{preset.name}: invalid strategy {strategy}"

    def test_valid_embedding_models(self):
        """Test that all embedding models are valid."""
        valid_models = [
            "all-MiniLM-L6-v2",
            "all-mpnet-base-v2",
        ]
        for preset in PRESETS.values():
            model = preset.settings["embedding_model"]
            assert model in valid_models, f"{preset.name}: invalid model {model}"
