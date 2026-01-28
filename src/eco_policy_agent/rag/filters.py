"""
Advanced metadata filtering for document retrieval.

This module provides powerful filtering capabilities to narrow down
search results based on document metadata.
"""

import re
from collections.abc import Callable
from datetime import datetime
from typing import Any


class MetadataFilter:
    """
    Filter documents based on metadata criteria.

    Supported filter types:
    - Exact match: field == value
    - Contains: field contains substring
    - Range: numeric/date ranges
    - In: field in set of values
    - Regex: pattern matching
    - Logical: AND/OR/NOT combinations

    Rationale:
    - Policy documents often have structured metadata
    - Users want to filter by source, date, type, etc.
    - Reduces search space for faster queries
    - Improves result relevance
    """

    def __init__(self):
        """Initialize metadata filter."""
        self.filters = []

    def add_exact_match(self, field: str, value: Any) -> 'MetadataFilter':
        """
        Add exact match filter.

        Args:
            field: Metadata field name
            value: Required value

        Returns:
            Self for chaining
        """
        self.filters.append({
            "type": "exact",
            "field": field,
            "value": value,
        })
        return self

    def add_contains(self, field: str, substring: str) -> 'MetadataFilter':
        """
        Add substring filter.

        Args:
            field: Metadata field name
            substring: Required substring

        Returns:
            Self for chaining
        """
        self.filters.append({
            "type": "contains",
            "field": field,
            "value": substring,
        })
        return self

    def add_range(
        self,
        field: str,
        min_value: Any | None = None,
        max_value: Any | None = None,
    ) -> 'MetadataFilter':
        """
        Add range filter.

        Args:
            field: Metadata field name (numeric or date)
            min_value: Minimum value (inclusive)
            max_value: Maximum value (inclusive)

        Returns:
            Self for chaining
        """
        self.filters.append({
            "type": "range",
            "field": field,
            "min": min_value,
            "max": max_value,
        })
        return self

    def add_in(self, field: str, values: list[Any]) -> 'MetadataFilter':
        """
        Add 'in' filter (field in set of values).

        Args:
            field: Metadata field name
            values: List of acceptable values

        Returns:
            Self for chaining
        """
        self.filters.append({
            "type": "in",
            "field": field,
            "values": set(values),
        })
        return self

    def add_regex(self, field: str, pattern: str) -> 'MetadataFilter':
        """
        Add regex pattern filter.

        Args:
            field: Metadata field name
            pattern: Regular expression pattern

        Returns:
            Self for chaining
        """
        self.filters.append({
            "type": "regex",
            "field": field,
            "pattern": pattern,
        })
        return self

    def add_date_range(
        self,
        field: str,
        start_date: str | None = None,
        end_date: str | None = None,
        date_format: str = "%Y-%m-%d",
    ) -> 'MetadataFilter':
        """
        Add date range filter.

        Args:
            field: Metadata field name
            start_date: Start date string
            end_date: End date string
            date_format: Date format (default: YYYY-MM-DD)

        Returns:
            Self for chaining
        """
        start = datetime.strptime(start_date, date_format) if start_date else None
        end = datetime.strptime(end_date, date_format) if end_date else None

        self.filters.append({
            "type": "date_range",
            "field": field,
            "start": start,
            "end": end,
        })
        return self

    def add_custom(
        self,
        filter_func: Callable[[dict[str, Any]], bool],
        description: str = "custom",
    ) -> 'MetadataFilter':
        """
        Add custom filter function.

        Args:
            filter_func: Function that takes metadata dict and returns bool
            description: Description of the filter

        Returns:
            Self for chaining
        """
        self.filters.append({
            "type": "custom",
            "func": filter_func,
            "description": description,
        })
        return self

    def apply(self, results: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """
        Apply all filters to results.

        Args:
            results: List of search results with metadata

        Returns:
            Filtered results
        """
        filtered = []

        for result in results:
            metadata = result.get("metadata", {})

            # Check all filters
            passes_all = True
            for filter_def in self.filters:
                if not self._apply_filter(metadata, filter_def):
                    passes_all = False
                    break

            if passes_all:
                filtered.append(result)

        return filtered

    def _apply_filter(self, metadata: dict[str, Any], filter_def: dict[str, Any]) -> bool:
        """Apply a single filter to metadata."""
        filter_type = filter_def["type"]
        field = filter_def.get("field")

        if filter_type == "exact":
            if field is None:
                return False
            value = metadata.get(field)
            # Type ignore: comparing Any with specific value
            return value == filter_def["value"]  # type: ignore[no-any-return]

        elif filter_type == "contains":
            if field is None:
                return False
            value = str(metadata.get(field, ""))
            return filter_def["value"] in value

        elif filter_type == "range":
            if field is None:
                return False
            value = metadata.get(field)
            if value is None:
                return False

            min_val = filter_def.get("min")
            max_val = filter_def.get("max")

            if min_val is not None and value < min_val:
                return False
            return not (max_val is not None and value > max_val)

        elif filter_type == "in":
            if field is None:
                return False
            return metadata.get(field) in filter_def["values"]

        elif filter_type == "regex":
            if field is None:
                return False
            value = str(metadata.get(field, ""))
            pattern = re.compile(filter_def["pattern"])
            return bool(pattern.search(value))

        elif filter_type == "date_range":
            if field is None:
                return False
            value = metadata.get(field)
            if value is None:
                return False

            # Parse date if string
            if isinstance(value, str):
                try:
                    value = datetime.strptime(value, "%Y-%m-%d")
                except ValueError:
                    return False

            start = filter_def.get("start")
            end = filter_def.get("end")

            if start and value < start:
                return False
            return not (end and value > end)

        elif filter_type == "custom":
            func: Callable[[dict[str, Any]], bool] = filter_def["func"]
            return func(metadata)

        return False

    def to_chroma_where(self) -> dict[str, Any]:
        """
        Convert filters to ChromaDB where clause format.

        Returns:
            ChromaDB-compatible where clause
        """
        where = {}

        for filter_def in self.filters:
            field = filter_def["field"]

            if filter_def["type"] == "exact":
                where[field] = filter_def["value"]

            elif filter_def["type"] == "in":
                # ChromaDB doesn't support 'in', use $or
                if "$or" not in where:
                    where["$or"] = []
                for value in filter_def["values"]:
                    where["$or"].append({field: value})

        return where

    def clear(self) -> None:
        """Clear all filters."""
        self.filters = []

    def count(self) -> int:
        """Return number of active filters."""
        return len(self.filters)

    def get_description(self) -> str:
        """
        Get human-readable description of filters.

        Returns:
            Description string
        """
        if not self.filters:
            return "No filters"

        descriptions = []

        for filter_def in self.filters:
            if filter_def["type"] == "exact":
                desc = f"{filter_def['field']} == {filter_def['value']}"
            elif filter_def["type"] == "contains":
                desc = f"{filter_def['field']} contains '{filter_def['value']}'"
            elif filter_def["type"] == "range":
                min_val = filter_def.get("min")
                max_val = filter_def.get("max")
                if min_val is not None and max_val is not None:
                    desc = f"{filter_def['field']} in [{min_val}, {max_val}]"
                elif min_val is not None:
                    desc = f"{filter_def['field']} >= {min_val}"
                else:
                    desc = f"{filter_def['field']} <= {max_val}"
            elif filter_def["type"] == "in":
                values = list(filter_def["values"])[:3]
                desc = f"{filter_def['field']} in {values}..."
            elif filter_def["type"] == "date_range":
                start = filter_def.get("start")
                end = filter_def.get("end")
                if start and end:
                    desc = f"{filter_def['field']} between {start.date()} and {end.date()}"
                elif start:
                    desc = f"{filter_def['field']} >= {start.date()}"
                else:
                    desc = f"{filter_def['field']} <= {end.date()}"
            elif filter_def["type"] == "custom":
                desc = filter_def.get("description", "custom filter")
            else:
                desc = f"{filter_def['type']} filter on {filter_def['field']}"

            descriptions.append(desc)

        return "; ".join(descriptions)


class LogicalFilter(MetadataFilter):
    """
    Combine multiple filters with logical operations.

    Supports:
    - AND: All filters must pass
    - OR: At least one filter must pass
    - NOT: Filter must not pass
    """

    def __init__(self, operation: str = "AND"):
        """
        Initialize logical filter.

        Args:
            operation: Logical operation ("AND", "OR", "NOT")
        """
        super().__init__()
        self.operation = operation.upper()
        self.subfilters: list[MetadataFilter] = []

    def add_subfilter(self, subfilter: MetadataFilter) -> 'LogicalFilter':
        """
        Add a subfilter.

        Args:
            subfilter: Another MetadataFilter instance

        Returns:
            Self for chaining
        """
        self.subfilters.append(subfilter)
        return self

    def apply(self, results: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """
        Apply logical filter combination.

        Args:
            results: List of search results

        Returns:
            Filtered results
        """
        if self.operation == "AND":
            # All subfilters must pass
            filtered = results
            for subfilter in self.subfilters:
                filtered = subfilter.apply(filtered)
            return filtered

        elif self.operation == "OR":
            # At least one subfilter must pass
            result_ids: set[str] = set()

            for subfilter in self.subfilters:
                sub_results = subfilter.apply(results)
                for r in sub_results:
                    rid = r.get("id", r.get("chunk_id"))
                    if rid is not None:
                        result_ids.add(rid)

            # Return results that passed any filter
            return [
                r for r in results
                if r.get("id", r.get("chunk_id")) in result_ids
            ]

        elif self.operation == "NOT":
            # Must not pass any subfilter
            excluded: set[str] = set()

            for subfilter in self.subfilters:
                sub_results = subfilter.apply(results)
                for r in sub_results:
                    rid = r.get("id", r.get("chunk_id"))
                    if rid is not None:
                        excluded.add(rid)

            # Return results not in excluded
            return [
                r for r in results
                if r.get("id", r.get("chunk_id")) not in excluded
            ]

        else:
            raise ValueError(f"Unknown operation: {self.operation}")


# Convenience functions for common filters

def filter_by_source(results: list[dict], source: str) -> list[dict]:
    """Filter results by source document."""
    metadata_filter = MetadataFilter()
    metadata_filter.add_exact_match("source", source)
    return metadata_filter.apply(results)


def filter_by_section(results: list[dict], section_pattern: str) -> list[dict]:
    """Filter results by section title pattern."""
    metadata_filter = MetadataFilter()
    metadata_filter.add_regex("section_title", section_pattern)
    return metadata_filter.apply(results)


def filter_by_section_level(results: list[dict], min_level: int, max_level: int | None = None) -> list[dict]:
    """Filter results by section hierarchy level."""
    metadata_filter = MetadataFilter()
    metadata_filter.add_range("section_level", min_level, max_level)
    return metadata_filter.apply(results)


def filter_by_page(results: list[dict], page: int) -> list[dict]:
    """Filter results by page number."""
    metadata_filter = MetadataFilter()
    metadata_filter.add_exact_match("page_num", page)
    return metadata_filter.apply(results)


def filter_by_page_range(results: list[dict], start_page: int, end_page: int) -> list[dict]:
    """Filter results by page range."""
    metadata_filter = MetadataFilter()
    metadata_filter.add_range("page_num", start_page, end_page)
    return metadata_filter.apply(results)


def filter_by_word_count(results: list[dict], min_words: int, max_words: int | None = None) -> list[dict]:
    """Filter results by word count."""
    metadata_filter = MetadataFilter()
    metadata_filter.add_range("word_count", min_words, max_words)
    return metadata_filter.apply(results)


def filter_by_chunk_type(results: list[dict], chunk_type: str) -> list[dict]:
    """Filter results by chunk type (section, fixed_size, etc.)."""
    metadata_filter = MetadataFilter()
    metadata_filter.add_exact_match("chunk_type", chunk_type)
    return metadata_filter.apply(results)
