"""
Simple web UI for eco-policy-agent using Streamlit.

This provides a user-friendly interface for querying policy documents.
"""

import streamlit as st
from pathlib import Path
from typing import Dict, Any

from eco_policy_agent.rag.pipeline import RAGPipeline, ChunkingStrategy
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline


# Page config
st.set_page_config(
    page_title="Eco-Policy-Agent",
    page_icon="📄",
    layout="wide",
)


@st.cache_resource
def load_pipeline(
    use_enhanced: bool = False,
    vector_db_path: str = "data/chroma_db",
    collection_name: str = "policy_documents",
) -> RAGPipeline | EnhancedRAGPipeline:
    """
    Load the RAG pipeline (cached for performance).

    Args:
        use_enhanced: Whether to use enhanced pipeline
        vector_db_path: Path to vector database
        collection_name: Name of collection

    Returns:
        RAG pipeline instance
    """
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
    """
    Render the sidebar with configuration options.

    Returns:
        Dictionary of configuration values
    """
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

    return {
        "pipeline_type": pipeline_type,
        "top_k": top_k,
        "alpha": alpha,
        "enhanced_options": enhanced_options,
    }


def render_statistics(pipeline: RAGPipeline) -> None:
    """
    Render system statistics.

    Args:
        pipeline: RAG pipeline instance
    """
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


def render_query_interface(config: Dict[str, Any], pipeline: RAGPipeline) -> None:
    """
    Render the main query interface.

    Args:
        config: Configuration dictionary
        pipeline: RAG pipeline instance
    """
    st.title("📄 Eco-Policy-Agent")
    st.markdown("Ask questions about policy documents and get context-aware answers.")

    # Query input
    query = st.text_input(
        "Your Question",
        placeholder="e.g., What are the tariff elimination provisions?",
        height=100,
    )

    # Search button
    col1, col2 = st.columns([1, 5])
    with col1:
        search_button = st.button("🔍 Search", use_container_width=True)
    with col2:
        st.write("")  # Spacer

    if search_button and query:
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

                # Render results
                st.subheader(f"📝 Search Results ({len(results)} found)")

                for i, result in enumerate(results, 1):
                    with st.expander(
                        f"Result {i} (Score: {result.get('score', 0):.3f})",
                        expanded=(i == 1),
                    ):
                        st.markdown(f"**Content:**\n{result['content']}")

                        # Metadata
                        metadata = result.get("metadata", {})
                        if metadata:
                            st.markdown("**Metadata:**")
                            for key, value in metadata.items():
                                if key != "source" or value:
                                    st.markdown(f"- {key}: {value}")

            except Exception as e:
                st.error(f"Error during search: {e}")


def render_indexing_interface(pipeline: RAGPipeline) -> None:
    """
    Render document indexing interface.

    Args:
        pipeline: RAG pipeline instance
    """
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

                    except Exception as e:
                        st.error(f"Error during indexing: {e}")


def main():
    """Main application."""
    # Render sidebar and get configuration
    config = render_sidebar()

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
        <small>Eco-Policy-Agent | RAG System for Policy Documents</small>
        </div>
        """,
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
