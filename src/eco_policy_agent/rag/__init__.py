"""
eco_policy_agent.rag — LangChain-based RAG components.

Quick-start::

    from eco_policy_agent.rag import RAGPipeline, EnhancedRAGPipeline

    pipeline = RAGPipeline()
    pipeline.index_documents(["data/raw/agreement.pdf"])

    # Plain retrieval
    results = pipeline.query("What are the data localisation rules?")

    # LCEL chain
    chain = pipeline.retrieval_chain(method="hybrid", top_k=5)
    docs = chain.invoke("...")
"""

from eco_policy_agent.rag.pipeline import RAGPipeline
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline
from eco_policy_agent.rag.chunker import DocumentChunker, ChunkingStrategy, DocumentChunk
from eco_policy_agent.rag.embeddings import EmbeddingModel
from eco_policy_agent.rag.vector_store import VectorStore
from eco_policy_agent.rag.bm25 import BM25Search
from eco_policy_agent.rag.reranker import (
    HybridScoreReranker,
    DiversityReranker,
    CombinedReranker,
    AdaptiveReranker,
)
from eco_policy_agent.rag.query_expansion import QueryExpander, MultiQueryRetriever
from eco_policy_agent.rag.cache import ResultCache, SemanticCache
from eco_policy_agent.rag.presets import get_preset, list_presets, apply_preset, PRESETS

__all__ = [
    "RAGPipeline",
    "EnhancedRAGPipeline",
    "DocumentChunker",
    "ChunkingStrategy",
    "DocumentChunk",
    "EmbeddingModel",
    "VectorStore",
    "BM25Search",
    "HybridScoreReranker",
    "DiversityReranker",
    "CombinedReranker",
    "AdaptiveReranker",
    "QueryExpander",
    "MultiQueryRetriever",
    "ResultCache",
    "SemanticCache",
    "get_preset",
    "list_presets",
    "apply_preset",
    "PRESETS",
]
