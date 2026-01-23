"""
Enhanced web UI for eco-policy-agent using Streamlit.

Features:
- Query history
- Export functionality
- Improved UI/UX
- Performance metrics
"""

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import streamlit as st
from streamlit import session_state as state

from eco_policy_agent.rag.pipeline import RAGPipeline
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline


# Page config
st.set_page_config(
    page_title="Eco-Policy-Agent",
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="expanded",
)


# Initialize session state
def init_session_state() -> None:
    """Initialize session state variables."""
    if "query_history" not in state:
        state.query_history = []
    if "metrics" not in state:
        state.metrics = {
            "total_queries": 0,
            "total_time": 0.0,
            "avg_time": 0.0,
        }


@st.cache_resource
def load_pipeline(
    use_enhanced: bool = False,
    vector_db_path: str = "data/chroma_db",
    collection_name: str = "policy_documents",
) -> RAGPipeline | EnhancedRAGPipeline:
    """Load the RAG pipeline (cached for performance)."""
    if use_enhanced:
        return EnhancedRAGPipeline(
            vector_db_path=vector_db_path,
            collection_name=collection_name,
            use_cache=True,
        )
    else:
        return RAGPipeline(
            vector_db_path=vector_db_path,
            collection_name=collection_name,
        )


def render_sidebar() -> Dict[str, Any]:
    """Render the sidebar with configuration options."""
    st.sidebar.title("⚙️ Configuration")

    # Pipeline type
    pipeline_type = st.sidebar.radio(
        "Pipeline Type",
        ["Basic", "Enhanced"],
        help="Enhanced pipeline has query expansion, reranking, and caching"
    )

    # Search parameters
    st.sidebar.subheader("Search Parameters")
    top_k = st.sidebar.slider(
        "Number of Results",
        min_value=1,
        max_value=10,
        value=3,
        help="Number of context chunks to retrieve"
    )

    alpha = st.sidebar.slider(
        "Hybrid Alpha (Vector vs Keyword)",
        min_value=0.0,
        max_value=1.0,
        value=0.5,
        step=0.1,
        help="0.0 = pure BM25, 1.0 = pure vector, 0.5 = balanced"
    )

    # Enhanced options
    enhanced_options = {}
    if pipeline_type == "Enhanced":
        st.sidebar.subheader("Enhanced Features")
        enhanced_options["use_query_expansion"] = st.sidebar.checkbox(
            "Query Expansion",
            value=True,
            help="Generate query variants for better recall"
        )
        enhanced_options["use_multi_query"] = st.sidebar.checkbox(
            "Multi-Query Retrieval",
            value=True,
            help="Search with multiple query variants"
        )
        enhanced_options["use_reranking"] = st.sidebar.checkbox(
            "Result Reranking",
            value=True,
            help="Rerank results for better precision"
        )

    # Export options
    st.sidebar.subheader("Export Options")
    export_format = st.sidebar.selectbox(
        "Export Format",
        ["JSON", "CSV", "TXT"],
        help="Format for exporting results"
    )

    return {
        "pipeline_type": pipeline_type,
        "top_k": top_k,
        "alpha": alpha,
        "enhanced_options": enhanced_options,
        "export_format": export_format,
    }


def render_statistics(pipeline: RAGPipeline) -> None:
    """Render system statistics."""
    stats = pipeline.get_stats()

    st.subheader("📊 System Statistics")

    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric(
            "Indexed Documents",
            stats.get("indexed_documents", 0)
        )

    with col2:
        vector_store_stats = stats.get("vector_store", {})
        st.metric(
            "Total Chunks",
            vector_store_stats.get("count", 0)
        )

    with col3:
        embedding_model = stats.get("embedding_model", "unknown")
        st.metric(
            "Embedding Model",
            embedding_model.split("-")[-1] if "-" in embedding_model else embedding_model
        )

    # Query performance metrics
    if state.metrics["total_queries"] > 0:
        st.divider()
        st.subheader("⚡ Performance")

        col1, col2 = st.columns(2)
        with col1:
            st.metric("Total Queries", state.metrics["total_queries"])
        with col2:
            avg_time = state.metrics["avg_time"]
            st.metric("Avg Query Time", f"{avg_time:.3f}s")


def render_query_history() -> None:
    """Render query history sidebar."""
    st.sidebar.subheader("📜 Query History")

    if not state.query_history:
        st.sidebar.info("No queries yet")
        return

    for i, entry in enumerate(reversed(state.query_history[-10:]), 1):
        query = entry["query"]
        timestamp = entry["timestamp"].strftime("%H:%M:%S")
        num_results = entry["num_results"]
        query_time = entry["query_time"]

        if st.sidebar.button(
            f"{i}. {query[:30]}...",
            key=f"history_{i}",
            help=f"{timestamp} • {num_results} results • {query_time:.3f}s",
        ):
            state.query_input = query


def render_export_button(results: List[Dict], query: str, export_format: str) -> None:
    """Render export button for results."""
    if not results:
        return

    col1, col2, col3 = st.columns([1, 1, 2])

    with col1:
        if st.button("📥 Export Results", use_container_width=True):
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"results_{timestamp}"

            if export_format == "JSON":
                data = {
                    "query": query,
                    "timestamp": datetime.now().isoformat(),
                    "num_results": len(results),
                    "results": results,
                }
                st.download_button(
                    label="Download JSON",
                    data=json.dumps(data, indent=2),
                    file_name=f"{filename}.json",
                    mime="application/json",
                )

            elif export_format == "CSV":
                import csv
                import io

                output = io.StringIO()
                writer = csv.writer(output)

                # Header
                writer.writerow(["Rank", "Score", "Content", "Source", "Page"])

                # Data
                for i, result in enumerate(results, 1):
                    metadata = result.get("metadata", {})
                    writer.writerow([
                        i,
                        f"{result.get('score', 0):.4f}",
                        result.get("content", "")[:500],
                        metadata.get("source", ""),
                        metadata.get("page", ""),
                    ])

                st.download_button(
                    label="Download CSV",
                    data=output.getvalue(),
                    file_name=f"{filename}.csv",
                    mime="text/csv",
                )

            elif export_format == "TXT":
                lines = [
                    f"Query: {query}",
                    f"Timestamp: {datetime.now().isoformat()}",
                    f"Results: {len(results)}",
                    "",
                    "=" * 80,
                ]

                for i, result in enumerate(results, 1):
                    lines.append(f"\n--- Result {i} ---")
                    lines.append(f"Score: {result.get('score', 0):.4f}")
                    lines.append(f"Content:\n{result.get('content', '')}")

                    metadata = result.get("metadata", {})
                    if metadata:
                        lines.append("Metadata:")
                        for key, value in metadata.items():
                            lines.append(f"  {key}: {value}")

                st.download_button(
                    label="Download TXT",
                    data="\n".join(lines),
                    file_name=f"{filename}.txt",
                    mime="text/plain",
                )

    with col2:
        if st.button("🗑️ Clear History", use_container_width=True):
            state.query_history = []
            state.metrics = {
                "total_queries": 0,
                "total_time": 0.0,
                "avg_time": 0.0,
            }
            st.rerun()


def render_query_interface(config: Dict[str, Any], pipeline: RAGPipeline) -> None:
    """Render the main query interface."""
    st.title("📄 Eco-Policy-Agent")
    st.markdown("Ask questions about policy documents and get context-aware answers.")

    # Query input - support from history
    if "query_input" not in state:
        state.query_input = ""

    query = st.text_input(
        "Your Question",
        value=state.query_input,
        placeholder="e.g., What are the tariff elimination provisions?",
        height=100,
        key="query_input_main",
    )

    # Search button
    col1, col2 = st.columns([1, 5])
    with col1:
        search_button = st.button("🔍 Search", use_container_width=True, type="primary")
    with col2:
        st.write("")  # Spacer

    if search_button and query:
        start_time = time.time()

        with st.spinner("Searching..."):
            try:
                # Update alpha
                if hasattr(pipeline, "hybrid_searcher") and pipeline.hybrid_searcher:
                    pipeline.hybrid_searcher.set_alpha(config["alpha"])

                # Perform search
                results = pipeline.search(
                    query,
                    top_k=config["top_k"],
                )

                query_time = time.time() - start_time

                # Update metrics
                state.metrics["total_queries"] += 1
                state.metrics["total_time"] += query_time
                state.metrics["avg_time"] = (
                    state.metrics["total_time"] / state.metrics["total_queries"]
                )

                # Add to history
                state.query_history.append({
                    "query": query,
                    "timestamp": datetime.now(),
                    "num_results": len(results),
                    "query_time": query_time,
                    "results": results,
                })

                # Keep only last 50 queries
                if len(state.query_history) > 50:
                    state.query_history = state.query_history[-50:]

                # Render results
                st.subheader(f"📝 Search Results ({len(results)} found)")
                st.caption(f"Query time: {query_time:.3f}s")

                # Export button
                render_export_button(results, query, config["export_format"])

                st.divider()

                # Results
                for i, result in enumerate(results, 1):
                    with st.expander(
                        f"Result {i} (Score: {result.get('score', 0):.3f})",
                        expanded=(i == 1),
                    ):
                        # Content
                        st.markdown(f"**Content:**\n{result['content']}")

                        # Metadata
                        metadata = result.get("metadata", {})
                        if metadata:
                            st.markdown("**Metadata:**")
                            for key, value in metadata.items():
                                if key != "source" or value:
                                    st.markdown(f"- {key}: {value}")

                # Clear query input
                state.query_input = ""

            except Exception as e:
                st.error(f"Error during search: {e}")
                import traceback
                st.error(traceback.format_exc())


def render_indexing_interface(pipeline: RAGPipeline) -> None:
    """Render document indexing interface."""
    with st.expander("📥 Index New Documents"):
        st.write("Upload PDF documents to index them for searching.")

        uploaded_files = st.file_uploader(
            "Choose PDF files",
            type=["pdf"],
            accept_multiple_files=True,
        )

        if uploaded_files:
            if st.button("Index Documents", type="primary"):
                with st.spinner("Indexing documents..."):
                    try:
                        # Save uploaded files
                        import tempfile
                        temp_dir = Path(tempfile.mkdtemp())

                        pdf_paths = []
                        for uploaded_file in uploaded_files:
                            pdf_path = temp_dir / uploaded_file.name
                            with open(pdf_path, "wb") as f:
                                f.write(uploaded_file.getbuffer())
                            pdf_paths.append(pdf_path)

                        # Index documents
                        stats = pipeline.index_documents(pdf_paths)

                        # Show results
                        st.success(f"Successfully indexed {stats['parsed']} documents!")
                        st.json(stats)

                        # Clear cache to force reload
                        load_pipeline.clear()

                        # Rerun to update stats
                        time.sleep(1)
                        st.rerun()

                    except Exception as e:
                        st.error(f"Error during indexing: {e}")
                        import traceback
                        st.error(traceback.format_exc())


def main():
    """Main application."""
    # Initialize session state
    init_session_state()

    # Render sidebar
    config = render_sidebar()

    # Query history in sidebar
    render_query_history()

    # Load pipeline
    use_enhanced = config["pipeline_type"] == "Enhanced"
    pipeline = load_pipeline(use_enhanced=use_enhanced)

    # Check if documents are indexed
    if pipeline.vector_store.count() == 0:
        st.warning("⚠️ No documents indexed. Please upload and index PDF documents below.")
        render_indexing_interface(pipeline)
        return

    # Main layout
    col1, col2 = st.columns([3, 1])

    with col1:
        render_query_interface(config, pipeline)

    with col2:
        render_statistics(pipeline)

    # Indexing interface (collapsed by default)
    render_indexing_interface(pipeline)

    # Footer
    st.divider()
    st.markdown(
        """
        <div style='text-align: center; color: gray;'>
        <small>Eco-Policy-Agent v0.1.0 | RAG System for Policy Documents</small><br/>
        <small><a href='https://github.com/YunfeiZHAO/eco-policy-agent' target='_blank'>GitHub</a> |
        <a href='https://github.com/YunfeiZHAO/eco-policy-agent/blob/main/docs/USER_GUIDE.md' target='_blank'>User Guide</a> |
        <a href='https://github.com/YunfeiZHAO/eco-policy-agent/blob/main/docs/API.md' target='_blank'>API Docs</a></small>
        </div>
        """,
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
