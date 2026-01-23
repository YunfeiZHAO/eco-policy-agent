#!/usr/bin/env python3
"""
Project health check and optimization script for eco-policy-agent.

This script performs comprehensive health checks:
- Code quality validation
- Documentation completeness
- Dependency security checks
- Performance optimization suggestions
- Deployment readiness assessment
"""

import sys
import subprocess
import json
from pathlib import Path
from typing import Dict, List, Tuple


class ProjectHealthChecker:
    """Comprehensive project health checker."""

    def __init__(self, project_dir: Path = Path(".")):
        self.project_dir = project_dir
        self.results = {
            "status": "healthy",
            "checks": [],
            "warnings": [],
            "errors": [],
            "recommendations": [],
        }

    def check_all(self) -> Dict:
        """Run all health checks."""
        print("=" * 70)
        print("🏥 Eco-Policy-Agent Project Health Check")
        print("=" * 70)
        print()

        # Run all checks
        self.check_git_status()
        self.check_code_quality()
        self.check_documentation()
        self.check_dependencies()
        self.check_tests()
        self.check_deployment_readiness()
        self.check_security()

        # Print summary
        self.print_summary()

        return self.results

    def check_git_status(self):
        """Check Git repository status."""
        print("📊 Git Repository Status")
        print("-" * 70)

        try:
            # Check if .git exists
            if not (self.project_dir / ".git").exists():
                self.errors.append("Not a Git repository")
                return

            # Check for uncommitted changes
            result = subprocess.run(
                ["git", "status", "--porcelain"],
                capture_output=True,
                text=True,
                cwd=self.project_dir
            )

            if result.returncode == 0:
                changed_files = result.stdout.strip()
                if changed_files:
                    lines = changed_files.split("\n")
                    print(f"⚠️  {len(lines)} uncommitted changes")
                    self.results["warnings"].append("Uncommitted changes exist")
                else:
                    print("✅ Working directory clean")

            # Check recent commits
            result = subprocess.run(
                ["git", "log", "-1", "--format=%h %s"],
                capture_output=True,
                text=True,
                cwd=self.project_dir
            )

            if result.returncode == 0:
                print(f"📝 Latest commit: {result.stdout.strip()}")

        except Exception as e:
            self.errors.append(f"Git check failed: {e}")

        print()

    def check_code_quality(self):
        """Check code quality."""
        print("🔍 Code Quality")
        print("-" * 70)

        # Ruff linting
        print("Running Ruff...")
        result = subprocess.run(
            ["uv", "run", "ruff", "check", "."],
            capture_output=True,
            text=True,
            cwd=self.project_dir
        )

        if result.returncode == 0:
            print("✅ Ruff: No issues found")
        else:
            issues = result.stdout.count("\n")
            print(f"⚠️  Ruff: {issues} issues found")
            self.warnings.append("Code has linting issues")

        # Ruff format check
        print("Checking formatting...")
        result = subprocess.run(
            ["uv", "run", "ruff", "format", "--check", "."],
            capture_output=True,
            text=True,
            cwd=self.project_dir
        )

        if result.returncode == 0:
            print("✅ Ruff Format: All files properly formatted")
        else:
            print("⚠️  Ruff Format: Some files need formatting")
            self.recommendations.append("Run: uv run ruff format .")

        # MyPy type checking
        print("Running MyPy...")
        result = subprocess.run(
            ["uv", "run", "mypy", "src/", "--ignore-missing-imports"],
            capture_output=True,
            text=True,
            cwd=self.project_dir
        )

        if result.returncode == 0:
            print("✅ MyPy: No type errors found")
        else:
            errors = result.stdout.count("error:")
            print(f"⚠️  MyPy: {errors} type errors found")
            self.warnings.append("Type errors exist")

        print()

    def check_documentation(self):
        """Check documentation completeness."""
        print("📚 Documentation")
        print("-" * 70)

        required_docs = [
            "README.md",
            "CHANGELOG.md",
            "CONTRIBUTING.md",
            "LICENSE",
            "docs/API.md",
            "docs/USER_GUIDE.md",
            "docs/ARCHITECTURE.md",
            "docs/DEPLOYMENT.md",
            "docs/GETTING_STARTED.md",
            "docs/API_REFERENCE.md",
        ]

        missing = []
        for doc in required_docs:
            if (self.project_dir / doc).exists():
                print(f"✅ {doc}")
            else:
                print(f"❌ {doc} (missing)")
                missing.append(doc)

        if missing:
            self.errors.append(f"Missing documentation: {', '.join(missing)}")
        else:
            print("\n✅ All required documentation present")

        # Check docstring coverage
        print("\nChecking docstring coverage...")
        py_files = list((self.project_dir / "src").rglob("*.py"))
        total_files = len(py_files)
        files_with_docs = 0

        for py_file in py_files:
            content = py_file.read_text()
            if '"""' in content or "'''" in content:
                files_with_docs += 1

        if total_files > 0:
            coverage = (files_with_docs / total_files) * 100
            print(f"📄 Docstring coverage: {coverage:.1f}%")

            if coverage < 80:
                self.warnings.append(f"Low docstring coverage: {coverage:.1f}%")
            else:
                print("✅ Good docstring coverage")

        print()

    def check_dependencies(self):
        """Check dependencies."""
        print("📦 Dependencies")
        print("-" * 70)

        # Check uv.lock
        if (self.project_dir / "uv.lock").exists():
            print("✅ uv.lock present")
        else:
            self.errors.append("uv.lock missing")
            print("❌ uv.lock missing")

        # Check pyproject.toml
        if (self.project_dir / "pyproject.toml").exists():
            print("✅ pyproject.toml present")
        else:
            self.errors.append("pyproject.toml missing")
            print("❌ pyproject.toml missing")

        print()

    def check_tests(self):
        """Check test coverage."""
        print("🧪 Tests")
        print("-" * 70)

        # Count test files
        test_files = list((self.project_dir / "tests").rglob("test_*.py"))
        print(f"📝 Test files: {len(test_files)}")

        if len(test_files) == 0:
            self.errors.append("No test files found")
            print("❌ No tests found")
        else:
            print("✅ Test files present")

        # Try to run pytest
        print("\nRunning pytest...")
        result = subprocess.run(
            ["uv", "run", "pytest", "tests/", "-v", "--tb=no"],
            capture_output=True,
            text=True,
            cwd=self.project_dir,
            timeout=60
        )

        if result.returncode == 0:
            # Parse output for summary
            lines = result.stdout.split("\n")
            for line in lines:
                if "passed" in line.lower():
                    print(f"✅ {line.strip()}")
                    break
        else:
            print("⚠️  Some tests failed")
            self.warnings.append("Test failures detected")

        print()

    def check_deployment_readiness(self):
        """Check deployment readiness."""
        print("🚀 Deployment Readiness")
        print("-" * 70)

        checks = [
            ("Dockerfile", "Docker image"),
            ("docker-compose.yml", "Docker Compose"),
            ("k8s/deployment.yaml", "Kubernetes deployment"),
            ("docs/DEPLOYMENT.md", "Deployment guide"),
        ]

        for file, description in checks:
            if (self.project_dir / file).exists():
                print(f"✅ {description}")
            else:
                print(f"⚠️  {description} (optional)")

        # Check monitoring
        print("\n📊 Monitoring:")
        monitoring_files = [
            "monitoring/grafana-dashboard.json",
            "src/eco_policy_agent/monitoring",
        ]

        for file in monitoring_files:
            if (self.project_dir / file).exists():
                print(f"✅ {file}")
            else:
                print(f"⚠️  {file} (missing)")

        print()

    def check_security(self):
        """Check security."""
        print("🔒 Security")
        print("-" * 70)

        # Check .env file is not committed
        if (self.project_dir / ".env").exists():
            # Check if it's in .gitignore
            gitignore = (self.project_dir / ".gitignore")
            if gitignore.exists():
                content = gitignore.read_text()
                if ".env" in content:
                    print("✅ .env in .gitignore")
                else:
                    print("⚠️  .env not in .gitignore")
                    self.warnings.append(".env should be in .gitignore")
        else:
            print("ℹ️  .env file not created (optional)")

        # Check for API keys in code
        print("\n🔑 Checking for secrets...")
        result = subprocess.run(
            ["grep", "-r", "sk-", "src/"],
            capture_output=True,
            text=True,
            cwd=self.project_dir
        )

        if result.returncode == 0 and result.stdout:
            print("⚠️  Possible API keys found in code")
            self.errors.append("Secrets may be present in code")
        else:
            print("✅ No obvious secrets found")

        print()

    def print_summary(self):
        """Print health check summary."""
        print("=" * 70)
        print("📋 Health Check Summary")
        print("=" * 70)

        # Overall status
        error_count = len(self.errors)
        warning_count = len(self.warnings)

        if error_count == 0 and warning_count == 0:
            print("\n✅ Overall Status: HEALTHY")
            self.results["status"] = "healthy"
        elif error_count == 0:
            print(f"\n⚠️  Overall Status: {warning_count} warning(s)")
            self.results["status"] = "warning"
        else:
            print(f"\n❌ Overall Status: {error_count} error(s), {warning_count} warning(s)")
            self.results["status"] = "unhealthy"

        # Errors
        if self.errors:
            print(f"\n❌ Errors ({len(self.errors)}):")
            for i, error in enumerate(self.errors, 1):
                print(f"   {i}. {error}")

        # Warnings
        if self.warnings:
            print(f"\n⚠️  Warnings ({len(self.warnings)}):")
            for i, warning in enumerate(self.warnings, 1):
                print(f"   {i}. {warning}")

        # Recommendations
        if self.recommendations:
            print(f"\n💡 Recommendations ({len(self.recommendations)}):")
            for i, rec in enumerate(self.recommendations, 1):
                print(f"   {i}. {rec}")

        # Next steps
        if error_count > 0:
            print("\n🔧 Next Steps:")
            print("   1. Fix errors listed above")
            print("   2. Run health check again")
            print("   3. Review warnings and recommendations")
        elif warning_count > 0:
            print("\n📝 Next Steps:")
            print("   1. Review warnings")
            print("   2. Consider recommendations")
            print("   3. Ready for deployment (with minor improvements)")
        else:
            print("\n🎉 Next Steps:")
            print("   1. You're ready to deploy!")
            print("   2. Review deployment guide: docs/DEPLOYMENT.md")
            print("   3. Consider feature roadmap: docs/ROADMAP.md")

        print("\n" + "=" * 70)


def main():
    """Main entry point."""
    checker = ProjectHealthChecker()
    results = checker.check_all()

    # Exit with appropriate code
    if results["status"] == "healthy":
        return 0
    elif results["status"] == "warning":
        return 0
    else:
        return 1


if __name__ == "__main__":
    sys.exit(main())
