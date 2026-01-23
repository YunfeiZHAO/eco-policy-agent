"""
Vector database implementation using ChromaDB.

This module handles document storage, retrieval, and similarity search
using ChromaDB as the vector database backend.
"""

from typing import List, Dict, Any, Optional
from pathlib import Path
import chromadb
from chromadb.config import Settings

from eco_policy_agent.rag.embeddings import EmbeddingModel
from eco_policy_agent.rag.chunker import DocumentChunk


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
        embedding_model: Optional[EmbeddingModel] = None,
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
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"Vector store initialized: {collection_name}")
        logger.info(f"Existing documents: {self.collection.count()}")

    def add_chunks(
        self,
        chunks: List[DocumentChunk],
        embeddings: Optional[List[List[float]]] = None,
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
            embeddings = self.embedding_model.embed_batch(texts)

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
        self.collection.add(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )

        logger = logging.getLogger(__name__)
        logger.info(f"Added {len(chunks)} chunks to vector store")

    def query(
        self,
        query_text: str,
        n_results: int = 5,
        where: Optional[Dict[str, Any]] = None,
        where_document: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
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
        results = self.collection.query(
            query_embeddings=[query_embedding.tolist()],
            n_results=n_results,
            where=where,
            where_document=where_document,
        )

        # Format results
        formatted_results = []
        for i in range(len(results["ids"][0])):
            formatted_results.append({
                "id": results["ids"][0][i],
                "content": results["documents"][0][i],
                "metadata": results["metadatas"][0][i],
                "score": results["distances"][0][i],
            })

        return formatted_results

    def get_by_id(self, chunk_id: str) -> Optional[Dict[str, Any]]:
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
            "content": results["documents"][0],
            "metadata": results["metadatas"][0],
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
        content: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        embedding: Optional[List[float]] = None,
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
                embedding = self.embedding_model.embed(content)
            update_data["documents"] = [content]

        if embedding is not None:
            update_data["embeddings"] = [embedding]

        if metadata is not None:
            update_data["metadatas"] = [metadata]

        # Perform update
        self.collection.update(**update_data)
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
        logger = logging.getLogger(__name__)
        logger.info(f"Cleared collection: {self.collection_name}")

    def get_all_ids(self) -> List[str]:
        """Return all document IDs in the collection."""
        results = self.collection.get()
        return results["ids"]

    def get_stats(self) -> Dict[str, Any]:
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
