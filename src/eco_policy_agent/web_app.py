"""
Streamlit Web App for Eco-Policy-Agent
=======================================
A clean 4-page app for managing RAG databases over policy/economic PDFs.

Pages:
  1. Home        — list & select databases
  2. New DB      — create a database with custom settings
  3. Database    — view info, upload & index PDFs
  4. Ask         — search documents & get AI answers
"""

import os
import tempfile
import time
import traceback
import uuid
from datetime import datetime
from pathlib import Path

import streamlit as st
from streamlit import session_state as ss

from langchain_community.chat_models import ChatZhipuAI
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable

try:
    from langchain_openai import ChatOpenAI as _ChatOpenAI
except ImportError:
    _ChatOpenAI = None  # type: ignore[assignment,misc]

try:
    from langchain_google_genai import ChatGoogleGenerativeAI as _ChatGemini
except ImportError:
    _ChatGemini = None  # type: ignore[assignment,misc]

from eco_policy_agent.rag.chunker import ChunkingStrategy
from eco_policy_agent.rag.database_manager import (
    DatabaseConfig,
    DatabaseManager,
    QueryRecord,
)
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline
from eco_policy_agent.rag.pipeline import RAGPipeline

# ── Page config ───────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="Eco-Policy Agent",
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Option maps ───────────────────────────────────────────────────────────────

EMBEDDING_MODELS = {
    "all-MiniLM-L6-v2": "MiniLM-L6  —  fast, 80 MB",
    "all-mpnet-base-v2": "MPNet-Base  —  higher quality, 420 MB",
    "paraphrase-multilingual-MiniLM-L12-v2": "Multilingual MiniLM  —  120 MB",
    "e5-base-v2": "E5-Base  —  retrieval-tuned, 420 MB",
}
CHUNKING_STRATEGIES = {
    "hierarchical": "Hierarchical  (recommended)",
    "fixed_size": "Fixed Size",
    "semantic": "Semantic",
    "hybrid": "Hybrid",
}
LLM_MODELS = {
    "zhipu": {
        "glm-4-air": "GLM-4 Air",
        "glm-4": "GLM-4",
        "glm-3-turbo": "GLM-3 Turbo",
        "glm-4-plus": "GLM-4 Plus",
    },
    "openai": {
        "gpt-5.4": "GPT-5.4",
        "gpt-4o": "GPT-4o",
        "gpt-4-turbo": "GPT-4 Turbo",
        "gpt-3.5-turbo": "GPT-3.5 Turbo",
        "gpt-4": "GPT-4",
    },
    "gemini": {
        "gemini-2.5-flash": "Gemini 2.5 Flash",
        "gemini-2.5-pro": "Gemini 2.5 Pro",
        "gemini-2.0-flash": "Gemini 2.0 Flash",
        "gemini-1.5-pro": "Gemini 1.5 Pro",
    },
}

_SYSTEM_PROMPT = (
    "You are a specialized policy analyst. Answer using ONLY the provided context. "
    "Cite article numbers and section titles. Admit when context is insufficient. "
    "Be objective, factual, and structured."
)

# ── Session helpers ───────────────────────────────────────────────────────────

_DEFAULTS: dict = {
    "page": "home",
    "db_id": None,
    "pipeline": None,
    "llm_chain": None,
    "results": None,
    "query_text": "",
    "answer": None,
    "answer_prompt": None,
    "provider": "gemini",
    "api_key": "",
    "model": "",
    "query_history": [],
}


def _init() -> None:
    """Set defaults for any missing session-state keys."""
    for k, v in _DEFAULTS.items():
        if k not in ss:
            ss[k] = v
    if "db_manager" not in ss:
        ss.db_manager = DatabaseManager()


def _go(page: str) -> None:
    ss.page = page
    st.rerun()


def _reset_db() -> None:
    for k in ("db_id", "pipeline", "llm_chain", "results",
              "query_text", "answer", "answer_prompt"):
        ss[k] = _DEFAULTS[k]
    ss.query_history = []


def _has_key() -> bool:
    return bool(
        ss.api_key
        or os.getenv("ZHIPU_API_KEY")
        or os.getenv("OPENAI_API_KEY")
        or os.getenv("GOOGLE_API_KEY")
    )


# ── Pipeline / LLM factories ─────────────────────────────────────────────────

@st.cache_resource
def _load_pipeline(db_config: DatabaseConfig) -> RAGPipeline:
    """Load (or create) the RAG pipeline for *db_config*."""
    db_path = DatabaseManager().get_database_path(db_config.db_id)
    if db_path is None:
        raise ValueError(f"Database {db_config.db_id} not found")
    kwargs = dict(
        embedding_model=db_config.embedding_model,
        vector_db_path=str(db_path / "chroma_db"),
        collection_name="policy_documents",
        chunking_strategy=ChunkingStrategy(db_config.chunking_strategy),
        chunk_size=db_config.chunk_size,
        chunk_overlap=db_config.chunk_overlap,
    )
    pipeline = (
        EnhancedRAGPipeline(**kwargs, use_cache=True)
        if db_config.use_enhanced
        else RAGPipeline(**kwargs)
    )
    index_path = db_path / "rag_index.json"
    if index_path.exists():
        try:
            pipeline.load_index(str(index_path))
        except Exception as exc:
            print(f"Warning: failed to load index – {exc}")
    return pipeline


def _build_llm_chain(model: str, api_key: str, provider: str) -> Runnable:
    """Build an LCEL chain: {prompt: str} -> str."""
    prompt_tpl = ChatPromptTemplate.from_messages([
        ("system", _SYSTEM_PROMPT),
        ("human", "{prompt}"),
    ])
    if provider == "zhipu":
        llm = ChatZhipuAI(model=model, api_key=api_key)
    elif provider == "openai":
        if _ChatOpenAI is None:
            raise ImportError("Install langchain-openai:  uv add langchain-openai")
        llm = _ChatOpenAI(model=model, api_key=api_key)
    elif provider == "gemini":
        if _ChatGemini is None:
            raise ImportError("Install langchain-google-genai:  uv add langchain-google-genai")
        llm = _ChatGemini(model=model, google_api_key=api_key)
    else:
        raise ValueError(f"Unknown provider: {provider!r}")
    return prompt_tpl | llm | StrOutputParser()


# ── Sidebar (always visible) ─────────────────────────────────────────────────

def _sidebar() -> None:
    with st.sidebar:
        st.title("📄 Eco-Policy Agent")
        st.caption("RAG system for policy & economic documents")
        st.divider()

        # Navigation
        if st.button("🏠  Home", use_container_width=True):
            _reset_db()
            _go("home")

        # Show current database info when one is loaded
        if ss.db_id:
            cfg = ss.db_manager.get_database(ss.db_id)
            if cfg:
                st.divider()
                st.markdown(f"**Current DB:** {cfg.name}")
                st.caption(f"Model: {cfg.embedding_model}")
                st.caption(f"Strategy: {cfg.chunking_strategy}")

                col1, col2 = st.columns(2)
                if col1.button("📊 Overview", use_container_width=True):
                    _go("database")
                if col2.button("❓ Ask", use_container_width=True):
                    _go("ask")

        # API key section
        st.divider()
        st.markdown("**LLM Settings**")
        _PROVIDERS = ["gemini", "openai", "zhipu"]
        _PROVIDER_LABELS = {"zhipu": "Zhipu AI", "openai": "OpenAI", "gemini": "Google Gemini"}
        provider = st.selectbox(
            "Provider",
            _PROVIDERS,
            index=_PROVIDERS.index(ss.provider) if ss.provider in _PROVIDERS else 0,
            format_func=_PROVIDER_LABELS.get,
            key="sb_provider",
        )
        if provider != ss.provider:
            ss.provider = provider
            ss.llm_chain = None
            ss.model = ""  # reset model when provider changes

        # Model selector
        models = LLM_MODELS[ss.provider]
        current_model = ss.model if ss.model in models else list(models)[0]
        model = st.selectbox(
            "Model",
            list(models),
            index=list(models).index(current_model),
            format_func=models.get,
            key="sb_model",
        )
        if model != ss.model:
            ss.model = model
            ss.llm_chain = None

        # API key
        _ENV_KEYS = {"zhipu": "ZHIPU_API_KEY", "openai": "OPENAI_API_KEY", "gemini": "GOOGLE_API_KEY"}
        env_var = _ENV_KEYS.get(ss.provider, "")
        key_val = st.text_input(
            "API Key",
            type="password",
            value=ss.api_key,
            key="sb_key",
            placeholder=f"Paste key or set {env_var}",
        )
        if key_val != ss.api_key:
            ss.api_key = key_val
            ss.llm_chain = None

        if _has_key():
            st.success("Key set ✓", icon="🔑")
        else:
            st.info("Needed for AI answers", icon="🔑")


# ══════════════════════════════════════════════════════════════════════════════
#  PAGE 1 – Home (database list)
# ══════════════════════════════════════════════════════════════════════════════

def _page_home() -> None:
    st.header("Your Databases")
    st.caption(
        "Each database has its own vector store, chunking settings, and query history. "
        "Create one, upload PDFs, then start asking questions."
    )

    databases = ss.db_manager.list_databases()

    if not databases:
        st.info("No databases yet — click **+ New Database** to create your first one.")
    else:
        for db in databases:
            stats = ss.db_manager.get_database_stats(db.db_id)
            with st.container(border=True):
                left, right = st.columns([4, 1])
                with left:
                    st.subheader(db.name)
                    if db.description:
                        st.caption(db.description)
                    tags = (
                        f"`{db.embedding_model}` · "
                        f"`{db.chunking_strategy}` · "
                        f"Chunk {db.chunk_size}"
                    )
                    if db.use_enhanced:
                        tags += " · `enhanced`"
                    st.markdown(tags)
                    if stats:
                        st.caption(
                            f"Created {stats['created_at'][:10]}  ·  "
                            f"{stats['query_count']} queries  ·  "
                            f"{'Indexed ✓' if stats['has_index'] else 'Not indexed'}"
                        )
                with right:
                    st.write("")  # vertical spacer
                    if st.button("Open", key=f"open_{db.db_id}",
                                 type="primary", use_container_width=True):
                        _open_database(db.db_id)
                    if st.button("Delete", key=f"del_{db.db_id}",
                                 use_container_width=True):
                        ss.db_manager.delete_database(db.db_id)
                        st.rerun()

    st.write("")
    if st.button("＋ New Database", type="primary"):
        _go("new_db")


def _open_database(db_id: str) -> None:
    cfg = ss.db_manager.get_database(db_id)
    if not cfg:
        st.error("Database not found.")
        return
    ss.db_id = db_id
    with st.spinner(f"Loading **{cfg.name}** …"):
        ss.pipeline = _load_pipeline(cfg)
    ss.llm_chain = None
    ss.query_history = ss.db_manager.get_query_history(db_id)
    _go("database")


# ══════════════════════════════════════════════════════════════════════════════
#  PAGE 2 – Create new database
# ══════════════════════════════════════════════════════════════════════════════

def _page_new_db() -> None:
    st.header("Create New Database")
    st.caption(
        "Configure how documents will be split and embedded. "
        "You can always create more databases with different settings later."
    )

    with st.form("create_db"):
        name = st.text_input("Database name *", placeholder="e.g. Trade Agreements 2024")
        description = st.text_input("Description (optional)",
                                    placeholder="e.g. US–Japan digital trade docs")

        st.markdown("##### Embedding & Chunking")
        col1, col2 = st.columns(2)
        embedding_model = col1.selectbox(
            "Embedding model", list(EMBEDDING_MODELS),
            format_func=EMBEDDING_MODELS.get,
        )
        chunking_strategy = col2.selectbox(
            "Chunking strategy", list(CHUNKING_STRATEGIES),
            format_func=CHUNKING_STRATEGIES.get,
        )
        col1, col2 = st.columns(2)
        chunk_size = col1.slider("Chunk size (tokens)", 128, 2048, 512, 64)
        chunk_overlap = col2.slider("Chunk overlap (tokens)", 0, 256, 50, 10)

        use_enhanced = st.toggle(
            "Enhanced pipeline",
            value=True,
            help="Adds query expansion, reranking, and caching for better results.",
        )

        submitted = st.form_submit_button("Create", type="primary", use_container_width=True)

    if submitted:
        if not name.strip():
            st.error("Please enter a database name.")
            return
        try:
            with st.spinner("Creating database…"):
                cfg = ss.db_manager.create_database(
                    name=name.strip(),
                    embedding_model=embedding_model,
                    chunking_strategy=chunking_strategy,
                    chunk_size=chunk_size,
                    chunk_overlap=chunk_overlap,
                    use_enhanced=use_enhanced,
                    description=description.strip(),
                )
            st.success(f"Created **{cfg.name}**")
            time.sleep(0.5)
            _open_database(cfg.db_id)
        except Exception as exc:
            st.error(f"Failed to create database: {exc}")

    if st.button("← Back to Home"):
        _go("home")


# ══════════════════════════════════════════════════════════════════════════════
#  PAGE 3 – Database overview & indexing
# ══════════════════════════════════════════════════════════════════════════════

def _page_database() -> None:
    if not ss.db_id:
        _go("home")
        return
    cfg = ss.db_manager.get_database(ss.db_id)
    if not cfg:
        _go("home")
        return

    st.header(cfg.name)
    if cfg.description:
        st.caption(cfg.description)

    # ── Stats row ─────────────────────────────────────────────────────────
    stats = ss.db_manager.get_database_stats(ss.db_id)
    pipeline_stats = ss.pipeline.get_stats() if ss.pipeline else {}

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Documents", pipeline_stats.get("indexed_documents", 0))
    c2.metric("Chunks", pipeline_stats.get("vector_store", {}).get("count", 0))
    c3.metric("Queries", stats["query_count"] if stats else 0)
    c4.metric("Status", "Ready ✓" if stats and stats["has_index"] else "Empty")

    # ── Indexed documents ─────────────────────────────────────────────────
    st.divider()
    st.subheader("📚 Indexed Documents")

    if ss.pipeline and ss.pipeline.indexed_docs:
        for p in sorted(ss.pipeline.indexed_docs):
            st.markdown(f"- `{Path(p).name}`")
    else:
        st.info("No documents indexed yet. Upload PDFs below to get started.")

    # ── Upload & index ────────────────────────────────────────────────────
    st.divider()
    st.subheader("📤 Upload & Index PDFs")
    st.caption("Upload one or more PDF files. They will be parsed, chunked, embedded, and stored.")

    files = st.file_uploader(
        "Choose PDF files",
        type=["pdf"],
        accept_multiple_files=True,
        label_visibility="collapsed",
    )

    if st.button("Index uploaded files", type="primary",
                 disabled=not files, use_container_width=True):
        _index_files(files)

    # ── Actions ───────────────────────────────────────────────────────────
    st.divider()
    col1, col2 = st.columns(2)
    if col1.button("❓ Start Asking Questions", type="primary", use_container_width=True):
        _go("ask")
    if col2.button("🔄 Refresh", use_container_width=True):
        ss.pipeline = _load_pipeline(cfg)
        st.rerun()


def _index_files(uploaded_files) -> None:
    if not uploaded_files or not ss.pipeline:
        return
    with tempfile.TemporaryDirectory() as tmpdir:
        paths = []
        for f in uploaded_files:
            dest = Path(tmpdir) / f.name
            dest.write_bytes(f.getbuffer())
            paths.append(dest)

        with st.spinner(f"Indexing {len(paths)} file(s) — parsing, chunking, embedding…"):
            try:
                result = ss.pipeline.index_documents(paths)
                db_path = ss.db_manager.get_database_path(ss.db_id)
                if db_path:
                    ss.pipeline.save_index(str(db_path / "rag_index.json"))
                st.success(
                    f"Done — {result['parsed']} docs parsed, "
                    f"{result['chunked']} chunks created, "
                    f"{result['embedded']} embedded."
                )
                if result["errors"]:
                    for err in result["errors"]:
                        st.warning(err)
                time.sleep(0.5)
                st.rerun()
            except Exception as exc:
                st.error(f"Indexing failed: {exc}")
                st.code(traceback.format_exc(), language="text")


# ══════════════════════════════════════════════════════════════════════════════
#  PAGE 4 – Ask questions
# ══════════════════════════════════════════════════════════════════════════════

def _page_ask() -> None:
    if not ss.db_id or not ss.pipeline:
        _go("home")
        return
    cfg = ss.db_manager.get_database(ss.db_id)
    if not cfg:
        _go("home")
        return

    st.header(f"Ask: {cfg.name}")

    # ── Search controls ───────────────────────────────────────────────────
    query = st.text_input(
        "Your question",
        value=ss.query_text,
        placeholder="e.g. What are the digital trade provisions?",
        key="q_input",
    )

    col1, col2 = st.columns([2, 1])
    top_k = col1.slider("Number of results", 1, 20, 5, key="topk")
    score_threshold = col2.slider("Min score", 0.0, 1.0, 0.3, 0.05, key="threshold")

    col_search, col_clear = st.columns(2)
    do_search = col_search.button("🔍 Search", type="primary", use_container_width=True)
    if col_clear.button("Clear results", use_container_width=True):
        ss.results = None
        ss.answer = ss.answer_prompt = None
        ss.query_text = ""
        st.rerun()

    # ── Execute search ────────────────────────────────────────────────────
    if do_search and query.strip():
        ss.query_text = query.strip()
        _run_search(query.strip(), top_k, score_threshold)

    # ── Show results ──────────────────────────────────────────────────────
    if ss.results:
        _show_results(score_threshold)

        # ── Generate AI answer ────────────────────────────────────────────
        st.divider()
        if _has_key():
            st.subheader("🤖 AI Answer")
            record: QueryRecord = ss.results
            good_count = sum(
                1 for r in record.results
                if record.annotations.get(r.get("id", "")) is not False
            )
            st.caption(
                f"Using {good_count} of {len(record.results)} retrieved chunks as context. "
                "Mark results as 'Not useful' above to exclude them."
            )

            with st.expander("View / edit prompt before sending", expanded=False):
                if ss.answer_prompt is None and not ss.answer:
                    ss.answer_prompt = _build_prompt(record)
                edited = st.text_area(
                    "Prompt",
                    value=ss.answer_prompt or _build_prompt(record),
                    height=200,
                    label_visibility="collapsed",
                    key="prompt_edit",
                )
                if edited != ss.answer_prompt:
                    ss.answer_prompt = edited

            c1, c2 = st.columns(2)
            if c1.button("✨ Generate Answer", type="primary", use_container_width=True):
                _generate_answer(ss.model, ss.answer_prompt or _build_prompt(record))
            if c2.button("Clear answer", use_container_width=True):
                ss.answer = ss.answer_prompt = None
                st.rerun()

            if ss.answer:
                st.markdown("---")
                st.markdown(ss.answer)
        else:
            st.info("Enter an API key in the sidebar to generate AI answers from your results.")

    # ── Query history ─────────────────────────────────────────────────────
    with st.expander("📜 Query History", expanded=False):
        if ss.query_history:
            for i, rec in enumerate(reversed(ss.query_history[-10:]), 1):
                col_q, col_btn = st.columns([5, 1])
                col_q.caption(
                    f"**{i}.** {rec.query[:80]}{'…' if len(rec.query) > 80 else ''}  \n"
                    f"{rec.timestamp[:19]} · {rec.num_results} results"
                )
                if col_btn.button("Replay", key=f"rp_{rec.query_id}",
                                  use_container_width=True):
                    ss.query_text = rec.query
                    ss.results = rec
                    ss.answer = rec.llm_response
                    ss.answer_prompt = _build_prompt(rec)
                    st.rerun()
        else:
            st.caption("No queries yet.")


# ── Search helpers ────────────────────────────────────────────────────────────

def _run_search(query: str, top_k: int, threshold: float) -> None:
    ss.answer = ss.answer_prompt = None
    with st.spinner("Searching documents…"):
        try:
            t0 = time.time()
            results = ss.pipeline.query(query, top_k=top_k, method="hybrid")
            record = QueryRecord(
                query_id=str(uuid.uuid4())[:8],
                query=query,
                timestamp=datetime.now().isoformat(),
                num_results=len(results),
                query_time=time.time() - t0,
                score_threshold=threshold,
                results=results,
                annotations={},
            )
            ss.db_manager.save_query_record(ss.db_id, record)
            ss.query_history.append(record)
            ss.results = record
        except Exception as exc:
            st.error(f"Search failed: {exc}")
            st.code(traceback.format_exc(), language="text")


def _show_results(threshold: float) -> None:
    record: QueryRecord = ss.results
    results = record.results

    st.divider()
    st.subheader(f"📋 {len(results)} Results")
    st.caption(f"Search completed in {record.query_time:.2f}s")

    for i, result in enumerate(results, 1):
        rid = result.get("id", str(i))
        score = result.get("final_score") or 0.0
        ann = record.annotations.get(rid)
        is_below = score < threshold

        label = f"**#{i}**  —  score {score:.4f}"
        if is_below:
            label += "  ⚠️ below threshold"
        if ann is False:
            label += "  ❌ excluded"

        with st.expander(label, expanded=(i <= 2 and not is_below)):
            # Relevance bar
            st.progress(min(score, 1.0))

            # Content
            st.markdown(result.get("content", ""))

            # Metadata
            meta = result.get("metadata")
            if meta:
                with st.popover("Metadata"):
                    st.json(meta)

            # Annotation buttons
            c1, c2 = st.columns(2)
            if c1.button(
                "👍 Useful" if ann is not True else "👍 Useful ✓",
                key=f"g_{rid}",
                use_container_width=True,
                type="primary" if ann is True else "secondary",
            ):
                _annotate(rid, True)
            if c2.button(
                "👎 Not useful" if ann is not False else "👎 Not useful ✓",
                key=f"b_{rid}",
                use_container_width=True,
                type="primary" if ann is False else "secondary",
            ):
                _annotate(rid, False)


def _annotate(rid: str, good: bool) -> None:
    if not ss.results:
        return
    ss.results.annotations[rid] = good
    ss.db_manager.update_annotation(ss.db_id, ss.results.query_id, rid, good)
    # Regenerate prompt to reflect new annotations
    ss.answer_prompt = _build_prompt(ss.results)
    st.rerun()


def _build_prompt(record: QueryRecord) -> str:
    """Build the LLM prompt from non-excluded results."""
    keep = [
        r for r in record.results
        if record.annotations.get(r.get("id", "")) is not False
    ]
    if not keep:
        keep = record.results  # fallback: use all if everything excluded

    parts = []
    for i, r in enumerate(keep, 1):
        src = r.get("metadata", {}).get("source", "Unknown")
        sec = r.get("metadata", {}).get("section_title", "Unknown")
        parts.append(
            f"[Source {i}: {src} — {sec}]\n{r.get('content', '')}\n"
        )

    return (
        f"Question: {record.query}\n\n"
        f"Context:\n{''.join(parts)}\n"
        "Answer the question using only the context above. Cite source numbers.\n\n"
        "Answer:"
    )


def _generate_answer(model_name: str, prompt: str) -> None:
    if not prompt.strip():
        st.error("Prompt is empty.")
        return
    with st.spinner("Generating answer…"):
        try:
            provider = ss.provider
            _ENV_KEYS = {"zhipu": "ZHIPU_API_KEY", "openai": "OPENAI_API_KEY", "gemini": "GOOGLE_API_KEY"}
            api_key = ss.api_key or os.getenv(_ENV_KEYS.get(provider, ""))
            if not api_key:
                st.warning(
                    "No API key found. Enter one in the sidebar or set "
                    "`ZHIPU_API_KEY` / `OPENAI_API_KEY` / `GOOGLE_API_KEY` as an environment variable."
                )
                return

            # Rebuild chain only when model/provider changed
            if (
                ss.llm_chain is None
                or model_name != getattr(ss, "_prev_model", None)
                or provider != getattr(ss, "_prev_provider", None)
            ):
                ss.llm_chain = _build_llm_chain(model_name, api_key, provider)
                ss._prev_model = model_name
                ss._prev_provider = provider

            ss.answer_prompt = prompt
            ss.answer = ss.llm_chain.invoke({"prompt": prompt})

            # Persist to history
            if ss.results:
                ss.results.llm_response = ss.answer
                ss.db_manager.update_llm_response(
                    ss.db_id, ss.results.query_id, ss.answer
                )
        except Exception as exc:
            st.error(f"Generation failed: {exc}")
            st.code(traceback.format_exc(), language="text")


# ══════════════════════════════════════════════════════════════════════════════
#  Main
# ══════════════════════════════════════════════════════════════════════════════

_PAGES = {
    "home": _page_home,
    "new_db": _page_new_db,
    "database": _page_database,
    "ask": _page_ask,
}


def main() -> None:
    _init()
    _sidebar()
    _PAGES.get(ss.page, _page_home)()


if __name__ == "__main__":
    main()
