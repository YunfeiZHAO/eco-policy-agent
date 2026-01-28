"""
Faceted search API endpoints.

Provides advanced filtering and aggregation of search results
by document metadata fields.
"""

import logging
from enum import Enum
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline

logger = logging.getLogger(__name__)

# Create router
router = APIRouter(prefix="/api/v1/search", tags=["search"])


# =============================================================================
# Facet Types and Models
# =============================================================================

class FacetType(str, Enum):
    """Types of facets available for filtering."""
    SOURCE = "source"           # Document source
    DOCUMENT_TYPE = "type"      # Document type
    DATE = "date"               # Publication date
    YEAR = "year"               # Publication year
    CATEGORY = "category"       # Document category
    TAGS = "tags"               # Document tags
    LANGUAGE = "language"       # Document language
    AUTHOR = "author"           # Document author


class FacetFilter(BaseModel):
    """Single facet filter."""
    facet: FacetType
    values: list[Any] = Field(..., min_length=1, max_length=50)

    class Config:
        schema_extra = {
            "example": {
                "facet": "source",
                "values": ["doc1.pdf", "doc2.pdf"]
            }
        }


class FacetedQueryRequest(BaseModel):
    """Faceted search request."""
    query: str = Field(..., min_length=1, max_length=2000)
    facets: list[FacetFilter] = Field(default_factory=list)
    top_k: int = Field(default=10, ge=1, le=100)
    search_method: str = Field(default="hybrid", pattern="^(semantic|bm25|hybrid)$")
    alpha: float | None = Field(default=None, ge=0.0, le=1.0)

    class Config:
        schema_extra = {
            "example": {
                "query": "trade provisions",
                "facets": [
                    {"facet": "source", "values": ["treaty_agreement.pdf"]},
                    {"facet": "year", "values": [2020, 2021, 2022]}
                ],
                "top_k": 10
            }
        }


class FacetCount(BaseModel):
    """Count of documents matching a facet value."""
    value: Any
    count: int
    display_name: str | None = None


class FacetResult(BaseModel):
    """Results for a single facet."""
    facet: FacetType
    counts: list[FacetCount]
    total_unique: int


class FacetedSearchResponse(BaseModel):
    """Faceted search response."""
    query: str
    results: list[dict[str, Any]]
    total_count: int
    facets_applied: list[FacetFilter]
    facet_results: list[FacetResult]
    duration_seconds: float


# =============================================================================
# Facet Aggregation
# =============================================================================

class FacetAggregator:
    """
    Aggregates facet counts from search results.

    Extracts and counts unique values for each facet type
    from document metadata.
    """

    def __init__(self):
        """Initialize facet aggregator."""
        self._facet_extractors = {
            FacetType.SOURCE: self._extract_source,
            FacetType.DOCUMENT_TYPE: self._extract_type,
            FacetType.DATE: self._extract_date,
            FacetType.YEAR: self._extract_year,
            FacetType.CATEGORY: self._extract_category,
            FacetType.TAGS: self._extract_tags,
            FacetType.LANGUAGE: self._extract_language,
            FacetType.AUTHOR: self._extract_author,
        }

    def aggregate_facets(
        self,
        results: list[dict[str, Any]],
        facet_types: list[FacetType],
    ) -> list[FacetResult]:
        """
        Aggregate facet counts from search results.

        Args:
            results: Search results with metadata
            facet_types: Types of facets to aggregate

        Returns:
            List of FacetResult
        """
        facet_results = []

        for facet_type in facet_types:
            # Extract values for this facet
            values = self._extract_facet_values(results, facet_type)

            # Count occurrences
            value_counts: dict[Any, int] = {}
            for value in values:
                if value is not None:
                    value_counts[value] = value_counts.get(value, 0) + 1

            # Sort by count (descending)
            sorted_counts = sorted(
                value_counts.items(),
                key=lambda x: x[1],
                reverse=True,
            )

            # Create facet result
            facet_result = FacetResult(
                facet=facet_type,
                counts=[
                    FacetCount(
                        value=value,
                        count=count,
                        display_name=str(value),
                    )
                    for value, count in sorted_counts[:20]  # Top 20
                ],
                total_unique=len(value_counts),
            )

            facet_results.append(facet_result)

        return facet_results

    def _extract_facet_values(
        self,
        results: list[dict[str, Any]],
        facet_type: FacetType,
    ) -> list[Any]:
        """Extract all values for a facet type from results."""
        extractor = self._facet_extractors.get(facet_type)
        if not extractor:
            return []

        values: list[Any] = []
        for result in results:
            metadata = result.get("metadata", {})
            value = extractor(metadata)
            if isinstance(value, list):
                values.extend(value)
            elif value is not None:
                values.append(value)

        return values

    def _extract_source(self, metadata: dict[str, Any]) -> str | None:
        """Extract document source."""
        return metadata.get("source")

    def _extract_type(self, metadata: dict[str, Any]) -> str | None:
        """Extract document type."""
        return metadata.get("type") or metadata.get("document_type")

    def _extract_date(self, metadata: dict[str, Any]) -> str | None:
        """Extract document date."""
        return metadata.get("date") or metadata.get("publication_date")

    def _extract_year(self, metadata: dict[str, Any]) -> int | None:
        """Extract document year."""
        date_str = metadata.get("date") or metadata.get("publication_date")
        if date_str:
            try:
                from datetime import datetime
                dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
                return dt.year
            except (ValueError, AttributeError):
                pass
        return metadata.get("year")

    def _extract_category(self, metadata: dict[str, Any]) -> str | None:
        """Extract document category."""
        return metadata.get("category") or metadata.get("section")

    def _extract_tags(self, metadata: dict[str, Any]) -> list[str] | None:
        """Extract document tags."""
        tags: Any = metadata.get("tags", [])
        if isinstance(tags, str):
            return [tags]
        if isinstance(tags, list):
            return tags
        return None

    def _extract_language(self, metadata: dict[str, Any]) -> str | None:
        """Extract document language."""
        return metadata.get("language")

    def _extract_author(self, metadata: dict[str, Any]) -> str | None:
        """Extract document author."""
        return metadata.get("author")


# =============================================================================
# Facet Filtering
# =============================================================================

class FacetResultFilter:
    """
    Filters search results based on facet values.

    Applies AND logic between different facet types,
    and OR logic within the same facet type.
    """

    def filter_results(
        self,
        results: list[dict[str, Any]],
        facet_filters: list[FacetFilter],
    ) -> list[dict[str, Any]]:
        """
        Filter search results by facet values.

        Args:
            results: Search results to filter
            facet_filters: List of facet filters

        Returns:
            Filtered search results
        """
        if not facet_filters:
            return results

        filtered = results

        for facet_filter in facet_filters:
            filtered = self._apply_facet_filter(filtered, facet_filter)

        return filtered

    def _apply_facet_filter(
        self,
        results: list[dict[str, Any]],
        facet_filter: FacetFilter,
    ) -> list[dict[str, Any]]:
        """
        Apply a single facet filter to results.

        Uses OR logic: result matches if ANY of the facet values match.
        """
        facet_type = facet_filter.facet
        allowed_values = set(facet_filter.values)

        filtered = []
        for result in results:
            metadata = result.get("metadata", {})

            # Extract facet value from metadata
            value = self._extract_facet_value(metadata, facet_type)

            # Check if value matches any allowed value
            if self._matches_filter(value, allowed_values):
                filtered.append(result)

        return filtered

    def _extract_facet_value(
        self,
        metadata: dict[str, Any],
        facet_type: FacetType,
    ) -> Any:
        """Extract facet value from metadata."""
        facet_key_map = {
            FacetType.SOURCE: "source",
            FacetType.DOCUMENT_TYPE: "type",
            FacetType.DATE: "date",
            FacetType.YEAR: "year",
            FacetType.CATEGORY: "category",
            FacetType.TAGS: "tags",
            FacetType.LANGUAGE: "language",
            FacetType.AUTHOR: "author",
        }

        # Try direct key lookup
        key = facet_key_map.get(facet_type)
        if key and key in metadata:
            return metadata[key]

        # Try alternative keys
        if facet_type == FacetType.DOCUMENT_TYPE:
            return metadata.get("document_type")
        elif facet_type == FacetType.DATE:
            return metadata.get("publication_date")
        elif facet_type == FacetType.CATEGORY:
            return metadata.get("section")

        return None

    def _matches_filter(self, value: Any, allowed_values: set[Any]) -> bool:
        """Check if value matches any allowed value."""
        if value is None:
            return False

        if isinstance(value, list):
            # For lists (e.g., tags), check if any item matches
            return any(v in allowed_values for v in value)
        else:
            # For single values, check direct match
            return value in allowed_values


# =============================================================================
# Endpoints
# =============================================================================

# Global pipeline (will be injected)
_pipeline: EnhancedRAGPipeline | None = None
_aggregator: FacetAggregator | None = None
_filter: FacetResultFilter | None = None


def set_pipeline(pipeline: EnhancedRAGPipeline) -> None:
    """Set the pipeline for faceted search."""
    global _pipeline, _aggregator, _filter
    _pipeline = pipeline
    _aggregator = FacetAggregator()
    _filter = FacetResultFilter()
    logger.info("Faceted search pipeline initialized")


@router.post("/faceted", response_model=FacetedSearchResponse)
async def faceted_search(request: FacetedQueryRequest):
    """
    Execute faceted search with metadata filters.

    Performs search and filters results by document metadata facets.
    Also returns facet counts for navigation.

    Args:
        request: Faceted search request

    Returns:
        FacetedSearchResponse with filtered results and facet counts

    Raises:
        HTTPException: If pipeline not initialized
    """
    import time

    if _pipeline is None:
        raise HTTPException(
            status_code=503,
            detail="Search pipeline not initialized"
        )

    start_time = time.time()

    # Execute base search
    all_results = _pipeline.query(
        request.query,
        top_k=100,  # Get more results for filtering
        method=request.search_method,
    )

    # Apply facet filters
    if request.facets and _filter:
        filtered_results = _filter.filter_results(all_results, request.facets)
    else:
        filtered_results = all_results

    # Limit to requested top_k
    results = filtered_results[:request.top_k]

    # Aggregate facet counts from filtered results
    facet_types = [f.facet for f in request.facets] if request.facets else list(FacetType)

    if _aggregator:
        facet_results = _aggregator.aggregate_facets(filtered_results, facet_types)
    else:
        facet_results = []

    duration = time.time() - start_time

    return FacetedSearchResponse(
        query=request.query,
        results=results,
        total_count=len(filtered_results),
        facets_applied=request.facets,
        facet_results=facet_results,
        duration_seconds=duration,
    )


@router.get("/facets", response_model=list[FacetType])
async def list_available_facets():
    """
    List available facet types for filtering.

    Returns:
        List of available FacetType values
    """
    return list(FacetType)


# =============================================================================
# Export Router
# =============================================================================

def get_faceted_search_router() -> APIRouter:
    """Get faceted search router."""
    return router
