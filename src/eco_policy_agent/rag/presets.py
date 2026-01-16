"""
Pre-configured optimization presets for the RAG system.

This module provides ready-to-use configurations optimized for
different use cases and deployment scenarios.
"""

from typing import Dict, Any
from dataclasses import dataclass


@dataclass
class PipelinePreset:
    """Pre-configured pipeline settings."""

    name: str
    description: str
    settings: Dict[str, Any]

    def __str__(self) -> str:
        """Return string representation."""
        return f"{self.name}: {self.description}"


# Preset configurations

FAST_PERFORMANCE = PipelinePreset(
    name="fast_performance",
    description="Optimized for speed with minimal quality loss",
    settings={
        # Chunking
        "chunk_size": 256,  # Smaller chunks = faster processing
        "chunk_overlap": 25,
        "chunking_strategy": "fixed_size",  # Faster than hierarchical

        # Embeddings
        "embedding_model": "all-MiniLM-L6-v2",  # Fastest model

        # Search
        "hybrid_alpha": 0.5,

        # Enhanced features
        "use_query_expansion": False,
        "use_multi_query": False,
        "use_reranking": True,
        "reranking_strategy": "hybrid",  # Fastest reranking
        "use_cache": True,
        "cache_type": "exact",  # Faster than semantic
        "cache_ttl_hours": 48,
    },
)


HIGH_QUALITY = PipelinePreset(
    name="high_quality",
    description="Maximum retrieval quality regardless of speed",
    settings={
        # Chunking
        "chunk_size": 512,  # Better context
        "chunk_overlap": 100,  # More overlap to avoid boundary issues
        "chunking_strategy": "hierarchical",  # Preserves structure

        # Embeddings
        "embedding_model": "all-mpnet-base-v2",  # Higher quality

        # Search
        "hybrid_alpha": 0.6,  # Favor semantic search

        # Enhanced features
        "use_query_expansion": True,
        "use_multi_query": True,  # Comprehensive retrieval
        "use_reranking": True,
        "reranking_strategy": "combined",  # Best reranking
        "use_cache": True,
        "cache_type": "semantic",
        "cache_ttl_hours": 24,
    },
)


BALANCED = PipelinePreset(
    name="balanced",
    description="Good balance between quality and speed (recommended)",
    settings={
        # Chunking
        "chunk_size": 512,
        "chunk_overlap": 50,
        "chunking_strategy": "hierarchical",

        # Embeddings
        "embedding_model": "all-MiniLM-L6-v2",

        # Search
        "hybrid_alpha": 0.5,

        # Enhanced features
        "use_query_expansion": True,
        "use_multi_query": False,  # Disable for speed
        "use_reranking": True,
        "reranking_strategy": "adaptive",
        "use_cache": True,
        "cache_type": "semantic",
        "cache_ttl_hours": 24,
    },
)


DOMAIN_SPECIFIC = PipelinePreset(
    name="domain_specific",
    description="Optimized for policy/legal documents with domain terminology",
    settings={
        # Chunking
        "chunk_size": 512,
        "chunk_overlap": 75,
        "chunking_strategy": "hierarchical",  # Preserve document structure

        # Embeddings
        "embedding_model": "all-MiniLM-L6-v2",  # Works well for legal text

        # Search
        "hybrid_alpha": 0.4,  # Favor BM25 for specific terms

        # Enhanced features
        "use_query_expansion": True,  # Critical for domain terms
        "use_multi_query": False,
        "use_reranking": True,
        "reranking_strategy": "adaptive",
        "use_cache": True,
        "cache_type": "semantic",
        "cache_ttl_hours": 24,
    },
)


KEYWORD_FOCUSED = PipelinePreset(
    name="keyword_focused",
    description="Optimized for queries with specific terms (names, numbers, citations)",
    settings={
        # Chunking
        "chunk_size": 512,
        "chunk_overlap": 50,
        "chunking_strategy": "hierarchical",

        # Embeddings
        "embedding_model": "all-MiniLM-L6-v2",

        # Search
        "hybrid_alpha": 0.3,  # Favor BM25

        # Enhanced features
        "use_query_expansion": True,  # Expand abbreviations
        "use_multi_query": False,
        "use_reranking": True,
        "reranking_strategy": "hybrid",  # Focus on coverage
        "use_cache": True,
        "cache_type": "exact",
        "cache_ttl_hours": 48,
    },
)


SEMANTIC_FOCUSED = PipelinePreset(
    name="semantic_focused",
    description="Optimized for conceptual/thematic queries",
    settings={
        # Chunking
        "chunk_size": 512,
        "chunk_overlap": 75,
        "chunking_strategy": "semantic",  # Semantic boundaries

        # Embeddings
        "embedding_model": "all-mpnet-base-v2",  # Better quality

        # Search
        "hybrid_alpha": 0.7,  # Strongly favor vector search

        # Enhanced features
        "use_query_expansion": True,
        "use_multi_query": True,  # Explore variations
        "use_reranking": True,
        "reranking_strategy": "diversity",  # Explore diverse results
        "use_cache": True,
        "cache_type": "semantic",
        "cache_ttl_hours": 24,
    },
)


MINIMAL = PipelinePreset(
    name="minimal",
    description="Basic RAG without enhancements (baseline)",
    settings={
        # Chunking
        "chunk_size": 512,
        "chunk_overlap": 50,
        "chunking_strategy": "hierarchical",

        # Embeddings
        "embedding_model": "all-MiniLM-L6-v2",

        # Search
        "hybrid_alpha": 0.5,

        # Enhanced features (all disabled)
        "use_query_expansion": False,
        "use_multi_query": False,
        "use_reranking": False,
        "use_cache": False,
    },
)


PRODUCTION = PipelinePreset(
    name="production",
    description="Production-ready with monitoring and error handling",
    settings={
        # Chunking
        "chunk_size": 512,
        "chunk_overlap": 50,
        "chunking_strategy": "hierarchical",

        # Embeddings
        "embedding_model": "all-MiniLM-L6-v2",

        # Search
        "hybrid_alpha": 0.5,

        # Enhanced features
        "use_query_expansion": True,
        "use_multi_query": False,
        "use_reranking": True,
        "reranking_strategy": "adaptive",
        "use_cache": True,
        "cache_type": "semantic",
        "cache_ttl_hours": 24,

        # Production-specific
        "enable_monitoring": True,
        "enable_error_handling": True,
        "max_retries": 3,
        "timeout_seconds": 30,
    },
)


DEVELOPMENT = PipelinePreset(
    name="development",
    description="Fast iteration during development",
    settings={
        # Chunking
        "chunk_size": 256,  # Faster processing
        "chunk_overlap": 25,
        "chunking_strategy": "fixed_size",

        # Embeddings
        "embedding_model": "all-MiniLM-L6-v2",

        # Search
        "hybrid_alpha": 0.5,

        # Enhanced features (minimal for speed)
        "use_query_expansion": False,
        "use_multi_query": False,
        "use_reranking": False,
        "use_cache": True,
        "cache_type": "exact",
        "cache_ttl_hours": 1,  # Short TTL for testing

        # Development-specific
        "enable_debug_logging": True,
        "save_intermediate_results": True,
    },
)


# Preset registry

PRESETS = {
    "fast_performance": FAST_PERFORMANCE,
    "high_quality": HIGH_QUALITY,
    "balanced": BALANCED,
    "domain_specific": DOMAIN_SPECIFIC,
    "keyword_focused": KEYWORD_FOCUSED,
    "semantic_focused": SEMANTIC_FOCUSED,
    "minimal": MINIMAL,
    "production": PRODUCTION,
    "development": DEVELOPMENT,
}


def get_preset(name: str) -> PipelinePreset:
    """
    Get a preset by name.

    Args:
        name: Preset name

    Returns:
        PipelinePreset instance

    Raises:
        ValueError: If preset not found
    """
    if name not in PRESETS:
        available = ", ".join(PRESETS.keys())
        raise ValueError(
            f"Unknown preset: {name}. Available: {available}"
        )

    return PRESETS[name]


def list_presets() -> None:
    """Print all available presets."""
    print("\nAvailable RAG Pipeline Presets:")
    print("=" * 80)

    for name, preset in PRESETS.items():
        print(f"\n{name}:")
        print(f"  Description: {preset.description}")

        # Show key settings
        settings = preset.settings
        print(f"  Chunking: {settings['chunking_strategy']} ({settings['chunk_size']} tokens)")
        print(f"  Query Expansion: {settings.get('use_query_expansion', False)}")
        print(f"  Reranking: {settings.get('use_reranking', False)} ({settings.get('reranking_strategy', 'N/A')})")
        print(f"  Cache: {settings.get('use_cache', False)} ({settings.get('cache_type', 'N/A')})")

    print("\n" + "=" * 80)


def apply_preset(
    pipeline_class,
    preset_name: str,
    **additional_kwargs
):
    """
    Apply a preset to create a pipeline instance.

    Args:
        pipeline_class: Pipeline class (e.g., EnhancedRAGPipeline)
        preset_name: Name of preset to apply
        **additional_kwargs: Additional settings to override/extend

    Returns:
        Configured pipeline instance
    """
    preset = get_preset(preset_name)
    settings = {**preset.settings, **additional_kwargs}

    return pipeline_class(**settings)


def compare_presets(
    preset_names: list[str],
) -> str:
    """
    Generate a comparison of presets.

    Args:
        preset_names: List of preset names to compare

    Returns:
        Comparison table string
    """
    comparison = []

    # Header
    comparison.append("Preset Comparison:")
    comparison.append("=" * 100)
    comparison.append(
        f"{'Preset':<20} {'Quality':<10} {'Speed':<10} {'Features':<30} {'Use Case'}"
    )
    comparison.append("-" * 100)

    # Preset characteristics
    characteristics = {
        "fast_performance": ("Medium", "Fast", "Caching", "High-traffic deployments"),
        "high_quality": ("High", "Slow", "All features", "Accuracy-critical apps"),
        "balanced": ("High", "Medium", "Selected features", "General use"),
        "domain_specific": ("High", "Medium", "Expansion, Adaptive", "Legal/policy docs"),
        "keyword_focused": ("Medium", "Fast", "Expansion, Hybrid", "Specific terms"),
        "semantic_focused": ("High", "Slow", "Expansion, Diversity", "Concept queries"),
        "minimal": ("Medium", "Fast", "None", "Baseline/testing"),
        "production": ("High", "Medium", "Production features", "Deployed systems"),
        "development": ("Medium", "Fast", "Minimal", "Development/testing"),
    }

    for name in preset_names:
        if name in characteristics:
            quality, speed, features, use_case = characteristics[name]
            comparison.append(
                f"{name:<20} {quality:<10} {speed:<10} {features:<30} {use_case}"
            )

    comparison.append("=" * 100)

    return "\n".join(comparison)


def recommend_preset(
    prioritize_quality: bool = False,
    prioritize_speed: bool = False,
    domain_specific: bool = False,
    keyword_heavy: bool = False,
    production: bool = False,
    development: bool = False,
) -> PipelinePreset:
    """
    Recommend a preset based on requirements.

    Args:
        prioritize_quality: Maximum quality regardless of speed
        prioritize_speed: Maximum speed regardless of quality
        domain_specific: Domain-specific terminology
        keyword_heavy: Many specific terms (names, numbers)
        production: Production deployment
        development: Development environment

    Returns:
        Recommended preset
    """
    if development:
        return get_preset("development")

    if production:
        return get_preset("production")

    if prioritize_speed:
        return get_preset("fast_performance")

    if prioritize_quality:
        return get_preset("high_quality")

    if keyword_heavy:
        return get_preset("keyword_focused")

    if domain_specific:
        return get_preset("domain_specific")

    # Default to balanced
    return get_preset("balanced")
