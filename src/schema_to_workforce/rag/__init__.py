"""
schema_to_workforce.rag — LangChain-based RAG components.

Quick-start::

    from schema_to_workforce.rag import RAGPipeline, EnhancedRAGPipeline

    pipeline = RAGPipeline()
    pipeline.index_documents(["data/raw/agreement.pdf"])

    # Plain retrieval
    results = pipeline.query("What are the data localisation rules?")

    # LCEL chain
    chain = pipeline.retrieval_chain(method="hybrid", top_k=5)
    docs = chain.invoke("...")
"""

from schema_to_workforce.rag.pipeline import RAGPipeline
from schema_to_workforce.rag.enhanced_pipeline import EnhancedRAGPipeline
from schema_to_workforce.rag.chunker import DocumentChunker, ChunkingStrategy, DocumentChunk
from schema_to_workforce.rag.embeddings import EmbeddingModel
from schema_to_workforce.rag.vector_store import VectorStore
from schema_to_workforce.rag.bm25 import BM25Search
from schema_to_workforce.rag.reranker import (
    HybridScoreReranker,
    DiversityReranker,
    CombinedReranker,
    AdaptiveReranker,
)
from schema_to_workforce.rag.query_expansion import QueryExpander, MultiQueryRetriever
from schema_to_workforce.rag.cache import ResultCache, SemanticCache
from schema_to_workforce.rag.presets import get_preset, list_presets, apply_preset, PRESETS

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
