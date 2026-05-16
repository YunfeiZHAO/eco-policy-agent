#!/usr/bin/env python3
"""
Simple query script that demonstrates how to query the RAG system.

This script handles the BM25 indexing issue by re-indexing in the same session.
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from dotenv import load_dotenv
load_dotenv()

from eco_policy_agent.rag.pipeline import RAGPipeline
from eco_policy_agent.agents.policy_agent import PolicyDocumentAgent
from camel.types import ModelType, ModelPlatformType


def main():
    """Run a simple query on the indexed document."""

    print("=" * 80)
    print("Eco-Policy-Agent: Simple Query Demo")
    print("=" * 80)

    # Initialize pipeline
    print("\n🔄 Initializing RAG pipeline...")
    pipeline = RAGPipeline(
        embedding_model="all-MiniLM-L6-v2",
        vector_db_path="data/chroma_db",
        collection_name="policy_documents",
    )

    # Check if we have documents indexed
    if pipeline.vector_store.count() == 0:
        print("\n❌ No documents found. Please index first:")
        print("   uv run eco-policy-agent index -i \"your-document.pdf\"")
        return 1

    print(f"✓ Found {pipeline.vector_store.count()} chunks in vector store")

    # Get all chunks from vector store for BM25
    print("\n🔄 Building BM25 index...")
    results = pipeline.vector_store.collection.get()
    documents = []
    for i, doc_id in enumerate(results['ids']):
        metadata = results['metadatas'][i] if results['metadatas'] else {}
        documents.append({
            'id': doc_id,
            'content': results['documents'][i] if results['documents'] else '',
            'metadata': metadata
        })

    # Index for BM25
    pipeline.bm25_search.index_documents(documents)
    print(f"✓ BM25 index ready with {len(documents)} documents")

    # Initialize hybrid searcher
    from eco_policy_agent.rag.hybrid_search import HybridSearcher
    pipeline.hybrid_searcher = HybridSearcher(
        vector_store=pipeline.vector_store,
        bm25_search=pipeline.bm25_search,
        alpha=pipeline.hybrid_alpha,
    )
    print("✓ Hybrid searcher initialized")

    # Mark as indexed so pipeline.query() works
    pipeline.indexed_docs.add("代表treatyaustralia-singapore-digital-economy-agreement.pdf")

    # Initialize agent
    print("\n🔄 Initializing policy agent with GLM-4-Air...")
    try:
        agent = PolicyDocumentAgent(
            rag_pipeline=pipeline,
            model_type=ModelType.GLM_4_AIR,
            model_platform=ModelPlatformType.ZHIPU,
        )
        print("✓ Agent ready")
    except Exception as e:
        print(f"\n❌ Failed to initialize agent: {e}")
        print("\nMake sure your .env file contains ZHIPU_API_KEY")
        return 1

    # Query
    question = "What are the data protection requirements?"
    print(f"\n{'=' * 80}")
    print(f"Question: {question}")
    print(f"{'=' * 80}\n")

    try:
        answer = agent.query(
            question,
            top_k=3,
            max_context_length=2000,
            method="hybrid",
        )

        print("\n" + "=" * 80)
        print("Answer")
        print("=" * 80)
        print(answer)
        print("\n" + "=" * 80)

    except Exception as e:
        print(f"\n❌ Query failed: {e}")
        import traceback
        traceback.print_exc()
        return 1

    print("\n✅ Query completed successfully!")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n\n⚠️  Interrupted by user")
        sys.exit(130)
