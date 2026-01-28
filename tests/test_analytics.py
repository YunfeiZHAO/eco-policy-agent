"""
Tests for analytics module.

Tests analytics data models, storage, and reporting functionality.
"""

import time

from eco_policy_agent.analytics import (
    AnalyticsStore,
    DocumentEvent,
    QueryEvent,
    SystemMetric,
)


class TestQueryEvent:
    """Test QueryEvent dataclass."""

    def test_query_event_creation(self):
        """Test creating a query event."""
        event = QueryEvent(
            query_id="q123",
            query_text="test query",
            user_id="user1",
            timestamp=time.time(),
            duration_seconds=0.5,
            results_count=10,
            search_method="hybrid",
            success=True
        )
        assert event.query_id == "q123"
        assert event.query_text == "test query"
        assert event.user_id == "user1"
        assert event.duration_seconds == 0.5
        assert event.results_count == 10
        assert event.search_method == "hybrid"
        assert event.success is True
        assert event.error_message is None

    def test_query_event_with_error(self):
        """Test creating a query event with error."""
        event = QueryEvent(
            query_id="q124",
            query_text="failing query",
            user_id=None,
            timestamp=time.time(),
            duration_seconds=0.1,
            results_count=0,
            search_method="semantic",
            success=False,
            error_message="Collection not found"
        )
        assert event.success is False
        assert event.error_message == "Collection not found"
        assert event.user_id is None

    def test_query_event_with_optional_params(self):
        """Test query event with optional parameters."""
        event = QueryEvent(
            query_id="q125",
            query_text="test",
            user_id="user1",
            timestamp=time.time(),
            duration_seconds=0.3,
            results_count=5,
            search_method="hybrid",
            success=True,
            top_k=10,
            alpha=0.7
        )
        assert event.top_k == 10
        assert event.alpha == 0.7


class TestDocumentEvent:
    """Test DocumentEvent dataclass."""

    def test_document_event_creation(self):
        """Test creating a document event."""
        event = DocumentEvent(
            document_id="doc123",
            document_source="test.pdf",
            user_id="user1",
            timestamp=time.time(),
            event_type="view"
        )
        assert event.document_id == "doc123"
        assert event.document_source == "test.pdf"
        assert event.user_id == "user1"
        assert event.event_type == "view"
        assert event.metadata == {}

    def test_document_event_with_metadata(self):
        """Test document event with metadata."""
        event = DocumentEvent(
            document_id="doc124",
            document_source="report.pdf",
            user_id="user2",
            timestamp=time.time(),
            event_type="index",
            metadata={"page_count": 15, "chunks": 80}
        )
        assert event.event_type == "index"
        assert event.metadata["page_count"] == 15
        assert event.metadata["chunks"] == 80

    def test_document_event_types(self):
        """Test different document event types."""
        for event_type in ["view", "index", "update", "delete"]:
            event = DocumentEvent(
                document_id="doc123",
                document_source="test.pdf",
                user_id="user1",
                timestamp=time.time(),
                event_type=event_type
            )
            assert event.event_type == event_type


class TestSystemMetric:
    """Test SystemMetric dataclass."""

    def test_system_metric_creation(self):
        """Test creating a system metric."""
        metric = SystemMetric(
            metric_name="cpu_usage",
            metric_value=75.5,
            timestamp=time.time()
        )
        assert metric.metric_name == "cpu_usage"
        assert metric.metric_value == 75.5
        assert metric.tags == {}

    def test_system_metric_with_tags(self):
        """Test system metric with tags."""
        metric = SystemMetric(
            metric_name="memory_usage",
            metric_value=1024.0,
            timestamp=time.time(),
            tags={"host": "server1", "region": "us-east"}
        )
        assert metric.tags["host"] == "server1"
        assert metric.tags["region"] == "us-east"


class TestAnalyticsStore:
    """Test AnalyticsStore functionality."""

    def test_store_initialization(self):
        """Test analytics store initialization."""
        store = AnalyticsStore(max_events=1000)
        assert store.max_events == 1000
        assert len(store._queries) == 0
        assert len(store._documents) == 0
        assert len(store._metrics) == 0

    def test_record_query(self):
        """Test recording a query event."""
        store = AnalyticsStore()
        event = QueryEvent(
            query_id="q1",
            query_text="test",
            user_id="user1",
            timestamp=time.time(),
            duration_seconds=0.5,
            results_count=10,
            search_method="hybrid",
            success=True
        )
        store.record_query(event)
        assert len(store._queries) == 1
        assert store._queries[0].query_id == "q1"

    def test_record_multiple_queries(self):
        """Test recording multiple query events."""
        store = AnalyticsStore()
        for i in range(5):
            event = QueryEvent(
                query_id=f"q{i}",
                query_text=f"query {i}",
                user_id="user1",
                timestamp=time.time(),
                duration_seconds=0.1 * i,
                results_count=i * 2,
                search_method="hybrid",
                success=True
            )
            store.record_query(event)
        assert len(store._queries) == 5

    def test_record_document(self):
        """Test recording a document event."""
        store = AnalyticsStore()
        event = DocumentEvent(
            document_id="doc1",
            document_source="test.pdf",
            user_id="user1",
            timestamp=time.time(),
            event_type="view"
        )
        store.record_document(event)
        assert len(store._documents) == 1
        assert store._documents[0].document_id == "doc1"

    def test_record_metric(self):
        """Test recording a system metric."""
        store = AnalyticsStore()
        metric = SystemMetric(
            metric_name="cpu_usage",
            metric_value=75.5,
            timestamp=time.time()
        )
        store.record_metric(metric)
        assert len(store._metrics) == 1
        assert store._metrics[0].metric_name == "cpu_usage"

    def test_query_event_trimming(self):
        """Test that old query events are trimmed when max_events is exceeded."""
        store = AnalyticsStore(max_events=5)
        # Add 10 events
        for i in range(10):
            event = QueryEvent(
                query_id=f"q{i}",
                query_text=f"query {i}",
                user_id="user1",
                timestamp=time.time(),
                duration_seconds=0.1,
                results_count=5,
                search_method="hybrid",
                success=True
            )
            store.record_query(event)
        # Should only keep last 5
        assert len(store._queries) == 5
        # Should be the last 5 (q5 through q9)
        assert store._queries[0].query_id == "q5"
        assert store._queries[4].query_id == "q9"

    def test_query_and_document_storage(self):
        """Test storing both query and document events."""
        store = AnalyticsStore()
        query_event = QueryEvent(
            query_id="q1",
            query_text="test1",
            user_id="user1",
            timestamp=time.time(),
            duration_seconds=0.5,
            results_count=10,
            search_method="hybrid",
            success=True
        )
        doc_event = DocumentEvent(
            document_id="doc1",
            document_source="test.pdf",
            user_id="user1",
            timestamp=time.time(),
            event_type="view"
        )
        metric = SystemMetric(
            metric_name="cpu_usage",
            metric_value=75.5,
            timestamp=time.time()
        )

        store.record_query(query_event)
        store.record_document(doc_event)
        store.record_metric(metric)

        # Verify all are stored
        assert len(store._queries) == 1
        assert len(store._documents) == 1
        assert len(store._metrics) == 1


class TestAnalyticsReporting:
    """Test analytics reporting functions."""

    def test_query_and_document_data_storage(self):
        """Test storing query and document data."""
        store = AnalyticsStore()
        # Record some queries
        for i in range(3):
            event = QueryEvent(
                query_id=f"q{i}",
                query_text=f"query {i}",
                user_id="user1",
                timestamp=time.time(),
                duration_seconds=0.5,
                results_count=10,
                search_method="hybrid",
                success=True
            )
            store.record_query(event)

        # Record documents
        for i in range(2):
            event = DocumentEvent(
                document_id=f"doc{i}",
                document_source="test.pdf",
                user_id="user1",
                timestamp=time.time(),
                event_type="view"
            )
            store.record_document(event)

        assert len(store._queries) == 3
        assert len(store._documents) == 2

    def test_analytics_store_data_integrity(self):
        """Test that analytics store maintains data integrity."""
        store = AnalyticsStore()
        event = QueryEvent(
            query_id="q1",
            query_text="test query for data integrity",
            user_id="user1",
            timestamp=time.time(),
            duration_seconds=0.5,
            results_count=10,
            search_method="hybrid",
            success=True
        )
        store.record_query(event)

        # Verify data integrity
        assert len(store._queries) == 1
        assert store._queries[0].query_id == "q1"
        assert store._queries[0].query_text == "test query for data integrity"
        assert store._queries[0].success is True
