"""
Embedding models for document vectorization built on LangChain.

``EmbeddingModel`` is itself a LangChain ``Embeddings`` subclass, so it can be
passed directly to any component that accepts an ``Embeddings`` object
(Chroma, FAISS, retrievers, chains …) without any bridge property::

    model = EmbeddingModel()
    vectorstore = Chroma(embedding_function=model, ...)
"""

import hashlib
from pathlib import Path


import numpy as np
from langchain_core.embeddings import Embeddings


def _get_huggingface_embeddings():
    """Lazy import of HuggingFaceEmbeddings to avoid loading heavy deps at import time."""
    from langchain_huggingface import HuggingFaceEmbeddings
    return HuggingFaceEmbeddings


class EmbeddingModel(Embeddings):
    """LangChain-native embedding model backed by a HuggingFace sentence-transformer.

    Extends ``langchain_core.embeddings.Embeddings`` so instances can be
    passed directly wherever LangChain expects an ``Embeddings`` object.
    """

    def __init__(
        self,
        model_name: str = "all-MiniLM-L6-v2",
        device: str = "cpu",
        cache_dir: str | None = None,
    ) -> None:
        self.model_name = model_name
        self.device = device

        model_kwargs: dict = {"device": device}
        if cache_dir:
            model_kwargs["cache_folder"] = cache_dir

        # Embeddings are L2-normalised so cosine similarity == dot product
        HuggingFaceEmbeddings = _get_huggingface_embeddings()
        # Cached models must work even when Hugging Face is unreachable. Only
        # attempt a download if the required local files are actually missing.
        try:
            self._hf = HuggingFaceEmbeddings(
                model_name=model_name,
                model_kwargs={**model_kwargs, "local_files_only": True},
                encode_kwargs={"normalize_embeddings": True},
            )
        except OSError:
            self._hf = HuggingFaceEmbeddings(
                model_name=model_name,
                model_kwargs=model_kwargs,
                encode_kwargs={"normalize_embeddings": True},
            )
        self._st_client = getattr(self._hf, "client", None) or getattr(self._hf, "_client", None)
        get_dim = getattr(self._st_client, "get_embedding_dimension", None) or self._st_client.get_sentence_embedding_dimension
        self.embedding_dim: int = get_dim()

    # ── LangChain Embeddings interface ────────────────────────────────

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a list of documents (required by LangChain)."""
        return self._hf.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query string (required by LangChain)."""
        return self._hf.embed_query(text)

    # ── Convenience helpers ───────────────────────────────────────────

    def embed(self, texts: str | list[str]) -> np.ndarray:
        """Embed one string or a list of strings; return a numpy array."""
        single = isinstance(texts, str)
        if single:
            texts = [texts]
        vecs = self.embed_documents(texts)
        arr = np.array(vecs, dtype=np.float32)
        return arr[0] if single else arr

    def embed_batch(
        self,
        texts: list[str],
        batch_size: int = 32,
        show_progress: bool = True,
    ) -> np.ndarray:
        """Batch-embed texts in chunks of ``batch_size`` and return a 2-D numpy array.

        Args:
            texts: Texts to embed.
            batch_size: Number of texts per embedding call.
            show_progress: Show a tqdm progress bar (requires tqdm; silently
                skipped if not installed).
        """
        batches = [texts[i : i + batch_size] for i in range(0, len(texts), batch_size)]

        if show_progress:
            try:
                from tqdm import tqdm
                batches = tqdm(batches, desc="Embedding", unit="batch")
            except ImportError:
                pass

        results = [
            np.array(self.embed_documents(batch), dtype=np.float32)
            for batch in batches
        ]
        return np.vstack(results) if results else np.empty((0, self.embedding_dim), dtype=np.float32)

    def get_similarity(
        self,
        query_embedding: np.ndarray,
        document_embeddings: np.ndarray,
    ) -> np.ndarray:
        """Cosine similarity (valid because embeddings are L2-normalised)."""
        return np.dot(document_embeddings, query_embedding)

    def get_embedding_dim(self) -> int:
        return self.embedding_dim

    def get_model_info(self) -> dict:
        return {
            "model_name": self.model_name,
            "embedding_dim": self.embedding_dim,
            "device": self.device,
            "max_seq_length": getattr(self._st_client, "max_seq_length", None),
        }


class EmbeddingCache:
    """
    Simple disk-based cache for embeddings to avoid recomputation.

    Cache strategy:
    - Hash based on text content and model name
    - Store as numpy files for efficient loading
    - Automatic cache invalidation if model changes
    """

    def __init__(self, cache_dir: str = "data/embeddings_cache"):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def get_cache_key(self, text: str, model_name: str) -> str:
        content = f"{model_name}:{text}"
        return hashlib.md5(content.encode()).hexdigest()

    def get(self, text: str, model_name: str) -> np.ndarray | None:
        key = self.get_cache_key(text, model_name)
        cache_file = self.cache_dir / f"{key}.npy"

        if cache_file.exists():
            try:
                return np.load(cache_file)
            except Exception:
                cache_file.unlink(missing_ok=True)

        return None

    def set(self, text: str, model_name: str, embedding: np.ndarray) -> None:
        key = self.get_cache_key(text, model_name)
        cache_file = self.cache_dir / f"{key}.npy"
        np.save(cache_file, embedding)

    def clear(self) -> None:
        for file in self.cache_dir.glob("*.npy"):
            file.unlink()


def evaluate_embedding_quality(
    model: EmbeddingModel,
    queries: list[str],
    relevant_docs: list[list[str]],
    corpus: list[str],
) -> dict:
    """Evaluate embedding quality using simple retrieval metrics."""
    corpus_embeddings = model.embed_batch(corpus)

    results = {"recall_at_1": [], "recall_at_5": [], "recall_at_10": [], "mrr": []}

    for query, relevant in zip(queries, relevant_docs):
        query_emb = model.embed(query)
        scores = model.get_similarity(query_emb, corpus_embeddings)
        ranked_indices = np.argsort(-scores)

        relevant_set = set(relevant)

        for k in [1, 5, 10]:
            retrieved = set(ranked_indices[:k])
            recall = len(retrieved & relevant_set) / len(relevant_set) if relevant_set else 0
            results[f"recall_at_{k}"].append(recall)

        for rank, idx in enumerate(ranked_indices, start=1):
            if idx in relevant_set:
                results["mrr"].append(1.0 / rank)
                break
        else:
            results["mrr"].append(0.0)

    return {k: np.mean(v) for k, v in results.items()}
