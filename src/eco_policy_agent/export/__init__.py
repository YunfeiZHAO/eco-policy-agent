"""
Data export functionality.

Provides:
- Export query results to various formats (CSV, JSON, Excel)
- Export document collections
- Export analytics reports
- Import functionality for documents
"""

import logging
import json
import csv
from typing import List, Dict, Any, Optional
from pathlib import Path
from datetime import datetime
from io import StringIO
from dataclasses import asdict

logger = logging.getLogger(__name__)


# =============================================================================
# Export Formats
# =============================================================================

class ExportFormat(str):
    """Supported export formats."""
    JSON = "json"
    CSV = "csv"
    EXCEL = "excel"
    MARKDOWN = "markdown"
    PDF = "pdf"


# =============================================================================
# Query Results Export
# =============================================================================

class QueryResultsExporter:
    """Export query results to various formats."""

    def export(
        self,
        results: List[Dict[str, Any]],
        format: str = ExportFormat.JSON,
        include_metadata: bool = True,
        include_scores: bool = True,
    ) -> str:
        """
        Export query results to specified format.

        Args:
            results: Query results to export
            format: Export format (json, csv, markdown)
            include_metadata: Include document metadata
            include_scores: Include relevance scores

        Returns:
            Exported data as string
        """
        if format == ExportFormat.JSON:
            return self._export_json(results, include_metadata, include_scores)
        elif format == ExportFormat.CSV:
            return self._export_csv(results, include_metadata, include_scores)
        elif format == ExportFormat.MARKDOWN:
            return self._export_markdown(results, include_metadata, include_scores)
        else:
            raise ValueError(f"Unsupported format: {format}")

    def _export_json(
        self,
        results: List[Dict[str, Any]],
        include_metadata: bool,
        include_scores: bool,
    ) -> str:
        """Export to JSON format."""
        exported = []

        for i, result in enumerate(results):
            item = {
                "rank": i + 1,
                "content": result.get("content", result.get("text", "")),
            }

            if include_scores:
                item["score"] = result.get("score", result.get("similarity", 0))

            if include_metadata:
                item["metadata"] = result.get("metadata", {})

            exported.append(item)

        return json.dumps(exported, indent=2, default=str)

    def _export_csv(
        self,
        results: List[Dict[str, Any]],
        include_metadata: bool,
        include_scores: bool,
    ) -> str:
        """Export to CSV format."""
        output = StringIO()
        writer = csv.writer(output)

        # Header
        headers = ["Rank", "Content"]
        if include_scores:
            headers.append("Score")
        if include_metadata:
            headers.append("Metadata")

        writer.writerow(headers)

        # Rows
        for i, result in enumerate(results):
            row = [
                i + 1,
                result.get("content", result.get("text", "")),
            ]

            if include_scores:
                row.append(result.get("score", result.get("similarity", 0)))

            if include_metadata:
                # Convert metadata to JSON string
                metadata = result.get("metadata", {})
                row.append(json.dumps(metadata, default=str))

            writer.writerow(row)

        return output.getvalue()

    def _export_markdown(
        self,
        results: List[Dict[str, Any]],
        include_metadata: bool,
        include_scores: bool,
    ) -> str:
        """Export to Markdown format."""
        lines = []

        lines.append("# Query Results")
        lines.append("")
        lines.append(f"**Total Results:** {len(results)}")
        lines.append(f"**Generated:** {datetime.now().isoformat()}")
        lines.append("")

        for i, result in enumerate(results):
            lines.append(f"## Result {i + 1}")

            if include_scores:
                score = result.get("score", result.get("similarity", 0))
                lines.append(f"**Score:** {score}")

            content = result.get("content", result.get("text", ""))
            lines.append(f"**Content:**")
            lines.append(f"```")
            lines.append(content[:500] + "..." if len(content) > 500 else content)
            lines.append(f"```")
            lines.append("")

            if include_metadata:
                metadata = result.get("metadata", {})
                if metadata:
                    lines.append(f"**Metadata:**")
                    for key, value in metadata.items():
                        lines.append(f"- {key}: {value}")
                    lines.append("")

        return "\n".join(lines)

    def export_to_file(
        self,
        results: List[Dict[str, Any]],
        filepath: str,
        format: str = ExportFormat.JSON,
        **kwargs
    ) -> None:
        """
        Export query results to file.

        Args:
            results: Query results to export
            filepath: File path to save to
            format: Export format
            **kwargs: Additional arguments for export()
        """
        content = self.export(results, format, **kwargs)

        Path(filepath).write_text(content)
        logger.info(f"Exported {len(results)} results to {filepath}")


# =============================================================================
# Document Collection Export
# =============================================================================

class DocumentCollectionExporter:
    """Export document collections and metadata."""

    def export_collection(
        self,
        documents: List[Dict[str, Any]],
        format: str = ExportFormat.JSON,
        include_content: bool = True,
    ) -> str:
        """
        Export document collection.

        Args:
            documents: Documents to export
            format: Export format
            include_content: Include document content

        Returns:
            Exported data as string
        """
        if format == ExportFormat.JSON:
            return self._export_collection_json(documents, include_content)
        elif format == ExportFormat.CSV:
            return self._export_collection_csv(documents, include_content)
        else:
            raise ValueError(f"Unsupported format: {format}")

    def _export_collection_json(
        self,
        documents: List[Dict[str, Any]],
        include_content: bool,
    ) -> str:
        """Export collection to JSON."""
        exported = []

        for doc in documents:
            item = {
                "document_id": doc.get("id", doc.get("document_id")),
                "source": doc.get("source"),
                "metadata": doc.get("metadata", {}),
            }

            if include_content:
                item["content"] = doc.get("content", "")

            exported.append(item)

        return json.dumps(exported, indent=2, default=str)

    def _export_collection_csv(
        self,
        documents: List[Dict[str, Any]],
        include_content: bool,
    ) -> str:
        """Export collection to CSV."""
        output = StringIO()
        writer = csv.writer(output)

        # Header
        headers = ["Document ID", "Source"]
        if include_content:
            headers.insert(1, "Content")

        writer.writerow(headers)

        # Rows
        for doc in documents:
            row = [
                doc.get("id", doc.get("document_id")),
                doc.get("source"),
            ]

            if include_content:
                row.insert(1, doc.get("content", ""))

            writer.writerow(row)

        return output.getvalue()


# =============================================================================
# Import Functionality
# =============================================================================

class DocumentImporter:
    """Import documents from various formats."""

    def import_from_json(
        self,
        filepath: str,
    ) -> List[Dict[str, Any]]:
        """
        Import documents from JSON file.

        Args:
            filepath: Path to JSON file

        Returns:
            List of documents
        """
        content = Path(filepath).read_text()
        data = json.loads(content)

        if isinstance(data, list):
            return data
        elif isinstance(data, dict) and "documents" in data:
            return data["documents"]
        else:
            raise ValueError("Invalid JSON format")

    def import_from_csv(
        self,
        filepath: str,
        content_column: str = "content",
        source_column: str = "source",
    ) -> List[Dict[str, Any]]:
        """
        Import documents from CSV file.

        Args:
            filepath: Path to CSV file
            content_column: Name of content column
            source_column: Name of source column

        Returns:
            List of documents
        """
        documents = []

        with open(filepath, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)

            for row in reader:
                doc = {
                    "content": row.get(content_column, ""),
                    "source": row.get(source_column, "unknown"),
                }
                documents.append(doc)

        return documents

    def validate_documents(
        self,
        documents: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """
        Validate imported documents.

        Args:
            documents: Documents to validate

        Returns:
            List of validation errors (empty if all valid)
        """
        errors = []

        for i, doc in enumerate(documents):
            if not doc.get("content"):
                errors.append({
                    "row": i + 1,
                    "error": "Missing content",
                })

            if not doc.get("source"):
                errors.append({
                    "row": i + 1,
                    "error": "Missing source",
                })

        return errors


# =============================================================================
# Analytics Report Export
# =============================================================================

class AnalyticsReportExporter:
    """Export analytics reports to various formats."""

    def export_report(
        self,
        report: Dict[str, Any],
        format: str = ExportFormat.JSON,
        filepath: Optional[str] = None,
    ) -> str:
        """
        Export analytics report.

        Args:
            report: Report data
            format: Export format
            filepath: Optional file path to save to

        Returns:
            Exported report as string
        """
        if format == ExportFormat.JSON:
            content = json.dumps(report, indent=2, default=str)
        elif format == ExportFormat.MARKDOWN:
            content = self._export_report_markdown(report)
        else:
            raise ValueError(f"Unsupported format: {format}")

        if filepath:
            Path(filepath).write_text(content)
            logger.info(f"Report exported to {filepath}")

        return content

    def _export_report_markdown(self, report: Dict[str, Any]) -> str:
        """Export report to Markdown format."""
        lines = []

        lines.append("# Analytics Report")
        lines.append("")
        lines.append(f"**Generated:** {report.get('report_generated_at')}")
        lines.append("")

        # Query Performance
        lines.append("## Query Performance")
        lines.append("")
        perf = report.get("query_performance", {})
        lines.append(f"- **Total Queries:** {perf.get('total_queries', 0)}")
        lines.append(f"- **Average Duration:** {perf.get('avg_duration_seconds', 0)}s")
        lines.append(f"- **P50 Duration:** {perf.get('p50_duration_seconds', 0)}s")
        lines.append(f"- **P95 Duration:** {perf.get('p95_duration_seconds', 0)}s")
        lines.append(f"- **Success Rate:** {perf.get('success_rate', 0) * 100:.1f}%")
        lines.append("")

        # Popular Queries
        lines.append("## Popular Queries")
        lines.append("")
        for i, query in enumerate(report.get("popular_queries", [])[:10]):
            lines.append(f"{i + 1}. **{query['query']}**")
            lines.append(f"   - Count: {query['count']}")
            lines.append(f"   - Avg Duration: {query['avg_duration_seconds']}s")
            lines.append(f"   - Success Rate: {query['success_rate'] * 100:.1f}%")
            lines.append("")

        # Search Method Usage
        lines.append("## Search Method Usage")
        lines.append("")
        for method, stats in report.get("search_method_usage", {}).items():
            lines.append(f"- **{method}:**")
            lines.append(f"  - Count: {stats['count']}")
            lines.append(f"  - Avg Duration: {stats['avg_duration_seconds']}s")
            lines.append(f"  - Success Rate: {stats['success_rate'] * 100:.1f}%")
        lines.append("")

        return "\n".join(lines)


# =============================================================================
# Convenience Functions
# =============================================================================

def export_query_results(
    results: List[Dict[str, Any]],
    filepath: str,
    format: str = ExportFormat.JSON,
) -> None:
    """
    Export query results to file.

    Convenience function for common use case.
    """
    exporter = QueryResultsExporter()
    exporter.export_to_file(results, filepath, format)


def export_analytics_report(
    report: Dict[str, Any],
    filepath: str,
    format: str = ExportFormat.JSON,
) -> None:
    """
    Export analytics report to file.

    Convenience function for common use case.
    """
    exporter = AnalyticsReportExporter()
    exporter.export_report(report, format, filepath)
