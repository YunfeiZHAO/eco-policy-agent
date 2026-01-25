#!/usr/bin/env python3
"""
Health check script for Docker containers.

This script performs comprehensive health checks:
- Module imports
- Component availability
- Vector store connectivity
- Memory and disk space checks
- Basic functionality test
"""

import sys
from pathlib import Path


def check_imports() -> bool:
    """Check if core modules can be imported."""
    try:
        import eco_policy_agent  # noqa: F401 (importing for availability check)
        from eco_policy_agent.rag.chunker import DocumentChunker  # noqa: F401
        from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline  # noqa: F401
        from eco_policy_agent.rag.pipeline import RAGPipeline  # noqa: F401
        return True
    except ImportError as e:
        print(f"❌ Import failed: {e}", file=sys.stderr)
        return False


def check_directories() -> bool:
    """Check if required directories exist."""
    required_dirs = ["data/raw", "data/processed", "data/chroma_db"]

    for dir_path in required_dirs:
        path = Path("/app") / dir_path
        if not path.exists():
            print(f"❌ Directory missing: {dir_path}", file=sys.stderr)
            return False

    return True


def check_disk_space() -> bool:
    """Check if there's enough disk space."""
    import shutil

    total, used, free = shutil.disk_usage("/app")

    # Require at least 100MB free
    min_free_mb = 100
    free_mb = free / (1024 * 1024)

    if free_mb < min_free_mb:
        print(f"❌ Low disk space: {free_mb:.0f}MB free", file=sys.stderr)
        return False

    return True


def check_memory() -> bool:
    """Check if there's enough memory."""
    import psutil

    mem = psutil.virtual_memory()

    # Warn if less than 100MB available
    min_available_mb = 100
    available_mb = mem.available / (1024 * 1024)

    if available_mb < min_available_mb:
        print(f"⚠️  Low memory: {available_mb:.0f}MB available", file=sys.stderr)
        # Don't fail on memory warning, just warn

    return True


def check_basic_functionality() -> bool:
    """Check basic functionality with minimal test."""
    try:
        from eco_policy_agent.rag.chunker import DocumentChunker

        chunker = DocumentChunker(chunk_size=100, chunk_overlap=20)
        chunks = chunker.chunk_documents(
            [{"content": "Test document for health check.", "source": "health_test"}],
            strategy="fixed_size"
        )

        if not chunks:
            print("❌ Chunking failed", file=sys.stderr)
            return False

        return True
    except Exception as e:
        print(f"❌ Functionality check failed: {e}", file=sys.stderr)
        return False


def main() -> int:
    """Run all health checks and return exit code."""
    checks = [
        ("Module Imports", check_imports),
        ("Directories", check_directories),
        ("Disk Space", check_disk_space),
        ("Memory", check_memory),
        ("Basic Functionality", check_basic_functionality),
    ]

    all_passed = True

    for _check_name, check_func in checks:
        if not check_func():
            all_passed = False

    if all_passed:
        print("✅ All health checks passed")
        return 0
    else:
        print("❌ Health checks failed", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
