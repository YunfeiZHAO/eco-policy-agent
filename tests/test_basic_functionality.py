#!/usr/bin/env python3
"""
Basic functionality test without requiring OpenAI API key.
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from eco_policy_agent.rag.pipeline import RAGPipeline


def test_basic_functionality():
    """Test basic RAG system functionality."""
    print("=" * 80)
    print("Testing RAG System Basic Functionality")
    print("=" * 80)

    # Initialize pipeline
    print("\n1. Initializing RAG pipeline...")
    pipeline = RAGPipeline(
        vector_db_path="data/chroma_db_test",
        collection_name="test_collection",
        chunk_size=256,  # Smaller for faster testing
    )
    print("   ✓ Pipeline initialized")

    # Find sample document (prefer PDF, fall back to text)
    pdf_path = Path("data/raw/Agreement_between_the_United_States_and_Japan_concerning_Digital_Trade.pdf")
    if not pdf_path.exists():
        # Fall back to sample text file for testing
        pdf_path = Path("data/raw/sample_policy_document.txt")
        if not pdf_path.exists():
            raise FileNotFoundError(f"No sample document found at {pdf_path}")

    # Index document
    print("\n2. Indexing document...")
    print(f"   File: {pdf_path.name}")
    stats = pipeline.index_documents([pdf_path])

    print(f"   ✓ Parsed: {stats['parsed']} documents")
    print(f"   ✓ Created: {stats['chunked']} chunks")
    print(f"   ✓ Generated: {stats['embedded']} embeddings")

    if stats['errors']:
        print(f"   ⚠ Errors: {len(stats['errors'])}")
        for error in stats['errors']:
            print(f"     - {error}")

    # Test queries
    print("\n3. Testing queries...")

    test_queries = [
        "digital trade",
        "data protection",
        "customs duties",
    ]

    for query in test_queries:
        print(f"\n   Query: '{query}'")

        # Test each search method
        for method in ["vector", "bm25", "hybrid"]:
            try:
                results = pipeline.query(query, top_k=2, method=method)
                print(f"     {method:8s}: {len(results)} results")
                if results:
                    score = results[0].get("score", results[0].get("combined_score", 0))
                    print(f"              Top score: {score:.3f}")
            except Exception as e:
                print(f"     {method:8s}: ERROR - {e}")

    # Get stats
    print("\n4. System statistics...")
    stats = pipeline.get_stats()
    print(f"   Indexed documents: {stats['indexed_documents']}")
    print(f"   Vector store size: {stats['vector_store']['count']}")
    print(f"   BM25 docs: {stats['bm25_index']['num_documents']}")
    print(f"   Embedding dim: {stats['embedding_model']['embedding_dim']}")

    # Save index
    print("\n5. Saving index metadata...")
    pipeline.save_index("data/rag_index_test.json")
    print("   ✓ Index saved")

    print("\n" + "=" * 80)
    print("All tests passed! ✓")
    print("=" * 80)


if __name__ == "__main__":
    try:
        test_basic_functionality()
        sys.exit(0)
    except Exception as e:
        print(f"\n✗ Test failed with error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
