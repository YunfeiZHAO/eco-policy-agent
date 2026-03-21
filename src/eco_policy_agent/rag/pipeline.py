"""
RAG pipeline for document indexing and retrieval

# Retrieval only: str → List[Dict]
results = pipeline.retrieval_chain(method="hybrid", top_k=5).invoke("question")

# Context string for custom prompts: str → str
ctx = pipeline.context_chain(top_k=3).invoke("question")

# Full RAG: str → str  (pass any LangChain LLM)
chain = pipeline.build_rag_chain(llm)
answer = chain.invoke("What are the digital trade provisions?")
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
from langchain_classic.retrievers import EnsembleRetriever
from langchain_community.retrievers import BM25Retriever
from langchain_core.documents import Document
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.retrievers import BaseRetriever
from langchain_core.runnables import (
    Runnable,
    RunnableLambda,
    RunnableParallel,
    RunnablePassthrough,
)

from eco_policy_agent.rag.bm25 import BM25Search
from eco_policy_agent.rag.chunker import ChunkingStrategy, DocumentChunker
from eco_policy_agent.rag.embeddings import EmbeddingModel
from eco_policy_agent.rag.vector_store import VectorStore
from eco_policy_agent.utils.pdf_parser import PDFParser

# ---------------------------------------------------------------------------
# Module-level LCEL building blocks
# ---------------------------------------------------------------------------

_DEFAULT_RAG_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are a specialized policy analyst. "
            "Answer using ONLY the provided context. "
            "Cite article numbers and section titles. "
            "Admit when context is insufficient.",
        ),
        ("human", "Context:\n{context}\n\nQuestion: {question}"),
    ]
)


def _format_docs(docs: List[Document], max_length: int = 4000) -> str:
    """Render retrieved docs as a numbered context string for prompts."""
    parts: List[str] = []
    total = 0
    for i, doc in enumerate(docs, 1):
        meta = doc.metadata or {}
        src = meta.get("source", "Unknown")
        sec = meta.get("section_title", "Unknown")
        text = f"[Source {i}: {src} – {sec}]\n{doc.page_content}\n"
        if total + len(text) > max_length:
            remaining = max_length - total
            if remaining > 100:
                parts.append(text[:remaining] + "…")
            break
        parts.append(text)
        total += len(text)
    return "\n".join(parts)


class RAGPipeline:
    """Index policy PDFs and retrieve relevant chunks via hybrid search.

    Every retrieval and generation path is expressed as a composable LCEL
    ``Runnable``.  Use ``retrieval_chain()`` for retrieval, ``build_rag_chain()`` for
    end-to-end RAG with an LLM, or ``context_chain()`` when you want just the
    formatted context string.
    """

    def __init__(
        self,
        embedding_model: str = "all-MiniLM-L6-v2",
        vector_db_path: str = "data/chroma_db",
        collection_name: str = "policy_documents",
        chunking_strategy: ChunkingStrategy = ChunkingStrategy.HIERARCHICAL,
        chunk_size: int = 512,
        chunk_overlap: int = 50,
        hybrid_alpha: float = 0.5,
    ):
        self.pdf_parser = PDFParser(detect_structure=True)
        self.chunker = DocumentChunker(
            strategy=chunking_strategy,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        self.embedding_model = EmbeddingModel(model_name=embedding_model)
        self.vector_store = VectorStore(
            collection_name=collection_name,
            persist_directory=vector_db_path,
            embedding_model=self.embedding_model,
        )
        self.bm25_search = BM25Search()
        self.hybrid_alpha = hybrid_alpha
        self.indexed_docs: set = set()

        # LangChain retrievers — built lazily
        self._vector_retriever: Optional[BaseRetriever] = None
        self._bm25_retriever: Optional[BM25Retriever] = None
        self._hybrid_retriever: Optional[EnsembleRetriever] = None

        # LCEL chain for parsing + chunking a single PDF path
        self._doc_chain: Runnable = (
            RunnableLambda(lambda p: self.pdf_parser.parse(p), name="ParsePDF")
            | RunnableLambda(lambda sections: self.chunker.chunk_document(sections), name="Chunk")
        )

        # LCEL chain for batch-embedding + storing chunks
        self._embed_store_chain: Runnable = (
            RunnableLambda(
                lambda chunks: (
                    chunks,
                    self.embedding_model.embed_batch([c.content for c in chunks]),
                ),
                name="Embed",
            ) | RunnableLambda(
                lambda pair: self.vector_store.add_chunks(
                    pair[0],
                    pair[1].tolist() if isinstance(pair[1], np.ndarray) else pair[1],
                ),
                name="StoreVectors",
            )
        )

    # ──────────────────────────────────────────────────────────────────
    # Indexing
    # ──────────────────────────────────────────────────────────────────

    def index_documents(
        self,
        pdf_paths: List[str | Path],
        force_reindex: bool = False,
    ) -> Dict[str, Any]:
        stats: Dict[str, Any] = {
            "total_docs": len(pdf_paths),
            "parsed": 0,
            "chunked": 0,
            "embedded": 0,
            "errors": [],
        }
        all_chunks = []

        for pdf_path in pdf_paths:
            pdf_path = Path(pdf_path)
            doc_id = str(pdf_path)
            if not force_reindex and doc_id in self.indexed_docs:
                print(f"Skipping already indexed: {pdf_path}")
                continue
            try:
                print(f"Parsing & chunking: {pdf_path}")
                # _doc_chain: Path → List[DocumentChunk]
                chunks = self._doc_chain.invoke(pdf_path)
                stats["parsed"] += 1
                stats["chunked"] += len(chunks)
                print(f"  Created {len(chunks)} chunks")
                all_chunks.extend(chunks)
                self.indexed_docs.add(doc_id)
            except Exception as exc:
                msg = f"Failed to process {pdf_path}: {exc}"
                print(f"  ERROR: {msg}")
                stats["errors"].append(msg)

        if not all_chunks:
            print("No chunks created — nothing to index")
            return stats

        print(f"\nEmbedding & storing {len(all_chunks)} chunks…")
        # _embed_store_chain: List[DocumentChunk] → None (side-effect: writes to Chroma)
        self._embed_store_chain.invoke(all_chunks)
        stats["embedded"] = len(all_chunks)

        lc_docs = [
            Document(
                page_content=c.content,
                metadata={**c.metadata, "chunk_id": c.chunk_id},
            )
            for c in all_chunks
        ]

        print("Building LangChain retrievers…")
        self._build_langchain_retrievers(lc_docs)

        print(f"\nIndexing complete — {stats['chunked']} chunks, {self.vector_store.count()} in store.")
        return stats

    # ──────────────────────────────────────────────────────────────────
    # Retrieval — plain API (delegates to LCEL chains)
    # ──────────────────────────────────────────────────────────────────

    def query(
        self,
        query_text: str,
        top_k: int = 5,
        method: str = "hybrid",
    ) -> List[Dict[str, Any]]:
        return self.retrieval_chain(method=method, top_k=top_k).invoke(query_text)

    def get_context(self, query: str, top_k: int = 3, max_length: int = 2000) -> str:
        return self.context_chain(top_k=top_k, max_length=max_length).invoke(query)

    # ──────────────────────────────────────────────────────────────────
    # LCEL chains
    # ──────────────────────────────────────────────────────────────────

    def as_langchain_retriever(self, method: str = "hybrid") -> BaseRetriever:
        """Return the raw LangChain retriever for *method*."""
        self._ensure_retrievers()
        if method == "vector":
            return self._vector_retriever
        if method == "bm25":
            return self._bm25_retriever
        return self._hybrid_retriever

    def retrieval_chain(self, method: str = "hybrid", top_k: int = 5) -> Runnable:
        """LCEL chain: str → List[Dict].

        ::

            results = pipeline.retrieval_chain("hybrid", top_k=5).invoke("question")
        """
        retriever = self.as_langchain_retriever(method)
        return retriever | RunnableLambda(
            lambda docs: self._docs_to_results(docs, top_k), name="FormatResults"
        )

    def context_chain(
        self, method: str = "hybrid", top_k: int = 5, max_length: int = 2000
    ) -> Runnable:
        """LCEL chain: str → formatted context string.

        ::

            ctx = pipeline.context_chain(top_k=3).invoke("question")
        """
        retriever = self.as_langchain_retriever(method)
        return retriever | RunnableLambda(
            lambda docs: _format_docs(docs[:top_k], max_length), name="FormatContext"
        )

    def build_rag_chain(
        self,
        llm: Runnable,
        method: str = "hybrid",
        top_k: int = 5,
        prompt: Optional[ChatPromptTemplate] = None,
        max_context_length: int = 4000,
    ) -> Runnable:
        """Build a full end-to-end RAG chain: str → str.

        ::

            from langchain_openai import ChatOpenAI
            chain = pipeline.build_rag_chain(ChatOpenAI(model="gpt-4o"))
            answer = chain.invoke("What are the digital trade provisions?")
        """
        retriever = self.as_langchain_retriever(method)
        _prompt = prompt or _DEFAULT_RAG_PROMPT
        _fmt = RunnableLambda(
            lambda docs: _format_docs(docs[:top_k], max_context_length),
            name="FormatContext",
        )
        return (
            RunnableParallel(
                context=retriever | _fmt,
                question=RunnablePassthrough(),
            )
            | _prompt
            | llm
            | StrOutputParser()
        )

    # ──────────────────────────────────────────────────────────────────
    # Helpers
    # ──────────────────────────────────────────────────────────────────
    def _build_langchain_retrievers(self, lc_docs: List[Document]) -> None:
        """(Re-)build all three retrievers from *lc_docs*."""
        self._vector_retriever = self.vector_store.as_retriever(search_kwargs={"k": 8})

        self._bm25_retriever = BM25Retriever.from_documents(lc_docs)
        self._bm25_retriever.k = 8

        self._hybrid_retriever = EnsembleRetriever(
            retrievers=[self._vector_retriever, self._bm25_retriever],
            weights=[self.hybrid_alpha, 1 - self.hybrid_alpha],
        )

    def _ensure_retrievers(self) -> None:
        if self._hybrid_retriever:
            return
        raw_docs = self.vector_store.get_all_documents()
        if not raw_docs:
            raise ValueError("No documents indexed. Call index_documents() first.")
        lc_docs = [
            Document(
                page_content=item.get("content", ""),
                metadata={**item.get("metadata", {}), "chunk_id": item.get("id")},
            )
            for item in raw_docs
        ]
        self._build_langchain_retrievers(lc_docs)

    @staticmethod
    def _docs_to_results(docs: List[Document], top_k: int) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        for doc in docs[:top_k]:
            meta = dict(doc.metadata or {})
            score = meta.pop("relevance_score", None) or meta.pop("score", None)
            rerank_score = meta.get("rerank_score")
            final_score = rerank_score if rerank_score is not None else score
            results.append(
                {
                    "id": meta.get("chunk_id") or meta.get("id"),
                    "content": doc.page_content,
                    "metadata": meta,
                    "score": score,
                    "final_score": final_score,
                }
            )
        return results

    # ──────────────────────────────────────────────────────────────────
    # Hybrid alpha
    # ──────────────────────────────────────────────────────────────────

    def set_hybrid_alpha(self, alpha: float) -> None:
        if not 0.0 <= alpha <= 1.0:
            raise ValueError("alpha must be in [0, 1]")
        self.hybrid_alpha = alpha
        if self._vector_retriever and self._bm25_retriever:
            self._hybrid_retriever = EnsembleRetriever(
                retrievers=[self._vector_retriever, self._bm25_retriever],
                weights=[alpha, 1 - alpha],
            )

    # ──────────────────────────────────────────────────────────────────
    # Stats & persistence
    # ──────────────────────────────────────────────────────────────────

    def get_stats(self) -> Dict[str, Any]:
        return {
            "indexed_documents": len(self.indexed_docs),
            "vector_store": self.vector_store.get_stats(),
            "bm25_index": self.bm25_search.get_stats(),
            "embedding_model": self.embedding_model.get_model_info(),
        }

    def save_index(self, path: str = "data/rag_index.json") -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as f:
            json.dump(
                {
                    "indexed_docs": list(self.indexed_docs),
                    "hybrid_alpha": self.hybrid_alpha,
                    "stats": self.get_stats(),
                },
                f,
                indent=2,
            )
        print(f"Index metadata saved to {path}")

    def load_index(self, path: str = "data/rag_index.json") -> None:
        with open(path) as f:
            metadata = json.load(f)

        self.indexed_docs = set(metadata["indexed_docs"])
        self.hybrid_alpha = metadata.get("hybrid_alpha", 0.5)

        print("Rebuilding retrievers from vector store…")
        try:
            raw_docs = self.vector_store.get_all_documents()
            if raw_docs:
                lc_docs = [
                    Document(
                        page_content=item.get("content", ""),
                        metadata={**item.get("metadata", {}), "chunk_id": item.get("id")},
                    )
                    for item in raw_docs
                ]
                self._build_langchain_retrievers(lc_docs)
                print(f"  Rebuilt retrievers with {len(lc_docs)} docs")
            else:
                print("  WARNING: No documents found in vector store")
        except Exception as exc:
            print(f"  ERROR: {exc}")
