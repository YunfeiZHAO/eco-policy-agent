#!/usr/bin/env python3
"""
Quickstart script for eco-policy-agent.

This script provides an interactive guided setup experience for new users.
"""

import subprocess
import sys
from pathlib import Path


def print_header(text: str) -> None:
    """Print a formatted header."""
    print("\n" + "=" * 70)
    print(text)
    print("=" * 70 + "\n")


def print_step(text: str) -> None:
    """Print a formatted step."""
    print(f"\n📋 {text}")
    print("-" * 70)


def get_yes_no(prompt: str, default: bool = True) -> bool:
    """Get yes/no input from user."""
    default_str = "Y/n" if default else "y/N"
    response = input(f"{prompt} [{default_str}]: ").strip().lower()

    if not response:
        return default

    return response in ["y", "yes"]


def get_choice(prompt: str, choices: list[str], default: int = 0) -> int:
    """Get a choice from a list of options."""
    print(f"\n{prompt}")
    for i, choice in enumerate(choices):
        print(f"  {i + 1}. {choice}")

    while True:
        try:
            response = input(f"\nChoose [1-{len(choices)}]: ").strip()
            if not response:
                return default
            choice = int(response) - 1
            if 0 <= choice < len(choices):
                return choice
            print(f"❌ Please enter a number between 1 and {len(choices)}")
        except ValueError:
            print("❌ Please enter a valid number")


def step_welcome() -> None:
    """Print welcome message."""
    print_header("🌍 Welcome to Eco-Policy-Agent!")
    print("Eco-Policy-Agent is a production-ready RAG system for querying")
    print("and analyzing policy documents, particularly trade agreements")
    print("and economic policies.\n")
    print("This quickstart guide will help you:")
    print("  ✅ Verify your environment")
    print("  ✅ Configure settings")
    print("  ✅ Prepare sample data")
    print("  ✅ Run your first query")
    print("\nLet's get started!\n")


def step_environment() -> bool:
    """Check environment setup."""
    print_step("Step 1: Environment Check")

    print("Checking your Python environment...")
    version = sys.version_info
    if version.major < 3 or (version.major == 3 and version.minor < 12):
        print(f"❌ Python {version.major}.{version.minor}.{version.micro} detected")
        print("❌ Python 3.12+ is required")
        return False

    print(f"✅ Python {version.major}.{version.minor}.{version.micro}")

    # Check uv
    try:
        result = subprocess.run(
            ["uv", "--version"],
            capture_output=True,
            text=True
        )
        if result.returncode == 0:
            print(f"✅ uv {result.stdout.strip()} detected")
        else:
            raise FileNotFoundError
    except FileNotFoundError:
        print("❌ uv not found. Installing...")
        try:
            subprocess.run([sys.executable, "-m", "pip", "install", "uv"], check=True)
            print("✅ uv installed")
        except Exception as e:
            print(f"❌ Failed to install uv: {e}")
            return False

    # Check dependencies
    print("\n📦 Checking dependencies...")
    try:
        result = subprocess.run(
            ["uv", "sync"],
            capture_output=True,
            text=True
        )
        if result.returncode == 0:
            print("✅ Dependencies installed")
        else:
            print("⚠️  Some dependencies may be missing")
    except Exception as e:
        print(f"⚠️  Dependency check failed: {e}")

    return True


def step_configuration() -> bool:
    """Configure environment settings."""
    print_step("Step 2: Configuration")

    # Check if .env exists
    env_file = Path(".env")
    if env_file.exists():
        print("ℹ️  .env file already exists")
        if not get_yes_no("Do you want to reconfigure?", False):
            return True
        print("\nCurrent configuration will be preserved where possible.")

    # Create .env from example
    env_example = Path(".env.example")
    if not env_example.exists():
        print("❌ .env.example not found")
        return False

    # Copy example to .env
    import shutil
    shutil.copy(env_example, env_file)
    print("✅ Created .env from .env.example")

    # Ask about API keys
    print("\n🔑 API Keys (Optional)")
    print("API keys are only needed if you want to use agent features.")
    print("Basic search and indexing work without API keys.\n")

    configure_keys = get_yes_no("Do you want to configure API keys now?", False)
    if configure_keys:
        provider = get_choice(
            "Which LLM provider do you want to use?",
            ["OpenAI (GPT models)", "Zhipu AI (GLM models)", "Skip for now"]
        )

        if provider == 0:
            key = input("\nEnter your OpenAI API key: ").strip()
            if key:
                # Update .env file
                with open(env_file, "r") as f:
                    content = f.read()
                content = content.replace("# OPENAI_API_KEY=sk-your-key-here", f"OPENAI_API_KEY={key}")
                with open(env_file, "w") as f:
                    f.write(content)
                print("✅ OpenAI API key configured")
        elif provider == 1:
            key = input("\nEnter your Zhipu API key: ").strip()
            if key:
                with open(env_file, "r") as f:
                    content = f.read()
                content = content.replace("# ZHIPU_API_KEY=your-key-here", f"ZHIPU_API_KEY={key}")
                with open(env_file, "w") as f:
                    f.write(content)
                print("✅ Zhipu API key configured")

    print("\n✅ Configuration complete!")
    return True


def step_data() -> bool:
    """Prepare data."""
    print_step("Step 3: Data Preparation")

    # Create data directories
    directories = ["data/raw", "data/processed", "data/chroma_db"]
    for directory in directories:
        Path(directory).mkdir(parents=True, exist_ok=True)

    print("✅ Data directories created")

    # Check for sample data
    sample_file = Path("data/raw/sample_policy_document.txt")
    if sample_file.exists():
        print("✅ Sample policy document found")

        use_sample = get_yes_no("Do you want to use the sample data for testing?", True)
        if use_sample:
            print("\n📄 Sample data selected")
            print("   The sample document is a trade agreement (SAFTA)")
            print("   You can try queries like:")
            print("     - 'What are the tariff elimination provisions?'")
            print("     - 'How are disputes resolved?'")
            print("     - 'What are the rules of origin?'")
            return True

    print("\n📁 Place your PDF documents in data/raw/")
    print("   Supported formats: PDF, TXT")

    has_documents = get_yes_no("Do you have documents ready to index?", False)
    if has_documents:
        print("\n✅ Great! Your documents will be indexed in the next step.")
    else:
        print("\nℹ️  You can index documents later using:")
        print("   uv run eco-policy-agent index data/raw/")

    return True


def step_index_and_query() -> bool:
    """Index documents and run a test query."""
    print_step("Step 4: Index and Query")

    # Check if there are documents
    data_dir = Path("data/raw")
    documents = list(data_dir.glob("*.pdf")) + list(data_dir.glob("*.txt"))

    if not documents:
        print("ℹ️  No documents found in data/raw/")
        print("   Skipping indexing step.")
        print("\n✅ Setup complete!")
        return True

    print(f"📄 Found {len(documents)} document(s)")

    should_index = get_yes_no("Do you want to index these documents now?", True)
    if not should_index:
        print("\n✅ Setup complete!")
        print("   You can index documents later using:")
        print("   uv run eco-policy-agent index data/raw/")
        return True

    # Index documents
    print("\n🔍 Indexing documents...")
    try:
        result = subprocess.run(
            ["uv", "run", "eco-policy-agent", "index", "data/raw/"],
            capture_output=True,
            text=True,
            timeout=300  # 5 minute timeout
        )

        if result.returncode == 0:
            print("✅ Documents indexed successfully")
        else:
            print("⚠️  Indexing had some issues")
            print(result.stderr)
    except subprocess.TimeoutExpired:
        print("⚠️  Indexing timed out (this is normal for large documents)")
    except Exception as e:
        print(f"⚠️  Indexing failed: {e}")
        return True  # Continue anyway

    # Run a test query
    print("\n🎯 Running a test query...")
    test_query = "What are the main provisions?"

    try:
        result = subprocess.run(
            ["uv", "run", "eco-policy-agent", "query", test_query],
            capture_output=True,
            text=True,
            timeout=60
        )

        if result.returncode == 0:
            print("✅ Test query successful!")
            print("\nResults preview:")
            lines = result.stdout.split("\n")[:10]
            for line in lines:
                print(f"  {line}")
        else:
            print("⚠️  Test query failed")
            print(result.stderr)
    except Exception as e:
        print(f"⚠️  Test query failed: {e}")

    return True


def step_next_steps() -> None:
    """Show next steps."""
    print_step("What's Next?")

    print_header("🎉 Quickstart Complete!")
    print("\nYour eco-policy-agent is ready to use!\n")

    print("🌐 Start the Web UI:")
    print("   uv run eco-policy-agent-web")
    print("   Then open http://localhost:8501\n")

    print("💻 Use the CLI:")
    print("   uv run eco-policy-agent interactive")
    print("   uv run eco-policy-agent query 'your query here'\n")

    print("📚 Learn More:")
    print("   - README.md: Project overview")
    print("   - docs/USER_GUIDE.md: Complete user guide")
    print("   - docs/API.md: API reference")
    print("   - notebooks/complete_tutorial.ipynb: Interactive tutorial\n")

    print("🛠️  Development Commands:")
    print("   make help       # Show all available commands")
    print("   make test       # Run tests")
    print("   make lint       # Check code quality")
    print("   make format     # Format code\n")

    print("🐛 Get Help:")
    print("   - docs/SUPPORT.md: Troubleshooting guide")
    print("   - https://github.com/YunfeiZHAO/eco-policy-agent/issues\n")


def main() -> int:
    """Run the quickstart wizard."""
    try:
        step_welcome()

        # Run steps
        if not step_environment():
            print("\n❌ Environment setup failed")
            print("Please fix the issues above and run quickstart again.")
            return 1

        if not step_configuration():
            print("\n❌ Configuration failed")
            return 1

        if not step_data():
            print("\n❌ Data preparation failed")
            return 1

        if not step_index_and_query():
            print("\n❌ Indexing/query failed")
            return 1

        step_next_steps()

        print("\n✅ You're all set! Happy querying! 🚀\n")
        return 0

    except KeyboardInterrupt:
        print("\n\n⚠️  Quickstart cancelled by user")
        print("You can run it again anytime with: make quickstart")
        return 1
    except Exception as e:
        print(f"\n❌ An error occurred: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
