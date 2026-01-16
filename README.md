# eco-policy-agent

Build agent for economy policy documents

## Overview

This is a Python project for building an agent that processes and analyzes economy policy documents.

## Prerequisites

- Python 3.12 or higher
- [uv](https://github.com/astral-sh/uv) package manager

## Installation

### Install uv (if not already installed)

```bash
pip install uv
```

### Install the project

```bash
# Clone the repository
git clone https://github.com/YunfeiZHAO/eco-policy-agent.git
cd eco-policy-agent

# Install dependencies
uv sync
```

## Usage

After installation, you can run the agent using:

```bash
uv run eco-policy-agent
```

Or install it in development mode:

```bash
uv pip install -e .
eco-policy-agent
```

## Development

### Project Structure

```
eco-policy-agent/
├── src/
│   └── eco_policy_agent/
│       └── __init__.py
├── pyproject.toml
├── .python-version
├── .gitignore
├── LICENSE
└── README.md
```

### Adding Dependencies

To add a new dependency:

```bash
uv add <package-name>
```

### Running Tests

```bash
uv run pytest
```

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
