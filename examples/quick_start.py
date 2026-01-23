"""
Quick Start Guide for Eco-Policy-Agent

This script demonstrates the most common use cases for the RAG system.
Run each example independently to learn the basics.
"""

from pathlib import Path
from eco_policy_agent.rag.pipeline import RAGPipeline
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline


# ============================================================================
# Example 1: Basic Usage - Index and Query
# ============================================================================

def example_1_basic_usage():
    """
    Most basic usage: Index a document and query it.

    This is the fastest way to get started with the RAG system.
    """
    print("\n" + "=" * 80)
    print("Example 1: Basic Usage")
    print("=" * 80)

    # Initialize the pipeline
    pipeline = RAGPipeline(
        vector_db_path="data/chroma_db",
        collection_name="quickstart_docs",
    )

    # Index a document
    print("\n1. Indexing document...")
    stats = pipeline.index_documents(["data/raw/sample_policy_document.txt"])
    print(f"   ✓ Indexed {stats['parsed']} documents")
    print(f"   ✓ Created {stats['chunked']} chunks")

    # Query the document
    print("\n2. Querying document...")
    results = pipeline.query("What are the trade provisions?", top_k=3)

    print(f"   ✓ Found {len(results)} results")
    for i, result in enumerate(results, 1):
        print(f"\n   Result {i}:")
        print(f"   - Score: {result.get('score', 'N/A')}")
        print(f"   - Content: {result['content'][:100]}...")


# ============================================================================
# Example 2: Enhanced Pipeline with Caching
# ============================================================================

def example_2_enhanced_pipeline():
    """
    Use the enhanced pipeline with caching and query expansion.

    The enhanced pipeline provides better retrieval quality and performance.
    """
    print("\n" + "=" * 80)
    print("Example 2: Enhanced Pipeline")
    print("=" * 80)

    # Initialize enhanced pipeline
    pipeline = EnhancedRAGPipeline(
        vector_db_path="data/chroma_db",
        collection_name="enhanced_docs",
        use_cache=True,  # Enable semantic caching
    )

    # Index documents
    print("\n1. Indexing documents...")
    stats = pipeline.index_documents(["data/raw/sample_policy_document.txt"])
    print(f"   ✓ Indexed {stats['parsed']} documents")

    # Query with all enhancements
    print("\n2. Querying with enhancements...")
    results = pipeline.query(
        "trade agreement rules",
        top_k=5,
        use_query_expansion=True,  # Expand query with synonyms
        use_reranking=True,         # Rerank results for relevance
        use_cache=True,             # Use cached results if available
    )

    print(f"   ✓ Found {len(results)} results")

    # Check cache statistics
    cache_stats = pipeline.cache.get_stats()
    print(f"\n3. Cache Statistics:")
    print(f"   - Hit rate: {cache_stats['hit_rate']:.1%}")
    print(f"   - Total entries: {cache_stats['total_entries']}")


# ============================================================================
# Example 3: Comparing Search Methods
# ============================================================================

def example_3_search_methods():
    """
    Compare different search methods: vector, keyword, and hybrid.

    Each method has different strengths:
    - Vector: Good for semantic similarity
    - Keyword: Good for exact matches
    - Hybrid: Best of both worlds
    """
    print("\n" + "=" * 80)
    print("Example 3: Comparing Search Methods")
    print("=" * 80)

    pipeline = RAGPipeline(
        vector_db_path="data/chroma_db",
        collection_name="method_comparison",
    )

    # Index document
    print("\n1. Indexing document...")
    stats = pipeline.index_documents(["data/raw/sample_policy_document.txt"])
    print(f"   ✓ Indexed {stats['parsed']} documents")

    query = "customs procedures"

    # Test different methods
    methods = ["vector", "keyword", "hybrid"]

    for method in methods:
        print(f"\n2. Testing {method.upper()} search...")
        results = pipeline.query(query, top_k=3, method=method)

        print(f"   ✓ Method: {method}")
        print(f"   ✓ Results: {len(results)}")
        if results:
            print(f"   ✓ Top result score: {results[0].get('score', 'N/A'):.3f}")


# ============================================================================
# Example 4: Getting Context for LLMs
# ============================================================================

def example_4_context_for_llm():
    """
    Retrieve formatted context for use with language models.

    The get_context() method formats results for easy LLM integration.
    """
    print("\n" + "=" * 80)
    print("Example 4: Getting Context for LLMs")
    print("=" * 80)

    pipeline = RAGPipeline(
        vector_db_path="data/chroma_db",
        collection_name="llm_context",
    )

    # Index document
    print("\n1. Indexing document...")
    stats = pipeline.index_documents(["data/raw/sample_policy_document.txt"])
    print(f"   ✓ Indexed {stats['parsed']} documents")

    # Get formatted context
    print("\n2. Getting formatted context...")
    context = pipeline.get_context(
        query="trade agreement provisions",
        top_k=3,
        max_length=500,  # Limit context length
    )

    print("   ✓ Formatted context:")
    print("   " + "-" * 76)
    print("   " + context.replace("\n", "\n   "))
    print("   " + "-" * 76)


# ============================================================================
# Example 5: Batch Processing
# ============================================================================

def example_5_batch_processing():
    """
    Index multiple documents at once for batch processing.
    """
    print("\n" + "=" * 80)
    print("Example 5: Batch Processing")
    print("=" * 80)

    pipeline = RAGPipeline(
        vector_db_path="data/chroma_db",
        collection_name="batch_docs",
    )

    # Find all documents
    data_dir = Path("data/raw")
    documents = list(data_dir.glob("*.txt")) + list(data_dir.glob("*.pdf"))

    print(f"\n1. Found {len(documents)} documents")

    if documents:
        # Index all documents
        print("\n2. Indexing all documents...")
        stats = pipeline.index_documents(documents)
        print(f"   ✓ Processed: {stats['total_docs']} documents")
        print(f"   ✓ Parsed: {stats['parsed']} documents")
        print(f"   ✓ Chunked: {stats['chunked']} chunks")
        print(f"   ✓ Embedded: {stats['embedded']} embeddings")

        if stats['errors']:
            print(f"   ⚠ Errors: {len(stats['errors'])}")
            for error in stats['errors'][:3]:  # Show first 3 errors
                print(f"      - {error}")


# ============================================================================
# Example 6: Custom Chunking Strategies
# ============================================================================

def example_6_chunking_strategies():
    """
    Compare different chunking strategies.

    Different strategies work better for different document types:
    - hierarchical: Best for structured documents (chapters, sections)
    - fixed_size: Best for unstructured text
    - semantic: Best for maintaining semantic coherence
    """
    print("\n" + "=" * 80)
    print("Example 6: Custom Chunking Strategies")
    print("=" * 80)

    strategies = ["hierarchical", "fixed_size", "semantic"]

    for strategy in strategies:
        print(f"\n{strategy.upper()} Chunking:")
        print("-" * 80)

        # Create pipeline with specific strategy
        # Note: In production, you'd specify this during initialization
        print(f"   ✓ Strategy: {strategy}")
        print(f"   ✓ Best for: ", end="")

        if strategy == "hierarchical":
            print("Structured documents with clear sections")
        elif strategy == "fixed_size":
            print("Unstructured text, faster processing")
        else:
            print("Maintaining semantic coherence")


# ============================================================================
# Example 7: Error Handling
# ============================================================================

def example_7_error_handling():
    """
    Demonstrate proper error handling.

    Always handle potential errors when working with the RAG system.
    """
    print("\n" + "=" * 80)
    print("Example 7: Error Handling")
    print("=" * 80)

    pipeline = RAGPipeline(
        vector_db_path="data/chroma_db",
        collection_name="error_handling",
    )

    # Example 1: Handle invalid query
    print("\n1. Handling invalid query...")
    try:
        results = pipeline.query("", top_k=5)  # Empty query
    except Exception as e:
        print(f"   ✓ Caught error: {type(e).__name__}")
        print(f"   ✓ Message: {str(e)}")

    # Example 2: Handle non-existent file
    print("\n2. Handling non-existent file...")
    try:
        stats = pipeline.index_documents(["/nonexistent/file.pdf"])
        print(f"   ✓ Parsed: {stats['parsed']}")
        print(f"   ✓ Errors: {len(stats['errors'])}")
        if stats['errors']:
            print(f"   ✓ Error message: {stats['errors'][0]}")
    except Exception as e:
        print(f"   ✓ Caught error: {type(e).__name__}")

    # Example 3: Query with no documents indexed
    print("\n3. Querying with no documents...")
    empty_pipeline = RAGPipeline(
        vector_db_path="data/chroma_db_empty",
        collection_name="empty_collection",
    )
    try:
        results = empty_pipeline.query("test query")
        print(f"   ✓ Results: {len(results)} (empty list)")
    except Exception as e:
        print(f"   ✓ Caught error: {type(e).__name__}")


# ============================================================================
# Example 8: Performance Monitoring
# ============================================================================

def example_8_performance_monitoring():
    """
    Monitor pipeline performance and statistics.

    Understanding performance helps optimize your RAG system.
    """
    print("\n" + "=" * 80)
    print("Example 8: Performance Monitoring")
    print("=" * 80)

    pipeline = RAGPipeline(
        vector_db_path="data/chroma_db",
        collection_name="performance_monitoring",
    )

    # Index document
    print("\n1. Indexing document...")
    stats = pipeline.index_documents(["data/raw/sample_policy_document.txt"])
    print(f"   ✓ Created {stats['chunked']} chunks")

    # Get pipeline statistics
    print("\n2. Pipeline Statistics:")
    pipeline_stats = pipeline.get_stats()
    for key, value in pipeline_stats.items():
        print(f"   - {key}: {value}")

    # Benchmark queries
    print("\n3. Benchmarking queries...")
    import time

    queries = [
        "trade provisions",
        "customs procedures",
        "dispute resolution",
    ]

    total_time = 0
    for query in queries:
        start = time.time()
        results = pipeline.query(query, top_k=5)
        duration = time.time() - start
        total_time += duration
        print(f"   - '{query}': {duration*1000:.1f}ms")

    print(f"\n   Average query time: {(total_time/len(query))*1000:.1f}ms")


# ============================================================================
# Main - Run Examples
# ============================================================================

def main():
    """
    Run all examples.

    Uncomment the examples you want to run.
    """
    print("\n" + "=" * 80)
    print("ECO-POLICY-AGENT QUICK START GUIDE")
    print("=" * 80)
    print("\nThis guide demonstrates common use cases step by step.")
    print("Each example can be run independently.")

    # Run examples (uncomment the ones you want to try)
    example_1_basic_usage()
    # example_2_enhanced_pipeline()
    # example_3_search_methods()
    # example_4_context_for_llm()
    # example_5_batch_processing()
    # example_6_chunking_strategies()
    # example_7_error_handling()
    # example_8_performance_monitoring()

    print("\n" + "=" * 80)
    print("Quick Start Guide Complete!")
    print("=" * 80)
    print("\nNext Steps:")
    print("1. Check examples/advanced_usage.py for more advanced examples")
    print("2. Read docs/API.md for complete API reference")
    print("3. Explore docs/ARCHITECTURE.md for system design details")
    print("\n")


if __name__ == "__main__":
    main()
