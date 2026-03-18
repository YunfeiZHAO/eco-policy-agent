"""
Query expansion utilities for improved retrieval.

Each expander is a plain Python class **and** a LangChain Runnable via
``as_runnable()``, so it composes naturally into LCEL chains::

    chain = QueryExpander().as_runnable() | RunnableLambda(retrieve_many)
"""

from __future__ import annotations

import re
from typing import Dict, List

from langchain_core.runnables import RunnableLambda


class QueryExpander:
    """Expand a query into multiple variant queries."""

    _SYNONYMS: Dict[str, List[str]] = {
        "data protection": [
            "data privacy", "privacy protection", "personal data",
            "data security", "information privacy",
        ],
        "digital trade": [
            "e-commerce", "electronic commerce", "online trade",
            "digital commerce", "cross-border data flows",
        ],
        "customs duties": ["tariffs", "import duties", "trade taxes", "customs fees"],
        "intellectual property": [
            "ip rights", "copyright", "patents", "trademarks", "trade secrets",
        ],
        "dispute resolution": ["arbitration", "mediation", "settlement", "dispute settlement"],
        "trade agreement": [
            "trade pact", "trade deal", "free trade agreement", "economic partnership",
        ],
    }

    _ABBREVIATIONS: Dict[str, str] = {
        "gdp": "gross domestic product",
        "fta": "free trade agreement",
        "wto": "world trade organization",
        "gdpr": "general data protection regulation",
        "ip": "intellectual property",
        "sme": "small and medium enterprises",
        "ict": "information and communications technology",
    }

    def expand_query(
        self, query: str, method: str = "combined", max_expansions: int = 5
    ) -> List[str]:
        queries: List[str] = [query]

        if method in {"synonym", "combined"}:
            queries.extend(self._expand_synonyms(query))

        if method in {"abbreviation", "combined"}:
            queries.extend(self._expand_abbreviations(query))

        if method == "decomposition":
            queries.extend(self._decompose(query))

        seen: set = set()
        unique: List[str] = []
        for q in queries:
            if q.lower() not in seen:
                seen.add(q.lower())
                unique.append(q)

        return unique[:max_expansions]

    # ------------------------------------------------------------------
    # LangChain integration
    # ------------------------------------------------------------------

    def as_runnable(
        self, method: str = "combined", max_expansions: int = 5
    ) -> RunnableLambda:
        """Return a Runnable that maps str -> List[str] for use in LCEL chains."""
        return RunnableLambda(
            lambda q: self.expand_query(q, method=method, max_expansions=max_expansions),
            name="QueryExpander",
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _expand_synonyms(self, query: str) -> List[str]:
        expanded: List[str] = []
        query_lower = query.lower()
        for term, synonyms in self._SYNONYMS.items():
            if term in query_lower:
                for syn in synonyms[:2]:
                    replaced = re.sub(re.escape(term), syn, query, flags=re.IGNORECASE)
                    if replaced.lower() != query_lower:
                        expanded.append(replaced)
                    augmented = f"{query} {syn}"
                    if augmented.lower() != query_lower:
                        expanded.append(augmented)
        return expanded[:3]

    def _expand_abbreviations(self, query: str) -> List[str]:
        expanded: List[str] = []
        query_lower = query.lower()
        for abbr, full in self._ABBREVIATIONS.items():
            if abbr in query_lower:
                replaced = re.sub(
                    r"\b" + re.escape(abbr) + r"\b", full, query, flags=re.IGNORECASE
                )
                if replaced.lower() != query_lower:
                    expanded.append(replaced)
        return expanded

    def _decompose(self, query: str) -> List[str]:
        parts = [query]
        for conj in (" and ", " or ", " as well as ", " plus "):
            parts = [seg for p in parts for seg in p.split(conj)]
        sub: List[str] = []
        for part in parts:
            cleaned = part.strip()
            if cleaned and len(cleaned) > 3 and cleaned.lower() != query.lower():
                sub.append(cleaned[0].upper() + cleaned[1:])
        return sub[:3]

    def get_expansion_explanation(self, query: str, expanded: List[str]) -> str:
        lines = [f"Original query: '{query}'", f"Expanded into {len(expanded)} queries:"]
        for i, q in enumerate(expanded, 1):
            tag = "(original)" if q.lower() == query.lower() else ""
            lines.append(f"  {i}. {q} {tag}".rstrip())
        return "\n".join(lines)


class MultiQueryRetriever:
    """Expand query into N variants, retrieve for each, then deduplicate by doc id."""

    def __init__(self, query_expander: QueryExpander | None = None) -> None:
        self.query_expander = query_expander or QueryExpander()

    def retrieve(
        self,
        query: str,
        retrieval_func,
        num_queries: int = 3,
        top_k_per_query: int = 5,
    ) -> List[Dict]:
        expanded = self.query_expander.expand_query(
            query, method="combined", max_expansions=num_queries
        )

        seen: Dict[str, Dict] = {}
        for eq in expanded:
            try:
                results = retrieval_func(eq, n_results=top_k_per_query)
            except Exception:
                continue
            for result in results:
                doc_id = result.get("id", result.get("chunk_id", ""))
                if doc_id not in seen:
                    seen[doc_id] = {"result": result, "queries": [], "scores": []}
                seen[doc_id]["queries"].append(eq)
                seen[doc_id]["scores"].append(result.get("score", result.get("combined_score", 0)))

        aggregated: List[Dict] = []
        for doc_id, data in seen.items():
            result = data["result"]
            n = len(data["queries"])
            avg = sum(data["scores"]) / n
            result.update(
                num_queries_found=n,
                aggregate_score=avg * (1 + 0.1 * n),
                matching_queries=data["queries"],
            )
            aggregated.append(result)

        aggregated.sort(key=lambda x: x["aggregate_score"], reverse=True)
        return aggregated


def get_expansion_statistics(query: str, expanded_queries: List[str]) -> Dict:
    original_words = set(query.lower().split())
    all_words: set = set()
    for q in expanded_queries:
        all_words.update(q.lower().split())
    return {
        "original_length": len(query.split()),
        "num_expanded": len(expanded_queries) - 1,
        "total_new_words": len(all_words - original_words),
        "expansion_ratio": len(all_words) / len(original_words) if original_words else 0,
    }
