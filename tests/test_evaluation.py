"""
Evaluation script for RAG system performance.

Run with: python tests/test_evaluation.py
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from schema_to_workforce.rag.pipeline import RAGPipeline


def evaluate_retrieval_quality(pipeline: RAGPipeline) -> dict:
    """
    Evaluate retrieval quality with sample queries.

    This is a simple manual evaluation since we don't have
    a labeled test set. For production, you would want:
    - Human-annotated relevance judgments
    - Standard IR metrics (MRR, NDCG, MAP)
    - A/B testing with different configurations

    Args:
        pipeline: RAG pipeline to evaluate

    Returns:
        Evaluation results
    """
    # Sample queries based on typical policy document questions
    sample_queries = [
        "What are the data protection provisions?",
        "How is digital trade defined?",
        "What are the dispute resolution mechanisms?",
        "What customs duties apply to digital products?",
        "How is intellectual property protected?",
    ]

    results = {}

    print("\n=== Retrieval Quality Evaluation ===\n")

    for i, query in enumerate(sample_queries, 1):
        print(f"Query {i}: {query}")

        # Get results from different methods
        hybrid_results = pipeline.query(query, top_k=3, method="hybrid")
        vector_results = pipeline.query(query, top_k=3, method="vector")
        bm25_results = pipeline.query(query, top_k=3, method="bm25")

        print(f"  Hybrid: {len(hybrid_results)} results")
        print(f"  Vector: {len(vector_results)} results")
        print(f"  BM25: {len(bm25_results)} results")

        # Show top result
        if hybrid_results:
            top = hybrid_results[0]
            score = top.get("combined_score", top.get("score", 0))
            source = top.get("metadata", {}).get("source", "Unknown")
            print(f"  Top result score: {score:.3f}")
            print(f"  Source: {Path(source).name}")

        results[query] = {
            "hybrid_count": len(hybrid_results),
            "vector_count": len(vector_results),
            "bm25_count": len(bm25_results),
            "top_score": hybrid_results[0].get("combined_score", 0) if hybrid_results else 0,
        }

        print()

    return results


def evaluate_indexing_performance(pipeline: RAGPipeline, pdf_path: str) -> dict:
    """
    Evaluate indexing performance.

    Args:
        pipeline: RAG pipeline
        pdf_path: Path to PDF for indexing

    Returns:
        Performance metrics
    """
    import time

    print("\n=== Indexing Performance Evaluation ===\n")

    # Time the indexing
    start_time = time.time()
    stats = pipeline.index_documents([pdf_path])
    end_time = time.time()

    duration = end_time - start_time

    results = {
        "duration_seconds": duration,
        "chunks_per_second": stats["chunked"] / duration if duration > 0 else 0,
        "total_chunks": stats["chunked"],
    }

    print(f"Indexing duration: {duration:.2f} seconds")
    print(f"Chunks created: {stats['chunked']}")
    print(f"Chunks per second: {results['chunks_per_second']:.2f}")
    print()

    return results


def evaluate_query_performance(pipeline: RAGPipeline) -> dict:
    """
    Evaluate query performance.

    Args:
        pipeline: RAG pipeline

    Returns:
        Performance metrics
    """
    import time

    print("\n=== Query Performance Evaluation ===\n")

    test_queries = [
        "data protection",
        "digital trade",
        "intellectual property",
        "customs duties",
        "dispute resolution",
    ]

    results = {
        "hybrid": [],
        "vector": [],
        "bm25": [],
    }

    for method in ["hybrid", "vector", "bm25"]:
        print(f"Testing {method} search...")

        times = []
        for query in test_queries:
            start = time.time()
            pipeline.query(query, top_k=3, method=method)
            end = time.time()

            times.append(end - start)

        avg_time = sum(times) / len(times)
        results[method] = {
            "avg_query_time": avg_time,
            "queries_per_second": 1.0 / avg_time if avg_time > 0 else 0,
        }

        print(f"  Average query time: {avg_time*1000:.2f}ms")
        print(f"  Queries per second: {results[method]['queries_per_second']:.2f}")
        print()

    return results


def main():
    """Run evaluation."""
    import argparse

    parser = argparse.ArgumentParser(description="Evaluate RAG system")
    parser.add_argument(
        "--pdf",
        default="data/raw/Agreement_between_the_United_States_and_Japan_concerning_Digital_Trade.pdf",
        help="Path to PDF for evaluation",
    )
    parser.add_argument(
        "--vector-db",
        default="data/chroma_db_eval",
        help="Path to vector database for evaluation",
    )

    args = parser.parse_args()

    # Check if PDF exists
    pdf_path = Path(args.pdf)
    if not pdf_path.exists():
        print(f"Error: PDF not found at {args.pdf}")
        return 1

    # Initialize pipeline
    print("Initializing RAG pipeline for evaluation...")
    pipeline = RAGPipeline(
        vector_db_path=args.vector_db,
        collection_name="evaluation",
        chunk_size=512,
    )

    # Run evaluations
    try:
        # Indexing performance
        indexing_perf = evaluate_indexing_performance(pipeline, str(pdf_path))

        # Query performance
        query_perf = evaluate_query_performance(pipeline)

        # Retrieval quality
        retrieval_quality = evaluate_retrieval_quality(pipeline)

        # Print summary
        print("\n=== Evaluation Summary ===\n")
        print(f"Indexing: {indexing_perf['chunks_per_second']:.2f} chunks/second")
        print(f"Query (hybrid): {query_perf['hybrid']['avg_query_time']*1000:.2f}ms average")
        print(f"Query (vector): {query_perf['vector']['avg_query_time']*1000:.2f}ms average")
        print(f"Query (BM25): {query_perf['bm25']['avg_query_time']*1000:.2f}ms average")

    except Exception as e:
        print(f"\nEvaluation failed: {e}")
        import traceback
        traceback.print_exc()
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
