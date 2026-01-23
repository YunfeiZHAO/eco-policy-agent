#!/usr/bin/env python3
"""
Simple test runner for eco-policy-agent tests.

This script runs the test suite and provides a summary of results.
"""

import sys
import subprocess
from pathlib import Path


def run_command(cmd: list[str], description: str) -> bool:
    """Run a command and report results."""
    print(f"\n{'='*70}")
    print(f"Running: {description}")
    print(f"Command: {' '.join(cmd)}")
    print('='*70)

    result = subprocess.run(cmd)

    if result.returncode == 0:
        print(f"✓ {description} PASSED")
        return True
    else:
        print(f"✗ {description} FAILED (exit code: {result.returncode})")
        return False


def main():
    """Run all tests."""
    print("="*70)
    print("Eco-Policy-Agent Test Suite")
    print("="*70)

    tests = [
        # Unit tests
        (["pytest", "tests/test_rag_system.py", "-v"], "Unit Tests (RAG System)"),

        # Integration tests with sample data
        (["pytest", "tests/test_integration_sample_data.py", "-v", "-s"],
         "Integration Tests (Sample Data)"),

        # Basic functionality tests
        (["pytest", "tests/test_basic_functionality.py", "-v"],
         "Basic Functionality Tests"),
    ]

    results = []
    for cmd, description in tests:
        results.append(run_command(cmd, description))

    # Summary
    print("\n" + "="*70)
    print("SUMMARY")
    print("="*70)

    for (_, description), passed in zip(tests, results):
        status = "✓ PASSED" if passed else "✗ FAILED"
        print(f"{status}: {description}")

    total = len(results)
    passed = sum(results)
    print(f"\nTotal: {passed}/{total} test suites passed")

    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
