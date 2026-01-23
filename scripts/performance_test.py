#!/usr/bin/env python3
"""
Comprehensive performance testing script for eco-policy-agent.

This script runs detailed performance benchmarks on all components:
- Indexing performance
- Search performance (all methods)
- Cache performance
- Memory usage
- Quality metrics
"""

import sys
import time
import json
import psutil
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any, Callable
from contextlib import contextmanager


# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from eco_policy_agent.rag.pipeline import RAGPipeline
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline
from eco_policy_agent.utils.pdf_parser import PDFParser
from eco_policy_agent.rag.chunker import DocumentChunker
from eco_policy_agent.rag.embeddings import EmbeddingModel
from eco_policy_agent.rag.vector_store import VectorStore
from eco_policy_agent.rag.bm25 import BM25Search
from eco_policy_agent.rag.evaluation import RetrievalEvaluator


@contextmanager
def measure_time(operation_name: str):
    """Context manager to measure execution time."""
    start = time.time()
    start_memory = psutil.Process().memory_info().rss / 1024 / 1024  # MB

    yield

    elapsed = time.time() - start
    end_memory = psutil.Process().memory_info().rss / 1024 / 1024  # MB
    memory_delta = end_memory - start_memory

    print(f"  {operation_name}: {elapsed:.3f}s (Memory: {memory_delta:+.2f}MB)")

    return {
        "time": elapsed,
        "memory_delta_mb": memory_delta,
        "start_memory_mb": start_memory,
        "end_memory_mb": end_memory,
    }


class PerformanceTester:
    """Comprehensive performance testing suite."""

    def __init__(self, output_dir: Path = Path("benchmarks")):
        self.output_dir = output_dir
        self.output_dir.mkdir(exist_ok=True)
        self.results: Dict[str, Any] = {
            "timestamp": datetime.now().isoformat(),
            "tests": {},
        }

    def test_pdf_parsing(self, pdf_path: Path) -> Dict[str, Any]:
        """Test PDF parsing performance."""
        print("\n📄 Testing PDF Parsing...")

        parser = PDFParser()
        result = {}

        with measure_time("Parse PDF") as metrics:
            parsed = parser.parse(pdf_path)

        result["parse_time"] = metrics["time"]
        result["memory_delta"] = metrics["memory_delta_mb"]
        result["num_pages"] = len(parsed.pages)
        result["total_chars"] = sum(len(p.content) for p in parsed.pages)
        result["chars_per_second"] = result["total_chars"] / metrics["time"]

        print(f"  Pages: {result['num_pages']}")
        print(f"  Characters: {result['total_chars']}")
        print(f"  Throughput: {result['chars_per_second']:.0f} chars/s")

        return result

    def test_chunking(
        self, text: str, chunk_size: int = 1000, overlap: int = 200
    ) -> Dict[str, Any]:
        """Test chunking performance."""
        print("\n🔪 Testing Chunking...")

        chunker = DocumentChunker(chunk_size=chunk_size, chunk_overlap=overlap)
        result = {}

        strategies = ["hierarchical", "fixed_size", "semantic"]

        for strategy in strategies:
            print(f"\n  Strategy: {strategy}")
            with measure_time(f"    Chunk with {strategy}") as metrics:
                chunks = chunker.chunk_documents(
                    [{"content": text, "source": "test"}],
                    strategy=strategy,
                )

            strategy_result = {
                "time": metrics["time"],
                "memory_delta": metrics["memory_delta_mb"],
                "num_chunks": len(chunks),
                "chunks_per_second": len(chunks) / metrics["time"],
            }
            result[strategy] = strategy_result

            print(f"    Chunks: {strategy_result['num_chunks']}")
            print(f"    Throughput: {strategy_result['chunks_per_second']:.1f} chunks/s")

        return result

    def test_embeddings(self, chunks: List[str]) -> Dict[str, Any]:
        """Test embedding generation performance."""
        print("\n🔢 Testing Embeddings...")

        models = ["all-MiniLM-L6-v2"]  # Add more models for comparison
        result = {}

        for model_name in models:
            print(f"\n  Model: {model_name}")
            embedder = EmbeddingModel(model_name=model_name)

            with measure_time(f"    Generate embeddings") as metrics:
                embeddings = embedder.embed_documents(chunks)

            model_result = {
                "time": metrics["time"],
                "memory_delta": metrics["memory_delta_mb"],
                "num_chunks": len(chunks),
                "embeddings_per_second": len(chunks) / metrics["time"],
                "embedding_dim": len(embeddings[0]) if embeddings else 0,
            }
            result[model_name] = model_result

            print(f"    Chunks: {model_result['num_chunks']}")
            print(f"    Throughput: {model_result['embeddings_per_second']:.1f} chunks/s")
            print(f"    Dimension: {model_result['embedding_dim']}")

        return result

    def test_vector_store(
        self, chunks: List[str], embeddings: List[List[float]]
    ) -> Dict[str, Any]:
        """Test vector store performance."""
        print("\n🗄️  Testing Vector Store...")

        store = VectorStore(collection_name="perf_test")
        result = {}

        # Indexing
        with measure_time("  Index documents") as metrics:
            store.index_documents(chunks, embeddings, [{"source": "test"} for _ in chunks])

        result["index_time"] = metrics["time"]
        result["index_memory_delta"] = metrics["memory_delta_mb"]

        # Search
        test_query = "test query about policy"
        query_embedder = EmbeddingModel()
        query_embedding = query_embedder.embed_query(test_query)

        with measure_time("  Search") as metrics:
            results = store.search(query_embedding, top_k=5)

        result["search_time"] = metrics["time"]
        result["num_results"] = len(results)

        print(f"  Index: {result['index_time']:.3f}s")
        print(f"  Search: {result['search_time']:.3f}s")
        print(f"  Results: {result['num_results']}")

        store.delete_collection()
        return result

    def test_bm25(self, chunks: List[str]) -> Dict[str, Any]:
        """Test BM25 search performance."""
        print("\n🔍 Testing BM25...")

        bm25 = BM25Search()
        result = {}

        # Indexing
        with measure_time("  Index documents") as metrics:
            bm25.index_documents(chunks, [{"source": "test"} for _ in chunks])

        result["index_time"] = metrics["time"]
        result["num_chunks"] = len(chunks)

        # Search
        test_query = "test query about policy"

        with measure_time("  Search") as metrics:
            results = bm25.search(test_query, top_k=5)

        result["search_time"] = metrics["time"]
        result["num_results"] = len(results)

        print(f"  Index: {result['index_time']:.3f}s")
        print(f"  Search: {result['search_time']:.3f}s")

        return result

    def test_hybrid_search(self, chunks: List[str]) -> Dict[str, Any]:
        """Test hybrid search performance."""
        print("\n🔀 Testing Hybrid Search...")

        from eco_policy_agent.rag.hybrid_search import HybridSearcher

        # Setup components
        embedder = EmbeddingModel()
        embeddings = embedder.embed_documents(chunks)
        store = VectorStore(collection_name="perf_hybrid")
        store.index_documents(chunks, embeddings, [{"source": "test"} for _ in chunks])

        bm25 = BM25Search()
        bm25.index_documents(chunks, [{"source": "test"} for _ in chunks])

        hybrid = HybridSearcher(vector_store=store, bm25_search=bm25)
        result = {}

        # Test different alpha values
        alphas = [0.0, 0.3, 0.5, 0.7, 1.0]
        test_query = "test query about policy"

        for alpha in alphas:
            print(f"\n  Alpha: {alpha}")
            hybrid.set_alpha(alpha)

            with measure_time(f"    Search") as metrics:
                results = hybrid.search(test_query, top_k=5)

            alpha_result = {
                "time": metrics["time"],
                "num_results": len(results),
            }
            result[f"alpha_{alpha}"] = alpha_result
            print(f"    Results: {alpha_result['num_results']}")

        store.delete_collection()
        return result

    def test_enhanced_pipeline(self, chunks: List[str]) -> Dict[str, Any]:
        """Test enhanced pipeline features."""
        print("\n⚡ Testing Enhanced Pipeline...")

        result = {}
        test_queries = [
            "tariff elimination",
            "dispute resolution",
            "intellectual property",
        ]

        # Test with different configurations
        configs = [
            {"use_cache": False, "use_query_expansion": False, "use_multi_query": False, "use_reranking": False},
            {"use_cache": True, "use_query_expansion": False, "use_multi_query": False, "use_reranking": False},
            {"use_cache": False, "use_query_expansion": True, "use_multi_query": False, "use_reranking": False},
            {"use_cache": False, "use_query_expansion": False, "use_multi_query": True, "use_reranking": False},
            {"use_cache": False, "use_query_expansion": False, "use_multi_query": False, "use_reranking": True},
            {"use_cache": True, "use_query_expansion": True, "use_multi_query": True, "use_reranking": True},
        ]

        for i, config in enumerate(configs):
            config_name = f"config_{i}"
            print(f"\n  Config {i}: {config}")

            pipeline = EnhancedRAGPipeline(**config)

            # Index
            test_docs = [{"content": c, "source": "test"} for c in chunks[:10]]
            pipeline.index_documents(test_docs)

            config_results = []

            for query in test_queries:
                with measure_time(f"    Query: {query}") as metrics:
                    results = pipeline.query(query, top_k=5)

                config_results.append({
                    "query": query,
                    "time": metrics["time"],
                    "num_results": len(results),
                })

            # Test cache speedup if enabled
            if config["use_cache"]:
                print("\n  Testing cache speedup...")
                cache_times = []

                for query in test_queries:
                    with measure_time(f"    Cached query: {query}") as metrics:
                        results = pipeline.query(query, top_k=5)

                    cache_times.append(metrics["time"])

                result[f"{config_name}_cached"] = {
                    "queries": cache_times,
                    "avg_time": sum(cache_times) / len(cache_times),
                }
                print(f"    Avg cached query: {result[f'{config_name}_cached']['avg_time']:.3f}s")

            result[config_name] = {
                "config": config,
                "queries": config_results,
                "avg_time": sum(r["time"] for r in config_results) / len(config_results),
            }
            print(f"    Avg query time: {result[config_name]['avg_time']:.3f}s")

            # Cleanup
            pipeline.vector_store.delete_collection()

        return result

    def test_cache_performance(self, chunks: List[str]) -> Dict[str, Any]:
        """Test cache performance with different scenarios."""
        print("\n💾 Testing Cache Performance...")

        from eco_policy_agent.rag.cache import SemanticCache, SimpleCache

        result = {}
        test_queries = [
            "tariff elimination",
            "trade barriers",
            "customs duties",
            "market access",
            "trade liberalization",
        ]

        # Test simple cache
        print("\n  Simple Cache:")
        simple_cache = SimpleCache(max_size=100)

        with measure_time("  Warmup") as metrics:
            for query in test_queries:
                simple_cache.get(query, lambda: [{"content": f"result for {query}"}])

        result["simple_warmup"] = metrics["time"]

        with measure_time("  Cached queries") as metrics:
            for query in test_queries:
                simple_cache.get(query, lambda: [{"content": f"result for {query}"}])

        result["simple_cached"] = metrics["time"]
        result["simple_speedup"] = result["simple_warmup"] / result["simple_cached"]

        print(f"  Speedup: {result['simple_speedup']:.1f}x")

        # Test semantic cache
        print("\n  Semantic Cache:")
        semantic_cache = SemanticCache(embedding_model="all-MiniLM-L6-v2", max_size=100)

        with measure_time("  Warmup") as metrics:
            for query in test_queries:
                semantic_cache.get(query, lambda: [{"content": f"result for {query}"}])

        result["semantic_warmup"] = metrics["time"]

        # Test with paraphrases
        paraphrases = [
            "eliminate tariffs",
            "barriers to trade",
            "duties on imports",
            "access to markets",
            "liberalizing trade",
        ]

        with measure_time("  Semantic cached queries") as metrics:
            for query in paraphrases:
                semantic_cache.get(query, lambda: [{"content": f"result for {query}"}])

        result["semantic_cached"] = metrics["time"]
        result["semantic_hit_rate"] = semantic_cache.hit_rate()
        result["semantic_speedup"] = result["semantic_warmup"] / result["semantic_cached"]

        print(f"  Hit rate: {result['semantic_hit_rate']:.1%}")
        print(f"  Speedup: {result['semantic_speedup']:.1f}x")

        return result

    def run_all_tests(self, data_path: Path) -> Dict[str, Any]:
        """Run all performance tests."""
        print("=" * 70)
        print("🚀 Eco-Policy-Agent Performance Test Suite")
        print("=" * 70)

        # Load test data
        if data_path.suffix == ".pdf":
            parser = PDFParser()
            parsed = parser.parse(data_path)
            text = "\n".join(p.content for p in parsed.pages)
        else:
            text = data_path.read_text()

        # Run tests
        self.results["tests"]["pdf_parsing"] = self.test_pdf_parsing(data_path) if data_path.suffix == ".pdf" else {}
        self.results["tests"]["chunking"] = self.test_chunking(text)

        # Get chunks for remaining tests
        chunker = DocumentChunker(chunk_size=1000, chunk_overlap=200)
        chunks = chunker.chunk_documents([{"content": text, "source": "test"}], strategy="fixed_size")
        chunk_texts = [c["content"] for c in chunks]

        self.results["tests"]["embeddings"] = self.test_embeddings(chunk_texts[:50])
        self.results["tests"]["vector_store"] = self.test_vector_store(
            chunk_texts[:50],
            EmbeddingModel().embed_documents(chunk_texts[:50])
        )
        self.results["tests"]["bm25"] = self.test_bm25(chunk_texts)
        self.results["tests"]["hybrid_search"] = self.test_hybrid_search(chunk_texts)
        self.results["tests"]["cache"] = self.test_cache_performance(chunk_texts)
        self.results["tests"]["enhanced_pipeline"] = self.test_enhanced_pipeline(chunk_texts)

        # Save results
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_file = self.output_dir / f"performance_{timestamp}.json"

        with open(output_file, "w") as f:
            json.dump(self.results, f, indent=2)

        print(f"\n✅ Results saved to {output_file}")

        return self.results


def main():
    """Main entry point."""
    if len(sys.argv) < 2:
        print("Usage: python performance_test.py <data_path>")
        print("\nExample:")
        print("  python performance_test.py data/raw/document.pdf")
        print("  python performance_test.py data/raw/sample.txt")
        sys.exit(1)

    data_path = Path(sys.argv[1])

    if not data_path.exists():
        print(f"❌ File not found: {data_path}")
        sys.exit(1)

    tester = PerformanceTester()
    results = tester.run_all_tests(data_path)

    # Print summary
    print("\n" + "=" * 70)
    print("📊 Performance Summary")
    print("=" * 70)

    print("\n🎯 Key Metrics:")
    if "vector_store" in results["tests"]:
        vs = results["tests"]["vector_store"]
        print(f"  Vector Search: {vs['search_time']*1000:.0f}ms")
    if "bm25" in results["tests"]:
        bm = results["tests"]["bm25"]
        print(f"  BM25 Search: {bm['search_time']*1000:.0f}ms")
    if "cache" in results["tests"]:
        ch = results["tests"]["cache"]
        print(f"  Cache Speedup: {ch['semantic_speedup']:.1f}x")

    print("\n✅ Performance testing complete!")


if __name__ == "__main__":
    main()
