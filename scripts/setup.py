#!/usr/bin/env python3
"""
Quick setup script for eco-policy-agent.

This script helps users get started with eco-policy-agent by:
1. Checking Python version
2. Installing dependencies
3. Setting up environment variables
4. Running basic validation
"""

import subprocess
import sys
from pathlib import Path


def check_python_version():
    """Check if Python version is compatible."""
    version = sys.version_info
    if version.major < 3 or (version.major == 3 and version.minor < 12):
        print(f"❌ Python {version.major}.{version.minor}.{version.micro} detected")
        print("❌ Python 3.12+ is required")
        print("\nPlease upgrade Python:")
        print("  - Download: https://www.python.org/downloads/")
        print("  - Or use: pyenv/env/conda")
        return False
    print(f"✅ Python {version.major}.{version.minor}.{version.micro} detected")
    return True


def check_uv():
    """Check if uv package manager is installed."""
    try:
        result = subprocess.run(
            ["uv", "--version"],
            capture_output=True,
            text=True
        )
        if result.returncode == 0:
            print(f"✅ uv {result.stdout.strip()} detected")
            return True
    except FileNotFoundError:
        pass
    print("❌ uv not found")
    print("\nInstalling uv...")
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "uv"], check=True)
        print("✅ uv installed successfully")
        return True
    except Exception as e:
        print(f"❌ Failed to install uv: {e}")
        return False


def install_dependencies():
    """Install project dependencies."""
    print("\n📦 Installing dependencies...")
    try:
        subprocess.run(["uv", "sync"], check=True)
        print("✅ Dependencies installed")
        return True
    except Exception as e:
        print(f"❌ Failed to install dependencies: {e}")
        return False


def setup_env_file():
    """Create .env file if it doesn't exist."""
    env_file = Path(".env")
    if env_file.exists():
        print("ℹ️  .env file already exists")
        return True

    print("📝 Creating .env file...")
    env_content = """# Environment variables for eco-policy-agent

# OpenAI API (for GPT models)
# OPENAI_API_KEY=your-key-here

# Zhipu API (for GLM models)
# ZHIPU_API_KEY=your-key-here

# Log level (DEBUG, INFO, WARNING, ERROR)
LOG_LEVEL=INFO
"""

    try:
        env_file.write_text(env_content)
        print("✅ .env file created")
        print("\n⚠️  Please edit .env to add your API keys if using the agent")
        return True
    except Exception as e:
        print(f"❌ Failed to create .env file: {e}")
        return False


def create_data_directories():
    """Create necessary data directories."""
    print("\n📁 Creating data directories...")
    directories = [
        "data/raw",
        "data/processed",
        "data/chroma_db",
    ]

    for directory in directories:
        Path(directory).mkdir(parents=True, exist_ok=True)
        print(f"✅ Created {directory}/")

    # Add placeholder files
    (Path("data/raw") / ".gitkeep").touch()
    (Path("data/raw") / "README.md").write_text("# Place your PDF documents here\n")

    print("ℹ️  Place your PDF documents in data/raw/")
    return True


def run_validation():
    """Run basic validation checks."""
    print("\n🔍 Running validation...")

    # Import check
    try:
        from eco_policy_agent import __version__  # noqa: F401 (importing for availability check)
        print("✅ Module import successful")
    except ImportError as e:
        print(f"❌ Import failed: {e}")
        return False

    # Component check
    try:
        from eco_policy_agent.rag.chunker import DocumentChunker  # noqa: F401
        from eco_policy_agent.rag.enhanced_pipeline import EnhancedRAGPipeline  # noqa: F401
        from eco_policy_agent.rag.pipeline import RAGPipeline  # noqa: F401
        print("✅ Core components loaded successfully")
    except ImportError as e:
        print(f"❌ Component import failed: {e}")
        return False

    return True


def show_next_steps():
    """Display next steps for the user."""
    print("\n" + "="*70)
    print("🎉 Setup Complete!")
    print("="*70)
    print("\n📚 Quick Start:")
    print("   1. Place PDF documents in data/raw/")
    print("   2. Edit .env to add API keys (optional for agent)")
    print("   3. Run: uv run eco-policy-agent interactive")
    print("\n🌐 Web UI:")
    print("   Run: uv run eco-policy-agent-web")
    print("   Open: http://localhost:8501")
    print("\n📖 Documentation:")
    print("   - README.md: Overview and quick start")
    print("   - docs/USER_GUIDE.md: Complete guide")
    print("   - docs/API.md: API reference")
    print("   - docs/DEVELOPMENT.md: For contributors")
    print("\n🐛 Need Help?")
    print("   - docs/SUPPORT.md: Troubleshooting")
    print("   - https://github.com/YunfeiZHAO/eco-policy-agent/issues")
    print("\n💡 Tips:")
    print("   - Use 'make help' to see all available commands")
    print("   - Use 'make quickstart' for guided setup")
    print("   - View notebooks/complete_tutorial.ipynb for examples")
    print("\n" + "="*70)


def main():
    """Run the setup process."""
    print("="*70)
    print("🚀 Eco-Policy-Agent Setup")
    print("="*70)
    print()

    steps = [
        ("Python Version", check_python_version),
        ("Package Manager", check_uv),
        ("Dependencies", install_dependencies),
        ("Environment", setup_env_file),
        ("Directories", create_data_directories),
        ("Validation", run_validation),
    ]

    for step_name, step_func in steps:
        if not step_func():
            print("\n❌ Setup failed at:", step_name)
            print("\nPlease fix the issue above and run this script again.")
            sys.exit(1)

    show_next_steps()
    print("\n✅ All checks passed! You're ready to use eco-policy-agent!")
    print("\n" + "="*70)


if __name__ == "__main__":
    main()
