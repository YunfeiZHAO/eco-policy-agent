"""
BM25 keyword search implementation.

This module implements BM25 (Best Matching 25) algorithm for keyword-based
search to complement vector similarity search in a hybrid approach.
"""

import string
from typing import Any, Dict, List

import numpy as np
from rank_bm25 import BM25Okapi

from eco_policy_agent.config import get_logger
from eco_policy_agent.exceptions import SearchError


class BM25Search:
    """
    BM25 keyword search for document retrieval.

    BM25 is a ranking function used by search engines to estimate
    the relevance of documents to a given search query.

    Algorithm parameters (with rationale):
    - k1: 1.5 (default)
      * Controls term frequency saturation
      * Higher = term frequency has more influence
      * 1.5 works well for most document collections

    - b: 0.75 (default)
      * Controls length normalization
      * Higher = longer documents penalized more
      * 0.75 balances document length effects

    Rationale for using BM25:
    - Complements vector search with exact keyword matching
    - Good for finding specific terms (names, numbers, citations)
    - Robust to vocabulary mismatches
    - Interpretable results
    """

    def __init__(self, k1: float = 1.5, b: float = 0.75):
        """
        Initialize BM25 search.

        Args:
            k1: Term frequency saturation parameter
            b: Length normalization parameter
        """
        self.k1 = k1
        self.b = b
        self.bm25 = None
        self.documents: List[Dict[str, Any]] = []
        self.tokenized_docs: List[List[str]] = []
        self.logger = get_logger(__name__)

    def index_documents(self, documents: List[Dict[str, Any]]) -> None:
        """
        Index documents for BM25 search.

        Args:
            documents: List of dicts with 'id' and 'content' keys
        """
        if not documents:
            self.logger.warning("No documents provided for indexing")
            return

        self.documents = documents

        # Tokenize documents
        self.tokenized_docs = [
            self._tokenize(doc["content"])
            for doc in documents
        ]

        # Create BM25 index
        self.bm25 = BM25Okapi(
            self.tokenized_docs,
            k1=self.k1,
            b=self.b,
            epsilon=0.25
        )

        self.logger.info(f"Indexed {len(documents)} documents for BM25 search")

    def _tokenize(self, text: str) -> List[str]:
        """
        Tokenize text for BM25 indexing.

        Strategy:
        - Lowercase for case-insensitive matching
        - Remove punctuation
        - Split on whitespace
        - Keep alphanumeric tokens

        Args:
            text: Input text

        Returns:
            List of tokens
        """
        # Convert to lowercase
        text = text.lower()

        # Remove punctuation
        text = text.translate(str.maketrans("", "", string.punctuation))

        # Split on whitespace and filter empty strings
        tokens = [t for t in text.split() if t]

        return tokens

    def search(
        self,
        query: str,
        top_k: int = 5,
    ) -> List[Dict[str, Any]]:
        """
        Search for documents using BM25.

        Args:
            query: Search query string
            top_k: Number of results to return

        Returns:
            List of results with scores

        Raises:
            SearchError: If no documents are indexed
        """
        if self.bm25 is None:
            raise SearchError(
                "No documents indexed",
                {"hint": "Call index_documents() first"}
            )

        # Tokenize query
        tokenized_query = self._tokenize(query)

        # Get scores
        scores = self.bm25.get_scores(tokenized_query)

        # Get top-k indices
        top_indices = np.argsort(scores)[-top_k:][::-1]

        # Format results
        results = []
        for idx in top_indices:
            if scores[idx] > 0:  # Only return relevant results
                results.append({
                    "id": self.documents[idx]["id"],
                    "content": self.documents[idx]["content"],
                    "metadata": self.documents[idx].get("metadata", {}),
                    "score": float(scores[idx]),
                })

        self.logger.debug(f"BM25 search for '{query}' returned {len(results)} results")
        return results

    def get_document_frequency(self, term: str) -> int:
        """
        Get the number of documents containing a term.

        Args:
            term: Search term

        Returns:
            Document frequency

        Raises:
            SearchError: If no documents are indexed
        """
        if self.bm25 is None:
            raise SearchError(
                "No documents indexed",
                {"hint": "Call index_documents() first"}
            )

        term = term.lower()
        count = 0
        for doc_tokens in self.tokenized_docs:
            if term in doc_tokens:
                count += 1
        return count

    def get_term_frequency(self, doc_id: str, term: str) -> int:
        """
        Get the frequency of a term in a specific document.

        Args:
            doc_id: Document ID
            term: Search term

        Returns:
            Term frequency

        Raises:
            SearchError: If no documents are indexed
        """
        if self.bm25 is None:
            raise SearchError(
                "No documents indexed",
                {"hint": "Call index_documents() first"}
            )

        term = term.lower()

        # Find document
        doc_idx = None
        for i, doc in enumerate(self.documents):
            if doc["id"] == doc_id:
                doc_idx = i
                break

        if doc_idx is None:
            return 0

        # Count term frequency
        return self.tokenized_docs[doc_idx].count(term)

    def get_stats(self) -> Dict[str, Any]:
        """
        Return statistics about the BM25 index.

        Returns:
            Dictionary with index statistics
        """
        if self.bm25 is None:
            return {"indexed": False}

        # Calculate corpus statistics
        doc_lengths = [len(tokens) for tokens in self.tokenized_docs]
        avg_doc_length = sum(doc_lengths) / len(doc_lengths) if doc_lengths else 0

        return {
            "indexed": True,
            "num_documents": len(self.documents),
            "avg_doc_length": avg_doc_length,
            "k1": self.k1,
            "b": self.b,
        }
