#!/usr/bin/env python
"""
Validate that the metadata optimization experiment is properly set up.

Checks:
- Required dependencies installed
- Ground truth file exists and is valid
- MLflow is available
- Evaluator functions work
- PDF directory exists
"""

from __future__ import annotations

import sys
from pathlib import Path

def check_dependency(module_name: str, friendly_name: str = None) -> bool:
    """Check if a module is installed."""
    name = friendly_name or module_name
    try:
        __import__(module_name)
        print(f"✓ {name}")
        return True
    except ImportError:
        print(f"✗ {name} (not installed)")
        return False


def check_file_exists(path: str, description: str) -> bool:
    """Check if a file exists."""
    p = Path(path)
    if p.exists():
        print(f"✓ {description}: {path}")
        return True
    else:
        print(f"✗ {description} not found: {path}")
        return False


def check_gt_file() -> bool:
    """Validate ground truth file."""
    gt_path = "experiments/gt.jsonl"
    if not Path(gt_path).exists():
        print(f"✗ Ground truth file not found: {gt_path}")
        return False

    try:
        import json
        count = 0
        with open(gt_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    json.loads(line)
                    count += 1
        print(f"✓ Ground truth file valid: {gt_path} ({count} records)")
        return True
    except Exception as e:
        print(f"✗ Ground truth file invalid: {e}")
        return False


def check_pdf_directory(pdf_dir: str = "data/raw") -> bool:
    """Check if PDF directory exists."""
    p = Path(pdf_dir)
    if not p.exists():
        print(f"✗ PDF directory not found: {pdf_dir}")
        print(f"  → Create one with sample PDFs or specify with --pdf-dir")
        return False

    pdfs = list(p.glob("*.pdf"))
    if not pdfs:
        print(f"✗ No PDFs found in: {pdf_dir}")
        return False

    print(f"✓ PDF directory found: {pdf_dir} ({len(pdfs)} PDFs)")
    return True


def check_imports() -> bool:
    """Test that key imports work."""
    try:
        sys.path.insert(0, str(Path(__file__).parent))
        sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

        # Test evaluator imports
        from evaluator import load_gt, evaluate_pipeline
        print("✓ Evaluator module imports")

        # Test RAG pipeline imports
        from schema_to_workforce.rag.pipeline import RAGPipeline
        from schema_to_workforce.rag.chunker import ChunkingStrategy
        print("✓ RAG pipeline imports")

        return True
    except Exception as e:
        print(f"✗ Import error: {e}")
        return False


def main() -> None:
    print("=" * 70)
    print("METADATA OPTIMIZATION EXPERIMENT VALIDATION")
    print("=" * 70)

    results = {}

    print("\n[1/5] Checking dependencies...")
    print("-" * 70)
    results["mlflow"] = check_dependency("mlflow")
    results["numpy"] = check_dependency("numpy")
    results["langchain"] = check_dependency("langchain_core")

    print("\n[2/5] Checking files...")
    print("-" * 70)
    results["pipeline"] = check_file_exists(
        "src/schema_to_workforce/rag/pipeline.py",
        "Pipeline module"
    )
    results["evaluator"] = check_file_exists(
        "experiments/evaluator.py",
        "Evaluator module"
    )
    results["metadata_opt"] = check_file_exists(
        "experiments/metadata_optimization.py",
        "Metadata optimization script"
    )
    results["analyze"] = check_file_exists(
        "experiments/analyze_metadata_results.py",
        "Analysis script"
    )

    print("\n[3/5] Checking ground truth...")
    print("-" * 70)
    results["gt"] = check_gt_file()

    print("\n[4/5] Checking PDF directory...")
    print("-" * 70)
    results["pdfs"] = check_pdf_directory()

    print("\n[5/5] Testing imports...")
    print("-" * 70)
    results["imports"] = check_imports()

    print("\n" + "=" * 70)
    print("VALIDATION SUMMARY")
    print("=" * 70)

    passed = sum(1 for v in results.values() if v)
    total = len(results)

    print(f"\nChecks passed: {passed}/{total}")

    if passed == total:
        print("\n✓ All checks passed! Ready to run the experiment.")
        print("\nNext steps:")
        print("  1. Start MLflow UI:")
        print("     uv run mlflow ui --port 5000 &")
        print("  2. Run the experiment:")
        print("     uv run python experiments/metadata_optimization.py --pdf-dir data/raw")
        print("  3. Analyze results:")
        print("     uv run python experiments/analyze_metadata_results.py --report")
        return 0
    else:
        print("\n✗ Some checks failed. Review issues above and fix them.")
        if not results.get("mlflow"):
            print("\n  Install MLflow with:")
            print("    uv pip install mlflow")
        if not results.get("pdfs"):
            print("\n  Create data/raw directory and add PDF files")
        if not results.get("gt"):
            print("\n  Ground truth file should be at experiments/gt.jsonl")
        return 1


if __name__ == "__main__":
    sys.exit(main())
