"""
Performance benchmarking suite for eco-policy-agent.

Run with: python tests/benchmark.py
"""

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from eco_policy_agent.rag.pipeline import RAGPipeline
from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline
from eco_policy_agent.rag.chunker import ChunkingStrategy


class BenchmarkSuite:
    """Performance benchmarking suite."""

    def __init__(self, results_path: str = "benchmarks/results.json"):
        """Initialize benchmark suite.

        Args:
            results_path: Path to save benchmark results
        """
        self.results_path = Path(results_path)
        self.results_path.parent.mkdir(parents=True, exist_ok=True)
        self.results: Dict[str, Any] = {
            "timestamp": datetime.now().isoformat(),
            "benchmarks": {},
        }

    def benchmark_indexing(
        self,
        pipeline: RAGPipeline,
        pdf_paths: List[str],
    ) -> Dict[str, Any]:
        """Benchmark document indexing.

        Args:
            pipeline: RAG pipeline
            pdf_paths: List of PDF paths

        Returns:
            Benchmark results
        """
        print(f"\n{'='*70}")
        print("INDEXING BENCHMARK")
        print('='*70)

        start_time = time.time()
        stats = pipeline.index_documents(pdf_paths)
        end_time = time.time()

        total_time = end_time - start_time
        num_chunks = stats["chunked"]

        results = {
            "total_time": total_time,
            "num_documents": stats["parsed"],
            "num_chunks": num_chunks,
            "time_per_document": total_time / stats["parsed"] if stats["parsed"] > 0 else 0,
            "time_per_chunk": total_time / num_chunks if num_chunks > 0 else 0,
            "chunks_per_second": num_chunks / total_time if total_time > 0 else 0,
        }

        print(f"Total time: {results['total_time']:.2f}s")
        print(f"Documents: {results['num_documents']}")
        print(f"Chunks: {results['num_chunks']}")
        print(f"Time per document: {results['time_per_document']:.2f}s")
        print(f"Time per chunk: {results['time_per_chunk']:.4f}s")
        print(f"Chunks per second: {results['chunks_per_second']:.2f}")

        return results

    def benchmark_search(
        self,
        pipeline: RAGPipeline,
        queries: List[str],
        iterations: int = 5,
    ) -> Dict[str, Any]:
        """Benchmark search performance.

        Args:
            pipeline: RAG pipeline
            queries: List of test queries
            iterations: Number of iterations per query

        Returns:
            Benchmark results
        """
        print(f"\n{'='*70}")
        print("SEARCH BENCHMARK")
        print('='*70)

        all_times = []
        query_times = {}

        for query in queries:
            query_time_list = []
            for _ in range(iterations):
                start_time = time.time()
                results = pipeline.search(query, top_k=5)
                end_time = time.time()
                query_time_list.append(end_time - start_time)
                all_times.append(end_time - start_time)

            avg_time = sum(query_time_list) / len(query_time_list)
            query_times[query] = {
                "avg": avg_time,
                "min": min(query_time_list),
                "max": max(query_time_list),
                "num_results": len(results),
            }

        results = {
            "iterations": iterations,
            "num_queries": len(queries),
            "total_queries": len(all_times),
            "avg_time": sum(all_times) / len(all_times),
            "min_time": min(all_times),
            "max_time": max(all_times),
            "queries_per_second": len(all_times) / sum(all_times),
            "query_times": query_times,
        }

        print(f"Iterations: {results['iterations']}")
        print(f"Queries: {results['num_queries']}")
        print(f"Average time: {results['avg_time']:.4f}s")
        print(f"Min time: {results['min_time']:.4f}s")
        print(f"Max time: {results['max_time']:.4f}s")
        print(f"Queries per second: {results['queries_per_second']:.2f}")

        return results

    def benchmark_chunking_strategies(
        self,
        sample_document,
        strategies: List[ChunkingStrategy] = None,
    ) -> Dict[str, Any]:
        """Benchmark different chunking strategies.

        Args:
            sample_document: Parsed document to chunk
            strategies: List of strategies to test

        Returns:
            Benchmark results
        """
        if strategies is None:
            strategies = [
                ChunkingStrategy.HIERARCHICAL,
                ChunkingStrategy.FIXED_SIZE,
                ChunkingStrategy.SEMANTIC,
            ]

        print(f"\n{'='*70}")
        print("CHUNKING STRATEGY BENCHMARK")
        print('='*70)

        from eco_policy_agent.rag.chunker import DocumentChunker

        results = {}

        for strategy in strategies:
            chunker = DocumentChunker(
                strategy=strategy,
                chunk_size=512,
                chunk_overlap=50,
            )

            start_time = time.time()
            chunks = chunker.chunk_document(sample_document)
            end_time = time.time()

            chunking_time = end_time - start_time

            results[strategy.value] = {
                "time": chunking_time,
                "num_chunks": len(chunks),
                "avg_chunk_size": sum(len(c.content.split()) for c in chunks) / len(chunks),
            }

            print(f"\n{strategy.value}:")
            print(f"  Time: {chunking_time:.4f}s")
            print(f"  Chunks: {len(chunks)}")
            print(f"  Avg size: {results[strategy.value]['avg_chunk_size']:.0f} words")

        return results

    def benchmark_memory_usage(self) -> Dict[str, Any]:
        """Benchmark memory usage.

        Returns:
            Memory usage statistics
        """
        print(f"\n{'='*70}")
        print("MEMORY USAGE BENCHMARK")
        print('='*70)

        import psutil
        import os

        process = psutil.Process(os.getpid())

        memory_info = process.memory_info()

        results = {
            "rss_mb": memory_info.rss / 1024 / 1024,  # Resident Set Size
            "vms_mb": memory_info.vms / 1024 / 1024,  # Virtual Memory Size
        }

        print(f"RSS (resident set size): {results['rss_mb']:.2f} MB")
        print(f"VMS (virtual memory size): {results['vms_mb']:.2f} MB")

        return results

    def run_full_benchmark(
        self,
        pdf_paths: List[str] = None,
        queries: List[str] = None,
    ) -> Dict[str, Any]:
        """Run full benchmark suite.

        Args:
            pdf_paths: List of PDF paths for indexing benchmark
            queries: List of queries for search benchmark

        Returns:
            Complete benchmark results
        """
        print("\n" + "="*70)
        print("ECO-POLICY-AGENT BENCHMARK SUITE")
        print("="*70)
        print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        # Use sample data if not provided
        if pdf_paths is None:
            sample_txt = Path("data/raw/sample_policy_document.txt")
            if sample_txt.exists():
                pdf_paths = [str(sample_txt)]
                print(f"Using sample document: {sample_txt}")
            else:
                print("No documents found for indexing benchmark")
                pdf_paths = []

        if queries is None:
            queries = [
                "tariff elimination",
                "dispute resolution",
                "intellectual property",
                "Article 15.2",
                "data protection",
            ]

        # Run benchmarks
        if pdf_paths:
            # Basic pipeline
            print("\n--- Basic Pipeline ---")
            basic_pipeline = RAGPipeline()
            self.results["benchmarks"]["basic_indexing"] = self.benchmark_indexing(
                basic_pipeline, pdf_paths
            )
            self.results["benchmarks"]["basic_search"] = self.benchmark_search(
                basic_pipeline, queries
            )

            # Enhanced pipeline
            print("\n--- Enhanced Pipeline ---")
            enhanced_pipeline = EnhancedRAGPipeline(use_cache=True)
            self.results["benchmarks"]["enhanced_search"] = self.benchmark_search(
                enhanced_pipeline, queries
            )

        # Memory benchmark
        self.results["benchmarks"]["memory"] = self.benchmark_memory_usage()

        # Save results
        self.results_path.write_text(json.dumps(self.results, indent=2))

        print(f"\n{'='*70}")
        print(f"BENCHMARK COMPLETE")
        print(f"Results saved to: {self.results_path}")
        print(f"Ended at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        return self.results


def main():
    """Main entry point."""
    import sys

    # Parse arguments
    pdf_paths = sys.argv[1:] if len(sys.argv) > 1 else None

    # Run benchmarks
    suite = BenchmarkSuite()
    results = suite.run_full_benchmark(pdf_paths)

    # Print summary
    print("\n" + "="*70)
    print("SUMMARY")
    print("="*70)

    if "basic_search" in results["benchmarks"]:
        basic = results["benchmarks"]["basic_search"]
        print(f"\nBasic Pipeline Search:")
        print(f"  Avg query time: {basic['avg_time']:.4f}s")
        print(f"  Queries/sec: {basic['queries_per_second']:.2f}")

    if "enhanced_search" in results["benchmarks"]:
        enhanced = results["benchmarks"]["enhanced_search"]
        print(f"\nEnhanced Pipeline Search:")
        print(f"  Avg query time: {enhanced['avg_time']:.4f}s")
        print(f"  Queries/sec: {enhanced['queries_per_second']:.2f}")

    memory = results["benchmarks"]["memory"]
    print(f"\nMemory Usage:")
    print(f"  RSS: {memory['rss_mb']:.2f} MB")


if __name__ == "__main__":
    main()
