"""
Embedding models for document vectorization.

This module provides a wrapper around various embedding models,
primarily focusing on local Hugging Face models for privacy and cost efficiency.
"""

import hashlib
from pathlib import Path
from typing import List, Optional, Union

import numpy as np
from sentence_transformers import SentenceTransformer


class EmbeddingModel:
    """
    Wrapper for embedding models with caching and batch processing.

    Model Selection:
    - Default: 'all-MiniLM-L6-v2'
      * Fast, lightweight (80MB)
      * Good quality for general text
      * 384 dimensions (compact)
      * ~20M params, efficient inference

    - Alternative models for evaluation:
      * 'all-mpnet-base-v2': Higher quality, slower (420MB, 768 dims)
      * 'paraphrase-multilingual-MiniLM-L12-v2': Multilingual support
      * 'e5-base-v2': Good for retrieval tasks

    Rationale for default choice:
    - Speed important for processing large policy documents
    - Sufficient quality for legal/policy text retrieval
    - Low memory footprint allows running on consumer hardware
    - Good balance between precision and recall
    """

    def __init__(
        self,
        model_name: str = "all-MiniLM-L6-v2",
        device: str = "cpu",
        cache_dir: Optional[str] = None,
    ):
        """
        Initialize the embedding model.

        Args:
            model_name: Hugging Face model name or path
            device: Device to run inference on ('cpu' or 'cuda')
            cache_dir: Directory to cache downloaded models
        """
        self.model_name = model_name
        self.device = device

        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"Loading embedding model: {model_name}")

        self.model = SentenceTransformer(
            model_name,
            device=device,
            cache_folder=cache_dir
        )
        self.embedding_dim = self.model.get_sentence_embedding_dimension()
        logger.info(f"Model loaded. Embedding dimension: {self.embedding_dim}")

    def embed(self, texts: Union[str, List[str]]) -> np.ndarray:
        """
        Generate embeddings for input text(s).

        Args:
            texts: Single text string or list of strings

        Returns:
            Embedding vector or matrix of shape (n_texts, embedding_dim)
        """
        single_input = isinstance(texts, str)
        if single_input:
            texts = [texts]

        embeddings = self.model.encode(
            texts,
            convert_to_numpy=True,
            show_progress_bar=len(texts) > 100,
            normalize_embeddings=True  # L2 normalization for better similarity
        )

        if single_input:
            result: np.ndarray = embeddings[0]  # type: ignore[no-any-return]
            return result
        return embeddings

    def embed_batch(
        self,
        texts: List[str],
        batch_size: int = 32,
        show_progress: bool = True,
    ) -> np.ndarray:
        """
        Generate embeddings for a batch of texts efficiently.

        Args:
            texts: List of text strings
            batch_size: Batch size for inference
            show_progress: Whether to show progress bar

        Returns:
            Matrix of shape (len(texts), embedding_dim)
        """
        return self.model.encode(
            texts,
            batch_size=batch_size,
            convert_to_numpy=True,
            show_progress_bar=show_progress,
            normalize_embeddings=True
        )

    def get_similarity(
        self,
        query_embedding: np.ndarray,
        document_embeddings: np.ndarray,
    ) -> np.ndarray:
        """
        Calculate cosine similarity between query and documents.

        Args:
            query_embedding: Query vector of shape (embedding_dim,)
            document_embeddings: Document vectors of shape (n_docs, embedding_dim)

        Returns:
            Similarity scores of shape (n_docs,)
        """
        # Cosine similarity with normalized embeddings is just dot product
        result: np.ndarray = np.dot(document_embeddings, query_embedding)  # type: ignore[no-any-return]
        return result

    def get_embedding_dim(self) -> int:
        """Return the embedding dimension."""
        return self.embedding_dim

    def get_model_info(self) -> dict:
        """Return information about the model."""
        return {
            "model_name": self.model_name,
            "embedding_dim": self.embedding_dim,
            "device": self.device,
            "max_seq_length": self.model.max_seq_length,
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
        """
        Initialize the embedding cache.

        Args:
            cache_dir: Directory to store cached embeddings
        """
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def get_cache_key(self, text: str, model_name: str) -> str:
        """
        Generate a cache key for the text and model.

        Args:
            text: Input text
            model_name: Name of embedding model

        Returns:
            Cache key (hash)
        """
        content = f"{model_name}:{text}"
        return hashlib.md5(content.encode()).hexdigest()

    def get(self, text: str, model_name: str) -> np.ndarray | None:
        """
        Retrieve cached embedding if available.

        Args:
            text: Input text
            model_name: Name of embedding model

        Returns:
            Cached embedding or None
        """
        key = self.get_cache_key(text, model_name)
        cache_file = self.cache_dir / f"{key}.npy"

        if cache_file.exists():
            try:
                return np.load(cache_file)
            except Exception:
                # Cache corrupted, remove it
                cache_file.unlink(missing_ok=True)

        return None

    def set(self, text: str, model_name: str, embedding: np.ndarray) -> None:
        """
        Store embedding in cache.

        Args:
            text: Input text
            model_name: Name of embedding model
            embedding: Embedding vector
        """
        key = self.get_cache_key(text, model_name)
        cache_file = self.cache_dir / f"{key}.npy"
        np.save(cache_file, embedding)

    def clear(self) -> None:
        """Clear all cached embeddings."""
        for file in self.cache_dir.glob("*.npy"):
            file.unlink()


def evaluate_embedding_quality(
    model: EmbeddingModel,
    queries: List[str],
    relevant_docs: List[List[str]],
    corpus: List[str],
) -> dict:
    """
    Evaluate embedding model quality using retrieval metrics.

    Metrics:
    - Recall@k: Percentage of relevant docs found in top k
    - MRR (Mean Reciprocal Rank): Average of 1/rank of first relevant doc
    - Precision@k: Precision of top k results

    Args:
        model: Embedding model to evaluate
        queries: List of query strings
        relevant_docs: List of lists of relevant doc indices for each query
        corpus: List of all documents

    Returns:
        Dictionary of evaluation metrics
    """
    # Embed all documents
    corpus_embeddings = model.embed_batch(corpus)

    results: Dict[str, List[float]] = {
        "recall_at_1": [],
        "recall_at_5": [],
        "recall_at_10": [],
        "mrr": []
    }

    for query, relevant in zip(queries, relevant_docs, strict=False):
        # Embed query
        query_emb = model.embed(query)

        # Get similarities
        scores = model.get_similarity(query_emb, corpus_embeddings)

        # Sort by score
        ranked_indices = np.argsort(-scores)  # Descending

        # Calculate metrics
        relevant_set = set(relevant)

        # Recall@k
        for k in [1, 5, 10]:
            retrieved = set(ranked_indices[:k])
            recall = len(retrieved & relevant_set) / len(relevant_set) if relevant_set else 0
            results[f"recall_at_{k}"].append(recall)

        # MRR
        for rank, idx in enumerate(ranked_indices, start=1):
            if idx in relevant_set:
                results["mrr"].append(1.0 / rank)
                break
        else:
            results["mrr"].append(0.0)

    # Average results
    return {k: np.mean(v) for k, v in results.items()}
