"""
RAG pipeline for document indexing and retrieval

# Retrieval only: str → list[dict]
results = pipeline.retrieval_chain(method="hybrid", top_k=5).invoke("question")

# Context string for custom prompts: str → str
ctx = pipeline.context_chain(top_k=3).invoke("question")

# Full RAG: str → str  (pass any LangChain LLM)
chain = pipeline.build_rag_chain(llm)
answer = chain.invoke("What are the digital trade provisions?")
"""

import json
from pathlib import Path
from typing import Any

import numpy as np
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

from schema_to_workforce.rag.bm25 import BM25Search
from schema_to_workforce.rag.chunker import ChunkingStrategy, DocumentChunker
from schema_to_workforce.rag.embeddings import EmbeddingModel
from schema_to_workforce.rag.vector_store import VectorStore
from schema_to_workforce.utils.pdf_parser import PDFParser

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


def _format_docs(docs: list[Document], max_length: int = 4000) -> str:
    """Render retrieved docs as a numbered context string for prompts."""
    parts: list[str] = []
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


class WeightedHybridRetriever(BaseRetriever):
    """Blend vector + BM25 using weighted reciprocal rank fusion.

    This avoids depending on langchain-classic's EnsembleRetriever while keeping
    the same str -> list[Document] retriever contract.
    """

    vector_retriever: BaseRetriever
    bm25_retriever: BaseRetriever
    vector_weight: float = 0.5
    bm25_weight: float = 0.5
    k: int = 8

    @staticmethod
    def _doc_key(doc: Document) -> str:
        meta = doc.metadata or {}
        chunk_id = meta.get("chunk_id") or meta.get("id")
        if chunk_id:
            return str(chunk_id)
        source = meta.get("source", "")
        section = meta.get("section_title", "")
        return f"{source}|{section}|{doc.page_content[:120]}"

    def _get_relevant_documents(self, query: str, *, run_manager=None) -> list[Document]:
        vector_docs = self.vector_retriever.invoke(query)[: self.k]
        bm25_docs = self.bm25_retriever.invoke(query)[: self.k]

        fused: dict[str, tuple[Document, float]] = {}

        for rank, doc in enumerate(vector_docs):
            key = self._doc_key(doc)
            score = self.vector_weight / (rank + 1)
            prev = fused.get(key)
            fused[key] = (doc, (prev[1] if prev else 0.0) + score)

        for rank, doc in enumerate(bm25_docs):
            key = self._doc_key(doc)
            score = self.bm25_weight / (rank + 1)
            prev = fused.get(key)
            fused[key] = (doc, (prev[1] if prev else 0.0) + score)

        ranked_docs = sorted(fused.values(), key=lambda item: item[1], reverse=True)[: self.k]
        results: list[Document] = []
        for doc, score in ranked_docs:
            meta = dict(doc.metadata or {})
            meta["relevance_score"] = float(score)
            results.append(Document(page_content=doc.page_content, metadata=meta))

        return results


class BM25SearchRetriever(BaseRetriever):
    """LangChain retriever wrapper over the local BM25Search implementation."""

    bm25_search: BM25Search
    k: int = 8

    def _get_relevant_documents(self, query: str, *, run_manager=None) -> list[Document]:
        results = self.bm25_search.search(query=query, top_k=self.k)
        docs: list[Document] = []
        for result in results:
            metadata = dict(result.get("metadata", {}))
            metadata["score"] = float(result.get("score", 0.0))
            docs.append(Document(page_content=result.get("content", ""), metadata=metadata))
        return docs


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
        self.min_retrieval_candidate_k = 30
        self.retrieval_candidate_k = self.min_retrieval_candidate_k
        self.indexed_docs: set = set()

        # LangChain retrievers — built lazily
        self._vector_retriever: BaseRetriever | None = None
        self._bm25_retriever: BaseRetriever | None = None
        self._hybrid_retriever: WeightedHybridRetriever | None = None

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
        pdf_paths: list[str | Path],
        force_reindex: bool = False,
    ) -> dict[str, Any]:
        stats: dict[str, Any] = {
            "total_docs": len(pdf_paths),
            "parsed": 0,
            "chunked": 0,
            "embedded": 0,
            "errors": [],
            "coverage_checks": [],
        }
        all_chunks = []
        pending_doc_ids = []

        for pdf_path in pdf_paths:
            pdf_path = Path(pdf_path)
            doc_id = str(pdf_path)
            if not force_reindex and doc_id in self.indexed_docs:
                print(f"Skipping already indexed: {pdf_path}")
                continue
            try:
                print(f"Parsing & chunking: {pdf_path}")
                # _doc_chain: Path → list[DocumentChunk]
                chunks = self._doc_chain.invoke(pdf_path)
                coverage = (self.chunker.coverage_reports.get(str(pdf_path.resolve()))
                    or self.chunker.coverage_reports.get(str(pdf_path)))
                if not coverage or not coverage.get("complete"):
                    raise ValueError("Parsed-text coverage was not verified; refusing to embed.")
                stats["coverage_checks"].append({"source": str(pdf_path.resolve()), **coverage})
                stats["parsed"] += 1
                stats["chunked"] += len(chunks)
                print(f"  Created {len(chunks)} chunks")
                all_chunks.extend(chunks)
                pending_doc_ids.append(doc_id)
            except Exception as exc:
                msg = f"Failed to process {pdf_path}: {exc}"
                print(f"  ERROR: {msg}")
                stats["errors"].append(msg)

        if stats["errors"]:
            print("Coverage/processing failed; this batch was not embedded.")
            return stats
        if not all_chunks:
            print("No chunks created — nothing to index")
            return stats

        print(f"\nEmbedding & storing {len(all_chunks)} chunks…")
        # _embed_store_chain: list[DocumentChunk] → None (side-effect: writes to Chroma)
        self._embed_store_chain.invoke(all_chunks)
        stats["embedded"] = len(all_chunks)
        self.indexed_docs.update(pending_doc_ids)

        print("Building LangChain retrievers…")
        self._rebuild_retrievers_from_store()
        self._clear_query_cache()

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
    ) -> list[dict[str, Any]]:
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
        """LCEL chain: str → list[dict].

        ::

            results = pipeline.retrieval_chain("hybrid", top_k=5).invoke("question")
        """
        retriever = self.as_langchain_retriever(method)
        self._configure_retriever_k(top_k)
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
        self._configure_retriever_k(top_k)
        return retriever | RunnableLambda(
            lambda docs: _format_docs(docs[:top_k], max_length), name="FormatContext"
        )

    def build_rag_chain(
        self,
        llm: Runnable,
        method: str = "hybrid",
        top_k: int = 5,
        prompt: ChatPromptTemplate | None = None,
        max_context_length: int = 4000,
    ) -> Runnable:
        """Build a full end-to-end RAG chain: str → str.

        ::

            from langchain_openai import ChatOpenAI
            chain = pipeline.build_rag_chain(ChatOpenAI(model="gpt-4o"))
            answer = chain.invoke("What are the digital trade provisions?")
        """
        retriever = self.as_langchain_retriever(method)
        self._configure_retriever_k(top_k)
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
    def _build_langchain_retrievers(self, lc_docs: list[Document]) -> None:
        """(Re-)build all three retrievers from *lc_docs*."""
        candidate_k = self.retrieval_candidate_k
        self._vector_retriever = self.vector_store.as_retriever(search_kwargs={"k": candidate_k})

        bm25_docs = [
            {
                "id": (doc.metadata or {}).get("chunk_id") or str(i),
                "content": doc.page_content,
                "metadata": dict(doc.metadata or {}),
            }
            for i, doc in enumerate(lc_docs)
        ]
        self.bm25_search.index_documents(bm25_docs)
        self._bm25_retriever = BM25SearchRetriever(bm25_search=self.bm25_search, k=candidate_k)

        self._hybrid_retriever = WeightedHybridRetriever(
            vector_retriever=self._vector_retriever,
            bm25_retriever=self._bm25_retriever,
            vector_weight=self.hybrid_alpha,
            bm25_weight=1 - self.hybrid_alpha,
            k=candidate_k,
        )

    def _rebuild_retrievers_from_store(self) -> None:
        """Rebuild in-memory retrievers from the current persisted Chroma contents."""
        raw_docs = self.vector_store.get_all_documents()
        lc_docs = [
            Document(
                page_content=item.get("content", ""),
                metadata={**item.get("metadata", {}), "chunk_id": item.get("id")},
            )
            for item in raw_docs
        ]
        self._build_langchain_retrievers(lc_docs)

    def _clear_query_cache(self) -> None:
        cache = getattr(self, "_cache", None)
        if cache is not None:
            cache.clear()

    def _candidate_k(self, top_k: int) -> int:
        return max(self.min_retrieval_candidate_k, top_k * 4)

    def _configure_retriever_k(self, top_k: int) -> None:
        """Keep the first-stage retrieval pool larger than the final top_k."""
        candidate_k = self._candidate_k(top_k)
        self.retrieval_candidate_k = candidate_k
        if self._vector_retriever is not None:
            search_kwargs = dict(getattr(self._vector_retriever, "search_kwargs", {}) or {})
            search_kwargs["k"] = candidate_k
            self._vector_retriever.search_kwargs = search_kwargs
        if self._bm25_retriever is not None:
            self._bm25_retriever.k = candidate_k
        if self._hybrid_retriever is not None:
            self._hybrid_retriever.k = candidate_k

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
    def _docs_to_results(docs: list[Document], top_k: int) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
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
            self._hybrid_retriever = WeightedHybridRetriever(
                vector_retriever=self._vector_retriever,
                bm25_retriever=self._bm25_retriever,
                vector_weight=alpha,
                bm25_weight=1 - alpha,
                k=self.retrieval_candidate_k,
            )

    # ──────────────────────────────────────────────────────────────────
    # Stats & persistence
    # ──────────────────────────────────────────────────────────────────

    def get_stats(self) -> dict[str, Any]:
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
