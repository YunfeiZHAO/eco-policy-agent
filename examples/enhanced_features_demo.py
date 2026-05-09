#!/usr/bin/env python3
"""
Demonstration of enhanced RAG pipeline features.

This script showcases:
1. Query expansion
2. Multi-query retrieval
3. Result reranking
4. Query caching
5. Strategy comparison
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from schema_to_workforce.rag.enhanced_pipeline import EnhancedRAGPipeline


def demo_enhanced_features():
    """Demonstrate enhanced RAG pipeline features."""

    print("=" * 80)
    print("Enhanced RAG Pipeline Feature Demonstration")
    print("=" * 80)

    # Initialize enhanced pipeline
    print("\n📦 Initializing Enhanced RAG Pipeline...")

    pipeline = EnhancedRAGPipeline(
        vector_db_path="data/chroma_db_test",
        collection_name="enhanced_demo",
        chunk_size=256,
        # Enable all enhanced features
        use_query_expansion=True,
        use_multi_query=True,
        use_reranking=True,
        reranking_strategy="adaptive",
        use_cache=True,
        cache_type="semantic",
        cache_ttl_hours=1,
    )

    # Check if we have indexed data
    if pipeline.vector_store.count() == 0:
        print("\n⚠️  No documents found. Indexing sample document...")

        pdf_path = Path("data/raw/Agreement_between_the_United_States_and_Japan_concerning_Digital_Trade.pdf")
        if not pdf_path.exists():
            print(f"❌ PDF not found: {pdf_path}")
            return False

        stats = pipeline.index_documents([pdf_path])
        print(f"✓ Indexed {stats['chunked']} chunks")

    print("\n✓ Pipeline ready with enhanced features:")
    print(f"  - Query expansion: {'✓' if pipeline.use_query_expansion else '✗'}")
    print(f"  - Multi-query retrieval: {'✓' if pipeline.use_multi_query else '✗'}")
    print(f"  - Result reranking: {'✓' if pipeline.use_reranking else '✗'}")
    print(f"  - Strategy: {pipeline.reranking_strategy}")
    print(f"  - Caching: {'✓' if pipeline.use_cache else '✗'}")
    print(f"  - Cache type: {pipeline.cache_type}")

    # Test queries
    test_queries = [
        "What are the data protection requirements?",
        "digital trade and e-commerce",
        "customs duties on electronic products",
    ]

    for query in test_queries:
        print("\n" + "=" * 80)
        print(f"Query: {query}")
        print("=" * 80)

        # Demo 1: Query with explanation
        print("\n📊 Query with Explanation:")
        print("-" * 80)

        result = pipeline.query_with_explanation(query, top_k=2)
        print(f"Features used: {', '.join(set(result['features_used']))}")

        if result.get('expanded_queries'):
            print(f"Query expansion: {len(result['expanded_queries'])} variants")
            for i, eq in enumerate(result['expanded_queries'][:3], 1):
                marker = "(original)" if eq.lower() == query.lower() else ""
                print(f"  {i}. {eq} {marker}")

        print(f"\nTop {len(result['results'])} results:")
        for r in result['results']:
            print(f"  {r['rank']}. Score: {r['score']:.3f} | Section: {r['section']}")

        # Demo 2: Cache test (same query again)
        print("\n📦 Cache Test (same query):")
        print("-" * 80)

        cached_results = pipeline.query(query, top_k=2)
        print(f"Cached results: {len(cached_results)} (should be instant!)")

        # Demo 3: Compare strategies
        print("\n🔄 Strategy Comparison:")
        print("-" * 80)

        comparison = pipeline.compare_strategies(query, top_k=2)

        for strategy, stats_data in comparison['strategies'].items():
            print(f"\n{strategy}:")
            print(f"  Results: {stats_data['num_results']}")
            print(f"  Avg score: {stats_data['avg_score']:.3f}")
            print(f"  Top IDs: {[id[:20]+'...' for id in stats_data['top_ids']]}")

    # Show enhanced statistics
    print("\n" + "=" * 80)
    print("Enhanced System Statistics")
    print("=" * 80)

    stats = pipeline.get_enhanced_stats()

    print(f"\nIndexed Documents: {stats['indexed_documents']}")
    print(f"Total Chunks: {stats['vector_store']['count']}")

    print(f"\nActive Features:")
    for feature, enabled in stats['features'].items():
        if enabled and enabled != 'None':
            print(f"  ✓ {feature}: {enabled}")
        else:
            print(f"  ✗ {feature}")

    if 'cache' in stats:
        cache_stats = stats['cache']
        print(f"\nCache Statistics:")
        print(f"  Total entries: {cache_stats['total_entries']}")
        print(f"  Hit rate: {cache_stats['hit_rate']:.1%}")
        print(f"  Hits: {cache_stats['hits']}")
        print(f"  Misses: {cache_stats['misses']}")

    print("\n" + "=" * 80)
    print("✅ Enhanced Features Demo Complete!")
    print("=" * 80)

    print("\n💡 Key Improvements:")
    print("  1. Query Expansion: Handles vocabulary mismatch")
    print("  2. Multi-Query Retrieval: Aggregates results from query variants")
    print("  3. Result Reranking: Improves precision with multiple signals")
    print("  4. Semantic Caching: Speeds up similar queries")
    print("  5. Adaptive Strategy: Selects best approach per query")

    print("\n🚀 Usage:")
    print("  from schema_to_workforce.rag.enhanced_pipeline import EnhancedRAGPipeline")
    print("  pipeline = EnhancedRAGPipeline(")
    print("      use_query_expansion=True,")
    print("      use_reranking=True,")
    print("      use_cache=True,")
    print("  )")
    print("  results = pipeline.query('your question')")

    return True


if __name__ == "__main__":
    try:
        success = demo_enhanced_features()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n\n⚠️  Demo interrupted")
        sys.exit(130)
    except Exception as e:
        print(f"\n❌ Demo failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
