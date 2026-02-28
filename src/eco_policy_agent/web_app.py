"""
Multi-stage Streamlit Web App for Eco-Policy-Agent.

Stages:
1. Database Loading/Selection - List available databases or create new
2. Create New Database - Configure hyperparameters and name
3. Database Overview - View stats and indexed documents
4. Query Interface - Search with long prompts and score threshold

Features:
- Multiple database management
- Query history with replay
- Result annotations (good/not good)
- LLM integration with Zhipu AI
"""

import os
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

import streamlit as st
from streamlit import session_state as state

from camel.types import ModelType, ModelPlatformType

from eco_policy_agent.rag.chunker import ChunkingStrategy
from eco_policy_agent.rag.database_manager import (
    DatabaseManager,
    DatabaseConfig,
    QueryRecord,
)
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline
from eco_policy_agent.rag.pipeline import RAGPipeline
from eco_policy_agent.agents.policy_agent import PolicyDocumentAgent

# Page config
st.set_page_config(
    page_title="Eco-Policy-Agent",
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Constants
EMBEDDING_MODELS = {
    "all-MiniLM-L6-v2": "MiniLM-L6 (Fast, 80MB, 384 dims)",
    "all-mpnet-base-v2": "MPNet-Base (Quality, 420MB, 768 dims)",
    "paraphrase-multilingual-MiniLM-L12-v2": "Multilingual MiniLM (120MB, 384 dims)",
    "e5-base-v2": "E5-Base (Retrieval, 420MB, 768 dims)",
}

CHUNKING_STRATEGIES = {
    "hierarchical": "Hierarchical - Respects document structure",
    "fixed_size": "Fixed Size - Fixed-size chunks with overlap",
    "semantic": "Semantic - Sentence-based with semantic awareness",
    "hybrid": "Hybrid - Combine hierarchical and semantic",
}

ZHIPU_MODELS = {
    "GLM_4_AIR": "GLM-4 Air (Balanced)",
    "GLM_4": "GLM-4 (General Purpose)",
    "GLM_3_TURBO": "GLM-3 Turbo (Fast)",
    "GLM_4_PLUS": "GLM-4 Plus (Complex Analysis)",
}

OPENAI_MODELS = {
    "GPT_4O": "GPT-4o (Latest)",
    "GPT_4_TURBO": "GPT-4 Turbo",
    "GPT_3_5_TURBO": "GPT-3.5 Turbo (Fast)",
    "GPT_4": "GPT-4",
}


# =============================================================================
# Session State Management
# =============================================================================

def init_session_state() -> None:
    """Initialize session state variables."""
    # App stage
    if "stage" not in state:
        state.stage = 1

    # Database manager
    if "db_manager" not in state:
        state.db_manager = DatabaseManager()

    # Current database
    if "current_db_id" not in state:
        # Try to load last used database ID from session file
        state.current_db_id = None
        last_db_id = load_last_database_id()
        if last_db_id:
            state.current_db_id = last_db_id

    # Pipeline (loaded when database is selected)
    if "pipeline" not in state:
        state.pipeline = None

    # Agent (for LLM queries)
    if "agent" not in state:
        state.agent = None

    # Query history
    if "query_history" not in state:
        state.query_history = []

    # Current query results
    if "current_results" not in state:
        state.current_results = None

    # Current query
    if "current_query" not in state:
        state.current_query = ""

    # LLM response
    if "llm_response" not in state:
        state.llm_response = None

    # Raw prompt sent to LLM (for debugging)
    if "llm_prompt" not in state:
        state.llm_prompt = None

    # Editable prompt for user to modify before generation
    if "editable_prompt" not in state:
        state.editable_prompt = None

    # API key type (zhipu or openai)
    if "api_key_type" not in state:
        state.api_key_type = "zhipu"

    # User-provided API key (for session)
    if "user_api_key" not in state:
        state.user_api_key = None


def load_last_database_id() -> Optional[str]:
    """Load the last used database ID from a session file."""
    session_file = Path("data/.last_database")
    if session_file.exists():
        try:
            return session_file.read_text().strip()
        except Exception:
            pass
    return None


def save_last_database_id(db_id: str) -> None:
    """Save the current database ID to a session file."""
    session_file = Path("data/.last_database")
    session_file.parent.mkdir(parents=True, exist_ok=True)
    session_file.write_text(db_id)


def reset_database_state() -> None:
    """Reset database-related state."""
    state.current_db_id = None
    state.pipeline = None
    state.agent = None
    state.query_history = []
    state.current_results = None
    state.current_query = ""
    state.llm_response = None
    state.llm_prompt = None
    state.editable_prompt = None


def go_to_stage(stage: int) -> None:
    """Navigate to a specific stage."""
    state.stage = stage
    st.rerun()


def has_api_key() -> bool:
    """Check if ZHIPU_API_KEY or OPENAI_API_KEY is set (env or session)."""
    return bool(
        os.getenv("ZHIPU_API_KEY") or
        os.getenv("OPENAI_API_KEY") or
        state.get("user_api_key")
    )


# =============================================================================
# Pipeline Loading
# =============================================================================

@st.cache_resource
def load_pipeline_for_db(db_config: DatabaseConfig) -> RAGPipeline:
    """Load RAG pipeline for a database configuration."""
    db_manager = DatabaseManager()
    db_path = db_manager.get_database_path(db_config.db_id)

    if db_path is None:
        raise ValueError(f"Database {db_config.db_id} not found")

    vector_db_path = str(db_path / "chroma_db")
    collection_name = "policy_documents"

    # Create pipeline based on config
    if db_config.use_enhanced:
        pipeline = EnhancedRAGPipeline(
            embedding_model=db_config.embedding_model,
            vector_db_path=vector_db_path,
            collection_name=collection_name,
            chunking_strategy=ChunkingStrategy(db_config.chunking_strategy),
            chunk_size=db_config.chunk_size,
            chunk_overlap=db_config.chunk_overlap,
            use_cache=True,
        )
    else:
        pipeline = RAGPipeline(
            embedding_model=db_config.embedding_model,
            vector_db_path=vector_db_path,
            collection_name=collection_name,
            chunking_strategy=ChunkingStrategy(db_config.chunking_strategy),
            chunk_size=db_config.chunk_size,
            chunk_overlap=db_config.chunk_overlap,
        )

    # Load index if exists
    index_path = db_path / "rag_index.json"
    if index_path.exists():
        try:
            pipeline.load_index(str(index_path))
        except Exception as e:
            print(f"Warning: Failed to load index: {e}")

    return pipeline


def load_agent_for_pipeline(_pipeline: RAGPipeline, model_name: str = "GLM_4_AIR", api_key: str = None, api_provider: str = "zhipu") -> PolicyDocumentAgent:
    """Load policy agent for a pipeline."""
    model_type = getattr(ModelType, model_name)

    # Determine platform based on provider
    if api_provider == "zhipu":
        model_platform = ModelPlatformType.ZHIPU
    elif api_provider == "openai":
        model_platform = ModelPlatformType.OPENAI
    else:
        model_platform = ModelPlatformType.ZHIPU  # Default

    return PolicyDocumentAgent(
        rag_pipeline=_pipeline,
        model_type=model_type,
        model_platform=model_platform,
        api_key=api_key,
    )


# =============================================================================
# Stage 1: Database Loading/Selection
# =============================================================================

def render_stage_1() -> None:
    """Render Stage 1: Database selection page."""
    st.title("📄 Eco-Policy-Agent")
    st.markdown("**Multi-stage Policy Document Query System**")

    st.divider()

    # List available databases
    databases = state.db_manager.list_databases()

    col1, col2 = st.columns([2, 1])

    with col1:
        st.subheader("📚 Available Databases")

        if databases:
            for db in databases:
                stats = state.db_manager.get_database_stats(db.db_id)

                with st.expander(
                    f"**{db.name}** ({db.db_id})",
                    expanded=False
                ):
                    # Show hyperparameters
                    st.caption("**Configuration:**")
                    st.caption(f"  • Embedding: {db.embedding_model}")
                    st.caption(f"  • Chunking: {db.chunking_strategy}")
                    st.caption(f"  • Chunk size: {db.chunk_size}")
                    st.caption(f"  • Enhanced: {'Yes' if db.use_enhanced else 'No'}")
                    if db.description:
                        st.caption(f"  • Description: {db.description}")

                    # Show stats
                    if stats:
                        st.caption("**Statistics:**")
                        st.caption(f"  • Created: {stats['created_at'][:10]}")
                        st.caption(f"  • Queries: {stats['query_count']}")
                        st.caption(f"  • Indexed: {'Yes' if stats['has_index'] else 'No'}")

                    col_a, col_b = st.columns(2)
                    with col_a:
                        if st.button("📂 Load", key=f"load_{db.db_id}", use_container_width=True):
                            load_database(db.db_id)
                    with col_b:
                        if st.button("🗑️ Delete", key=f"delete_{db.db_id}", use_container_width=True):
                            delete_database(db.db_id)
        else:
            st.info("No databases found. Create a new one to get started!")

    with col2:
        st.subheader("➕ New Database")
        st.markdown("Create a new database with custom hyperparameters.")

        st.markdown("**Benefits of creating a database:**")
        st.markdown("- Separate vector store and index")
        st.  markdown("- Custom hyperparameters")
        st.markdown("- Independent query history")
        st.markdown("- Persistent annotations")

        if st.button("Create New Database", type="primary", use_container_width=True):
            go_to_stage(2)


def load_database(db_id: str) -> None:
    """Load a database and navigate to Stage 3."""
    db_config = state.db_manager.get_database(db_id)
    if db_config is None:
        st.error(f"Database {db_id} not found")
        return

    state.current_db_id = db_id

    # Save last used database ID
    save_last_database_id(db_id)

    # Load pipeline
    with st.spinner(f"Loading database '{db_config.name}'..."):
        state.pipeline = load_pipeline_for_db(db_config)

    # Don't load agent yet - it will be loaded on-demand when LLM is needed
    state.agent = None

    # Load query history
    state.query_history = state.db_manager.get_query_history(db_id)

    go_to_stage(3)


def delete_database(db_id: str) -> None:
    """Delete a database after confirmation."""
    db_config = state.db_manager.get_database(db_id)
    if db_config is None:
        return

    if state.current_db_id == db_id:
        st.error("Cannot delete the currently loaded database.")
        return

    # Confirmation dialog using session state
    if f"confirm_delete_{db_id}" not in state:
        state[f"confirm_delete_{db_id}"] = False

    if not state[f"confirm_delete_{db_id}"]:
        if st.button(f"Confirm delete '{db_config.name}'?", key=f"confirm_{db_id}"):
            state[f"confirm_delete_{db_id}"] = True
            st.rerun()
    else:
        col1, col2 = st.columns(2)
        with col1:
            if st.button("⚠️ Yes, delete permanently", key=f"yes_{db_id}", type="primary"):
                if state.db_manager.delete_database(db_id):
                    st.success(f"Database '{db_config.name}' deleted!")
                    time.sleep(1)
                    del state[f"confirm_delete_{db_id}"]
                    st.rerun()
        with col2:
            if st.button("Cancel", key=f"cancel_{db_id}"):
                del state[f"confirm_delete_{db_id}"]
                st.rerun()


# =============================================================================
# Stage 2: Create New Database
# =============================================================================

def render_stage_2() -> None:
    """Render Stage 2: Create new database page."""
    st.title("➕ Create New Database")
    st.markdown("Configure hyperparameters for your new database")

    st.divider()

    # Form for creating database
    with st.form("create_database_form"):
        st.subheader("Basic Information")

        col1, col2 = st.columns(2)
        with col1:
            name = st.text_input(
                "Database Name *",
                placeholder="e.g., Policy Documents 2024",
                help="A descriptive name for this database"
            )
        with col2:
            description = st.text_input(
                "Description",
                placeholder="Optional description",
                help="Additional context about this database"
            )

        st.subheader("Embedding Model")
        embedding_model = st.selectbox(
            "Embedding Model",
            options=list(EMBEDDING_MODELS.keys()),
            format_func=lambda x: EMBEDDING_MODELS[x],
            index=0,
            help="Model for generating document embeddings"
        )

        st.subheader("Chunking Strategy")
        col1, col2 = st.columns(2)

        with col1:
            chunking_strategy = st.selectbox(
                "Strategy",
                options=list(CHUNKING_STRATEGIES.keys()),
                format_func=lambda x: x.title(),
                index=0,
                help="How documents are split into chunks"
            )

        with col2:
            chunk_size = st.slider(
                "Chunk Size (tokens)",
                min_value=128,
                max_value=2048,
                value=512,
                step=64,
                help="Size of document chunks"
            )

        chunk_overlap = st.slider(
            "Chunk Overlap (tokens)",
            min_value=0,
            max_value=256,
            value=50,
            step=10,
            help="Overlap between chunks"
        )

        st.subheader("Features")
        use_enhanced = st.checkbox(
            "Use Enhanced Pipeline",
            value=True,
            help="Enable query expansion, reranking, and caching"
        )

        st.divider()

        col1, col2 = st.columns(2)
        with col1:
            submitted = st.form_submit_button("Create Database", type="primary", use_container_width=True)
        with col2:
            cancelled = st.form_submit_button("Cancel", use_container_width=True)

        if cancelled:
            go_to_stage(1)

        if submitted:
            if not name:
                st.error("Database name is required!")
                return

            create_database(name, description, embedding_model, chunking_strategy, chunk_size, chunk_overlap, use_enhanced)


def create_database(
    name: str,
    description: str,
    embedding_model: str,
    chunking_strategy: str,
    chunk_size: int,
    chunk_overlap: int,
    use_enhanced: bool,
) -> None:
    """Create a new database."""
    try:
        with st.spinner(f"Creating database '{name}'..."):
            db_config = state.db_manager.create_database(
                name=name,
                embedding_model=embedding_model,
                chunking_strategy=chunking_strategy,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
                use_enhanced=use_enhanced,
                description=description,
            )

        st.success(f"Database '{name}' created successfully!")
        st.info(f"Database ID: {db_config.db_id}")

        time.sleep(1)
        load_database(db_config.db_id)

    except Exception as e:
        st.error(f"Failed to create database: {e}")


# =============================================================================
# Stage 3: Database Overview
# =============================================================================

def render_stage_3() -> None:
    """Render Stage 3: Database overview page."""
    if state.current_db_id is None:
        go_to_stage(1)
        return

    db_config = state.db_manager.get_database(state.current_db_id)
    if db_config is None:
        go_to_stage(1)
        return

    stats = state.db_manager.get_database_stats(state.current_db_id)

    # Header with database info
    col1, col2 = st.columns([4, 1])
    with col1:
        st.title(f"📊 {db_config.name}")
    with col2:
        if st.button("🔙 Back", use_container_width=True):
            reset_database_state()
            go_to_stage(1)

    st.divider()

    # Statistics
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        if state.pipeline:
            pipeline_stats = state.pipeline.get_stats()
            st.metric("Documents", pipeline_stats.get("indexed_documents", 0))
            vector_stats = pipeline_stats.get("vector_store", {})
            st.metric("Chunks", vector_stats.get("count", 0))

    with col2:
        st.metric("Queries", stats["query_count"] if stats else 0)
        st.metric("Status", "✅ Ready" if stats and stats["has_index"] else "⚠️ No Index")

    with col3:
        st.metric("Embedding", db_config.embedding_model[:15])
        st.metric("Strategy", db_config.chunking_strategy.title())

    with col4:
        st.metric("Chunk Size", db_config.chunk_size)
        st.metric("Enhanced", "Yes" if db_config.use_enhanced else "No")

    st.divider()

    # Indexed documents list
    st.subheader("📄 Indexed Documents")
    if state.pipeline and state.pipeline.indexed_docs:
        for doc_path in sorted(state.pipeline.indexed_docs):
            st.caption(f"  • {Path(doc_path).name}")
    else:
        st.info("No documents indexed yet.")

    st.divider()

    # Document indexing section
    st.subheader("📥 Index Documents")

    # File uploader for PDFs
    uploaded_files = st.file_uploader(
        "Upload PDF documents to index",
        type=["pdf"],
        accept_multiple_files=True,
        help="Select one or more PDF files to add to the database"
    )

    col1, col2, col3 = st.columns(3)
    with col1:
        index_button = st.button("📇 Index Uploaded Files", type="primary", use_container_width=True)
    with col2:
        if st.button("🔄 Refresh Index", use_container_width=True):
            # Reload the pipeline to refresh index info
            db_config = state.db_manager.get_database(state.current_db_id)
            state.pipeline = load_pipeline_for_db(db_config)
            st.success("Index refreshed!")
            time.sleep(0.5)
            st.rerun()
    with col3:
        pass

    # Handle indexing
    if index_button and uploaded_files:
        index_uploaded_files(uploaded_files)

    st.divider()

    # Action buttons
    col1, col2 = st.columns(2)
    with col1:
        if st.button("🔍 Start Querying", type="primary", use_container_width=True):
            go_to_stage(4)
    with col2:
        pass


def index_uploaded_files(uploaded_files) -> None:
    """Index uploaded PDF files into the current database."""
    if not uploaded_files or state.pipeline is None:
        return

    import tempfile
    from pathlib import Path

    # Create a temporary directory for uploaded files
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir_path = Path(tmpdir)
        pdf_paths = []

        # Save uploaded files to temp directory
        with st.spinner(f"Saving {len(uploaded_files)} file(s)..."):
            for uploaded_file in uploaded_files:
                file_path = tmpdir_path / uploaded_file.name
                with open(file_path, "wb") as f:
                    f.write(uploaded_file.getbuffer())
                pdf_paths.append(file_path)
                st.caption(f"  • {uploaded_file.name}")

        # Index the documents
        with st.spinner("Indexing documents..."):
            try:
                stats = state.pipeline.index_documents(
                    pdf_paths,
                    force_reindex=False,
                )

                # Save index metadata
                db_path = state.db_manager.get_database_path(state.current_db_id)
                if db_path:
                    state.pipeline.save_index(str(db_path / "rag_index.json"))

                # Show results
                st.success(f"✅ Indexing complete!")
                st.info(f"  • Parsed: {stats['parsed']} documents")
                st.info(f"  • Chunks: {stats['chunked']}")
                st.info(f"  • Embedded: {stats['embedded']} chunks")

                if stats['errors']:
                    st.warning(f"  • Errors: {len(stats['errors'])}")
                    for error in stats['errors']:
                        st.caption(f"    - {error}")

                # Reload pipeline to update stats
                time.sleep(1)
                st.rerun()

            except Exception as e:
                st.error(f"❌ Indexing failed: {str(e)}")
                import traceback
                st.error(traceback.format_exc())


# =============================================================================
# Stage 4: Query Interface
# =============================================================================

def render_stage_4() -> None:
    """Render Stage 4: Query interface."""
    if state.current_db_id is None or state.pipeline is None:
        go_to_stage(1)
        return

    db_config = state.db_manager.get_database(state.current_db_id)
    if db_config is None:
        go_to_stage(1)
        return

    # Header
    col1, col2, col3 = st.columns([3, 1, 1])
    with col1:
        st.title(f"🔍 {db_config.name}")
    with col2:
        if st.button("📊 Overview", use_container_width=True):
            go_to_stage(3)
    with col3:
        if st.button("🔙 Back", use_container_width=True):
            reset_database_state()
            go_to_stage(1)

    st.divider()

    # Query interface
    st.subheader("💬 Query Database")

    # Show replayed query info if applicable
    if state.current_query and state.current_results:
        st.info(f"📝 **Current Query:** {state.current_query}")

    # Query input
    query = st.text_area(
        "Enter your question (long prompts supported)",
        value=state.current_query,
        height=100,
        placeholder="e.g., What are the provisions for tariff elimination in Chapter 3? How do these compare to the exceptions listed in Article 5?",
        help="You can write detailed questions with context. The more specific, the better the results.",
        key="query_input_stage4"
    )

    col1, col2, col3 = st.columns([1, 1, 1])

    with col1:
        score_threshold = st.slider(
            "Score Threshold",
            min_value=0.0,
            max_value=1.0,
            value=0.3,
            step=0.05,
            help="Minimum similarity score to include in results"
        )

    with col2:
        top_k = st.slider(
            "Top K Results",
            min_value=1,
            max_value=20,
            value=5,
            help="Number of results to retrieve"
        )

    with col3:
        hybrid_alpha = st.slider(
            "Hybrid Alpha (Vector Weight)",
            min_value=0.0,
            max_value=1.0,
            value=0.5,
            step=0.1,
            help="Weight for vector search (0=BM25 only, 1=Vector only, 0.5=equal weight)"
        )
        bypass_cache = st.checkbox(
            "Bypass cache",
            value=False,
            help="Skip cache and execute fresh query"
        )

    col1, col2, col3 = st.columns([1, 1, 2])
    with col1:
        submit = st.button("🔍 Search", type="primary", use_container_width=True)
    with col2:
        if st.button("🧹 Clear", use_container_width=True):
            state.current_query = ""
            state.current_results = None
            state.llm_response = None
            state.llm_prompt = None
            state.editable_prompt = None
            st.rerun()

    # Query history section
    with st.expander("📜 Query History (click to expand)", expanded=False):
        if state.query_history:
            for i, record in enumerate(reversed(state.query_history[-10:]), 1):
                col1, col2 = st.columns([4, 1])
                with col1:
                    st.caption(f"{i}. {record.query[:60]}{'...' if len(record.query) > 60 else ''}")
                    st.caption(f"   ⏰ {record.timestamp[:19]} • 📊 {record.num_results} results")
                with col2:
                    if st.button("🔄 Replay", key=f"replay_{record.query_id}", use_container_width=True):
                        replay_query(record)
        else:
            st.info("No query history yet.")

    # Handle query
    if submit and query:
        state.current_query = query
        execute_query(query, top_k, score_threshold, bypass_cache, hybrid_alpha)

    # Display results
    if state.current_results:
        display_query_results()

        st.divider()

        # API Key input section
        with st.expander("🔑 API Key Configuration", expanded=not has_api_key()):
            st.caption("Enter your API key to enable LLM features. The key is stored only for this session.")

            # Check if env vars are set
            has_zhipu_key = bool(os.getenv("ZHIPU_API_KEY"))
            has_openai_key = bool(os.getenv("OPENAI_API_KEY"))

            if has_zhipu_key or has_openai_key:
                if has_zhipu_key:
                    st.success("✅ Zhipu AI key detected in environment")
                if has_openai_key:
                    st.success("✅ OpenAI key detected in environment")
                st.caption("You can override it by entering a key below:")

            # API key type selector
            col1, col2 = st.columns([1, 2])
            with col1:
                api_key_type = st.selectbox(
                    "API Provider",
                    options=["zhipu", "openai"],
                    index=0 if state.api_key_type == "zhipu" else 1,
                    format_func=lambda x: "Zhipu AI (GLM)" if x == "zhipu" else "OpenAI (GPT)",
                    help="Choose your LLM provider"
                )
                if api_key_type != state.api_key_type:
                    state.api_key_type = api_key_type
                    state.agent = None  # Reset agent to reload with new platform

            with col2:
                placeholder = "sk-xxxxxxxxxxxxxxxxxxxxx"
                if api_key_type == "zhipu":
                    help_text = "Get your API key from https://open.bigmodel.cn/"
                else:
                    help_text = "Get your API key from https://platform.openai.com/"

                api_key_input = st.text_input(
                    "API Key",
                    value=state.user_api_key if state.api_key_type == api_key_type else "",
                    type="password",
                    placeholder=placeholder,
                    help=help_text,
                    key=f"api_key_input_{api_key_type}"
                )

        # Update session state if changed
        if api_key_input and api_key_input != state.user_api_key:
            state.user_api_key = api_key_input
            # Reset agent to force reload with new key
            state.agent = None
            st.success(f"API key updated for {api_key_type.upper()}! Agent will be loaded on next query.")
            time.sleep(0.5)
            st.rerun()

        # LLM generation section (only show if results exist)
        if has_api_key():
            st.divider()
            st.subheader("🤖 Generate LLM Answer")

            # Show info about which results will be used
            record = state.current_results
            results = record.results
            good_count = sum(1 for r in results if record.annotations.get(r.get("id", r.get("chunk_id", ""))) is True)
            bad_count = sum(1 for r in results if record.annotations.get(r.get("id", r.get("chunk_id", ""))) is False)
            will_use = len(results) - bad_count

            if bad_count > 0:
                st.info(f"📊 Will use {will_use} results for LLM context ({bad_count} excluded)")
            else:
                st.info(f"📊 Will use {will_use} results for LLM context")

            # Build the prompt if not already built
            if state.editable_prompt is None and state.llm_response is None:
                state.editable_prompt = build_llm_prompt(record, results)

            # Show editable prompt preview
            st.markdown("**📝 Preview and Edit the Query to LLM:**")
            st.caption("You can edit the prompt below before sending it to the LLM. The prompt includes your query and the retrieved context.")
            edited_prompt = st.text_area(
                "Edit the prompt that will be sent to LLM",
                value=state.editable_prompt if state.editable_prompt else "",
                height=300,
                key="editable_prompt_input",
                help="This prompt includes your question and the retrieved document context. Feel free to modify it before sending to the LLM."
            )

            # Show models based on API provider (for LLM generation)
            if state.api_key_type == "zhipu":
                available_models = ZHIPU_MODELS
            else:
                available_models = OPENAI_MODELS

            model_type = st.selectbox(
                "LLM Model",
                options=list(available_models.keys()),
                format_func=lambda x: available_models[x],
                index=0,
                disabled=not has_api_key(),
                help="Select model for LLM generation (requires API key)"
            )

            # Update the editable prompt if user changes it
            if edited_prompt != state.editable_prompt:
                state.editable_prompt = edited_prompt

            # Generate button
            col1, col2 = st.columns([1, 1])
            with col1:
                generate = st.button("✨ Generate Answer", type="primary", use_container_width=True)
            with col2:
                if st.button("🧹 Clear Answer", use_container_width=True):
                    state.llm_response = None
                    state.llm_prompt = None
                    state.editable_prompt = None
                    st.rerun()

            # Handle generate
            if generate:
                generate_llm_answer(model_type, state.editable_prompt)

    # Display LLM response
    if state.llm_response:
        st.divider()
        st.subheader("🤖 LLM Answer")
        st.markdown(state.llm_response)

        # Show raw prompt in expandable section
        with st.expander("📝 Show raw prompt sent to LLM", expanded=False):
            st.caption("This is the exact prompt with context that was sent to the LLM:")
            st.text_area(
                "Raw Prompt",
                value=state.llm_prompt,
                height=400,
                key="raw_prompt_display",
                label_visibility="collapsed"
            )


def execute_query(
    query: str,
    top_k: int,
    score_threshold: float,
    bypass_cache: bool = False,
    hybrid_alpha: float = 0.5,
) -> None:
    """Execute a query and store results (without LLM)."""
    # Reset previous LLM state
    state.llm_response = None
    state.llm_prompt = None
    state.editable_prompt = None

    # Store the hybrid alpha value in session state
    state.current_hybrid_alpha = hybrid_alpha

    with st.spinner(f"Searching: '{query[:50]}...'"):
        start_time = time.time()

        try:
            # Set the hybrid alpha value on the pipeline
            if hasattr(state.pipeline, 'hybrid_alpha'):
                state.pipeline.hybrid_alpha = hybrid_alpha
                # Re-initialize hybrid searcher with new alpha
                if state.pipeline.hybrid_searcher:
                    state.pipeline.hybrid_searcher.alpha = hybrid_alpha

            # Query the pipeline (returns all results with converted similarity scores)
            results = state.pipeline.query(
                query,
                top_k=top_k,
                method="hybrid",
                bypass_cache=bypass_cache,
                hybrid_alpha=hybrid_alpha,
            )

            query_time = time.time() - start_time

            # Create query record with all results
            query_id = str(uuid.uuid4())[:8]
            record = QueryRecord(
                query_id=query_id,
                query=query,
                timestamp=datetime.now().isoformat(),
                num_results=len(results),
                query_time=query_time,
                score_threshold=score_threshold,
                results=results,
                annotations={},
            )

            # Save to database history
            state.db_manager.save_query_record(state.current_db_id, record)

            # Update session state
            state.query_history.append(record)
            state.current_results = record

        except Exception as e:
            st.error(f"❌ Error during query: {str(e)}")
            import traceback
            st.error(traceback.format_exc())


def generate_llm_answer(model_type: str, custom_prompt: str = None) -> None:
    """Generate LLM answer from the current filtered results using a custom prompt."""
    if state.current_results is None:
        st.error("No query results to use. Please run a query first.")
        return

    if not custom_prompt:
        st.error("No prompt provided. Please enter a prompt first.")
        return

    with st.spinner("Generating LLM answer..."):
        try:
            # Determine API provider and get API key
            api_provider = state.get("api_key_type", "zhipu")

            # Get API key from session state or environment
            if state.get("user_api_key"):
                api_key = state.user_api_key
            elif api_provider == "zhipu":
                api_key = os.getenv("ZHIPU_API_KEY") or os.getenv("OPENAI_API_KEY")
            else:  # openai
                api_key = os.getenv("OPENAI_API_KEY")

            if not api_key:
                raise ValueError("API key not found")

            # Load agent with selected model
            if state.agent is None or model_type != getattr(state, "_last_model", None) or api_provider != getattr(state, "_last_provider", None):
                state.agent = load_agent_for_pipeline(state.pipeline, model_type, api_key, api_provider)
                state._last_model = model_type
                state._last_provider = api_provider

            # Store the prompt for display
            state.llm_prompt = custom_prompt

            # Use the custom prompt directly with the agent
            response = state.agent.agent.step(custom_prompt)
            answer = response.msg.content

            state.llm_response = answer

            # Save the LLM response to the database record
            if state.current_results:
                state.current_results.llm_response = answer
                state.db_manager.update_llm_response(
                    state.current_db_id,
                    state.current_results.query_id,
                    answer
                )

        except ValueError as e:
            if "API key" in str(e):
                state.llm_response = None
                st.warning("⚠️ LLM features require an API key. Please enter your API key above or set `ZHIPU_API_KEY` or `OPENAI_API_KEY` in your `.env` file.")
            else:
                raise
        except Exception as e:
            st.error(f"❌ Error generating LLM answer: {str(e)}")
            import traceback
            st.error(traceback.format_exc())


def build_llm_prompt(record: QueryRecord, results: list) -> str:
    """Build the LLM prompt from query results."""
    query = record.query

    # Filter out results marked as "not good" for LLM context
    results_for_llm = []
    for result in results:
        result_id = result.get("id", result.get("chunk_id", ""))
        annotation = record.annotations.get(result_id)
        # Include result if: not annotated, or marked as good
        if annotation is None or annotation is True:
            results_for_llm.append(result)

    # Build the prompt with context
    context_parts = []
    for i, result in enumerate(results_for_llm if results_for_llm else results, 1):
        content = result.get("content", "")
        metadata = result.get("metadata", {})
        source = metadata.get("source", "Unknown")
        section = metadata.get("section_title", "Unknown")
        part = f"[Source {i}: {source} - {section}]\n{content}\n"
        context_parts.append(part)

    context = "\n".join(context_parts)
    prompt = f"""Question: {query}

Relevant Context from Policy Documents:
{context}

Please answer the question using only the context provided above. Follow the guidelines in your system prompt regarding citations, objectivity, and admitting when information is insufficient.

Answer:"""

    return prompt


def replay_query(record: QueryRecord) -> None:
    """Replay a query from history."""
    state.current_query = record.query
    state.current_results = record
    # Restore LLM response if it exists
    state.llm_response = record.llm_response
    state.llm_prompt = None
    # Rebuild the editable prompt for the replayed query
    state.editable_prompt = build_llm_prompt(record, record.results)
    st.rerun()


def display_query_results() -> None:
    """Display query results with annotation buttons."""
    if state.current_results is None:
        return

    results = state.current_results.results
    record = state.current_results

    st.divider()
    st.subheader(f"📋 Found {len(results)} Results")
    # Get the current hybrid alpha from session state (default 0.5)
    current_alpha = getattr(state, 'current_hybrid_alpha', 0.5)
    st.caption(f"Query time: {record.query_time:.3f}s | Threshold: {record.score_threshold} | Hybrid Alpha: {current_alpha:.1f} (Vector: {current_alpha*100:.0f}%, BM25: {(1-current_alpha)*100:.0f}%)")

    # Show annotation summary
    good_count = sum(1 for r in results if record.annotations.get(r.get("id", r.get("chunk_id", ""))) is True)
    bad_count = sum(1 for r in results if record.annotations.get(r.get("id", r.get("chunk_id", ""))) is False)
    unannotated_count = len(results) - good_count - bad_count

    # Show threshold summary
    def get_result_score(r):
        """Get the score from a result (combined_score, score, or rerank_score)."""
        return r.get("combined_score", r.get("score", r.get("rerank_score", 0)))

    below_threshold_count = sum(1 for r in results if get_result_score(r) < record.score_threshold)
    if below_threshold_count > 0:
        st.info(f"📊 Score: {len(results) - below_threshold_count} results at or above threshold ({below_threshold_count} below)")

    if bad_count > 0:
        st.info(f"📊 Annotations: {good_count} good, {bad_count} excluded from LLM, {unannotated_count} unannotated")
    elif good_count > 0:
        st.info(f"📊 Annotations: {good_count} marked as good, {unannotated_count} unannotated")
    else:
        st.caption(f"💡 Tip: Mark results as 'Good' or 'Not Good' to control which context is sent to the LLM")

    if not results:
        st.info("No results found. Try a different query.")
        return

    for i, result in enumerate(results, 1):
        result_id = result.get("id", result.get("chunk_id", str(i)))
        # Use combined_score for hybrid search, score for vector/BM25
        score = result.get("combined_score", result.get("score", result.get("rerank_score", 0.0)))
        content = result.get("content", "")
        metadata = result.get("metadata", {})

        # Check if result is below threshold
        is_below_threshold = score < record.score_threshold

        with st.expander(
            f"**Result {i}** - Score: {score:.4f} {'⚠️ Below Threshold' if is_below_threshold else '✓'}",
            expanded=(i <= 2)
        ):
            # Show warning if below threshold
            if is_below_threshold:
                st.warning(f"⚠️ This result is below the threshold ({record.score_threshold:.2f})")

            # Annotation buttons
            annotation = record.annotations.get(result_id)

            # Show warning if result is excluded from LLM
            if annotation is False:
                st.warning("⚠️ This result is excluded from LLM context (marked as 'Not Good')")

            col1, col2 = st.columns([1, 1])

            with col1:
                if st.button(
                    "👍 Good",
                    key=f"good_{result_id}",
                    use_container_width=True,
                    type="primary" if annotation is True else "secondary"
                ):
                    update_annotation(result_id, True)

            with col2:
                if st.button(
                    "👎 Not Good",
                    key=f"bad_{result_id}",
                    use_container_width=True,
                    type="primary" if annotation is False else "secondary"
                ):
                    update_annotation(result_id, False)

            # Score bar with color indication
            normalized_score = max(0.0, min(1.0, score))
            st.progress(normalized_score)
            if is_below_threshold:
                st.caption("🔴 Score below threshold")

            # Display detailed scores if available
            score_details = []
            if "combined_score" in result:
                score_details.append(f"Combined: {result['combined_score']:.4f}")
            if "vector_score" in result:
                score_details.append(f"Vector: {result['vector_score']:.4f}")
            if "bm25_score" in result:
                score_details.append(f"BM25: {result['bm25_score']:.4f}")
            if "rerank_score" in result:
                score_details.append(f"Rerank: {result['rerank_score']:.4f}")
            if "score" in result and "combined_score" not in result:
                score_details.append(f"Score: {result['score']:.4f}")

            if score_details:
                st.caption("📊 Scores: " + " | ".join(score_details))

            # Content
            st.text_area(
                "Content",
                content,
                height=150,
                key=f"content_{result_id}",
                label_visibility="collapsed"
            )

            # Metadata
            if metadata:
                st.json(metadata)


def update_annotation(result_id: str, is_good: bool) -> None:
    """Update annotation for a result."""
    if state.current_results is None:
        return

    # Update in current record
    state.current_results.annotations[result_id] = is_good

    # Update in database
    state.db_manager.update_annotation(
        state.current_db_id,
        state.current_results.query_id,
        result_id,
        is_good,
    )

    # Show feedback message
    if is_good:
        st.toast("✅ Marked as Good - will be included in LLM context")
    else:
        st.toast("⚠️ Marked as Not Good - will be excluded from LLM context")

    st.rerun()


# =============================================================================
# Main Application
# =============================================================================

def main() -> None:
    """Main application."""
    init_session_state()

    # Auto-load database if last used database exists
    if state.current_db_id and state.pipeline is None:
        db_config = state.db_manager.get_database(state.current_db_id)
        if db_config:
            # Database still exists, auto-load it and go to query page
            with st.spinner(f"Loading last used database '{db_config.name}'..."):
                state.pipeline = load_pipeline_for_db(db_config)
                state.query_history = state.db_manager.get_query_history(state.current_db_id)
            go_to_stage(4)  # Go directly to query page
        else:
            # Database no longer exists, clear the ID
            state.current_db_id = None

    # Route to appropriate stage
    if state.stage == 1:
        render_stage_1()
    elif state.stage == 2:
        render_stage_2()
    elif state.stage == 3:
        render_stage_3()
    elif state.stage == 4:
        render_stage_4()
    else:
        go_to_stage(1)


if __name__ == "__main__":
    main()
