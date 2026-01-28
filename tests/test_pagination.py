#!/usr/bin/env python3
"""
Tests for pagination utilities module.

Tests the pagination system supporting page-based, cursor-based, and offset-based pagination.
"""



from eco_policy_agent.api.pagination import (
    CursorMetadata,
    CursorResponse,
    PageMetadata,
    PaginatedResponse,
    PaginationParams,
    PaginationType,
    Paginator,
    create_pagination_links,
    paginate_list,
)


class TestPaginationType:
    """Test PaginationType enum."""

    def test_pagination_type_values(self):
        """Test that PaginationType has correct values."""
        assert PaginationType.PAGE == "page"
        assert PaginationType.OFFSET == "offset"
        assert PaginationType.CURSOR == "cursor"


class TestPaginationParams:
    """Test PaginationParams dataclass."""

    def test_initialization_defaults(self):
        """Test PaginationParams initialization with defaults."""
        params = PaginationParams()

        assert params.page == 1
        assert params.page_size == 10
        assert params.offset is None
        assert params.cursor is None
        assert params.pagination_type == PaginationType.PAGE

    def test_initialization_custom_values(self):
        """Test PaginationParams with custom values."""
        params = PaginationParams(
            page=3,
            page_size=25,
            offset=100,
            cursor="abc123",
            pagination_type=PaginationType.OFFSET,
        )

        assert params.page == 3
        assert params.page_size == 25
        assert params.offset == 100
        assert params.cursor == "abc123"
        assert params.pagination_type == PaginationType.OFFSET

    def test_post_init_validates_page_size_minimum(self):
        """Test that page_size < 1 is set to 10."""
        params = PaginationParams(page_size=0)
        assert params.page_size == 10

        params = PaginationParams(page_size=-5)
        assert params.page_size == 10

    def test_post_init_validates_page_size_maximum(self):
        """Test that page_size > MAX_PAGE_SIZE is capped."""
        params = PaginationParams(page_size=150)
        assert params.page_size == 100  # MAX_PAGE_SIZE

        params = PaginationParams(page_size=1000)
        assert params.page_size == 100

    def test_post_init_validates_page_minimum(self):
        """Test that page < 1 is set to 1."""
        params = PaginationParams(page=0)
        assert params.page == 1

        params = PaginationParams(page=-5)
        assert params.page == 1

    def test_post_init_validates_offset_minimum(self):
        """Test that offset < 0 is set to 0."""
        params = PaginationParams(offset=-1)
        assert params.offset == 0

        params = PaginationParams(offset=-100)
        assert params.offset == 0

    def test_post_init_validates_offset_maximum(self):
        """Test that offset > MAX_OFFSET is capped."""
        params = PaginationParams(offset=15000)
        assert params.offset == 10000  # MAX_OFFSET

    def test_skip_property_page_based(self):
        """Test skip property for page-based pagination."""
        params = PaginationParams(page=1, page_size=10, pagination_type=PaginationType.PAGE)
        assert params.skip == 0

        params = PaginationParams(page=3, page_size=10, pagination_type=PaginationType.PAGE)
        assert params.skip == 20  # (3-1) * 10

    def test_skip_property_offset_based(self):
        """Test skip property for offset-based pagination."""
        params = PaginationParams(offset=0, pagination_type=PaginationType.OFFSET)
        assert params.skip == 0

        params = PaginationParams(offset=50, pagination_type=PaginationType.OFFSET)
        assert params.skip == 50

        params = PaginationParams(offset=None, pagination_type=PaginationType.OFFSET)
        assert params.skip == 0

    def test_skip_property_cursor_based(self):
        """Test skip property for cursor-based pagination."""
        params = PaginationParams(pagination_type=PaginationType.CURSOR)
        assert params.skip == 0  # Cursor-based handled separately

    def test_limit_property(self):
        """Test limit property."""
        params = PaginationParams(page_size=10)
        assert params.limit == 10

        params = PaginationParams(page_size=50)
        assert params.limit == 50


class TestPageMetadata:
    """Test PageMetadata dataclass."""

    def test_initialization(self):
        """Test PageMetadata initialization."""
        metadata = PageMetadata(
            total_items=100,
            total_pages=10,
            current_page=2,
            page_size=10,
            has_next=True,
            has_previous=True,
            next_page=3,
            previous_page=1,
            first_page=1,
            last_page=10,
        )

        assert metadata.total_items == 100
        assert metadata.total_pages == 10
        assert metadata.current_page == 2
        assert metadata.page_size == 10
        assert metadata.has_next is True
        assert metadata.has_previous is True
        assert metadata.next_page == 3
        assert metadata.previous_page == 1
        assert metadata.first_page == 1
        assert metadata.last_page == 10

    def test_to_dict(self):
        """Test PageMetadata to_dict method."""
        metadata = PageMetadata(
            total_items=100,
            total_pages=10,
            current_page=2,
            page_size=10,
            has_next=True,
            has_previous=True,
            next_page=3,
            previous_page=1,
        )

        result = metadata.to_dict()

        assert result == {
            "total_items": 100,
            "total_pages": 10,
            "current_page": 2,
            "page_size": 10,
            "has_next": True,
            "has_previous": True,
            "next_page": 3,
            "previous_page": 1,
            "first_page": 1,
            "last_page": None,
        }


class TestCursorMetadata:
    """Test CursorMetadata dataclass."""

    def test_initialization_defaults(self):
        """Test CursorMetadata with defaults."""
        metadata = CursorMetadata()

        assert metadata.next_cursor is None
        assert metadata.previous_cursor is None
        assert metadata.has_next is False
        assert metadata.has_previous is False
        assert metadata.limit == 10

    def test_initialization_custom(self):
        """Test CursorMetadata with custom values."""
        metadata = CursorMetadata(
            next_cursor="next123",
            previous_cursor="prev123",
            has_next=True,
            has_previous=True,
            limit=25,
        )

        assert metadata.next_cursor == "next123"
        assert metadata.previous_cursor == "prev123"
        assert metadata.has_next is True
        assert metadata.has_previous is True
        assert metadata.limit == 25

    def test_to_dict(self):
        """Test CursorMetadata to_dict method."""
        metadata = CursorMetadata(
            next_cursor="next123",
            previous_cursor="prev123",
            has_next=True,
            has_previous=True,
            limit=25,
        )

        result = metadata.to_dict()

        assert result == {
            "next_cursor": "next123",
            "previous_cursor": "prev123",
            "has_next": True,
            "has_previous": True,
            "limit": 25,
        }


class TestPaginatedResponse:
    """Test PaginatedResponse dataclass."""

    def test_initialization(self):
        """Test PaginatedResponse initialization."""
        metadata = PageMetadata(
            total_items=100,
            total_pages=10,
            current_page=1,
            page_size=10,
            has_next=True,
            has_previous=False,
        )
        response = PaginatedResponse(
            items=[1, 2, 3],
            metadata=metadata,
            success=True,
        )

        assert response.items == [1, 2, 3]
        assert response.metadata == metadata
        assert response.success is True

    def test_to_dict(self):
        """Test PaginatedResponse to_dict method."""
        metadata = PageMetadata(
            total_items=100,
            total_pages=10,
            current_page=1,
            page_size=10,
            has_next=True,
            has_previous=False,
        )
        response = PaginatedResponse(
            items=[1, 2, 3],
            metadata=metadata,
        )

        result = response.to_dict()

        assert result == {
            "items": [1, 2, 3],
            "metadata": metadata.to_dict(),
            "success": True,
        }


class TestCursorResponse:
    """Test CursorResponse dataclass."""

    def test_initialization(self):
        """Test CursorResponse initialization."""
        metadata = CursorMetadata(
            next_cursor="next123",
            has_next=True,
        )
        response = CursorResponse(
            items=[1, 2, 3],
            metadata=metadata,
            success=True,
        )

        assert response.items == [1, 2, 3]
        assert response.metadata == metadata
        assert response.success is True

    def test_to_dict(self):
        """Test CursorResponse to_dict method."""
        metadata = CursorMetadata(
            next_cursor="next123",
            has_next=True,
        )
        response = CursorResponse(
            items=[1, 2, 3],
            metadata=metadata,
        )

        result = response.to_dict()

        assert result == {
            "items": [1, 2, 3],
            "metadata": metadata.to_dict(),
            "success": True,
        }


class TestPaginator:
    """Test Paginator class."""

    def test_initialization(self):
        """Test Paginator initialization."""
        items = list(range(100))
        params = PaginationParams(page=1, page_size=10)
        paginator = Paginator(items, params)

        assert paginator.items == items
        assert paginator.params == params
        assert paginator.total_items == 100

    def test_initialization_custom_total(self):
        """Test Paginator with custom total_items."""
        items = list(range(10))
        params = PaginationParams(page=1, page_size=10)
        paginator = Paginator(items, params, total_items=100)

        assert paginator.total_items == 100

    def test_paginate_page_based(self):
        """Test page-based pagination."""
        items = list(range(100))
        params = PaginationParams(page=1, page_size=10, pagination_type=PaginationType.PAGE)
        paginator = Paginator(items, params)

        result = paginator.paginate()

        assert isinstance(result, PaginatedResponse)
        assert len(result.items) == 10
        assert result.items == list(range(10))
        assert result.metadata.current_page == 1
        assert result.metadata.total_items == 100
        assert result.metadata.has_next is True
        assert result.metadata.has_previous is False

    def test_paginate_page_based_second_page(self):
        """Test page-based pagination for second page."""
        items = list(range(100))
        params = PaginationParams(page=2, page_size=10, pagination_type=PaginationType.PAGE)
        paginator = Paginator(items, params)

        result = paginator.paginate()

        # Type narrowing: PAGE pagination returns PaginatedResponse
        assert isinstance(result, PaginatedResponse)
        assert result.items == list(range(10, 20))
        assert result.metadata.current_page == 2
        assert result.metadata.has_previous is True
        assert result.metadata.has_next is True

    def test_paginate_page_based_last_page(self):
        """Test page-based pagination for last page."""
        items = list(range(95))
        params = PaginationParams(page=10, page_size=10, pagination_type=PaginationType.PAGE)
        paginator = Paginator(items, params)

        result = paginator.paginate()

        # Type narrowing: PAGE pagination returns PaginatedResponse
        assert isinstance(result, PaginatedResponse)
        assert len(result.items) == 5  # Only 5 items left
        assert result.items == list(range(90, 95))
        assert result.metadata.has_next is False
        assert result.metadata.has_previous is True

    def test_paginate_offset_based(self):
        """Test offset-based pagination."""
        items = list(range(100))
        params = PaginationParams(offset=20, page_size=10, pagination_type=PaginationType.OFFSET)
        paginator = Paginator(items, params)

        result = paginator.paginate()

        # Type narrowing: OFFSET pagination returns PaginatedResponse
        assert isinstance(result, PaginatedResponse)
        assert result.items == list(range(20, 30))
        assert result.metadata.current_page == 3  # 20 // 10 + 1
        assert result.metadata.has_next is True
        assert result.metadata.has_previous is True

    def test_paginate_offset_beginning(self):
        """Test offset-based pagination from beginning."""
        items = list(range(100))
        params = PaginationParams(offset=0, page_size=10, pagination_type=PaginationType.OFFSET)
        paginator = Paginator(items, params)

        result = paginator.paginate()

        # Type narrowing: OFFSET pagination returns PaginatedResponse
        assert isinstance(result, PaginatedResponse)
        assert result.items == list(range(10))
        assert result.metadata.current_page == 1
        assert result.metadata.has_previous is False

    def test_paginate_cursor_based_no_cursor(self):
        """Test cursor-based pagination without cursor."""
        items = list(range(100))
        params = PaginationParams(page_size=10, pagination_type=PaginationType.CURSOR)
        paginator = Paginator(items, params)

        result = paginator.paginate()

        assert isinstance(result, CursorResponse)
        assert len(result.items) == 10
        assert result.items == list(range(10))
        assert result.metadata.has_next is True
        assert result.metadata.has_previous is False
        assert result.metadata.next_cursor is not None
        assert result.metadata.previous_cursor is None

    def test_paginate_cursor_based_with_cursor(self):
        """Test cursor-based pagination with cursor."""
        items = list(range(100))

        # First page
        params1 = PaginationParams(page_size=10, pagination_type=PaginationType.CURSOR)
        paginator1 = Paginator(items, params1)
        result1 = paginator1.paginate()

        # Type narrowing: CURSOR pagination returns CursorResponse
        assert isinstance(result1, CursorResponse)

        # Second page using cursor
        next_cursor = result1.metadata.next_cursor
        params2 = PaginationParams(
            cursor=next_cursor,
            page_size=10,
            pagination_type=PaginationType.CURSOR,
        )
        paginator2 = Paginator(items, params2)
        result2 = paginator2.paginate()

        assert isinstance(result2, CursorResponse)
        assert result2.items == list(range(10, 20))
        assert result2.metadata.has_previous is True
        assert result2.metadata.previous_cursor is not None

    def test_paginate_cursor_based_invalid_cursor(self):
        """Test cursor-based pagination with invalid cursor."""
        items = list(range(100))
        params = PaginationParams(
            cursor="invalid_cursor",
            page_size=10,
            pagination_type=PaginationType.CURSOR,
        )
        paginator = Paginator(items, params)

        result = paginator.paginate()

        # Should default to first page on invalid cursor
        assert result.items == list(range(10))

    def test_paginate_cursor_based_last_page(self):
        """Test cursor-based pagination for last page."""
        items = list(range(95))

        # Create cursor for last page
        last_page_start = 90
        import base64
        cursor = base64.b64encode(str(last_page_start).encode()).decode()

        params = PaginationParams(
            cursor=cursor,
            page_size=10,
            pagination_type=PaginationType.CURSOR,
        )
        paginator = Paginator(items, params)

        result = paginator.paginate()

        assert len(result.items) == 5  # Only 5 items left
        assert result.items == list(range(90, 95))
        assert result.metadata.has_next is False
        assert result.metadata.has_previous is True


class TestPaginateList:
    """Test paginate_list utility function."""

    def test_paginate_list_first_page(self):
        """Test paginate_list for first page."""
        items = list(range(100))
        result = paginate_list(items, page=1, page_size=10)

        assert isinstance(result, PaginatedResponse)
        assert result.items == list(range(10))
        assert result.metadata.current_page == 1

    def test_paginate_list_middle_page(self):
        """Test paginate_list for middle page."""
        items = list(range(100))
        result = paginate_list(items, page=5, page_size=10)

        assert result.items == list(range(40, 50))
        assert result.metadata.current_page == 5

    def test_paginate_list_beyond_end(self):
        """Test paginate_list with page beyond available items."""
        items = list(range(25))
        result = paginate_list(items, page=10, page_size=10)

        # Should return empty list for out-of-range page
        assert result.items == []
        assert result.metadata.has_next is False

    def test_paginate_list_defaults(self):
        """Test paginate_list with default parameters."""
        items = list(range(100))
        result = paginate_list(items)

        assert len(result.items) == 10  # Default page_size
        assert result.items == list(range(10))


class TestCreatePaginationLinks:
    """Test create_pagination_links utility function."""

    def test_create_links_first_page(self):
        """Test pagination links for first page."""
        metadata = PageMetadata(
            total_items=100,
            total_pages=10,
            current_page=1,
            page_size=10,
            has_next=True,
            has_previous=False,
            next_page=2,
            previous_page=None,
            last_page=10,
        )

        links = create_pagination_links("/api/v1/documents", metadata)

        assert links["self"] == "/api/v1/documents?page=1&page_size=10"
        assert links["first"] == "/api/v1/documents?page=1&page_size=10"
        assert links["last"] == "/api/v1/documents?page=10&page_size=10"
        assert links["next"] == "/api/v1/documents?page=2&page_size=10"
        assert "prev" not in links  # No previous link on first page

    def test_create_links_middle_page(self):
        """Test pagination links for middle page."""
        metadata = PageMetadata(
            total_items=100,
            total_pages=10,
            current_page=5,
            page_size=10,
            has_next=True,
            has_previous=True,
            next_page=6,
            previous_page=4,
            last_page=10,
        )

        links = create_pagination_links("/api/v1/documents", metadata)

        assert links["self"] == "/api/v1/documents?page=5&page_size=10"
        assert links["first"] == "/api/v1/documents?page=1&page_size=10"
        assert links["last"] == "/api/v1/documents?page=10&page_size=10"
        assert links["next"] == "/api/v1/documents?page=6&page_size=10"
        assert links["prev"] == "/api/v1/documents?page=4&page_size=10"

    def test_create_links_last_page(self):
        """Test pagination links for last page."""
        metadata = PageMetadata(
            total_items=100,
            total_pages=10,
            current_page=10,
            page_size=10,
            has_next=False,
            has_previous=True,
            next_page=None,
            previous_page=9,
            last_page=10,
        )

        links = create_pagination_links("/api/v1/documents", metadata)

        assert links["self"] == "/api/v1/documents?page=10&page_size=10"
        assert links["first"] == "/api/v1/documents?page=1&page_size=10"
        assert links["last"] == "/api/v1/documents?page=10&page_size=10"
        assert "next" not in links  # No next link on last page
        assert links["prev"] == "/api/v1/documents?page=9&page_size=10"

    def test_create_links_custom_base_url(self):
        """Test pagination links with custom base URL."""
        metadata = PageMetadata(
            total_items=50,
            total_pages=5,
            current_page=2,
            page_size=10,
            has_next=True,
            has_previous=True,
            next_page=3,
            previous_page=1,
            last_page=5,
        )

        links = create_pagination_links("/api/v1/search", metadata)

        assert links["self"] == "/api/v1/search?page=2&page_size=10"
        assert links["first"] == "/api/v1/search?page=1&page_size=10"


class TestEdgeCases:
    """Test edge cases and error conditions."""

    def test_empty_items_list(self):
        """Test pagination with empty items list."""
        items: list[int] = []
        params = PaginationParams(page=1, page_size=10, pagination_type=PaginationType.PAGE)
        paginator = Paginator(items, params)

        result = paginator.paginate()

        # Type narrowing: PAGE pagination returns PaginatedResponse
        assert isinstance(result, PaginatedResponse)
        assert result.items == []
        assert result.metadata.total_items == 0
        assert result.metadata.total_pages == 1  # Minimum 1 page
        assert result.metadata.has_next is False

    def test_single_item(self):
        """Test pagination with single item."""
        items = [1]
        params = PaginationParams(page=1, page_size=10, pagination_type=PaginationType.PAGE)
        paginator = Paginator(items, params)

        result = paginator.paginate()

        # Type narrowing: PAGE pagination returns PaginatedResponse
        assert isinstance(result, PaginatedResponse)
        assert result.items == [1]
        assert result.metadata.total_items == 1
        assert result.metadata.total_pages == 1
        assert result.metadata.has_next is False

    def test_page_size_equals_total(self):
        """Test pagination when page_size equals total items."""
        items = list(range(10))
        params = PaginationParams(page=1, page_size=10, pagination_type=PaginationType.PAGE)
        paginator = Paginator(items, params)

        result = paginator.paginate()

        assert len(result.items) == 10
        assert result.metadata.has_next is False
        assert result.metadata.has_previous is False

    def test_offset_pagination_beyond_end(self):
        """Test offset pagination beyond available items."""
        items = list(range(50))
        params = PaginationParams(offset=1000, page_size=10, pagination_type=PaginationType.OFFSET)
        paginator = Paginator(items, params)

        result = paginator.paginate()

        assert result.items == []
        assert result.metadata.has_next is False

    def test_cursor_pagination_beyond_end(self):
        """Test cursor pagination beyond available items."""
        items = list(range(50))

        # Create cursor beyond end
        import base64
        cursor = base64.b64encode(str(1000).encode()).decode()

        params = PaginationParams(
            cursor=cursor,
            page_size=10,
            pagination_type=PaginationType.CURSOR,
        )
        paginator = Paginator(items, params)

        result = paginator.paginate()

        assert result.items == []
        assert result.metadata.has_next is False

    def test_large_page_size_validation(self):
        """Test that large page_size is capped at MAX_PAGE_SIZE."""
        params = PaginationParams(page_size=1000)

        assert params.page_size == 100  # MAX_PAGE_SIZE constant

    def test_large_offset_validation(self):
        """Test that large offset is capped at MAX_OFFSET."""
        params = PaginationParams(offset=100000)

        assert params.offset == 10000  # MAX_OFFSET constant
