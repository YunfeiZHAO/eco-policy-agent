#!/usr/bin/env python3
"""
Development Mode Indicator for Eco-Policy-Agent

This script helps identify the current development mode and environment,
useful for debugging and ensuring correct setup.
"""

import os
import sys
from pathlib import Path
from typing import Dict, Any
import subprocess


def get_git_info() -> Dict[str, str]:
    """Get git repository information."""
    info = {
        "branch": "unknown",
        "commit": "unknown",
        "tag": "none",
        "status": "clean"
    }

    try:
        # Get branch
        result = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True,
            text=True,
            check=False
        )
        if result.returncode == 0:
            info["branch"] = result.stdout.strip()

        # Get commit
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=False
        )
        if result.returncode == 0:
            info["commit"] = result.stdout.strip()[:8]

        # Get tag
        result = subprocess.run(
            ["git", "describe", "--tags", "--abbrev=0"],
            capture_output=True,
            text=True,
            check=False
        )
        if result.returncode == 0:
            info["tag"] = result.stdout.strip()

        # Get status
        result = subprocess.run(
            ["git", "status", "--porcelain"],
            capture_output=True,
            text=True,
            check=False
        )
        if result.returncode == 0 and result.stdout.strip():
            info["status"] = "dirty"

    except Exception:
        pass

    return info


def get_python_info() -> Dict[str, Any]:
    """Get Python environment information."""
    return {
        "version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "executable": sys.executable,
        "path": sys.path[:3],  # First 3 paths
        "prefix": sys.prefix,
        "base_prefix": sys.base_prefix,
    }


def get_env_info() -> Dict[str, str]:
    """Get environment configuration."""
    env_file = Path(".env")
    env_exists = env_file.exists()

    return {
        "env_file": "present" if env_exists else "missing",
        "python_path": os.environ.get("PYTHONPATH", "not set"),
        "virtual_env": os.environ.get("VIRTUAL_ENV", "not set"),
        "conda_env": os.environ.get("CONDA_DEFAULT_ENV", "not set"),
    }


def check_dependencies() -> Dict[str, bool]:
    """Check if key dependencies are installed."""
    dependencies = {
        "camel": "camel",
        "chromadb": "chromadb",
        "sentence_transformers": "sentence_transformers",
        "pypdf": "pypdf",
        "numpy": "numpy",
        "fastapi": "fastapi",
        "streamlit": "streamlit",
        "prometheus_client": "prometheus_client",
    }

    status = {}
    for module, package in dependencies.items():
        try:
            __import__(package)
            status[module] = True
        except ImportError:
            status[module] = False

    return status


def check_data_directory() -> Dict[str, Any]:
    """Check data directory status."""
    data_dir = Path("data")
    status = {
        "exists": data_dir.exists(),
        "subdirs": [],
        "chroma_db": False,
        "processed_files": 0,
    }

    if data_dir.exists():
        for subdir in ["raw", "processed", "chroma_db"]:
            subpath = data_dir / subdir
            if subpath.exists():
                status["subdirs"].append(subdir)
                if subdir == "chroma_db":
                    status["chroma_db"] = True

        # Count processed files
        processed_dir = data_dir / "processed"
        if processed_dir.exists():
            json_files = list(processed_dir.glob("*.json"))
            pkl_files = list(processed_dir.glob("*.pkl"))
            status["processed_files"] = len(json_files) + len(pkl_files)

    return status


def determine_mode() -> str:
    """Determine current development mode."""
    mode = "STANDARD"

    # Check if in development mode
    if Path(".git").exists():
        git_info = get_git_info()
        if git_info["status"] == "dirty":
            mode = "DEVELOPMENT"
        elif git_info["branch"] != "main":
            mode = "BRANCH"

    # Check for development markers
    if Path(".env.local").exists():
        mode = "LOCAL_DEVELOPMENT"

    if Path("tests").exists() and Path(".pytest_cache").exists():
        mode = f"{mode}_WITH_TESTS"

    return mode


def print_header(title: str, char: str = "=") -> None:
    """Print section header."""
    width = 70
    print(f"\n{char * width}")
    print(f"{title:^{width}}")
    print(f"{char * width}")


def print_section(title: str, items: Dict[str, Any], indent: int = 0) -> None:
    """Print section with items."""
    prefix = "  " * indent
    print(f"\n{prefix}{title}:")
    for key, value in items.items():
        if isinstance(value, list):
            value_str = ", ".join(str(v) for v in value) if value else "empty"
        elif isinstance(value, bool):
            value_str = "✓" if value else "✗"
        else:
            value_str = str(value)
        print(f"{prefix}  {key:<20}: {value_str}")


def main() -> int:
    """Main function."""
    print_header("🔍 Eco-Policy-Agent Development Mode Indicator", "=")

    # Determine mode
    mode = determine_mode()
    print(f"\n📋 Development Mode: {mode}")

    # Git information
    git_info = get_git_info()
    print_section("Git Information", git_info)

    # Python information
    python_info = get_python_info()
    print_section("Python Environment", python_info)

    # Environment configuration
    env_info = get_env_info()
    print_section("Environment", env_info)

    # Dependencies
    deps = check_dependencies()
    print_section("Dependencies", deps)

    # Data directory
    data_info = check_data_directory()
    print_section("Data Directory", data_info)

    # Recommendations
    print_header("Recommendations", "-")

    recommendations = []

    # Check .env
    if not Path(".env").exists():
        recommendations.append("⚠️  .env file not found. Run 'make setup' to create one.")

    # Check dependencies
    missing_deps = [k for k, v in deps.items() if not v]
    if missing_deps:
        recommendations.append(
            f"⚠️  Missing dependencies: {', '.join(missing_deps)}. "
            "Run 'make install' to install them."
        )

    # Check data directory
    if not data_info["exists"]:
        recommendations.append("ℹ️  Data directory not found. Run 'make setup' to create it.")
    elif not data_info["chroma_db"]:
        recommendations.append("ℹ️  No indexed documents found. Run 'make index <pdf-file>' to index a document.")

    # Mode-specific recommendations
    if "DEVELOPMENT" in mode:
        recommendations.append("ℹ️  You have uncommitted changes. Consider committing them.")

    if git_info["branch"] != "main" and git_info["branch"] != "unknown":
        recommendations.append(f"ℹ️  You're on branch '{git_info['branch']}', not 'main'.")

    if not recommendations:
        recommendations.append("✅ Everything looks good! You're ready to develop.")

    for rec in recommendations:
        print(f"  {rec}")

    # Footer
    print_header("", "=")
    print(f"  For more information, see: docs/GETTING_STARTED.md")
    print(f"  For help, run: make help")
    print_header("", "=")

    return 0


if __name__ == "__main__":
    sys.exit(main())
