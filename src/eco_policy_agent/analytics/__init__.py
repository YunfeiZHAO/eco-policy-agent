"""
Usage analytics and reporting module.

Provides:
- Query analytics (popular queries, response times, success rates)
- Document analytics (views, access patterns)
- System performance metrics
- Report generation and export
"""

import json
import logging
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


# =============================================================================
# Analytics Data Models
# =============================================================================

@dataclass
class QueryEvent:
    """Record of a query execution."""
    query_id: str
    query_text: str
    user_id: Optional[str]
    timestamp: float
    duration_seconds: float
    results_count: int
    search_method: str
    success: bool
    error_message: Optional[str] = None
    top_k: int = 5
    alpha: Optional[float] = None


@dataclass
class DocumentEvent:
    """Record of a document access."""
    document_id: str
    document_source: str
    user_id: Optional[str]
    timestamp: float
    event_type: str  # "view", "index", "update", "delete"
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SystemMetric:
    """System performance metric."""
    metric_name: str
    metric_value: float
    timestamp: float
    tags: Dict[str, str] = field(default_factory=dict)


# =============================================================================
# Analytics Store
# =============================================================================

class AnalyticsStore:
    """
    In-memory analytics store.

    In production, replace with a database (PostgreSQL, TimescaleDB, etc.)
    for persistent storage and better querying.
    """

    def __init__(self, max_events: int = 100000):
        """
        Initialize analytics store.

        Args:
            max_events: Maximum number of events to keep in memory
        """
        self.max_events = max_events
        self._queries: List[QueryEvent] = []
        self._documents: List[DocumentEvent] = []
        self._metrics: List[SystemMetric] = []

        logger.info(f"Analytics store initialized (max_events: {max_events})")

    def record_query(self, event: QueryEvent) -> None:
        """Record a query event."""
        self._queries.append(event)

        # Trim if necessary
        if len(self._queries) > self.max_events:
            self._queries = self._queries[-self.max_events:]

    def record_document(self, event: DocumentEvent) -> None:
        """Record a document event."""
        self._documents.append(event)

        # Trim if necessary
        if len(self._documents) > self.max_events:
            self._documents = self._documents[-self.max_events:]

    def record_metric(self, metric: SystemMetric) -> None:
        """Record a system metric."""
        self._metrics.append(metric)

        # Trim if necessary (keep fewer metrics)
        if len(self._metrics) > self.max_events:
            self._metrics = self._metrics[-self.max_events:]

    def get_queries(
        self,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        limit: Optional[int] = None,
    ) -> List[QueryEvent]:
        """Get query events within time range."""
        queries = self._queries

        # Filter by time
        if start_time is not None:
            queries = [q for q in queries if q.timestamp >= start_time]

        if end_time is not None:
            queries = [q for q in queries if q.timestamp <= end_time]

        # Limit
        if limit is not None:
            queries = queries[-limit:]

        return queries

    def get_documents(
        self,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        limit: Optional[int] = None,
    ) -> List[DocumentEvent]:
        """Get document events within time range."""
        documents = self._documents

        # Filter by time
        if start_time is not None:
            documents = [d for d in documents if d.timestamp >= start_time]

        if end_time is not None:
            documents = [d for d in documents if d.timestamp <= end_time]

        # Limit
        if limit is not None:
            documents = documents[-limit:]

        return documents

    def get_stats(self) -> Dict[str, int]:
        """Get statistics about stored events."""
        return {
            "total_queries": len(self._queries),
            "total_document_events": len(self._documents),
            "total_metrics": len(self._metrics),
        }


# =============================================================================
# Query Analytics
# =============================================================================

class QueryAnalytics:
    """
    Analyze query patterns and performance.

    Provides insights into:
    - Popular queries
    - Query performance over time
    - Error rates and patterns
    - Search method usage
    """

    def __init__(self, store: AnalyticsStore):
        """
        Initialize query analytics.

        Args:
            store: Analytics store with query events
        """
        self.store = store

    def get_popular_queries(
        self,
        limit: int = 10,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
    ) -> List[Dict[str, Any]]:
        """
        Get most frequently run queries.

        Args:
            limit: Maximum number of queries to return
            start_time: Start of time range
            end_time: End of time range

        Returns:
            List of query summaries with counts
        """
        queries = self.store.get_queries(start_time, end_time)

        # Count queries by text
        query_counts = Counter(q.query_text for q in queries)

        # Get top queries
        popular = []
        for query_text, count in query_counts.most_common(limit):
            # Get stats for this query
            matching = [q for q in queries if q.query_text == query_text]

            avg_duration = sum(q.duration_seconds for q in matching) / len(matching)
            avg_results = sum(q.results_count for q in matching) / len(matching)
            success_rate = sum(1 for q in matching if q.success) / len(matching)

            popular.append({
                "query": query_text,
                "count": count,
                "avg_duration_seconds": round(avg_duration, 3),
                "avg_results_count": round(avg_results, 1),
                "success_rate": round(success_rate, 3),
            })

        return popular

    def get_query_performance(
        self,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Get query performance statistics.

        Returns:
            Performance metrics (latency, throughput, success rate)
        """
        queries = self.store.get_queries(start_time, end_time)

        if not queries:
            return {
                "total_queries": 0,
                "avg_duration_seconds": 0,
                "p50_duration_seconds": 0,
                "p95_duration_seconds": 0,
                "p99_duration_seconds": 0,
                "success_rate": 0,
                "queries_per_second": 0,
            }

        # Calculate durations
        durations = [q.duration_seconds for q in queries]
        durations.sort()

        n = len(durations)
        p50 = durations[n // 2]
        p95 = durations[int(n * 0.95)] if n >= 20 else durations[-1]
        p99 = durations[int(n * 0.99)] if n >= 100 else durations[-1]

        # Success rate
        successful = sum(1 for q in queries if q.success)
        success_rate = successful / n

        # Throughput
        time_range = max(q.timestamp for q in queries) - min(q.timestamp for q in queries)
        queries_per_second = n / time_range if time_range > 0 else 0

        return {
            "total_queries": n,
            "avg_duration_seconds": round(sum(durations) / n, 3),
            "p50_duration_seconds": round(p50, 3),
            "p95_duration_seconds": round(p95, 3),
            "p99_duration_seconds": round(p99, 3),
            "success_rate": round(success_rate, 3),
            "queries_per_second": round(queries_per_second, 2),
        }

    def get_search_method_usage(
        self,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
    ) -> Dict[str, Dict[str, Any]]:
        """
        Get usage statistics by search method.

        Returns:
            Stats for each search method (semantic, bm25, hybrid)
        """
        queries = self.store.get_queries(start_time, end_time)

        method_stats = defaultdict(lambda: {
            "count": 0,
            "total_duration": 0,
            "successful": 0,
        })

        for q in queries:
            stats = method_stats[q.search_method]
            stats["count"] += 1
            stats["total_duration"] += q.duration_seconds
            if q.success:
                stats["successful"] += 1

        # Calculate averages
        result = {}
        for method, stats in method_stats.items():
            count = stats["count"]
            result[method] = {
                "count": count,
                "avg_duration_seconds": round(stats["total_duration"] / count, 3),
                "success_rate": round(stats["successful"] / count, 3),
            }

        return result

    def get_error_patterns(
        self,
        limit: int = 10,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
    ) -> List[Dict[str, Any]]:
        """
        Get common error patterns.

        Args:
            limit: Maximum number of error patterns
            start_time: Start of time range
            end_time: End of time range

        Returns:
            List of error patterns with counts
        """
        queries = self.store.get_queries(start_time, end_time)

        # Get failed queries
        failed = [q for q in queries if not q.success]

        # Count by error message
        error_counts = Counter(q.error_message for q in failed if q.error_message)

        # Get top errors
        patterns = []
        for error_msg, count in error_counts.most_common(limit):
            # Get example queries with this error
            examples = [q.query_text for q in failed if q.error_message == error_msg][:3]

            patterns.append({
                "error_message": error_msg,
                "count": count,
                "example_queries": examples,
            })

        return patterns


# =============================================================================
# Document Analytics
# =============================================================================

class DocumentAnalytics:
    """
    Analyze document access patterns.

    Provides insights into:
    - Most accessed documents
    - Document indexing trends
    - User interaction patterns
    """

    def __init__(self, store: AnalyticsStore):
        """
        Initialize document analytics.

        Args:
            store: Analytics store with document events
        """
        self.store = store

    def get_popular_documents(
        self,
        limit: int = 10,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
    ) -> List[Dict[str, Any]]:
        """
        Get most accessed documents.

        Returns:
            List of document summaries with access counts
        """
        documents = self.store.get_documents(start_time, end_time)

        # Count by document
        doc_counts = Counter(d.document_id for d in documents)

        # Get top documents
        popular = []
        for doc_id, count in doc_counts.most_common(limit):
            # Get events for this document
            matching = [d for d in documents if d.document_id == doc_id]

            # Get unique users
            unique_users = set(d.user_id for d in documents if d.user_id)

            # Get event types
            event_types = Counter(d.event_type for d in matching)

            popular.append({
                "document_id": doc_id,
                "access_count": count,
                "unique_users": len(unique_users),
                "event_types": dict(event_types),
            })

        return popular

    def get_indexing_trends(
        self,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Get document indexing trends.

        Returns:
            Indexing statistics and trends
        """
        documents = self.store.get_documents(start_time, end_time)

        # Filter for indexing events
        index_events = [d for d in documents if d.event_type == "index"]

        if not index_events:
            return {
                "total_indexed": 0,
                "indexing_rate_per_hour": 0,
                "by_source": {},
            }

        # Count by source
        source_counts = Counter(d.document_source for d in index_events)

        # Calculate rate
        time_range = max(d.timestamp for d in index_events) - min(d.timestamp for d in index_events)
        rate = len(index_events) / (time_range / 3600) if time_range > 0 else 0

        return {
            "total_indexed": len(index_events),
            "indexing_rate_per_hour": round(rate, 2),
            "by_source": dict(source_counts),
        }


# =============================================================================
# Report Generator
# =============================================================================

class ReportGenerator:
    """
    Generate analytics reports.

    Supports:
    - Query performance reports
    - Usage summaries
    - Custom time range reports
    - Export to various formats
    """

    def __init__(
        self,
        query_analytics: QueryAnalytics,
        document_analytics: DocumentAnalytics,
        store: AnalyticsStore,
    ):
        """
        Initialize report generator.

        Args:
            query_analytics: Query analytics instance
            document_analytics: Document analytics instance
            store: Analytics store
        """
        self.query_analytics = query_analytics
        self.document_analytics = document_analytics
        self.store = store

    def generate_summary_report(
        self,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Generate comprehensive analytics summary.

        Returns:
            Summary report with all key metrics
        """
        return {
            "report_generated_at": datetime.now().isoformat(),
            "time_range": {
                "start": datetime.fromtimestamp(start_time).isoformat() if start_time else None,
                "end": datetime.fromtimestamp(end_time).isoformat() if end_time else None,
            },
            "query_performance": self.query_analytics.get_query_performance(start_time, end_time),
            "popular_queries": self.query_analytics.get_popular_queries(
                limit=10, start_time=start_time, end_time=end_time
            ),
            "search_method_usage": self.query_analytics.get_search_method_usage(start_time, end_time),
            "error_patterns": self.query_analytics.get_error_patterns(
                limit=5, start_time=start_time, end_time=end_time
            ),
            "popular_documents": self.document_analytics.get_popular_documents(
                limit=10, start_time=start_time, end_time=end_time
            ),
            "indexing_trends": self.document_analytics.get_indexing_trends(start_time, end_time),
            "store_stats": self.store.get_stats(),
        }

    def export_to_json(
        self,
        report: Dict[str, Any],
        filepath: Optional[str] = None,
    ) -> str:
        """
        Export report to JSON.

        Args:
            report: Report data
            filepath: Optional file path to save to

        Returns:
            JSON string
        """
        json_str = json.dumps(report, indent=2, default=str)

        if filepath:
            Path(filepath).write_text(json_str)
            logger.info(f"Report exported to {filepath}")

        return json_str

    def export_to_csv(
        self,
        report: Dict[str, Any],
        filepath: str,
        section: str = "popular_queries",
    ) -> None:
        """
        Export report section to CSV.

        Args:
            report: Report data
            filepath: File path to save to
            section: Section to export
        """
        import csv

        data = report.get(section, [])
        if not data:
            logger.warning(f"No data for section: {section}")
            return

        # Write CSV
        with open(filepath, 'w', newline='') as f:
            if data:
                writer = csv.DictWriter(f, fieldnames=data[0].keys())
                writer.writeheader()
                writer.writerows(data)

        logger.info(f"Report section '{section}' exported to {filepath}")


# =============================================================================
# Global Instances
# =============================================================================

_global_store: Optional[AnalyticsStore] = None
_global_query_analytics: Optional[QueryAnalytics] = None
_global_document_analytics: Optional[DocumentAnalytics] = None
_global_report_generator: Optional[ReportGenerator] = None


def get_analytics_store() -> AnalyticsStore:
    """Get or create global analytics store."""
    global _global_store
    if _global_store is None:
        _global_store = AnalyticsStore()
    return _global_store


def get_query_analytics() -> QueryAnalytics:
    """Get or create global query analytics."""
    global _global_query_analytics
    if _global_query_analytics is None:
        _global_query_analytics = QueryAnalytics(get_analytics_store())
    return _global_query_analytics


def get_document_analytics() -> DocumentAnalytics:
    """Get or create global document analytics."""
    global _global_document_analytics
    if _global_document_analytics is None:
        _global_document_analytics = DocumentAnalytics(get_analytics_store())
    return _global_document_analytics


def get_report_generator() -> ReportGenerator:
    """Get or create global report generator."""
    global _global_report_generator
    if _global_report_generator is None:
        _global_report_generator = ReportGenerator(
            get_query_analytics(),
            get_document_analytics(),
            get_analytics_store(),
        )
    return _global_report_generator


# =============================================================================
# Helper Functions
# =============================================================================

def track_query(
    query_text: str,
    duration_seconds: float,
    results_count: int,
    search_method: str = "hybrid",
    success: bool = True,
    error_message: Optional[str] = None,
    user_id: Optional[str] = None,
    top_k: int = 5,
    alpha: Optional[float] = None,
) -> None:
    """
    Track a query execution.

    Convenience function for recording query events.
    """
    import uuid

    event = QueryEvent(
        query_id=str(uuid.uuid4()),
        query_text=query_text,
        user_id=user_id,
        timestamp=time.time(),
        duration_seconds=duration_seconds,
        results_count=results_count,
        search_method=search_method,
        success=success,
        error_message=error_message,
        top_k=top_k,
        alpha=alpha,
    )

    get_analytics_store().record_query(event)


def track_document(
    document_id: str,
    document_source: str,
    event_type: str,
    user_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    """
    Track a document event.

    Convenience function for recording document events.
    """
    event = DocumentEvent(
        document_id=document_id,
        document_source=document_source,
        user_id=user_id,
        timestamp=time.time(),
        event_type=event_type,
        metadata=metadata or {},
    )

    get_analytics_store().record_document(event)
