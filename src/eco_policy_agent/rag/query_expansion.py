"""
Query expansion for improved retrieval.

This module implements query expansion techniques to improve retrieval
by augmenting queries with related terms and synonyms.
"""

from typing import List, Set, Dict
import re


class QueryExpander:
    """
    Query expansion using multiple strategies.

    Strategies:
    1. Synonym expansion: Add synonyms of key terms
    2. Abbreviation expansion: Expand abbreviations to full terms
    3. Domain-specific terms: Add related policy terminology
    4. Query decomposition: Split complex queries

    Rationale:
    - Users may use different terminology than documents
    - Policy documents have specific jargon
    - Expanding queries increases recall
    - Helps with vocabulary mismatch
    """

    def __init__(self):
        """Initialize the query expander with domain-specific dictionaries."""
        # Policy and trade-related synonyms
        self.synonyms = {
            "data protection": [
                "data privacy",
                "privacy protection",
                "personal data",
                "data security",
                "information privacy",
            ],
            "digital trade": [
                "e-commerce",
                "electronic commerce",
                "online trade",
                "digital commerce",
                "cross-border data flows",
            ],
            "customs duties": [
                "tariffs",
                "import duties",
                "trade taxes",
                "customs fees",
            ],
            "intellectual property": [
                "ip rights",
                "copyright",
                "patents",
                "trademarks",
                "trade secrets",
            ],
            "dispute resolution": [
                "arbitration",
                "mediation",
                "settlement",
                "dispute settlement",
            ],
            "trade agreement": [
                "trade pact",
                "trade deal",
                "free trade agreement",
                "economic partnership",
            ],
        }

        # Abbreviations and their expansions
        self.abbreviations = {
            "gdp": "gross domestic product",
            "fta": "free trade agreement",
            "wto": "world trade organization",
            "gdpr": "general data protection regulation",
            "ip": "intellectual property",
            "sme": "small and medium enterprises",
            "ict": "information and communications technology",
        }

        # Domain-specific term relationships
        self.related_terms = {
            "data": ["information", "personal data", "digital information"],
            "trade": ["commerce", "exchange", "economic", "market"],
            "digital": ["electronic", "online", "virtual", "cyber"],
            "agreement": ["treaty", "pact", "contract", "accord"],
            "protection": ["security", "safeguard", "defense", "privacy"],
            "consumer": ["customer", "buyer", "user", "individual"],
        }

    def expand_query(
        self,
        query: str,
        method: str = "combined",
        max_expansions: int = 5,
    ) -> List[str]:
        """
        Expand a query using the specified method.

        Args:
            query: Original query string
            method: Expansion method ('synonym', 'abbreviation', 'combined', 'decomposition')
            max_expansions: Maximum number of expanded queries to return

        Returns:
            List of expanded queries (including original)
        """
        queries = [query]  # Always include original

        if method in ["synonym", "combined"]:
            synonym_expansions = self._expand_with_synonyms(query)
            queries.extend(synonym_expansions)

        if method in ["abbreviation", "combined"]:
            abbr_expansions = self._expand_abbreviations(query)
            queries.extend(abbr_expansions)

        if method == "decomposition":
            decomposed = self._decompose_query(query)
            queries.extend(decomposed)

        # Remove duplicates while preserving order
        seen = set()
        unique_queries = []
        for q in queries:
            if q.lower() not in seen:
                seen.add(q.lower())
                unique_queries.append(q)

        return unique_queries[:max_expansions]

    def _expand_with_synonyms(self, query: str) -> List[str]:
        """Expand query using synonym dictionary."""
        expanded = []
        query_lower = query.lower()

        # Find terms in query that have synonyms
        for term, synonyms in self.synonyms.items():
            if term in query_lower:
                # Create expanded queries with each synonym
                for synonym in synonyms[:2]:  # Limit to 2 synonyms per term
                    # Replace term with synonym
                    expanded_query = re.sub(
                        re.escape(term),
                        synonym,
                        query,
                        flags=re.IGNORECASE,
                    )
                    if expanded_query.lower() != query_lower:
                        expanded.append(expanded_query)

                # Also add synonym as additional term
                for synonym in synonyms[:2]:
                    augmented_query = f"{query} {synonym}"
                    if augmented_query.lower() != query_lower:
                        expanded.append(augmented_query)

        return expanded[:3]  # Limit expansions

    def _expand_abbreviations(self, query: str) -> List[str]:
        """Expand abbreviations in query."""
        expanded = []
        query_lower = query.lower()

        for abbr, full_term in self.abbreviations.items():
            if abbr in query_lower:
                # Replace abbreviation with full term
                expanded_query = re.sub(
                    r"\b" + re.escape(abbr) + r"\b",
                    full_term,
                    query,
                    flags=re.IGNORECASE,
                )
                if expanded_query.lower() != query_lower:
                    expanded.append(expanded_query)

        return expanded

    def _decompose_query(self, query: str) -> List[str]:
        """
        Decompose complex query into simpler sub-queries.

        Strategy:
        - Split on conjunctions (and, or)
        - Split into individual questions
        - Extract key phrases

        Args:
            query: Complex query

        Returns:
            List of sub-queries
        """
        sub_queries = []

        # Split on common conjunctions
        conjunctions = [" and ", " or ", " as well as ", " plus "]
        parts = [query]

        for conj in conjunctions:
            new_parts = []
            for part in parts:
                new_parts.extend(part.split(conj))
            parts = new_parts

        # Clean up parts
        for part in parts:
            cleaned = part.strip()
            if cleaned and len(cleaned) > 3 and cleaned != query.lower():
                # Capitalize first letter
                cleaned = cleaned[0].upper() + cleaned[1:]
                sub_queries.append(cleaned)

        return sub_queries[:3]  # Limit to 3 sub-queries

    def get_expansion_explanation(self, query: str, expanded_queries: List[str]) -> str:
        """
        Generate an explanation of how queries were expanded.

        Args:
            query: Original query
            expanded_queries: List of expanded queries

        Returns:
            Explanation string
        """
        explanation = f"Original query: '{query}'\n\n"
        explanation += f"Expanded into {len(expanded_queries)} queries:\n"

        for i, expanded in enumerate(expanded_queries, 1):
            if expanded.lower() == query.lower():
                explanation += f"{i}. {expanded} (original)\n"
            else:
                # Try to identify what changed
                changes = []
                for abbr, full in self.abbreviations.items():
                    if abbr in query.lower() and full.lower() in expanded.lower():
                        changes.append(f"expanded '{abbr}' to '{full}'")

                for term, synonyms in self.synonyms.items():
                    if term in query.lower():
                        for syn in synonyms:
                            if syn.lower() in expanded.lower() and syn.lower() not in query.lower():
                                changes.append(f"added synonym '{syn}' for '{term}'")

                if changes:
                    explanation += f"{i}. {expanded} ({', '.join(changes)})\n"
                else:
                    explanation += f"{i}. {expanded}\n"

        return explanation


class MultiQueryRetriever:
    """
    Multi-query retrieval strategy.

    Instead of a single query, retrieve with multiple expanded queries
    and aggregate results. This improves recall and handles vocabulary
    mismatch better.

    Strategy:
    1. Expand original query into multiple variants
    2. Retrieve results for each variant
    3. Aggregate and deduplicate results
    4. Re-rank based on frequency and scores
    """

    def __init__(self, query_expander: QueryExpander = None):
        """
        Initialize multi-query retriever.

        Args:
            query_expander: Query expander to use
        """
        self.query_expander = query_expander or QueryExpander()

    def retrieve(
        self,
        query: str,
        retrieval_func,  # Function that takes query and returns results
        num_queries: int = 3,
        top_k_per_query: int = 5,
    ) -> List[Dict]:
        """
        Retrieve documents using multiple query variants.

        Args:
            query: Original query
            retrieval_func: Function to retrieve documents (takes query, returns list of results)
            num_queries: Number of query variants to use
            top_k_per_query: Number of results per query variant

        Returns:
            Aggregated and re-ranked results
        """
        # Expand query
        expanded_queries = self.query_expander.expand_query(
            query,
            method="combined",
            max_expansions=num_queries,
        )

        # Retrieve results for each query
        all_results = []
        query_results = {}  # Track which queries returned which results

        for expanded_query in expanded_queries:
            try:
                results = retrieval_func(expanded_query, n_results=top_k_per_query)

                for result in results:
                    doc_id = result.get("id", result.get("chunk_id", ""))

                    # Track which queries found this document
                    if doc_id not in query_results:
                        query_results[doc_id] = {
                            "result": result,
                            "queries": [],
                            "scores": [],
                        }

                    query_results[doc_id]["queries"].append(expanded_query)
                    # Scores are already similarity (higher = better)
                    query_results[doc_id]["scores"].append(
                        result.get("combined_score", result.get("score", 0))
                    )

            except Exception as e:
                # Skip failed queries
                continue

        # Aggregate and re-rank
        aggregated = []

        for doc_id, data in query_results.items():
            result = data["result"]

            # Calculate aggregate score
            # Prefer documents found by multiple queries
            num_queries_found = len(data["queries"])
            avg_score = sum(data["scores"]) / len(data["scores"])

            # Boost documents found by multiple queries
            aggregate_score = avg_score * (1 + 0.1 * num_queries_found)

            result["num_queries_found"] = num_queries_found
            result["aggregate_score"] = aggregate_score
            result["matching_queries"] = data["queries"]

            aggregated.append(result)

        # Sort by aggregate score
        aggregated.sort(key=lambda x: x["aggregate_score"], reverse=True)

        return aggregated


def get_expansion_statistics(query: str, expanded_queries: List[str]) -> Dict:
    """
    Calculate statistics about query expansion.

    Args:
        query: Original query
        expanded_queries: List of expanded queries

    Returns:
        Statistics dictionary
    """
    original_words = set(query.lower().split())

    expanded_words = set()
    for eq in expanded_queries:
        expanded_words.update(eq.lower().split())

    new_words = expanded_words - original_words

    return {
        "original_length": len(query.split()),
        "num_expanded": len(expanded_queries) - 1,
        "total_new_words": len(new_words),
        "expansion_ratio": len(expanded_words) / len(original_words) if original_words else 0,
    }
