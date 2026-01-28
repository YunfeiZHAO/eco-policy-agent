"""
RAG pipeline for document indexing and retrieval.

This module provides a complete pipeline for processing documents,
building indexes, and retrieving relevant context for queries.
"""

import json
import logging
from pathlib import Path
from typing import Any

from eco_policy_agent.rag.bm25 import BM25Search
from eco_policy_agent.rag.chunker import ChunkingStrategy, DocumentChunk, DocumentChunker
from eco_policy_agent.rag.embeddings import EmbeddingModel
from eco_policy_agent.rag.hybrid_search import HybridSearcher
from eco_policy_agent.rag.vector_store import VectorStore
from eco_policy_agent.utils.pdf_parser import PDFParser

logger = logging.getLogger(__name__)


class RAGPipeline:
    """
    Complete RAG pipeline for document processing and retrieval.

    Pipeline stages:
    1. Document parsing: Extract text and structure from PDFs
    2. Chunking: Split documents into manageable pieces
    3. Embedding: Generate vector representations
    4. Indexing: Store in vector database and BM25 index
    5. Retrieval: Query using hybrid search

    Configuration:
    - All components configurable through parameters
    - Persistent storage for fast restart
    - Incremental updates supported
    """

    def __init__(
        self,
        embedding_model: str | None = "all-MiniLM-L6-v2",
        vector_db_path: str = "data/chroma_db",
        collection_name: str = "policy_documents",
        chunking_strategy: ChunkingStrategy = ChunkingStrategy.HIERARCHICAL,
        chunk_size: int = 512,
        chunk_overlap: int = 50,
        hybrid_alpha: float = 0.5,
    ) -> None:
        """
        Initialize the RAG pipeline.

        Args:
            embedding_model: Name of embedding model
            vector_db_path: Path for vector database storage
            collection_name: Name of the collection
            chunking_strategy: Strategy for document chunking
            chunk_size: Target chunk size in tokens
            chunk_overlap: Overlap between chunks in tokens
            hybrid_alpha: Weight for vector search in hybrid (0-1)
        """
        # Initialize components
        self.pdf_parser: PDFParser = PDFParser(detect_structure=True)
        self.chunker: DocumentChunker = DocumentChunker(
            strategy=chunking_strategy,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        self.embedding_model: EmbeddingModel = EmbeddingModel(model_name=embedding_model or "all-MiniLM-L6-v2")
        self.vector_store: VectorStore = VectorStore(
            collection_name=collection_name,
            persist_directory=vector_db_path,
            embedding_model=self.embedding_model,
        )
        self.bm25_search: BM25Search = BM25Search()
        self.hybrid_searcher: HybridSearcher | None = None  # Initialized after indexing

        self.hybrid_alpha: float = hybrid_alpha
        self.chunk_size: int = chunk_size
        self.chunk_overlap: int = chunk_overlap

        # Track indexed documents
        self.indexed_docs: set[str] = set()

    def index_documents(
        self,
        pdf_paths: list[str | Path],
        force_reindex: bool = False,
    ) -> dict[str, Any]:
        """
        Index PDF documents into the RAG system.

        Args:
            pdf_paths: List of paths to PDF files
            force_reindex: Whether to reindex already processed documents

        Returns:
            Statistics about indexing process
        """
        stats: dict[str, Any] = {
            "total_docs": len(pdf_paths),
            "parsed": 0,
            "chunked": 0,
            "embedded": 0,
            "errors": [],
        }

        all_chunks: list[DocumentChunk] = []

        for pdf_path in pdf_paths:
            pdf_path = Path(pdf_path)

            # Check if already indexed
            doc_id = str(pdf_path)
            if not force_reindex and doc_id in self.indexed_docs:
                logger.info(f"Skipping already indexed: {pdf_path}")
                continue

            try:
                # Parse PDF
                logger.info(f"Parsing: {pdf_path}")
                document = self.pdf_parser.parse(pdf_path)
                stats["parsed"] += 1

                # Chunk document
                chunks = self.chunker.chunk_document(document)
                stats["chunked"] += len(chunks)
                logger.info(f"  Created {len(chunks)} chunks")

                all_chunks.extend(chunks)
                self.indexed_docs.add(doc_id)

            except Exception as e:
                error_msg = f"Failed to process {pdf_path}: {e}"
                logger.error(f"  ERROR: {error_msg}")
                stats["errors"].append(error_msg)

        if not all_chunks:
            logger.warning("No chunks created, nothing to index")
            return stats

        # Generate embeddings
        logger.info(f"Generating embeddings for {len(all_chunks)} chunks...")
        texts = [chunk.content for chunk in all_chunks]
        embeddings = self.embedding_model.embed_batch(texts)
        stats["embedded"] = len(embeddings)

        # Add to vector store
        logger.info("Adding to vector store...")
        self.vector_store.add_chunks(all_chunks, embeddings)  # type: ignore[arg-type]

        # Index for BM25
        logger.info("Indexing for BM25...")
        bm25_docs = [
            {
                "id": chunk.chunk_id,
                "content": chunk.content,
                "metadata": chunk.metadata,
            }
            for chunk in all_chunks
        ]
        self.bm25_search.index_documents(bm25_docs)

        # Initialize hybrid searcher
        self.hybrid_searcher = HybridSearcher(
            vector_store=self.vector_store,
            bm25_search=self.bm25_search,
            alpha=self.hybrid_alpha,
        )

        logger.info("Indexing complete!")
        logger.info(f"  Total chunks: {stats['chunked']}")
        logger.info(f"  Vector store size: {self.vector_store.count()}")

        return stats

    def query(
        self,
        query_text: str,
        top_k: int = 5,
        method: str = "hybrid",
    ) -> list[dict[str, Any]]:
        """
        Query the RAG system for relevant documents.

        Args:
            query_text: Query string
            top_k: Number of results to return
            method: Search method ('hybrid', 'vector', 'bm25')

        Returns:
            List of relevant document chunks with metadata

        Raises:
            InvalidQueryError: If query parameters are invalid
            IndexNotFoundError: If no documents are indexed
        """
        from eco_policy_agent.exceptions import IndexNotFoundError
        from eco_policy_agent.utils.validation import (
            validate_query,
            validate_search_method,
            validate_top_k,
        )

        # Validate inputs
        query_text = validate_query(query_text)
        top_k = validate_top_k(top_k)
        method = validate_search_method(method)

        if not self.hybrid_searcher:
            raise IndexNotFoundError(
                self.vector_store.collection_name
            )

        if method == "hybrid":
            results = self.hybrid_searcher.search(query_text, top_k=top_k)
        elif method == "vector":
            results = self.vector_store.query(query_text, n_results=top_k)
        elif method == "bm25":
            results = self.bm25_search.search(query_text, top_k=top_k)
        else:
            raise ValueError(f"Unknown search method: {method}")

        return results

    def get_context(
        self,
        query: str,
        top_k: int = 3,
        max_length: int = 2000,
    ) -> str:
        """
        Retrieve and format context for a query.

        Args:
            query: Query string
            top_k: Number of chunks to retrieve
            max_length: Maximum context length in characters

        Returns:
            Formatted context string
        """
        results = self.query(query, top_k=top_k)

        context_parts = []
        current_length = 0

        for i, result in enumerate(results, 1):
            source = result.get("metadata", {}).get("source", "Unknown")
            section = result.get("metadata", {}).get("section_title", "Unknown")
            content = result.get("content", "")

            part = f"[Source {i}: {source} - {section}]\n{content}\n"

            if current_length + len(part) > max_length:
                # Truncate content to fit
                remaining = max_length - current_length
                if remaining > 100:  # Only add if we have space
                    content = content[:remaining - 50] + "..."
                    part = f"[Source {i}: {source} - {section}]\n{content}\n"
                    context_parts.append(part)
                break

            context_parts.append(part)
            current_length += len(part)

        return "\n".join(context_parts)

    def get_stats(self) -> dict[str, Any]:
        """
        Return statistics about the RAG system.

        Returns:
            Dictionary with system statistics
        """
        return {
            "indexed_documents": len(self.indexed_docs),
            "vector_store": self.vector_store.get_stats(),
            "bm25_index": self.bm25_search.get_stats(),
            "embedding_model": self.embedding_model.get_model_info(),
        }

    def save_index(self, path: str = "data/rag_index.json") -> None:
        """
        Save index metadata for quick reloading.

        Args:
            path: Path to save index metadata
        """
        metadata = {
            "indexed_docs": list(self.indexed_docs),
            "hybrid_alpha": self.hybrid_alpha,
            "stats": self.get_stats(),
        }

        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as f:
            json.dump(metadata, f, indent=2)

        print(f"Index metadata saved to {path}")

    def load_index(self, path: str = "data/rag_index.json") -> None:
        """
        Load index metadata.

        Note: This only loads metadata, assumes vector store and BM25
        index already exist on disk.

        Args:
            path: Path to index metadata file
        """
        with open(path) as f:
            metadata = json.load(f)

        self.indexed_docs = set(metadata["indexed_docs"])
        self.hybrid_alpha = metadata.get("hybrid_alpha", 0.5)

        # Reinitialize hybrid searcher
        self.hybrid_searcher = HybridSearcher(
            vector_store=self.vector_store,
            bm25_search=self.bm25_search,
            alpha=self.hybrid_alpha,
        )

        print(f"Index metadata loaded from {path}")
        print(f"  Indexed documents: {len(self.indexed_docs)}")
