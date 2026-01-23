"""
Utility functions for evaluation.
"""

from typing import List, Dict, Any, Set, Tuple

from .evaluator import RAGEvaluator


def quick_eval(
    pipeline,
    queries_with_relevant: List[Tuple[str, List[str]]],
) -> Dict[str, Any]:
    """
    Quick evaluation of a pipeline.

    Args:
        pipeline: RAG pipeline instance
        queries_with_relevant: List of (query, relevant_doc_ids) tuples

    Returns:
        Evaluation metrics
    """
    evaluator = RAGEvaluator()

    queries = [q for q, _ in queries_with_relevant]
    relevant_docs = [set(docs) for _, docs in queries_with_relevant]

    # Retrieve results
    retrieved_results = []
    for query, _ in queries_with_relevant:
        results = pipeline.query(query, top_k=10)
        doc_ids = [r.get("id", r.get("chunk_id")) for r in results]
        retrieved_results.append(doc_ids)

    # Evaluate
    return evaluator.evaluate_retrieval(
        queries,
        retrieved_results,
        relevant_docs,
    )
