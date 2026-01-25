"""
Pagination utilities for API endpoints.

Supports:
- Page-based pagination
- Cursor-based pagination
- Offset-based pagination
- Response metadata
"""

import base64
import binascii
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, Generic, List, Optional, TypeVar

T = TypeVar("T")


class PaginationType(str, Enum):
    """Pagination types."""
    PAGE = "page"          # Traditional page-based
    OFFSET = "offset"      # Offset-based
    CURSOR = "cursor"      # Cursor-based (for infinite scroll)


@dataclass
class PaginationParams:
    """Pagination parameters."""
    page: int = 1
    page_size: int = 10
    offset: Optional[int] = None
    cursor: Optional[str] = None
    pagination_type: PaginationType = PaginationType.PAGE

    # Max limits for safety
    MAX_PAGE_SIZE = 100
    MAX_OFFSET = 10000

    def __post_init__(self):
        """Validate and normalize parameters."""
        # Validate page size
        if self.page_size < 1:
            self.page_size = 10
        elif self.page_size > self.MAX_PAGE_SIZE:
            self.page_size = self.MAX_PAGE_SIZE

        # Validate page number
        if self.page < 1:
            self.page = 1

        # Validate offset
        if self.offset is not None:
            if self.offset < 0:
                self.offset = 0
            elif self.offset > self.MAX_OFFSET:
                self.offset = self.MAX_OFFSET

    @property
    def skip(self) -> int:
        """Calculate skip value for database queries."""
        if self.pagination_type == PaginationType.PAGE:
            return (self.page - 1) * self.page_size
        elif self.pagination_type == PaginationType.OFFSET:
            return self.offset or 0
        else:  # CURSOR
            return 0  # Cursor-based handled separately

    @property
    def limit(self) -> int:
        """Get limit value for database queries."""
        return self.page_size


@dataclass
class PageMetadata:
    """Metadata for paginated response."""
    total_items: int
    total_pages: int
    current_page: int
    page_size: int
    has_next: bool
    has_previous: bool
    next_page: Optional[int] = None
    previous_page: Optional[int] = None
    first_page: int = 1
    last_page: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "total_items": self.total_items,
            "total_pages": self.total_pages,
            "current_page": self.current_page,
            "page_size": self.page_size,
            "has_next": self.has_next,
            "has_previous": self.has_previous,
            "next_page": self.next_page,
            "previous_page": self.previous_page,
            "first_page": self.first_page,
            "last_page": self.last_page,
        }


@dataclass
class CursorMetadata:
    """Metadata for cursor-based pagination."""
    next_cursor: Optional[str] = None
    previous_cursor: Optional[str] = None
    has_next: bool = False
    has_previous: bool = False
    limit: int = 10

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "next_cursor": self.next_cursor,
            "previous_cursor": self.previous_cursor,
            "has_next": self.has_next,
            "has_previous": self.has_previous,
            "limit": self.limit,
        }


@dataclass
class PaginatedResponse(Generic[T]):
    """Paginated API response."""
    items: List[T]
    metadata: PageMetadata
    success: bool = True

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "items": self.items,
            "metadata": self.metadata.to_dict(),
            "success": self.success,
        }


@dataclass
class CursorResponse(Generic[T]):
    """Cursor-based paginated response."""
    items: List[T]
    metadata: CursorMetadata
    success: bool = True

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "items": self.items,
            "metadata": self.metadata.to_dict(),
            "success": self.success,
        }


class Paginator(Generic[T]):
    """
    Generic paginator for list-type responses.

    Supports multiple pagination strategies.
    """

    def __init__(
        self,
        items: List[T],
        params: PaginationParams,
        total_items: Optional[int] = None,
    ):
        """
        Initialize paginator.

        Args:
            items: List of items to paginate
            params: Pagination parameters
            total_items: Total count (if different from len(items))
        """
        self.items = items
        self.params = params
        self.total_items = total_items if total_items is not None else len(items)

    def paginate(self) -> PaginatedResponse[T] | CursorResponse[T]:
        """
        Paginate items based on parameters.

        Returns:
            PaginatedResponse with items and metadata
        """
        if self.params.pagination_type == PaginationType.PAGE:
            return self._paginate_page()
        elif self.params.pagination_type == PaginationType.OFFSET:
            return self._paginate_offset()
        else:
            # CursorResponse is compatible with PaginatedResponse at runtime
            return self._paginate_cursor()  # type: ignore[return-value]

    def _paginate_page(self) -> PaginatedResponse[T]:
        """Page-based pagination."""
        total_pages = (self.total_items + self.params.page_size - 1) // self.params.page_size
        total_pages = max(total_pages, 1)

        start_idx = self.params.skip
        end_idx = start_idx + self.params.page_size

        paginated_items = self.items[start_idx:end_idx]

        metadata = PageMetadata(
            total_items=self.total_items,
            total_pages=total_pages,
            current_page=self.params.page,
            page_size=self.params.page_size,
            has_next=self.params.page < total_pages,
            has_previous=self.params.page > 1,
            next_page=self.params.page + 1 if self.params.page < total_pages else None,
            previous_page=self.params.page - 1 if self.params.page > 1 else None,
            first_page=1,
            last_page=total_pages,
        )

        return PaginatedResponse(
            items=paginated_items,
            metadata=metadata,
        )

    def _paginate_offset(self) -> PaginatedResponse[T]:
        """Offset-based pagination."""
        start_idx = self.params.skip
        end_idx = start_idx + self.params.page_size

        paginated_items = self.items[start_idx:end_idx]

        # Calculate page from offset
        current_page = (self.params.offset or 0) // self.params.page_size + 1
        total_pages = (self.total_items + self.params.page_size - 1) // self.params.page_size
        total_pages = max(total_pages, 1)

        metadata = PageMetadata(
            total_items=self.total_items,
            total_pages=total_pages,
            current_page=current_page,
            page_size=self.params.page_size,
            has_next=end_idx < self.total_items,
            has_previous=start_idx > 0,
            next_page=current_page + 1 if end_idx < self.total_items else None,
            previous_page=current_page - 1 if start_idx > 0 else None,
            first_page=1,
            last_page=total_pages,
        )

        return PaginatedResponse(
            items=paginated_items,
            metadata=metadata,
        )

    def _paginate_cursor(self) -> CursorResponse[T]:
        """Cursor-based pagination."""
        # Decode cursor if provided
        start_idx = 0
        if self.params.cursor:
            try:
                decoded = base64.b64decode(self.params.cursor.encode()).decode()
                start_idx = int(decoded)
            except (ValueError, binascii.Error):
                start_idx = 0

        end_idx = start_idx + self.params.page_size
        paginated_items = self.items[start_idx:end_idx]

        # Encode next cursor
        next_cursor = None
        if end_idx < len(self.items):
            next_cursor = base64.b64encode(str(end_idx).encode()).decode()

        # Encode previous cursor
        previous_cursor = None
        if start_idx > 0:
            prev_idx = max(0, start_idx - self.params.page_size)
            previous_cursor = base64.b64encode(str(prev_idx).encode()).decode()

        metadata = CursorMetadata(
            next_cursor=next_cursor,
            previous_cursor=previous_cursor,
            has_next=end_idx < len(self.items),
            has_previous=start_idx > 0,
            limit=self.params.page_size,
        )

        return CursorResponse(
            items=paginated_items,
            metadata=metadata,
        )


def paginate_list(
    items: List[T],
    page: int = 1,
    page_size: int = 10,
) -> PaginatedResponse[T]:
    """
    Simple pagination for a list.

    Args:
        items: List of items to paginate
        page: Page number (1-indexed)
        page_size: Number of items per page

    Returns:
        PaginatedResponse

    Example:
        >>> items = list(range(100))
        >>> result = paginate_list(items, page=2, page_size=10)
        >>> result.items
        [10, 11, 12, 13, 14, 15, 16, 17, 18, 19]
    """
    params = PaginationParams(
        page=page,
        page_size=page_size,
        pagination_type=PaginationType.PAGE,
    )

    paginator = Paginator(items, params)
    return paginator.paginate()


def create_pagination_links(
    base_url: str,
    metadata: PageMetadata,
) -> Dict[str, Optional[str]]:
    """
    Create pagination links (HATEOAS-style).

    Args:
        base_url: Base URL for the endpoint
        metadata: Page metadata

    Returns:
        Dictionary with pagination links

    Example:
        >>> links = create_pagination_links(
        ...     "/api/v1/documents",
        ...     metadata
        ... )
        >>> links
        {
            "self": "/api/v1/documents?page=2&page_size=10",
            "first": "/api/v1/documents?page=1&page_size=10",
            "last": "/api/v1/documents?page=10&page_size=10",
            "next": "/api/v1/documents?page=3&page_size=10",
            "prev": "/api/v1/documents?page=1&page_size=10",
        }
    """
    links: Dict[str, Optional[str]] = {
        "self": f"{base_url}?page={metadata.current_page}&page_size={metadata.page_size}",
        "first": f"{base_url}?page=1&page_size={metadata.page_size}",
    }

    if metadata.last_page:
        links["last"] = f"{base_url}?page={metadata.last_page}&page_size={metadata.page_size}"

    if metadata.next_page:
        links["next"] = f"{base_url}?page={metadata.next_page}&page_size={metadata.page_size}"

    if metadata.previous_page:
        links["prev"] = f"{base_url}?page={metadata.previous_page}&page_size={metadata.page_size}"

    return links
