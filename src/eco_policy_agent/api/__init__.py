"""
REST API for eco-policy-agent.

Provides programmatic access to RAG functionality via REST endpoints.
"""

from .app import app, run_server

__all__ = ["app", "run_server"]
