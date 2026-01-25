#!/usr/bin/env python3
"""
Environment validation script for eco-policy-agent.

This script checks that all required dependencies and configurations
are properly set up for running the application.
"""

import importlib
import sys
from pathlib import Path
from typing import List, Tuple


def check_python_version() -> Tuple[bool, str]:
    """Check if Python version meets requirements."""
    version = sys.version_info
    if version.major < 3 or (version.major == 3 and version.minor < 12):
        return False, f"Python {version.major}.{version.minor}.{version.micro} (requires 3.12+)"
    return True, f"Python {version.major}.{version.minor}.{version.micro}"


def check_module(module_name: str) -> Tuple[bool, str]:
    """Check if a Python module can be imported."""
    try:
        importlib.import_module(module_name)
        return True, f"{module_name}"
    except ImportError:
        return False, f"{module_name} (missing)"


def check_file_exists(path: Path, description: str) -> Tuple[bool, str]:
    """Check if a file exists."""
    if path.exists():
        return True, f"{description}: {path}"
    return False, f"{description}: {path} (missing)"


def check_directory(path: Path, description: str) -> Tuple[bool, str]:
    """Check if a directory exists."""
    if path.is_dir():
        return True, f"{description}: {path}"
    return False, f"{description}: {path} (not a directory or missing)"


def run_validations() -> List[Tuple[bool, str]]:
    """Run all validation checks."""
    results = []

    # Python version
    results.append(check_python_version())

    # Required modules
    required_modules = [
        "pypdf",
        "sentence_transformers",
        "chromadb",
        "numpy",
        "rank_bm25",
    ]
    for module in required_modules:
        results.append(check_module(module))

    # Optional modules
    optional_modules = [
        ("streamlit", "streamlit"),
        ("camel", "camel"),
    ]
    for _module, name in optional_modules:
        results.append(check_module(name))

    # Project structure
    project_dir = Path.cwd()
    results.append(check_directory(project_dir / "src", "Source directory"))
    results.append(check_directory(project_dir / "data", "Data directory"))
    results.append(check_directory(project_dir / "data" / "raw", "Raw data directory"))
    results.append(check_directory(project_dir / "data" / "processed", "Processed data directory"))

    # Configuration files
    results.append(check_file_exists(project_dir / "pyproject.toml", "Project config"))

    # Sample data (optional)
    results.append(check_file_exists(project_dir / "data" / "raw" / "sample_policy_document.txt", "Sample data"))

    return results


def main() -> int:
    """Run validation and return exit code."""
    print("=" * 70)
    print("🔍 Eco-Policy-Agent Environment Validation")
    print("=" * 70)
    print()

    results = run_validations()

    # Print results
    passed = 0
    failed = 0

    for success, message in results:
        status = "✅" if success else "❌"
        print(f"{status} {message}")
        if success:
            passed += 1
        else:
            failed += 1

    print()
    print("=" * 70)
    print(f"Results: {passed} passed, {failed} failed")
    print("=" * 70)

    # Critical failures (return non-zero exit code)
    critical_failures = [
        not r[0] for r in results
        if "Python" in r[1] or "missing" in r[1] and "streamlit" not in r[1] and "camel" not in r[1]
    ]

    if any(critical_failures):
        print()
        print("❌ Validation failed! Please install missing dependencies:")
        print("   uv sync")
        return 1

    print()
    print("✅ All critical checks passed!")
    print()
    print("📚 Next steps:")
    print("   1. Place PDF documents in data/raw/")
    print("   2. Run: uv run eco-policy-agent interactive")
    print("   3. Or web UI: uv run eco-policy-agent-web")

    return 0


if __name__ == "__main__":
    sys.exit(main())
