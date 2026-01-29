"""
Enhanced Streamlit UI for eco-policy-agent with full hyperparameter control.

Features:
- Query history with detailed results
- Controllable hyperparameters (chunk size, embedding models, etc.)
- Long prompt support with result scores
- Real-time pipeline reconfiguration
- Performance metrics and statistics
"""

import json
import time
from datetime import datetime
from typing import Any

import streamlit as st
from streamlit import session_state as state

from eco_policy_agent.rag.chunker import ChunkingStrategy
from eco_policy_agent.rag.embeddings import EmbeddingModel
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline
from eco_policy_agent.rag.pipeline import RAGPipeline

# Page config
st.set_page_config(
    page_title="Eco-Policy-Agent Enhanced",
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Available embedding models
EMBEDDING_MODELS = {
    "all-MiniLM-L6-v2": {
        "name": "MiniLM-L6 (Fast)",
        "description": "Fast & lightweight (80MB, 384 dims)",
        "use_case": "General queries, fastest performance"
    },
    "all-mpnet-base-v2": {
        "name": "MPNet-Base (Quality)",
        "description": "Higher quality (420MB, 768 dims)",
        "use_case": "Complex queries requiring precision"
    },
    "paraphrase-multilingual-MiniLM-L12-v2": {
        "name": "Multilingual MiniLM",
        "description": "Multilingual support (120MB, 384 dims)",
        "use_case": "Non-English documents"
    },
    "e5-base-v2": {
        "name": "E5-Base (Retrieval)",
        "description": "Optimized for retrieval (420MB, 768 dims)",
        "use_case": "Best retrieval performance"
    }
}

# Chunking strategies
CHUNKING_STRATEGIES = {
    "hierarchical": "Respects document structure (sections, subsections)",
    "fixed_size": "Fixed-size chunks with overlap",
    "semantic": "Sentence-based with semantic awareness",
    "hybrid": "Combine hierarchical and semantic"
}


def init_session_state() -> None:
    """Initialize session state variables."""
    # Query history
    if "query_history" not in state:
        state.query_history = []

    # Metrics
    if "metrics" not in state:
        state.metrics = {
            "total_queries": 0,
            "total_time": 0.0,
            "avg_time": 0.0,
            "cache_hits": 0,
            "cache_misses": 0,
        }

    # Pipeline configuration
    if "config" not in state:
        state.config = {
            "chunk_size": 512,
            "chunk_overlap": 50,
            "embedding_model": "all-MiniLM-L6-v2",
            "chunking_strategy": "hierarchical",
            "use_enhanced": True,
        }

    # Query input
    if "query_input" not in state:
        state.query_input = ""

    # Current results
    if "current_results" not in state:
        state.current_results = None


@st.cache_resource
def load_pipeline(config: dict[str, Any]) -> EnhancedRAGPipeline | RAGPipeline:
    """Load RAG pipeline with specified configuration (cached)."""
    use_enhanced = config.get("use_enhanced", True)
    vector_db_path = "data/chroma_db"
    collection_name = "policy_documents"
    index_path = "data/rag_index.json"

    if use_enhanced:
        pipeline = EnhancedRAGPipeline(
            vector_db_path=vector_db_path,
            collection_name=collection_name,
            use_cache=True,
        )

        # Configure chunker if parameters changed
        if pipeline.chunker:
            chunk_size = config.get("chunk_size", 512)
            chunk_overlap = config.get("chunk_overlap", 50)
            strategy = ChunkingStrategy(config.get("chunking_strategy", "hierarchical"))

            # Update chunker configuration
            pipeline.chunker.chunk_size = chunk_size
            pipeline.chunker.chunk_overlap = chunk_overlap
            pipeline.chunker.strategy = strategy
    else:
        pipeline = RAGPipeline(
            vector_db_path=vector_db_path,
            collection_name=collection_name,
        )

    # Load existing index if available
    from pathlib import Path
    if Path(index_path).exists():
        try:
            pipeline.load_index(index_path)
        except Exception as e:
            print(f"Warning: Failed to load index: {e}")

    return pipeline


@st.cache_resource
def load_embedding_model(model_name: str) -> EmbeddingModel:
    """Load embedding model (cached)."""
    return EmbeddingModel(model_name=model_name)


def render_sidebar() -> dict[str, Any]:
    """Render enhanced sidebar with all hyperparameters."""
    st.sidebar.title("⚙️ Configuration")

    # Pipeline type
    st.sidebar.subheader("Pipeline Type")
    pipeline_type = st.sidebar.radio(
        "Pipeline Mode",
        ["Basic", "Enhanced"],
        index=1 if state.config.get("use_enhanced", True) else 0,
        help="Enhanced: query expansion, reranking, caching"
    )
    state.config["use_enhanced"] = (pipeline_type == "Enhanced")

    # Embedding Model Selection
    st.sidebar.subheader("🤖 Embedding Model")
    model_options = list(EMBEDDING_MODELS.keys())
    current_model_idx = model_options.index(state.config.get("embedding_model", "all-MiniLM-L6-v2"))

    selected_model = st.sidebar.selectbox(
        "Model",
        model_options,
        index=current_model_idx,
        format_func=lambda x: EMBEDDING_MODELS[x]["name"],
        help="Choose embedding model for vectorization"
    )

    # Show model info
    model_info = EMBEDDING_MODELS[selected_model]
    st.sidebar.caption(f"💡 {model_info['description']}")
    st.sidebar.caption(f"🎯 {model_info['use_case']}")

    state.config["embedding_model"] = selected_model

    # Chunking Configuration
    st.sidebar.subheader("📝 Chunking Strategy")

    chunk_strategy = st.sidebar.selectbox(
        "Strategy",
        list(CHUNKING_STRATEGIES.keys()),
        index=list(CHUNKING_STRATEGIES.keys()).index(
            state.config.get("chunking_strategy", "hierarchical")
        ),
        format_func=lambda x: x.title(),
        help="How documents are split into chunks"
    )

    st.sidebar.caption(CHUNKING_STRATEGIES[chunk_strategy])
    state.config["chunking_strategy"] = chunk_strategy

    # Chunk size
    chunk_size = st.sidebar.slider(
        "Chunk Size (tokens)",
        min_value=128,
        max_value=2048,
        value=state.config.get("chunk_size", 512),
        step=64,
        help="Size of document chunks (larger = more context, slower)"
    )
    state.config["chunk_size"] = chunk_size

    # Chunk overlap
    chunk_overlap = st.sidebar.slider(
        "Chunk Overlap (tokens)",
        min_value=0,
        max_value=256,
        value=state.config.get("chunk_overlap", 50),
        step=10,
        help="Overlap between chunks (maintains context)"
    )
    state.config["chunk_overlap"] = chunk_overlap

    # Search parameters
    st.sidebar.subheader("🔍 Search Parameters")

    top_k = st.sidebar.slider(
        "Top K Results",
        min_value=1,
        max_value=20,
        value=3,
        help="Number of chunks to retrieve"
    )

    alpha = st.sidebar.slider(
        "Hybrid Alpha (Vector vs Keyword)",
        min_value=0.0,
        max_value=1.0,
        value=0.5,
        step=0.05,
        help="0.0 = pure BM25, 1.0 = pure vector, 0.5 = balanced"
    )

    # Enhanced features
    enhanced_features = {}
    if pipeline_type == "Enhanced":
        st.sidebar.subheader("✨ Enhanced Features")

        enhanced_features["use_query_expansion"] = st.sidebar.checkbox(
            "Query Expansion",
            value=True,
            help="Generate query variants for better recall"
        )

        enhanced_features["use_multi_query"] = st.sidebar.checkbox(
            "Multi-Query Retrieval",
            value=True,
            help="Search with multiple query variants"
        )

        enhanced_features["use_reranking"] = st.sidebar.checkbox(
            "Result Reranking",
            value=True,
            help="Rerank results for better precision"
        )

        enhanced_features["use_cache"] = st.sidebar.checkbox(
            "Semantic Cache",
            value=True,
            help="Cache queries for faster repeat searches"
        )

    # Rebuild button
    st.sidebar.divider()
    if st.sidebar.button("🔄 Rebuild Pipeline", use_container_width=True, help="Rebuild pipeline with new config"):
        st.cache_resource.clear()
        st.success("Pipeline rebuilt with new configuration!")
        time.sleep(1)
        st.rerun()

    return {
        "pipeline_type": pipeline_type,
        "top_k": top_k,
        "alpha": alpha,
        "enhanced_features": enhanced_features,
    }


def render_query_history() -> None:
    """Render query history with detailed results."""
    st.sidebar.subheader("📜 Query History")

    if not state.query_history:
        st.sidebar.info("No queries yet. Start by asking a question below!")
        return

    # Show stats
    st.sidebar.caption(f"Total queries: {len(state.query_history)}")

    # Recent queries (last 10)
    st.sidebar.caption("**Recent Queries:**")

    for i, entry in enumerate(reversed(state.query_history[-10:]), 1):
        query = entry["query"]
        timestamp = entry["timestamp"].strftime("%H:%M:%S")
        num_results = entry["num_results"]
        query_time = entry["query_time"]
        config = entry.get("config", {})

        # Create expandable section for each query
        with st.sidebar.expander(
            f"{i}. {query[:40]}{'...' if len(query) > 40 else ''}",
            expanded=False
        ):
            st.caption(f"⏰ {timestamp}")
            st.caption(f"📊 {num_results} results")
            st.caption(f"⚡ {query_time:.3f}s")

            # Show config used
            if config:
                st.caption("**Configuration:**")
                if "chunk_size" in config:
                    st.caption(f"  • Chunk size: {config['chunk_size']}")
                if "embedding_model" in config:
                    st.caption(f"  • Model: {config['embedding_model']}")
                if "chunking_strategy" in config:
                    st.caption(f"  • Strategy: {config['chunking_strategy']}")

            # Reuse query button
            if st.button("🔄 Reuse Query", key=f"reuse_{i}", use_container_width=True):
                state.query_input = query
                st.rerun()

    # Clear history button
    st.sidebar.divider()
    if st.sidebar.button("🗑️ Clear History", use_container_width=True):
        state.query_history = []
        state.metrics = {
            "total_queries": 0,
            "total_time": 0.0,
            "avg_time": 0.0,
            "cache_hits": 0,
            "cache_misses": 0,
        }
        st.success("History cleared!")
        time.sleep(0.5)
        st.rerun()


def render_statistics(pipeline: RAGPipeline) -> None:
    """Render system statistics."""
    stats = pipeline.get_stats()

    st.subheader("📊 System Statistics")

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric(
            "Documents",
            stats.get("indexed_documents", 0)
        )

    with col2:
        vector_store_stats = stats.get("vector_store", {})
        st.metric(
            "Chunks",
            vector_store_stats.get("count", 0)
        )

    with col3:
        embedding_model_info = stats.get("embedding_model", {})
        if isinstance(embedding_model_info, dict):
            model_name = embedding_model_info.get("model_name", "unknown")
        else:
            model_name = embedding_model_info
        display_name = model_name.split("-")[-1][:15] if "-" in model_name else model_name[:15]
        st.metric("Model", display_name)

    with col4:
        st.metric(
            "Queries",
            state.metrics["total_queries"]
        )

    # Performance metrics
    if state.metrics["total_queries"] > 0:
        st.divider()
        st.subheader("⚡ Performance")

        col1, col2, col3 = st.columns(3)
        with col1:
            avg_time = state.metrics["avg_time"]
            st.metric("Avg Time", f"{avg_time:.3f}s")

        with col2:
            cache_hits = state.metrics.get("cache_hits", 0)
            st.metric("Cache Hits", cache_hits)

        with col3:
            cache_misses = state.metrics.get("cache_misses", 0)
            st.metric("Cache Misses", cache_misses)


def render_results(results: list[dict], query: str, query_time: float) -> None:
    """Render search results with scores and details."""
    if not results:
        st.info("🔍 No results found. Try rephrasing your question or changing the search parameters.")
        return

    st.subheader(f"📋 Found {len(results)} Results")
    st.caption(f"Query time: {query_time:.3f} seconds")

    # Results tabs
    tab1, tab2 = st.tabs(["📄 Detailed Results", "📊 Score Distribution"])

    with tab1:
        for i, result in enumerate(results, 1):
            score = result.get("score", 0.0)
            content = result.get("content", "")
            metadata = result.get("metadata", {})

            # Result card
            with st.expander(f"**Result {i}** - Score: {score:.4f}", expanded=(i <= 2)):
                # Score bar
                score_pct = min(score * 100, 100)
                st.progress(score_pct)

                # Content
                st.text_area(
                    "Content",
                    content,
                    height=150,
                    key=f"content_{i}",
                    label_visibility="collapsed"
                )

                # Metadata
                if metadata:
                    st.json(metadata)

    with tab2:
        # Score distribution chart
        scores = [r.get("score", 0.0) for r in results]

        import plotly.graph_objects as go  # type: ignore[import-not-found]
        fig = go.Figure(data=[
            go.Bar(
                x=list(range(1, len(results) + 1)),
                y=scores,
                marker_color='lightblue',
                marker_line_color='darkblue',
                marker_line_width=2,
            )
        ])

        fig.update_layout(
            title="Result Scores Distribution",
            xaxis_title="Result Rank",
            yaxis_title="Similarity Score",
            yaxis_range=[0, 1.0]
        )

        st.plotly_chart(fig, use_container_width=True)

        # Score statistics
        st.subheader("Score Statistics")
        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.metric("Max", f"{max(scores):.4f}")
        with col2:
            st.metric("Min", f"{min(scores):.4f}")
        with col3:
            st.metric("Mean", f"{sum(scores)/len(scores):.4f}")
        with col4:
            st.metric("Median", f"{sorted(scores)[len(scores)//2]:.4f}")


def render_export_section(results: list[dict], query: str) -> None:
    """Render export options."""
    if not results:
        return

    st.divider()
    st.subheader("📥 Export Results")

    col1, col2, col3 = st.columns(3)

    with col1:
        # JSON export
        data = {
            "query": query,
            "timestamp": datetime.now().isoformat(),
            "num_results": len(results),
            "results": results,
        }

        st.download_button(
            "📄 Download JSON",
            data=json.dumps(data, indent=2),
            file_name=f"results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
            mime="application/json",
            use_container_width=True
        )

    with col2:
        # CSV export
        import csv
        import io

        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["Rank", "Score", "Content", "Source", "Page"])

        for i, result in enumerate(results, 1):
            metadata = result.get("metadata", {})
            writer.writerow([
                i,
                f"{result.get('score', 0):.4f}",
                result.get('content', "")[:500],
                metadata.get('source', ""),
                metadata.get('page', ""),
            ])

        st.download_button(
            "📊 Download CSV",
            data=output.getvalue(),
            file_name=f"results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
            mime="text/csv",
            use_container_width=True
        )

    with col3:
        # Plain text export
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

        st.download_button(
            "📝 Download Text",
            data="\n".join(lines),
            file_name=f"results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt",
            mime="text/plain",
            use_container_width=True
        )


def main() -> None:
    """Main application."""
    # Initialize session state
    init_session_state()

    # Render sidebar
    search_config = render_sidebar()

    # Main content
    st.title("📄 Eco-Policy-Agent Enhanced")
    st.markdown("**Ask questions about policy documents with full control over retrieval parameters**")

    # Load pipeline
    with st.spinner("Loading pipeline..."):
        pipeline = load_pipeline(state.config)

    # Render statistics
    render_statistics(pipeline)

    st.divider()

    # Query interface
    st.subheader("💬 Your Question")

    query = st.text_input(
        "Enter your question",
        value=state.query_input,
        placeholder="e.g., What are the provisions for tariff elimination in Chapter 3?",
        key="query_input_main"
    )

    col1, col2, col3 = st.columns([1, 1, 2])

    with col1:
        submit = st.button("🔍 Search", use_container_width=True, type="primary")

    with col2:
        clear = st.button("🧹 Clear", use_container_width=True)

    # Handle clear
    if clear:
        state.query_input = ""
        state.current_results = None
        st.rerun()

    # Handle search
    if submit and query:
        state.query_input = query

        with st.spinner(f"Searching: '{query}'..."):
            start_time = time.time()

            try:
                # Perform search
                # Set alpha on hybrid_searcher if available
                if hasattr(pipeline, 'hybrid_searcher') and pipeline.hybrid_searcher:
                    pipeline.hybrid_searcher.set_alpha(search_config["alpha"])

                if isinstance(pipeline, EnhancedRAGPipeline):
                    # Enhanced pipeline - map parameter names
                    features = search_config.get("enhanced_features", {})
                    results = pipeline.query(
                        query,
                        top_k=search_config["top_k"],
                        method="hybrid",
                        use_expansion=features.get("use_query_expansion"),
                        use_rerank=features.get("use_reranking"),
                    )
                else:
                    # Basic pipeline
                    results = pipeline.query(
                        query,
                        top_k=search_config["top_k"],
                        method="hybrid",
                    )

                query_time = time.time() - start_time

                # Update metrics
                state.metrics["total_queries"] += 1
                state.metrics["total_time"] += query_time
                state.metrics["avg_time"] = (
                    state.metrics["total_time"] / state.metrics["total_queries"]
                )

                # Store in history
                state.query_history.append({
                    "query": query,
                    "timestamp": datetime.now(),
                    "num_results": len(results) if results else 0,
                    "query_time": query_time,
                    "config": state.config.copy(),
                })

                # Store current results
                state.current_results = {
                    "results": results,
                    "query": query,
                    "query_time": query_time,
                }

                # Render results
                render_results(results, query, query_time)

                # Export section
                render_export_section(results, query)

            except Exception as e:
                st.error(f"❌ Error during search: {str(e)}")
                import traceback
                st.error(traceback.format_exc())

    # Display previous results if available
    elif state.current_results and not submit:
        render_results(
            state.current_results["results"],
            state.current_results["query"],
            state.current_results["query_time"]
        )
        render_export_section(
            state.current_results["results"],
            state.current_results["query"]
        )

    # Query history in sidebar
    render_query_history()


if __name__ == "__main__":
    main()
