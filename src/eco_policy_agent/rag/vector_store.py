"""
Vector database implementation
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from langchain_chroma import Chroma
from langchain_core.documents import Document

from eco_policy_agent.rag.chunker import DocumentChunk
from eco_policy_agent.rag.embeddings import EmbeddingModel


def _sanitize_metadata(metadata: Dict[str, Any]) -> Dict[str, Any]:
    """Chroma only accepts str/int/float/bool/None — serialize everything else."""
    clean: Dict[str, Any] = {}
    for k, v in metadata.items():
        if isinstance(v, (str, int, float, bool)) or v is None:
            clean[k] = v
        else:
            clean[k] = json.dumps(v)
    return clean


class VectorStore:
    def __init__(
        self,
        collection_name: str = "policy_documents",
        persist_directory: str = "data/chroma_db",
        embedding_model: Optional[EmbeddingModel] = None,
    ):
        self.collection_name = collection_name
        self.persist_directory = Path(persist_directory)
        self.persist_directory.mkdir(parents=True, exist_ok=True)

        self.embedding_model = embedding_model or EmbeddingModel()

        self.vectorstore = Chroma(
            collection_name=collection_name,
            embedding_function=self.embedding_model,
            persist_directory=str(self.persist_directory),
            collection_metadata={"hnsw:space": "cosine"},
        )

    def add_chunks(
        self,
        chunks: List[DocumentChunk],
        embeddings: Optional[List[List[float]]] = None,
    ) -> None:
        if not chunks:
            return

        documents = [
            Document(
                page_content=chunk.content,
                metadata=_sanitize_metadata(
                    {
                        **chunk.metadata,
                        "chunk_id": chunk.chunk_id,
                        "section_path": chunk.section_path,
                        "parent_section": chunk.parent_section,
                    }
                ),
            )
            for chunk in chunks
        ]

        ids = [chunk.chunk_id for chunk in chunks]
        self.vectorstore.add_documents(
            documents=documents,
            ids=ids,
            embeddings=embeddings,
        )

    def query(
        self,
        query_text: str,
        n_results: int = 5,
        where: Optional[Dict[str, Any]] = None,
        where_document: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        _ = where_document  # unsupported by Chroma wrapper; kept for signature

        results = self.vectorstore.similarity_search_with_relevance_scores(
            query_text,
            k=n_results,
            filter=where,
        )

        formatted = []
        for doc, score in results:
            metadata = dict(doc.metadata)
            chunk_id = metadata.get("chunk_id") or metadata.get("id") or ""
            formatted.append(
                {
                    "id": chunk_id,
                    "content": doc.page_content,
                    "metadata": metadata,
                    "score": float(score),
                }
            )

        return formatted

    def as_retriever(self, search_kwargs: Optional[Dict[str, Any]] = None):
        """Expose LangChain retriever for native RAG chains."""
        return self.vectorstore.as_retriever(search_kwargs=search_kwargs or {"k": 4})

    def get_by_id(self, chunk_id: str) -> Optional[Dict[str, Any]]:
        result = self.vectorstore._collection.get(
            ids=[chunk_id], include=["documents", "metadatas", "ids"]
        )

        if not result.get("ids"):
            return None

        return {
            "id": result["ids"][0],
            "content": result["documents"][0],
            "metadata": result["metadatas"][0],
        }

    def delete_by_id(self, chunk_id: str) -> bool:
        try:
            self.vectorstore.delete(ids=[chunk_id])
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
        existing = self.get_by_id(chunk_id)
        if not existing:
            return False

        new_content = content or existing["content"]
        new_metadata = metadata or existing.get("metadata", {})
        embeddings = [embedding] if embedding is not None else None

        # Replace by deleting and re-adding
        self.delete_by_id(chunk_id)
        doc = Document(page_content=new_content, metadata=new_metadata)
        self.vectorstore.add_documents([doc], ids=[chunk_id], embeddings=embeddings)
        return True

    def count(self) -> int:
        return self.vectorstore._collection.count()

    def clear(self) -> None:
        self.vectorstore._client.delete_collection(self.collection_name)
        self.vectorstore = Chroma(
            collection_name=self.collection_name,
            embedding_function=self.embedding_model,
            persist_directory=str(self.persist_directory),
            collection_metadata={"hnsw:space": "cosine"},
        )

    def get_all_ids(self) -> List[str]:
        results = self.vectorstore._collection.get()
        return results.get("ids", [])

    def get_all_documents(self) -> List[Dict[str, Any]]:
        raw = self.vectorstore._collection.get(include=["ids", "documents", "metadatas"])
        docs = []
        for idx, doc_id in enumerate(raw.get("ids", [])):
            docs.append(
                {
                    "id": doc_id,
                    "content": raw["documents"][idx],
                    "metadata": raw["metadatas"][idx],
                }
            )
        return docs

    def get_stats(self) -> Dict[str, Any]:
        return {
            "collection_name": self.collection_name,
            "count": self.count(),
            "persist_directory": str(self.persist_directory),
            "metadata": getattr(self.vectorstore._collection, "metadata", {}),
        }
