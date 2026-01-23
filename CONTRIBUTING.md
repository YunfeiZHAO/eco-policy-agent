# Contributing to Eco-Policy-Agent

Thank you for your interest in contributing to eco-policy-agent! This document provides guidelines and instructions for contributing.

## Table of Contents

- [Code of Conduct](#code-of-conduct)
- [Getting Started](#getting-started)
- [Development Workflow](#development-workflow)
- [Coding Standards](#coding-standards)
- [Testing Guidelines](#testing-guidelines)
- [Documentation](#documentation)
- [Pull Request Process](#pull-request-process)
- [Release Process](#release-process)

## Code of Conduct

Please be respectful and constructive in all interactions. We aim to maintain a welcoming and inclusive community.

## Getting Started

### Prerequisites

- Python 3.12 or higher
- [uv](https://github.com/astral-sh/uv) package manager
- Git
- GitHub account

### Initial Setup

```bash
# Fork the repository on GitHub
# Clone your fork
git clone https://github.com/YOUR_USERNAME/eco-policy-agent.git
cd eco-policy-agent

# Add upstream remote
git remote add upstream https://github.com/YunfeiZHAO/eco-policy-agent.git

# Install development dependencies
uv sync --dev

# Install pre-commit hooks
pre-commit install
```

### Development Environment

```bash
# Activate the virtual environment
source .venv/bin/activate  # Linux/macOS
# or
.venv\Scripts\activate  # Windows

# Verify installation
eco-policy-agent --version
```

## Development Workflow

### 1. Create a Branch

```bash
# Sync with upstream
git fetch upstream
git checkout main
git merge upstream/main

# Create a feature branch
git checkout -b feature/your-feature-name
# or
git checkout -b fix/your-bug-fix
```

### 2. Make Changes

```bash
# Make your changes
# Edit files, add features, fix bugs

# Run pre-commit hooks
pre-commit run --all-files

# Run tests
uv run pytest tests/ -v

# Run linting
uv run ruff check .
uv run ruff format .
```

### 3. Commit Changes

```bash
# Stage changes
git add .

# Commit with conventional commit message
git commit -m "feat: add support for DOCX files"
```

### Conventional Commit Messages

We use conventional commits:

- `feat:` New feature
- `fix:` Bug fix
- `docs:` Documentation changes
- `style:` Code style changes (formatting, etc.)
- `refactor:` Code refactoring
- `test:` Test changes
- `chore:` Maintenance tasks

**Examples:**
```
feat: add multi-language support
fix: resolve memory leak in embedding generation
docs: update API documentation
test: add integration tests for chunking
refactor: improve error handling in pipeline
```

### 4. Push and Create Pull Request

```bash
# Push to your fork
git push origin feature/your-feature-name

# Create pull request on GitHub
```

## Coding Standards

### Python Style

We follow:
- **PEP 8** for Python style
- **Ruff** for linting and formatting
- **Type hints** for all public APIs
- **Docstrings** for all modules, classes, and functions

### Type Hints

```python
from typing import List, Dict, Any, Optional

def search_documents(
    query: str,
    top_k: int = 5,
    filters: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Search for documents matching the query.

    Args:
        query: Search query string
        top_k: Number of results to return
        filters: Optional metadata filters

    Returns:
        List of search results with scores
    """
    ...
```

### Docstrings

We use Google style docstrings:

```python
def process_document(file_path: str) -> ParsedDocument:
    """Process a document and extract its content.

    This function parses the document, identifies structure,
    and returns a ParsedDocument object.

    Args:
        file_path: Path to the document file

    Returns:
        ParsedDocument object with extracted content

    Raises:
        DocumentParsingError: If the document cannot be parsed
        FileNotFoundError: If the file doesn't exist

    Example:
        >>> doc = process_document("agreement.pdf")
        >>> print(doc.title)
        'Singapore-Australia Free Trade Agreement'
    """
    ...
```

### Error Handling

```python
from eco_policy_agent.exceptions import DocumentParsingError

try:
    result = parse_document(path)
except DocumentParsingError as e:
    logger.error(f"Failed to parse document: {e}")
    # Handle error appropriately
```

### Logging

```python
from eco_policy_agent.config import get_logger

logger = get_logger(__name__)

logger.debug("Detailed diagnostic information")
logger.info("General informational message")
logger.warning("Warning about unexpected issue")
logger.error("Error message for failure")
```

## Testing Guidelines

### Test Structure

```
tests/
├── test_rag_system.py           # Unit tests for RAG components
├── test_basic_functionality.py  # Integration tests
├── test_evaluation.py           # Evaluation metrics tests
└── test_integration_sample_data.py  # Tests with sample data
```

### Writing Tests

```python
import pytest
from eco_policy_agent.rag.chunker import DocumentChunker, ChunkingStrategy

def test_hierarchical_chunking():
    """Test hierarchical chunking strategy."""
    chunker = DocumentChunker(
        strategy=ChunkingStrategy.HIERARCHICAL,
        chunk_size=512,
    )

    chunks = chunker.chunk_document(sample_document)

    assert len(chunks) > 0
    assert all(c.content for c in chunks)
    assert all(c.metadata for c in chunks)
```

### Running Tests

```bash
# Run all tests
pytest tests/ -v

# Run specific test file
pytest tests/test_rag_system.py -v

# Run with coverage
pytest tests/ --cov=src/eco_policy_agent --cov-report=html

# Run specific test
pytest tests/test_chunker.py::test_hierarchical_chunking -v
```

### Test Coverage

We aim for:
- **Unit tests**: 80%+ coverage
- **Integration tests**: Key workflows covered
- **Critical paths**: 100% coverage

## Documentation

### Code Documentation

- Every module should have a module docstring
- Every public class should have a class docstring
- Every public function should have a function docstring

### API Documentation

API documentation is generated from docstrings. Ensure:
- All parameters are documented
- Return types are specified
- Raises are documented
- Examples are provided for complex functions

### User Documentation

User-facing documentation should be:
- Clear and concise
- Include examples
- Cover common use cases
- Address edge cases

## Pull Request Process

### PR Title

Use conventional commit format:
```
feat: add support for DOCX files
fix: resolve memory leak in embeddings
docs: update installation guide
```

### PR Description

Include:
- **Summary**: What changes were made and why
- **Type**: Feature, bug fix, refactor, etc.
- **Testing**: How changes were tested
- **Breaking Changes**: Any breaking changes
- **Screenshots**: For UI changes

### PR Checklist

- [ ] Code follows project style guidelines
- [ ] Tests added/updated
- [ ] Documentation updated
- [ ] All tests pass
- [ ] Pre-commit hooks pass
- [ ] No merge conflicts

### Review Process

1. **Automated Checks**: CI runs tests, linting, security scans
2. **Code Review**: Maintainer reviews code
3. **Feedback**: Address review comments
4. **Approval**: PR approved and merged

## Release Process

Releases are automated via GitHub Actions.

### Creating a Release

```bash
# Update version in pyproject.toml
# Update CHANGELOG.md

# Commit changes
git add pyproject.toml CHANGELOG.md
git commit -m "chore: bump version to 0.2.0"

# Create and push tag
git tag v0.2.0
git push upstream v0.2.0
```

The release workflow will:
1. Run CI checks
2. Build Docker image
3. Push to GHCR
4. Create GitHub release
5. Publish to PyPI

### Version Numbers

We use semantic versioning: `MAJOR.MINOR.PATCH`

- **MAJOR**: Breaking changes
- **MINOR**: New features (backwards compatible)
- **PATCH**: Bug fixes (backwards compatible)

Examples:
- `0.1.0` → `0.2.0`: New feature
- `0.2.0` → `0.2.1`: Bug fix
- `0.2.1` → `1.0.0`: Breaking change

## Development Areas

We welcome contributions in:

### High Priority
- [ ] Performance optimization
- [ ] Additional document types (DOCX, HTML, TXT)
- [ ] Multilingual support improvements
- [ ] Error handling enhancements

### Medium Priority
- [ ] Web UI improvements
- [ ] Additional embedding models
- [ ] Advanced search features
- [ ] Export functionality enhancements

### Low Priority
- [ ] Documentation improvements
- [ ] Example notebooks
- [ ] Benchmarking tools
- [ ] CLI enhancements

## Getting Help

### Questions?

- Open a GitHub Discussion
- Check existing issues
- Read the documentation

### Bugs?

- Search existing issues
- Create a new issue with template
- Include reproduction steps

### Feature Requests?

- Check existing feature requests
- Create a new issue
- Describe use case and proposed solution

## Recognition

Contributors will be:
- Listed in CONTRIBUTORS.md
- Mentioned in release notes
- Credited in significant features

## License

By contributing, you agree that your contributions will be licensed under the MIT License.

---

Thank you for contributing to eco-policy-agent! 🎉
