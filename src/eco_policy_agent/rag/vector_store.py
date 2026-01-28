"""
Vector database implementation using ChromaDB.

This module handles document storage, retrieval, and similarity search
using ChromaDB as the vector database backend.
"""

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

import chromadb
from chromadb.config import Settings

if TYPE_CHECKING:
    pass

from eco_policy_agent.rag.chunker import DocumentChunk
from eco_policy_agent.rag.embeddings import EmbeddingModel

logger = logging.getLogger(__name__)


class VectorStore:
    """
    Vector database for document chunks using ChromaDB.

    Architecture choices:
    - ChromaDB: Lightweight, local-first, easy setup
    - Persistent storage: Data survives restarts
    - Collection-based organization: Separate collections per document set

    Configuration rationale:
    - HNSW index: Fast approximate nearest neighbor search
    - Distance metric: Cosine (standard for normalized embeddings)
    """

    def __init__(
        self,
        collection_name: str = "policy_documents",
        persist_directory: str = "data/chroma_db",
        embedding_model: EmbeddingModel | None = None,
    ):
        """
        Initialize the vector store.

        Args:
            collection_name: Name of the collection
            persist_directory: Directory to store the database
            embedding_model: Embedding model to use (optional)
        """
        self.collection_name = collection_name
        self.persist_directory = Path(persist_directory)
        self.embedding_model = embedding_model

        # Create persist directory
        self.persist_directory.mkdir(parents=True, exist_ok=True)

        # Initialize ChromaDB client
        self.client = chromadb.PersistentClient(
            path=str(self.persist_directory),
            settings=Settings(
                anonymized_telemetry=False,
                allow_reset=True,
            )
        )

        # Get or create collection
        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"}  # Cosine similarity
        )

        # Log initialization
        logger.info(f"Vector store initialized: {collection_name}")
        logger.info(f"Existing documents: {self.collection.count()}")

    def add_chunks(
        self,
        chunks: list[DocumentChunk],
        embeddings: list[list[float]] | None = None,
    ) -> None:
        """
        Add document chunks to the vector store.

        Args:
            chunks: List of DocumentChunk objects
            embeddings: Pre-computed embeddings (optional)
        """
        if not chunks:
            return

        # Generate embeddings if not provided
        if embeddings is None:
            if self.embedding_model is None:
                raise ValueError("Embedding model required if embeddings not provided")
            texts = [chunk.content for chunk in chunks]
            embeddings = self.embedding_model.embed_batch(texts)  # type: ignore[assignment]

        # Prepare data for ChromaDB
        ids = [chunk.chunk_id for chunk in chunks]
        documents = [chunk.content for chunk in chunks]
        metadatas = [
            {
                **chunk.metadata,
                "section_path": "|".join(chunk.section_path),
                "parent_section": chunk.parent_section,
            }
            for chunk in chunks
        ]

        # Add to collection
        # Type ignores for ChromaDB API type issues (external library has incomplete stubs)
        self.collection.add(
            ids=ids,
            embeddings=embeddings,  # type: ignore[arg-type]
            documents=documents,
            metadatas=metadatas,  # type: ignore[arg-type]
        )

        logger.info(f"Added {len(chunks)} chunks to vector store")

    def query(
        self,
        query_text: str,
        n_results: int = 5,
        where: dict[str, Any] | None = None,
        where_document: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """
        Query the vector store for similar documents.

        Args:
            query_text: Query string
            n_results: Number of results to return
            where: Metadata filter
            where_document: Document content filter

        Returns:
            List of results with metadata
        """
        if self.embedding_model is None:
            raise ValueError("Embedding model required for querying")

        # Generate query embedding
        query_embedding = self.embedding_model.embed(query_text)

        # Query the collection
        # Type ignores for ChromaDB API type issues (external library has incomplete stubs)
        results = self.collection.query(
            query_embeddings=[query_embedding.tolist()],
            n_results=n_results,
            where=where,
            where_document=where_document,  # type: ignore[arg-type]
        )

        # Format results - type ignores for handling None from ChromaDB
        formatted_results = []
        if results["ids"] and results["ids"][0]:
            for i in range(len(results["ids"][0])):
                formatted_results.append({
                    "id": results["ids"][0][i],
                    "content": results["documents"][0][i] if results["documents"] else "",
                    "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                    "score": results["distances"][0][i] if results["distances"] else 0.0,
                })

        return formatted_results

    def get_by_id(self, chunk_id: str) -> dict[str, Any] | None:
        """
        Retrieve a document chunk by its ID.

        Args:
            chunk_id: Chunk identifier

        Returns:
            Chunk data or None if not found
        """
        results = self.collection.get(ids=[chunk_id])

        if not results["ids"]:
            return None

        return {
            "id": results["ids"][0],
            "content": results["documents"][0] if results["documents"] else "",
            "metadata": results["metadatas"][0] if results["metadatas"] else {},
        }

    def delete_by_id(self, chunk_id: str) -> bool:
        """
        Delete a document chunk by its ID.

        Args:
            chunk_id: Chunk identifier

        Returns:
            True if deleted, False if not found
        """
        try:
            self.collection.delete(ids=[chunk_id])
            return True
        except Exception:
            return False

    def update_chunk(
        self,
        chunk_id: str,
        content: str | None = None,
        metadata: dict[str, Any] | None = None,
        embedding: list[float] | None = None,
    ) -> bool:
        """
        Update an existing document chunk.

        Args:
            chunk_id: Chunk identifier
            content: New content (optional)
            metadata: New metadata (optional)
            embedding: New embedding (optional)

        Returns:
            True if updated, False if not found
        """
        # Get existing data
        existing = self.get_by_id(chunk_id)
        if not existing:
            return False

        # Prepare update data
        update_data = {"ids": [chunk_id]}

        if content is not None:
            if embedding is None and self.embedding_model:
                embedding = self.embedding_model.embed(content).tolist()
            update_data["documents"] = [content]

        if embedding is not None:
            update_data["embeddings"] = [embedding]  # type: ignore[list-item]

        if metadata is not None:
            update_data["metadatas"] = [metadata]  # type: ignore[list-item]

        # Perform update
        self.collection.update(**update_data)  # type: ignore[arg-type]
        return True

    def count(self) -> int:
        """Return the number of documents in the store."""
        return self.collection.count()

    def clear(self) -> None:
        """Clear all documents from the collection."""
        self.client.delete_collection(name=self.collection_name)
        self.collection = self.client.create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"}
        )
        logger.info(f"Cleared collection: {self.collection_name}")

    def get_all_ids(self) -> list[str]:
        """Return all document IDs in the collection."""
        results = self.collection.get()
        return results["ids"]

    def get_stats(self) -> dict[str, Any]:
        """
        Return statistics about the vector store.

        Returns:
            Dictionary with store statistics
        """
        return {
            "collection_name": self.collection_name,
            "count": self.count(),
            "persist_directory": str(self.persist_directory),
            "metadata": self.collection.metadata,
        }
