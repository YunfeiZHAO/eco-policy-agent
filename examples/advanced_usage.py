"""
Advanced Usage Examples for Eco-Policy-Agent

This script demonstrates advanced features and techniques for power users.
"""

from pathlib import Path
from typing import List, Dict, Any
import time

from eco_policy_agent.rag.pipeline import RAGPipeline
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline
from eco_policy_agent.rag.filters import MetadataFilter, LogicalFilter
from eco_policy_agent.rag.cache_improvements import create_semantic_cache
from eco_policy_agent.utils.benchmarks import (
    Benchmark,
    BenchmarkSuite,
    benchmark_query_function,
)
from eco_policy_agent.rag.evaluation import RAGEvaluator


# ============================================================================
# Example 1: Custom Filtering
# ============================================================================

def example_1_custom_filtering():
    """
    Use metadata filters to narrow down search results.

    Filters are powerful for finding specific types of content.
    """
    print("\n" + "=" * 80)
    print("Example 1: Custom Metadata Filtering")
    print("=" * 80)

    pipeline = RAGPipeline(
        vector_db_path="data/chroma_db",
        collection_name="filtering_demo",
    )

    # Index documents
    print("\n1. Indexing documents...")
    stats = pipeline.index_documents(["data/raw/sample_policy_document.txt"])
    print(f"   ✓ Indexed {stats['parsed']} documents")

    # Create filter
    print("\n2. Applying filters...")

    # Filter by page range
    filter1 = MetadataFilter()
    filter1.add_range("page_num", min_value=1, max_value=10)
    print("   ✓ Filter: Pages 1-10")

    # Filter by section level
    filter2 = MetadataFilter()
    filter2.add_range("section_level", min_value=1, max_value=2)
    print("   ✓ Filter: Section levels 1-2")

    # Combine filters with AND logic
    combined_filter = LogicalFilter(operation="AND")
    combined_filter.add_subfilter(filter1)
    combined_filter.add_subfilter(filter2)
    print("   ✓ Combined: Pages 1-10 AND section levels 1-2")

    # Query with filter
    print("\n3. Querying with filter...")
    results = pipeline.query("trade", top_k=10)

    # Apply filter to results
    filtered_results = combined_filter.apply(results)
    print(f"   ✓ Original results: {len(results)}")
    print(f"   ✓ Filtered results: {len(filtered_results)}")


# ============================================================================
# Example 2: Semantic Cache Enhancement
# ============================================================================

def example_2_semantic_cache():
    """
    Use semantic cache to improve hit rates.

    Semantic cache finds similar queries even when exact match fails.
    """
    print("\n" + "=" * 80)
    print("Example 2: Semantic Cache Enhancement")
    print("=" * 80)

    # Create enhanced pipeline
    pipeline = EnhancedRAGPipeline(
        vector_db_path="data/chroma_db",
        collection_name="semantic_cache_demo",
        use_cache=True,
    )

    # Index documents
    print("\n1. Indexing documents...")
    stats = pipeline.index_documents(["data/raw/sample_policy_document.txt"])
    print(f"   ✓ Indexed {stats['parsed']} documents")

    # Upgrade to semantic cache
    print("\n2. Upgrading to semantic cache...")
    from eco_policy_agent.rag.embeddings import EmbeddingModel

    embedding_model = EmbeddingModel()
    semantic_cache = create_semantic_cache(
        base_cache=pipeline.cache,
        embedding_model=embedding_model,
        similarity_threshold=0.85,
    )
    pipeline.cache = semantic_cache
    print("   ✓ Semantic cache enabled (threshold: 0.85)")

    # Query with variations
    print("\n3. Testing semantic similarity...")

    queries = [
        "trade agreement provisions",
        "trade rules and regulations",  # Similar meaning
        "customs procedures",           # Different topic
    ]

    for query in queries:
        start = time.time()
        results = semantic_cache.get(query, method="hybrid", use_semantic_fallback=True)
        duration = time.time() - start

        cache_stats = semantic_cache.get_stats()
        print(f"   - Query: '{query}'")
        print(f"     Duration: {duration*1000:.1f}ms")
        print(f"     Cache hits: {cache_stats['total_hits']}")
        print(f"     Cache hit rate: {cache_stats['hit_rate']:.1%}")


# ============================================================================
# Example 3: Performance Benchmarking
# ============================================================================

def example_3_benchmarking():
    """
    Benchmark and compare different configurations.

    Benchmarking helps optimize performance for your use case.
    """
    print("\n" + "=" * 80)
    print("Example 3: Performance Benchmarking")
    print("=" * 80)

    # Create pipeline
    pipeline = RAGPipeline(
        vector_db_path="data/chroma_db",
        collection_name="benchmark_demo",
    )

    # Index documents
    print("\n1. Indexing documents...")
    stats = pipeline.index_documents(["data/raw/sample_policy_document.txt"])
    print(f"   ✓ Indexed {stats['parsed']} documents")

    # Create benchmark suite
    suite = BenchmarkSuite("rag_performance_comparison")

    # Test queries
    queries = [
        "trade agreement provisions",
        "customs procedures",
        "dispute resolution",
        "market access",
        "rules of origin",
    ]

    # Benchmark different search methods
    print("\n2. Benchmarking search methods...")

    for method in ["vector", "keyword", "hybrid"]:
        print(f"\n   Testing {method.upper()} search...")

        benchmark = Benchmark(
            name=f"{method}_search",
            metadata={"method": method}
        )

        for query in queries:
            with benchmark.measure():
                pipeline.query(query, top_k=5, method=method)

        suite.add_result(benchmark.results())

    # Print comparison
    print("\n3. Performance Summary:")
    print("-" * 80)
    print(suite.summary())

    # Compare methods
    print("\n4. Method Comparison:")
    comparison = suite.compare_benchmarks("vector_search", "hybrid_search")
    print(f"   - Hybrid is {comparison['speedup']:.2f}x {'faster' if comparison['speedup'] > 1 else 'slower'} than vector")
    print(f"   - Difference: {comparison['percent_faster']:.1f}%")


# ============================================================================
# Example 4: Custom Evaluation
# ============================================================================

def example_4_custom_evaluation():
    """
    Evaluate retrieval quality with custom metrics.

    Evaluation helps measure and improve RAG performance.
    """
    print("\n" + "=" * 80)
    print("Example 4: Custom Evaluation")
    print("=" * 80)

    # Create pipeline
    pipeline = RAGPipeline(
        vector_db_path="data/chroma_db",
        collection_name="evaluation_demo",
    )

    # Index documents
    print("\n1. Indexing documents...")
    stats = pipeline.index_documents(["data/raw/sample_policy_document.txt"])
    print(f"   ✓ Indexed {stats['parsed']} documents")

    # Create evaluator
    evaluator = RAGEvaluator()

    # Define test queries with relevant documents
    print("\n2. Defining test cases...")

    test_queries = [
        ("trade agreement provisions", ["chunk_1", "chunk_2"]),  # Example IDs
        ("customs procedures", ["chunk_3", "chunk_4"]),
        ("dispute resolution", ["chunk_5"]),
    ]

    # Note: In real usage, you'd use actual retrieved results
    # This is a simplified example
    print("\n3. Running evaluation...")

    # Get retrieval results
    queries = [q for q, _ in test_queries]
    retrieved_results = []
    for query in queries:
        results = pipeline.query(query, top_k=5)
        retrieved_results.append([r.get("id", r.get("chunk_id", "")) for r in results])

    # Define relevant documents (simplified for demo)
    relevant_docs = [set(docs) for _, docs in test_queries]

    # Evaluate
    metrics = evaluator.evaluate_retrieval(
        queries=queries,
        retrieved_results=retrieved_results,
        relevant_docs=relevant_docs,
        k_values=[1, 3, 5],
    )

    # Print results
    print("\n4. Evaluation Results:")
    print("-" * 80)
    print(f"Precision@5: {metrics['precision_at_k'].get(5, 0):.3f}")
    print(f"Recall@5: {metrics['recall_at_k'].get(5, 0):.3f}")
    print(f"F1@5: {metrics['f1_at_k'].get(5, 0):.3f}")
    print(f"Mean Reciprocal Rank: {metrics['mrr']:.3f}")
    print(f"Mean Average Precision: {metrics['map']:.3f}")


# ============================================================================
# Example 5: Query Explanation
# ============================================================================

def example_5_query_explanation():
    """
    Get detailed explanations of query results.

    Explanations help understand why certain results were returned.
    """
    print("\n" + "=" * 80)
    print("Example 5: Query Result Explanation")
    print("=" * 80)

    pipeline = EnhancedRAGPipeline(
        vector_db_path="data/chroma_db",
        collection_name="explanation_demo",
    )

    # Index documents
    print("\n1. Indexing documents...")
    stats = pipeline.index_documents(["data/raw/sample_policy_document.txt"])
    print(f"   ✓ Indexed {stats['parsed']} documents")

    # Query with explanation
    print("\n2. Querying with explanation...")

    results = pipeline.query(
        "trade agreement provisions",
        top_k=3,
        explain=True,
    )

    print(f"\n   Found {len(results)} results\n")

    for i, result in enumerate(results, 1):
        print(f"   Result {i}:")
        print(f"   - Content: {result['content'][:100]}...")
        print(f"   - Score: {result.get('score', 'N/A')}")

        if 'explanation' in result:
            print(f"   - Explanation: {result['explanation']}")

        if 'metadata' in result:
            metadata = result['metadata']
            print(f"   - Source: {metadata.get('source', 'N/A')}")
            print(f"   - Page: {metadata.get('page_num', 'N/A')}")
            print(f"   - Section: {metadata.get('section_title', 'N/A')}")

        print()


# ============================================================================
# Example 6: Multi-Query Strategy
# ============================================================================

def example_6_multi_query():
    """
    Use multi-query strategy for better retrieval.

    Multi-query expands your question in multiple ways for better coverage.
    """
    print("\n" + "=" * 80)
    print("Example 6: Multi-Query Strategy")
    print("=" * 80)

    pipeline = EnhancedRAGPipeline(
        vector_db_path="data/chroma_db",
        collection_name="multi_query_demo",
    )

    # Index documents
    print("\n1. Indexing documents...")
    stats = pipeline.index_documents(["data/raw/sample_policy_document.txt"])
    print(f"   ✓ Indexed {stats['parsed']} documents")

    # Compare single query vs multi-query
    query = "trade dispute resolution"

    print(f"\n2. Comparing strategies for: '{query}'")

    # Single query
    print("\n   Single Query:")
    start = time.time()
    single_results = pipeline.query(
        query,
        top_k=5,
        use_multi_query=False,
    )
    single_duration = time.time() - start
    print(f"   - Results: {len(single_results)}")
    print(f"   - Duration: {single_duration*1000:.1f}ms")

    # Multi-query
    print("\n   Multi-Query:")
    start = time.time()
    multi_results = pipeline.query(
        query,
        top_k=5,
        use_multi_query=True,
    )
    multi_duration = time.time() - start
    print(f"   - Results: {len(multi_results)}")
    print(f"   - Duration: {multi_duration*1000:.1f}ms")
    print(f"   - Overhead: {(multi_duration/single_duration - 1)*100:.1f}%")


# ============================================================================
# Example 7: Result Reranking
# ============================================================================

def example_7_reranking():
    """
    Use advanced reranking for better result quality.

    Reranking improves result relevance by re-scoring initial results.
    """
    print("\n" + "=" * 80)
    print("Example 7: Result Reranking")
    print("=" * 80)

    pipeline = EnhancedRAGPipeline(
        vector_db_path="data/chroma_db",
        collection_name="reranking_demo",
    )

    # Index documents
    print("\n1. Indexing documents...")
    stats = pipeline.index_documents(["data/raw/sample_policy_document.txt"])
    print(f"   ✓ Indexed {stats['parsed']} documents")

    query = "customs and trade facilitation"

    # Compare with and without reranking
    print(f"\n2. Comparing reranking for: '{query}'")

    # Without reranking
    print("\n   Without Reranking:")
    no_rerank = pipeline.query(
        query,
        top_k=5,
        use_reranking=False,
    )
    print(f"   - Results: {len(no_rerank)}")
    if no_rerank:
        print(f"   - Top score: {no_rerank[0].get('score', 0):.3f}")

    # With reranking
    print("\n   With Reranking:")
    with_rerank = pipeline.query(
        query,
        top_k=5,
        use_reranking=True,
    )
    print(f"   - Results: {len(with_rerank)}")
    if with_rerank:
        print(f"   - Top score: {with_rerank[0].get('score', 0):.3f}")


# ============================================================================
# Example 8: Integration with LLMs
# ============================================================================

def example_8_llm_integration():
    """
    Integrate RAG with a language model for QA.

    This pattern combines retrieval with generation for powerful QA.
    """
    print("\n" + "=" * 80)
    print("Example 8: LLM Integration for Question Answering")
    print("=" * 80)

    pipeline = RAGPipeline(
        vector_db_path="data/chroma_db",
        collection_name="llm_integration_demo",
    )

    # Index documents
    print("\n1. Indexing documents...")
    stats = pipeline.index_documents(["data/raw/sample_policy_document.txt"])
    print(f"   ✓ Indexed {stats['parsed']} documents")

    # Get context for a question
    question = "What are the provisions for trade disputes?"

    print(f"\n2. Question: {question}")

    # Retrieve relevant context
    context = pipeline.get_context(
        query=question,
        top_k=3,
        max_length=1000,
    )

    print("\n3. Retrieved Context:")
    print("-" * 80)
    print(context[:500] + "...")
    print("-" * 80)

    # Note: In production, you'd send this to an LLM
    print("\n4. LLM Integration Pattern:")
    print("   prompt = f'''")
    print("   Context: {context}")
    print("   ")
    print("   Question: {question}")
    print("   ")
    print("   Answer: ")
    print("   '''")
    print("   ")
    print("   # Send to LLM (OpenAI, Anthropic, etc.)")
    print("   response = llm.generate(prompt)")


# ============================================================================
# Main - Run Examples
# ============================================================================

def main():
    """
    Run all advanced examples.

    Uncomment the examples you want to run.
    """
    print("\n" + "=" * 80)
    print("ECO-POLICY-AGENT ADVANCED USAGE")
    print("=" * 80)
    print("\nThis guide demonstrates advanced features for power users.")

    # Run examples (uncomment the ones you want to try)
    # example_1_custom_filtering()
    # example_2_semantic_cache()
    # example_3_benchmarking()
    # example_4_custom_evaluation()
    # example_5_query_explanation()
    # example_6_multi_query()
    # example_7_reranking()
    # example_8_llm_integration()

    print("\n" + "=" * 80)
    print("Advanced Usage Examples Complete!")
    print("=" * 80)
    print("\nNext Steps:")
    print("1. Read docs/API.md for complete API reference")
    print("2. Check examples/ for more example scripts")
    print("3. Explore source code for implementation details")
    print("\n")


if __name__ == "__main__":
    main()
