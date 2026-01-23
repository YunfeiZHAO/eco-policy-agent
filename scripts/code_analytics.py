#!/usr/bin/env python3
"""
Code analytics and statistics script for eco-policy-agent.

Generates comprehensive statistics about the codebase:
- Lines of code, comments, documentation
- File type breakdown
- Module complexity analysis
- Dependency analysis
- Test coverage summary
"""

import os
import sys
from pathlib import Path
from collections import defaultdict, Counter
from typing import Dict, List, Tuple
import re


class CodeAnalyzer:
    """Analyze codebase statistics."""

    def __init__(self, root_dir: Path = Path(".")):
        self.root_dir = root_dir
        self.stats = {
            "files": defaultdict(int),
            "lines": defaultdict(int),
            "code_lines": defaultdict(int),
            "comment_lines": defaultdict(int),
            "docstring_lines": defaultdict(int),
            "blank_lines": defaultdict(int),
        }

    def analyze(self) -> Dict:
        """Run complete analysis."""
        print("=" * 70)
        print("🔍 Eco-Policy-Agent Code Analytics")
        print("=" * 70)
        print()

        # Analyze files
        self._analyze_files()

        # Print results
        self._print_summary()
        self._print_by_type()
        self._print_directories()
        self._print_top_files()

        return dict(self.stats)

    def _analyze_files(self):
        """Analyze all files in the codebase."""
        ignore_dirs = {
            ".git", ".venv", "venv", "__pycache__", ".pytest_cache",
            ".ruff_cache", ".mypy_cache", "node_modules", "htmlcov",
            ".uv", "data/chroma_db", "benchmarks"
        }

        for root, dirs, files in os.walk(self.root_dir):
            # Filter ignored directories
            dirs[:] = [d for d in dirs if d not in ignore_dirs]

            for file in files:
                file_path = Path(root) / file
                ext = file_path.suffix

                # Only analyze known file types
                if ext not in [".py", ".md", ".txt", ".yaml", ".yml", ".json", ".toml", ".sh"]:
                    continue

                self._analyze_file(file_path)

    def _analyze_file(self, file_path: Path):
        """Analyze a single file."""
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                lines = f.readlines()

            ext = file_path.suffix
            rel_path = file_path.relative_to(self.root_dir)

            # Count lines
            total_lines = len(lines)
            code_lines = 0
            comment_lines = 0
            docstring_lines = 0
            blank_lines = 0

            if ext == ".py":
                code_lines, comment_lines, docstring_lines, blank_lines = self._analyze_python(lines)
            elif ext == ".md":
                code_lines, comment_lines, docstring_lines, blank_lines = self._analyze_markdown(lines)
            else:
                for line in lines:
                    if line.strip() == "":
                        blank_lines += 1
                    elif line.strip().startswith("#"):
                        comment_lines += 1
                    else:
                        code_lines += 1

            # Update stats
            self.stats["files"][ext] += 1
            self.stats["lines"][ext] += total_lines
            self.stats["code_lines"][ext] += code_lines
            self.stats["comment_lines"][ext] += comment_lines
            self.stats["docstring_lines"][ext] += docstring_lines
            self.stats["blank_lines"][ext] += blank_lines

        except Exception as e:
            print(f"⚠️  Error analyzing {file_path}: {e}")

    def _analyze_python(self, lines: List[str]) -> Tuple[int, int, int, int]:
        """Analyze Python file."""
        code_lines = 0
        comment_lines = 0
        docstring_lines = 0
        blank_lines = 0
        in_docstring = False
        docstring_delim = None

        for line in lines:
            stripped = line.strip()

            # Handle docstrings
            if '"""' in stripped or "'''" in stripped:
                if not in_docstring:
                    in_docstring = True
                    docstring_delim = '"""' if '"""' in stripped else "'''"
                    if stripped.count(docstring_delim) == 2:
                        # Single line docstring
                        docstring_lines += 1
                        in_docstring = False
                    else:
                        docstring_lines += 1
                    continue
                elif in_docstring and docstring_delim in stripped:
                    in_docstring = False
                    docstring_lines += 1
                    continue

            if in_docstring:
                docstring_lines += 1
                continue

            # Regular lines
            if not stripped:
                blank_lines += 1
            elif stripped.startswith("#"):
                comment_lines += 1
            else:
                code_lines += 1

        return code_lines, comment_lines, docstring_lines, blank_lines

    def _analyze_markdown(self, lines: List[str]) -> Tuple[int, int, int, int]:
        """Analyze Markdown file."""
        code_lines = 0
        comment_lines = 0
        docstring_lines = 0
        blank_lines = 0

        for line in lines:
            stripped = line.strip()

            if not stripped:
                blank_lines += 1
            elif stripped.startswith("```"):
                # Code block
                code_lines += 1
            elif stripped.startswith("#"):
                comment_lines += 1
            else:
                docstring_lines += 1

        return code_lines, comment_lines, docstring_lines, blank_lines

    def _print_summary(self):
        """Print overall summary."""
        print("📊 Overall Summary")
        print("-" * 70)

        total_files = sum(self.stats["files"].values())
        total_lines = sum(self.stats["lines"].values())
        total_code = sum(self.stats["code_lines"].values())
        total_docs = sum(self.stats["docstring_lines"].values())
        total_comments = sum(self.stats["comment_lines"].values())

        print(f"Total Files:        {total_files:,}")
        print(f"Total Lines:        {total_lines:,}")
        print(f"Code Lines:         {total_code:,}")
        print(f"Docstring Lines:    {total_docs:,}")
        print(f"Comment Lines:      {total_comments:,}")
        print(f"Blank Lines:        {sum(self.stats['blank_lines'].values()):,}")
        print()

        # Documentation ratio
        if total_code > 0:
            doc_ratio = (total_docs + total_comments) / total_code * 100
            print(f"Documentation Ratio: {doc_ratio:.1f}%")
        print()

    def _print_by_type(self):
        """Print breakdown by file type."""
        print("📁 Breakdown by File Type")
        print("-" * 70)

        headers = ["Type", "Files", "Total Lines", "Code", "Docs", "Comments"]
        print(f"{'Type':<10} {'Files':>8} {'Lines':>12} {'Code':>10} {'Docs':>10} {'Comments':>10}")
        print("-" * 70)

        for ext in [".py", ".md", ".yaml", ".json", ".toml", ".sh"]:
            if ext in self.stats["files"]:
                files = self.stats["files"][ext]
                lines = self.stats["lines"][ext]
                code = self.stats["code_lines"][ext]
                docs = self.stats["docstring_lines"][ext]
                comments = self.stats["comment_lines"][ext]

                print(f"{ext:<10} {files:>8} {lines:>12,} {code:>10,} {docs:>10,} {comments:>10,}")

        print()

    def _print_directories(self):
        """Print breakdown by directory."""
        print("📂 Breakdown by Directory")
        print("-" * 70)

        dir_stats = defaultdict(lambda: {
            "files": 0,
            "lines": 0,
        })

        for root, dirs, files in os.walk(self.root_dir):
            # Skip ignored dirs
            if any(ignored in root for ignored in [".git", ".venv", "__pycache__"]):
                continue

            for file in files:
                file_path = Path(root) / file
                ext = file_path.suffix

                if ext not in [".py", ".md", ".yaml", ".json"]:
                    continue

                try:
                    lines = len(file_path.read_text(encoding="utf-8", errors="ignore").splitlines())
                    rel_dir = file_path.parent.relative_to(self.root_dir)
                    dir_stats[str(rel_dir)]["files"] += 1
                    dir_stats[str(rel_dir)]["lines"] += lines
                except:
                    pass

        # Sort by lines
        sorted_dirs = sorted(dir_stats.items(), key=lambda x: x[1]["lines"], reverse=True)

        print(f"{'Directory':<40} {'Files':>8} {'Lines':>12}")
        print("-" * 70)

        for dir_name, stats in sorted_dirs[:15]:
            print(f"{dir_name:<40} {stats['files']:>8} {stats['lines']:>12,}")

        print()

    def _print_top_files(self):
        """Print largest files."""
        print("📄 Largest Files (by lines)")
        print("-" * 70)

        file_sizes = []

        for root, dirs, files in os.walk(self.root_dir):
            if any(ignored in root for ignored in [".git", ".venv", "__pycache__"]):
                continue

            for file in files:
                file_path = Path(root) / file
                ext = file_path.suffix

                if ext not in [".py", ".md", ".yaml"]:
                    continue

                try:
                    lines = len(file_path.read_text(encoding="utf-8", errors="ignore").splitlines())
                    rel_path = file_path.relative_to(self.root_dir)
                    file_sizes.append((rel_path, lines))
                except:
                    pass

        # Sort and print top 20
        file_sizes.sort(key=lambda x: x[1], reverse=True)

        print(f"{'File':<60} {'Lines':>10}")
        print("-" * 70)

        for file_path, lines in file_sizes[:20]:
            print(f"{str(file_path):<60} {lines:>10,}")

        print()


def main():
    """Main entry point."""
    analyzer = CodeAnalyzer(Path("."))
    analyzer.analyze()

    print("=" * 70)
    print("✅ Analysis complete!")
    print("=" * 70)


if __name__ == "__main__":
    main()
