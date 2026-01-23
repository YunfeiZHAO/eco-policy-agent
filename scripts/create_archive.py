#!/usr/bin/env python3
"""
Create project archive for distribution.

This script creates a complete archive of the eco-policy-agent project
suitable for distribution, backup, or release.
"""

import sys
import subprocess
import shutil
from pathlib import Path
from datetime import datetime


def create_archive():
    """Create project archive."""
    print("=" * 70)
    print("📦 Creating Eco-Policy-Agent Project Archive")
    print("=" * 70)
    print()

    # Get version from git or use default
    try:
        result = subprocess.run(
            ["git", "describe", "--tags", "--abbrev=0"],
            capture_output=True,
            text=True,
            check=False
        )
        if result.returncode == 0:
            version = result.stdout.strip()
        else:
            version = "v0.1.0"
    except:
        version = "v0.1.0"

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    archive_name = f"eco-policy-agent-{version}-{timestamp}"

    print(f"Version: {version}")
    print(f"Archive: {archive_name}")
    print()

    # Create build directory
    build_dir = Path("dist")
    build_dir.mkdir(exist_ok=True)

    # Files to exclude
    exclude = {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        "*.pyc",
        "*.pyo",
        ".uv",
        "data/chroma_db",
        "data/processed/*.json",
        "data/processed/*.pkl",
        "dist",
        "build",
        "*.egg-info",
        ".claude",
    }

    # Create archive using git
    print("Creating archive from git...")
    archive_cmd = [
        "git", "archive",
        "--format=tar.gz",
        f"--output={build_dir / archive_name}.tar.gz",
        "--prefix=eco-policy-agent/",
        "HEAD"
    ]

    try:
        subprocess.run(archive_cmd, check=True)
        print(f"✅ Archive created: {build_dir / archive_name}.tar.gz")
    except subprocess.CalledProcessError as e:
        print(f"❌ Failed to create archive: {e}")
        return 1

    # Create checksum
    print("\n📋 Creating checksum...")
    import hashlib

    archive_path = build_dir / f"{archive_name}.tar.gz"
    sha256_hash = hashlib.sha256()

    with open(archive_path, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            sha256_hash.update(chunk)

    checksum = sha256_hash.hexdigest()

    # Save checksum
    checksum_file = build_dir / f"{archive_name}.sha256"
    checksum_file.write_text(f"{checksum}  {archive_name}.tar.gz\n")

    print(f"✅ Checksum: {checksum[:16]}...")
    print(f"   Saved: {checksum_file}")

    # Get archive size
    size_mb = archive_path.stat().st_size / (1024 * 1024)
    print(f"\n📊 Archive size: {size_mb:.2f} MB")

    # Print summary
    print("\n" + "=" * 70)
    print("📦 Archive Summary")
    print("=" * 70)
    print(f"Archive: {archive_name}.tar.gz")
    print(f"Location: {archive_path.absolute()}")
    print(f"Size: {size_mb:.2f} MB")
    print(f"SHA256: {checksum}")
    print()
    print("✅ Archive ready for distribution!")
    print("=" * 70)

    return 0


if __name__ == "__main__":
    sys.exit(create_archive())
