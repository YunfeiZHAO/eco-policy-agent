#!/usr/bin/env python3
"""
Complete workflow demonstration with Australia-Singapore Digital Economy Agreement.

This script demonstrates:
1. PDF parsing with structure detection
2. Document chunking
3. Embedding generation
4. Vector storage
5. Hybrid search (vector + BM25)
6. Results comparison
"""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from eco_policy_agent.utils.pdf_parser import PDFParser
from eco_policy_agent.rag.chunker import DocumentChunker, ChunkingStrategy
from eco_policy_agent.rag.embeddings import EmbeddingModel
from eco_policy_agent.rag.vector_store import VectorStore
from eco_policy_agent.rag.bm25 import BM25Search
from eco_policy_agent.rag.hybrid_search import HybridSearcher


def print_section(title):
    """Print a section header."""
    print("\n" + "=" * 80)
    print(f" {title}")
    print("=" * 80)


def demonstrate_workflow():
    """Demonstrate the complete RAG workflow."""

    print_section("RAG System Complete Workflow Demo - Australia-Singapore Agreement")

    # Step 1: Parse PDF
    print_section("Step 1: PDF Parsing with Structure Detection")
    parser = PDFParser(detect_structure=True)

    # Use the Australia-Singapore PDF
    pdf_path = Path("data/raw/代表treatyaustralia-singapore-digital-economy-agreement.pdf")
    if not pdf_path.exists():
        print(f"❌ PDF not found: {pdf_path}")
        return False

    print(f"📄 Parsing: {pdf_path.name}")
    try:
        document = parser.parse(pdf_path)
    except Exception as e:
        print(f"❌ Error parsing PDF: {e}")
        import traceback
        traceback.print_exc()
        return False

    print(f"✓ Document parsed successfully")
    print(f"  - Title: {document.title}")
    print(f"  - Pages: {document.metadata['num_pages']}")
    print(f"  - Sections detected: {len(document.sections)}")
    print(f"  - Full text length: {len(document.full_text):,} characters")

    # Show some sections
    print(f"\n  Sample sections:")
    for i, section in enumerate(document.sections[:3], 1):
        preview = section.content[:100].replace("\n", " ")
        print(f"    {i}. Level {section.level}: {section.title}")
        print(f"       {preview}...")

    # Step 2: Chunking
    print_section("Step 2: Document Chunking (Hierarchical Strategy)")
    chunker = DocumentChunker(
        strategy=ChunkingStrategy.HIERARCHICAL,
        chunk_size=256,  # Smaller for demo
        chunk_overlap=25,
    )

    chunks = chunker.chunk_document(document)
    print(f"✓ Document chunked into {len(chunks)} chunks")

    # Show some chunks
    print(f"\n  Sample chunks:")
    for i, chunk in enumerate(chunks[:3], 1):
        word_count = chunk.metadata.get("word_count", 0)
        section_path = " → ".join(chunk.section_path)
        print(f"    {i}. {section_path}")
        print(f"       Words: {word_count}, ID: {chunk.chunk_id[:30]}...")
        preview = chunk.content[:80].replace("\n", " ")
        print(f"       {preview}...")

    # Step 3: Embedding Generation
    print_section("Step 3: Embedding Generation")
    print("🔄 Loading embedding model: all-MiniLM-L6-v2")

    embedding_model = EmbeddingModel(model_name="all-MiniLM-L6-v2")

    print(f"✓ Model loaded")
    print(f"  - Model: {embedding_model.model_name}")
    print(f"  - Dimensions: {embedding_model.embedding_dim}")
    print(f"  - Device: {embedding_model.device}")

    # Generate embeddings for a sample
    sample_text = "Digital trade agreements promote economic growth."
    sample_embedding = embedding_model.embed(sample_text)
    print(f"\n✓ Sample embedding generated")
    print(f"  - Text: {sample_text}")
    print(f"  - Shape: {sample_embedding.shape}")
    print(f"  - Sample values: {sample_embedding[:5]}")

    # Generate embeddings for all chunks
    print(f"\n🔄 Generating embeddings for {len(chunks)} chunks...")
    texts = [chunk.content for chunk in chunks]
    embeddings = embedding_model.embed_batch(texts, show_progress=False)
    print(f"✓ Generated {len(embeddings)} embeddings")
    print(f"  - Shape: {embeddings.shape}")

    # Step 4: Vector Storage
    print_section("Step 4: Vector Database (ChromaDB)")
    vector_store = VectorStore(
        collection_name="australia_singapore_demo",
        persist_directory="data/chroma_db_demo",
        embedding_model=embedding_model,
    )

    print(f"🔄 Adding chunks to vector store...")
    vector_store.add_chunks(chunks, embeddings.tolist())
    print(f"✓ Added {len(chunks)} chunks to vector store")
    print(f"  - Total documents: {vector_store.count()}")

    # Step 5: BM25 Indexing
    print_section("Step 5: BM25 Keyword Search Indexing")
    bm25_search = BM25Search()

    bm25_docs = [
        {
            "id": chunk.chunk_id,
            "content": chunk.content,
            "metadata": chunk.metadata,
        }
        for chunk in chunks
    ]

    print(f"🔄 Indexing {len(bm25_docs)} documents for BM25...")
    bm25_search.index_documents(bm25_docs)
    print(f"✓ BM25 index created")
    print(f"  - Documents: {len(bm25_docs)}")
    print(f"  - Avg doc length: {bm25_search.get_stats()['avg_doc_length']:.1f} words")

    # Step 6: Hybrid Search
    print_section("Step 6: Hybrid Search (Vector + BM25)")
    hybrid_searcher = HybridSearcher(
        vector_store=vector_store,
        bm25_search=bm25_search,
        alpha=0.5,
    )
    print(f"✓ Hybrid searcher initialized")
    print(f"  - Alpha: {hybrid_searcher.alpha}")

    # Test queries
    test_queries = [
        "What are the data protection requirements?",
        "digital trade provisions",
        "customs duties on electronic products",
        "dispute resolution mechanisms",
    ]

    for query in test_queries:
        print(f"\n{'─' * 80}")
        print(f"🔍 Query: {query}")
        print(f"{'─' * 80}")

        # Get results from different methods
        vector_results = vector_store.query(query, n_results=2)
        bm25_results = bm25_search.search(query, top_k=2)
        hybrid_results = hybrid_searcher.search(query, top_k=2)

        # Compare results
        print(f"\n📊 Results Comparison:")

        print(f"\n  1. Vector Search (Semantic):")
        if vector_results:
            for i, result in enumerate(vector_results, 1):
                score = result["score"]
                section = result["metadata"].get("section_title", "Unknown")
                print(f"     {i}. Score: {score:.3f}")
                print(f"        Section: {section}")
                preview = result["content"][:60].replace("\n", " ")
                print(f"        Preview: {preview}...")
        else:
            print(f"     No results")

        print(f"\n  2. BM25 Search (Keywords):")
        if bm25_results:
            for i, result in enumerate(bm25_results, 1):
                score = result["score"]
                section = result["metadata"].get("section_title", "Unknown")
                print(f"     {i}. Score: {score:.3f}")
                print(f"        Section: {section}")
                preview = result["content"][:60].replace("\n", " ")
                print(f"        Preview: {preview}...")
        else:
            print(f"     No results")

        print(f"\n  3. Hybrid Search (Combined):")
        if hybrid_results:
            for i, result in enumerate(hybrid_results, 1):
                combined = result["combined_score"]
                vector = result["vector_score"]
                bm25 = result["bm25_score"]
                section = result["metadata"].get("section_title", "Unknown")
                print(f"     {i}. Combined: {combined:.3f} (Vector: {vector:.3f}, BM25: {bm25:.3f})")
                print(f"        Section: {section}")
                preview = result["content"][:60].replace("\n", " ")
                print(f"        Preview: {preview}...")
        else:
            print(f"     No results")

    # Summary
    print_section("Summary")
    print("✅ Complete workflow demonstrated successfully!")
    print("\nKey Components:")
    print("  1. ✅ PDF parsing with structure detection")
    print("  2. ✅ Hierarchical document chunking")
    print("  3. ✅ Local embedding generation (all-MiniLM-L6-v2)")
    print("  4. ✅ Vector storage (ChromaDB)")
    print("  5. ✅ BM25 keyword search")
    print("  6. ✅ Hybrid search with score fusion")

    print("\n📊 Performance:")
    print(f"  - Document: {pdf_path.name}")
    print(f"  - Chunks: {len(chunks)}")
    print(f"  - Embeddings: {len(embeddings)} ({embeddings.shape[1]} dims)")
    print(f"  - Storage: ChromaDB + BM25 index")

    print("\n💡 Next Steps:")
    print("  - Add OpenAI API key to enable LLM agent")
    print("  - Use 'eco-policy-agent query' to ask questions")
    print("  - Use 'eco-policy-agent interactive' for chat mode")
    print("  - Adjust alpha for different query types")

    print("\n" + "=" * 80)

    return True


if __name__ == "__main__":
    try:
        success = demonstrate_workflow()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n\n⚠️  Demo interrupted by user")
        sys.exit(130)
    except Exception as e:
        print(f"\n❌ Demo failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
