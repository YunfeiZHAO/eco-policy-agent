"""
Command-line interface for the policy document RAG system.
"""

import argparse
import logging
from pathlib import Path

from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

from camel.types import ModelPlatformType, ModelType

from schema_to_workforce.agents.single_agent_workflow import PolicyDocumentAgent
from schema_to_workforce.rag.pipeline import ChunkingStrategy, RAGPipeline

logger = logging.getLogger(__name__)


def index_command(args) -> None:
    """Index PDF documents."""
    logger.info("Initializing RAG pipeline...")

    pipeline = RAGPipeline(
        embedding_model=args.embedding_model,
        vector_db_path=args.vector_db_path,
        collection_name=args.collection_name,
        chunking_strategy=ChunkingStrategy(args.chunking_strategy),
        chunk_size=args.chunk_size,
        chunk_overlap=args.chunk_overlap,
        hybrid_alpha=args.hybrid_alpha,
    )

    # Find PDF files
    if args.input:
        pdf_paths = [Path(p) for p in args.input]
    else:
        # Default to data/raw directory
        raw_dir = Path("data/raw")
        if not raw_dir.exists():
            logger.error("Directory %s does not exist", raw_dir)
            return
        pdf_paths = list(raw_dir.glob("*.pdf"))

    if not pdf_paths:
        logger.warning("No PDF files found to index")
        return

    logger.info("Found %d PDF files", len(pdf_paths))

    # Index documents
    stats = pipeline.index_documents(
        pdf_paths,
        force_reindex=args.force_reindex,
    )

    # Print statistics
    logger.info("\n=== Indexing Statistics ===")
    logger.info("Total documents: %s", stats['total_docs'])
    logger.info("Successfully parsed: %s", stats['parsed'])
    logger.info("Total chunks created: %s", stats['chunked'])
    logger.info("Total embeddings: %s", stats['embedded'])

    if stats['errors']:
        logger.error("Errors: %d", len(stats['errors']))
        for error in stats['errors']:
            logger.error("  - %s", error)

    # Save index metadata
    pipeline.save_index(args.index_metadata)

    logger.info("Indexing complete!")


def query_command(args) -> None:
    """Query the RAG system."""
    logger.info("Loading RAG pipeline...")

    pipeline = RAGPipeline(
        embedding_model=args.embedding_model,
        vector_db_path=args.vector_db_path,
        collection_name=args.collection_name,
        hybrid_alpha=args.hybrid_alpha,
    )

    # Try to load index metadata
    if Path(args.index_metadata).exists():
        pipeline.load_index(args.index_metadata)
    else:
        logger.warning("No index metadata found, assuming indexes exist")

    # Rebuild BM25 index if not already indexed
    if pipeline.bm25_search.bm25 is None and pipeline.vector_store.count() > 0:
        logger.info("Rebuilding BM25 index from vector store...")
        results = pipeline.vector_store.get_all_documents()
        pipeline.bm25_search.index_documents(results)
        pipeline._ensure_retrievers()
        logger.info("BM25 index ready with %d documents", len(results))


    # Initialize agent
    logger.info("Initializing policy agent...")
    agent = PolicyDocumentAgent(
        rag_pipeline=pipeline,
        model_type=getattr(ModelType, args.model_type),
        model_platform=getattr(ModelPlatformType, args.model_platform),
    )

    # Query
    if args.explain:
        # Explain search results
        explanation = agent.explain_search(args.question, top_k=args.top_k)
        print(explanation)
    else:
        # Get answer
        logger.info("=== Answer ===")
        answer = agent.query(
            args.question,
            top_k=args.top_k,
            max_context_length=args.max_context_length,
            method=args.search_method,
        )
        print(answer)


def interactive_command(args) -> None:
    """Interactive query mode."""
    logger.info("Loading RAG pipeline...")

    pipeline = RAGPipeline(
        embedding_model=args.embedding_model,
        vector_db_path=args.vector_db_path,
        collection_name=args.collection_name,
        hybrid_alpha=args.hybrid_alpha,
    )

    # Try to load index metadata
    if Path(args.index_metadata).exists():
        pipeline.load_index(args.index_metadata)
    else:
        logger.warning("No index metadata found")

    # Rebuild BM25 index if not already indexed
    if pipeline.bm25_search.bm25 is None and pipeline.vector_store.count() > 0:
        logger.info("Rebuilding BM25 index from vector store...")
        results = pipeline.vector_store.get_all_documents()
        pipeline.bm25_search.index_documents(results)
        pipeline._build_langchain_retrievers()
        logger.info("BM25 index ready with %d documents", len(results))

    # Initialize agent
    logger.info("Initializing policy agent...")
    agent = PolicyDocumentAgent(
        rag_pipeline=pipeline,
        model_type=getattr(ModelType, args.model_type),
        model_platform=getattr(ModelPlatformType, args.model_platform),
    )

    print("\n=== Interactive Mode ===")
    print("Type your questions about policy documents.")
    print("Commands: /stats, /alpha <value>, /compare, /quit")
    print()

    while True:
        try:
            user_input = input("\nQuestion: ").strip()

            if not user_input:
                continue

            if user_input.lower() in ["/quit", "/exit", "/q"]:
                logger.info("Interactive mode exited")
                break

            if user_input.lower() == "/stats":
                stats = pipeline.get_stats()
                print("\n=== System Statistics ===")
                for key, value in stats.items():
                    print(f"{key}: {value}")
                continue

            if user_input.lower().startswith("/alpha"):
                parts = user_input.split()
                if len(parts) == 2:
                    try:
                        alpha = float(parts[1])
                        agent.set_hybrid_alpha(alpha)
                    except ValueError:
                        logger.warning("Invalid alpha value. Use a number between 0 and 1")
                else:
                    current = agent.rag_pipeline.hybrid_alpha
                    logger.info("Current alpha: %s", current)
                continue

            if user_input.lower() == "/compare":
                logger.info("Comparing search methods...")
                print("\n=== Comparing Search Methods ===")
                print("This will compare hybrid, vector, and BM25 search methods")
                print("Usage: /compare <question>")
                continue

            if user_input.lower().startswith("/compare "):
                question = user_input[9:].strip()
                comparison = agent.compare_search_methods(question)
                print("\n=== Method Comparison ===")
                for method, results in comparison.items():
                    print(f"\n{method.upper()}:")
                    for key, value in results.items():
                        print(f"  {key}: {value}")
                continue

            # Normal query
            logger.info("Processing query: %s", user_input)
            answer = agent.query(user_input, top_k=args.top_k)
            print("\n=== Answer ===\n")
            print(answer)

        except KeyboardInterrupt:
            logger.info("Interrupted by user")
        except Exception as e:
            logger.error("Error processing query: %s", e)


def stats_command(args) -> None:
    """Show system statistics."""
    logger.info("Loading RAG pipeline...")

    pipeline = RAGPipeline(
        vector_db_path=args.vector_db_path,
        collection_name=args.collection_name,
    )

    # Try to load index metadata
    if Path(args.index_metadata).exists():
        pipeline.load_index(args.index_metadata)

    stats = pipeline.get_stats()

    print("\n=== System Statistics ===")
    for key, value in stats.items():
        print(f"\n{key}:")
        if isinstance(value, dict):
            for k, v in value.items():
                print(f"  {k}: {v}")
        else:
            print(f"  {value}")


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Policy Document RAG System",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Index documents
  %(prog)s index -i document.pdf

  # Query documents
  %(prog)s query "What are the data protection provisions?"

  # Interactive mode
  %(prog)s interactive

  # Show statistics
  %(prog)s stats
        """,
    )

    parser.add_argument(
        "--vector-db-path",
        default="data/chroma_db",
        help="Path to vector database",
    )
    parser.add_argument(
        "--collection-name",
        default="policy_documents",
        help="Name of the collection",
    )
    parser.add_argument(
        "--index-metadata",
        default="data/rag_index.json",
        help="Path to index metadata file",
    )
    parser.add_argument(
        "--embedding-model",
        default="all-MiniLM-L6-v2",
        help="Embedding model to use",
    )
    parser.add_argument(
        "--hybrid-alpha",
        type=float,
        default=0.5,
        help="Weight for vector search in hybrid (0-1)",
    )

    subparsers = parser.add_subparsers(dest="command", help="Command to execute")

    # Index command
    index_parser = subparsers.add_parser("index", help="Index PDF documents")
    index_parser.add_argument(
        "-i", "--input",
        nargs="+",
        help="Path(s) to PDF files",
    )
    index_parser.add_argument(
        "--chunking-strategy",
        default="hierarchical",
        choices=["hierarchical", "fixed_size", "semantic", "hybrid"],
        help="Document chunking strategy",
    )
    index_parser.add_argument(
        "--chunk-size",
        type=int,
        default=512,
        help="Target chunk size in tokens",
    )
    index_parser.add_argument(
        "--chunk-overlap",
        type=int,
        default=50,
        help="Overlap between chunks in tokens",
    )
    index_parser.add_argument(
        "--force-reindex",
        action="store_true",
        help="Reindex already processed documents",
    )

    # Query command
    query_parser = subparsers.add_parser("query", help="Query the RAG system")
    query_parser.add_argument(
        "question",
        help="Question to ask",
    )
    query_parser.add_argument(
        "--top-k",
        type=int,
        default=3,
        help="Number of context chunks to retrieve",
    )
    query_parser.add_argument(
        "--max-context-length",
        type=int,
        default=2000,
        help="Maximum context length in characters",
    )
    query_parser.add_argument(
        "--search-method",
        default="hybrid",
        choices=["hybrid", "vector", "bm25"],
        help="Search method to use",
    )
    query_parser.add_argument(
        "--model-type",
        default="GLM_4_AIR",
        choices=["GLM_4_AIR", "GLM_4", "GLM_3_TURBO", "GLM_4_PLUS", "GLM_4_AIRX", "GPT_4O", "GPT_4O_MINI", "GPT_3_5_TURBO"],
        help="LLM model to use for answering",
    )
    query_parser.add_argument(
        "--model-platform",
        default="ZHIPU",
        choices=["ZHIPU", "OPENAI"],
        help="Model platform (ZHIPU for GLM models, OPENAI for GPT models)",
    )
    query_parser.add_argument(
        "--explain",
        action="store_true",
        help="Explain search results instead of getting answer",
    )

    # Interactive command
    interactive_parser = subparsers.add_parser(
        "interactive",
        help="Interactive query mode"
    )
    interactive_parser.add_argument(
        "--top-k",
        type=int,
        default=3,
        help="Number of context chunks to retrieve",
    )
    interactive_parser.add_argument(
        "--model-type",
        default="GLM_4_AIR",
        choices=["GLM_4_AIR", "GLM_4", "GLM_3_TURBO", "GLM_4_PLUS", "GLM_4_AIRX", "GPT_4O", "GPT_4O_MINI", "GPT_3_5_TURBO"],
        help="LLM model to use",
    )
    interactive_parser.add_argument(
        "--model-platform",
        default="ZHIPU",
        choices=["ZHIPU", "OPENAI"],
        help="Model platform (ZHIPU for GLM models, OPENAI for GPT models)",
    )

    # Stats command
    subparsers.add_parser("stats", help="Show system statistics")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    # Execute command
    if args.command == "index":
        index_command(args)
    elif args.command == "query":
        query_command(args)
    elif args.command == "interactive":
        interactive_command(args)
    elif args.command == "stats":
        stats_command(args)


if __name__ == "__main__":
    main()
