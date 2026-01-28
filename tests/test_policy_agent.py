#!/usr/bin/env python3
"""
Tests for PolicyDocumentAgent module.

Tests the CamelAI-based agent for querying policy documents using RAG.
"""

import os
from unittest.mock import MagicMock, Mock, patch

import pytest

from eco_policy_agent.agents.policy_agent import PolicyDocumentAgent


class TestPolicyDocumentAgentInit:
    """Test PolicyDocumentAgent initialization."""

    def test_initialization_with_api_key(self, mock_rag_pipeline):
        """Test initialization with provided API key."""
        with patch("eco_policy_agent.agents.policy_agent.ModelFactory"):
            with patch("eco_policy_agent.agents.policy_agent.ChatAgent"):
                agent = PolicyDocumentAgent(
                    rag_pipeline=mock_rag_pipeline,
                    api_key="test_api_key"
                )

                assert agent.rag_pipeline == mock_rag_pipeline
                assert agent.model_type.name == "GLM_4_AIR"
                assert agent.model_platform.name == "ZHIPU"

    def test_initialization_with_env_api_key(self, mock_rag_pipeline):
        """Test initialization with API key from environment."""
        with patch.dict(os.environ, {"ZHIPU_API_KEY": "env_api_key"}):
            with patch("eco_policy_agent.agents.policy_agent.ModelFactory"):
                with patch("eco_policy_agent.agents.policy_agent.ChatAgent"):
                    agent = PolicyDocumentAgent(
                        rag_pipeline=mock_rag_pipeline
                    )

                    assert agent.rag_pipeline == mock_rag_pipeline

    def test_initialization_no_api_key_raises_error(self, mock_rag_pipeline):
        """Test that initialization fails when no API key is available."""
        with patch.dict(os.environ, {}, clear=True):
            with pytest.raises(ValueError, match="API key not found"):
                PolicyDocumentAgent(
                    rag_pipeline=mock_rag_pipeline,
                    api_key=None
                )

    def test_initialization_uses_openai_fallback(self, mock_rag_pipeline):
        """Test that OPENAI_API_KEY is used as fallback."""
        with patch.dict(os.environ, {"OPENAI_API_KEY": "openai_key"}):
            with patch("eco_policy_agent.agents.policy_agent.ModelFactory"):
                with patch("eco_policy_agent.agents.policy_agent.ChatAgent"):
                    agent = PolicyDocumentAgent(
                        rag_pipeline=mock_rag_pipeline
                    )

                    assert agent.rag_pipeline == mock_rag_pipeline


class TestSystemPrompt:
    """Test system prompt generation."""

    def test_get_system_prompt_returns_string(self, mock_rag_pipeline):
        """Test that system prompt returns a string."""
        with patch("eco_policy_agent.agents.policy_agent.ModelFactory"):
            with patch("eco_policy_agent.agents.policy_agent.ChatAgent"):
                agent = PolicyDocumentAgent(
                    rag_pipeline=mock_rag_pipeline,
                    api_key="test_key"
                )

                prompt = agent._get_system_prompt()

                assert isinstance(prompt, str)
                assert len(prompt) > 0
                assert "policy analyst" in prompt.lower()
                assert "guidelines" in prompt.lower()

    def test_system_prompt_contains_key_elements(self, mock_rag_pipeline):
        """Test that system prompt contains required elements."""
        with patch("eco_policy_agent.agents.policy_agent.ModelFactory"):
            with patch("eco_policy_agent.agents.policy_agent.ChatAgent"):
                agent = PolicyDocumentAgent(
                    rag_pipeline=mock_rag_pipeline,
                    api_key="test_key"
                )

                prompt = agent._get_system_prompt()

                # Check for key guidelines
                assert "cite sources" in prompt.lower()
                assert "objective" in prompt.lower()
                assert "context" in prompt.lower()


class TestConstructPrompt:
    """Test prompt construction."""

    def test_construct_prompt_basic(self, mock_rag_pipeline):
        """Test basic prompt construction."""
        with patch("eco_policy_agent.agents.policy_agent.ModelFactory"):
            with patch("eco_policy_agent.agents.policy_agent.ChatAgent"):
                agent = PolicyDocumentAgent(
                    rag_pipeline=mock_rag_pipeline,
                    api_key="test_key"
                )

                question = "What is the policy?"
                context = "This is the context."

                prompt = agent._construct_prompt(question, context)

                assert question in prompt
                assert context in prompt
                assert "Question:" in prompt
                assert "Relevant Context" in prompt
                assert "Answer:" in prompt


class TestQuery:
    """Test query method."""

    def test_query_calls_rag_pipeline(self, mock_rag_pipeline):
        """Test that query method calls RAG pipeline."""
        mock_rag_pipeline.get_context.return_value = "Test context"

        mock_agent_response = Mock()
        mock_agent_response.msg.content = "Test answer"

        with patch("eco_policy_agent.agents.policy_agent.ModelFactory"):
            with patch("eco_policy_agent.agents.policy_agent.ChatAgent") as mock_chat_agent:
                mock_instance = Mock()
                mock_instance.step.return_value = mock_agent_response
                mock_chat_agent.return_value = mock_instance

                agent = PolicyDocumentAgent(
                    rag_pipeline=mock_rag_pipeline,
                    api_key="test_key"
                )

                response = agent.query("Test question")

                mock_rag_pipeline.get_context.assert_called_once()
                assert response == "Test answer"

    def test_query_with_custom_parameters(self, mock_rag_pipeline):
        """Test query with custom parameters."""
        mock_rag_pipeline.get_context.return_value = "Test context"

        mock_agent_response = Mock()
        mock_agent_response.msg.content = "Test answer"

        with patch("eco_policy_agent.agents.policy_agent.ModelFactory"):
            with patch("eco_policy_agent.agents.policy_agent.ChatAgent") as mock_chat_agent:
                mock_instance = Mock()
                mock_instance.step.return_value = mock_agent_response
                mock_chat_agent.return_value = mock_instance

                agent = PolicyDocumentAgent(
                    rag_pipeline=mock_rag_pipeline,
                    api_key="test_key"
                )

                response = agent.query(
                    "Test question",
                    top_k=5,
                    max_context_length=3000,
                    method="vector"
                )

                mock_rag_pipeline.get_context.assert_called_once_with(
                    "Test question",
                    top_k=5,
                    max_length=3000,
                )
                assert response == "Test answer"


class TestChat:
    """Test chat method."""

    def test_chat_with_context_retrieval(self, mock_rag_pipeline):
        """Test chat with context retrieval enabled."""
        mock_agent_response = Mock()
        mock_agent_response.msg.content = "Test answer"

        with patch("eco_policy_agent.agents.policy_agent.ModelFactory"):
            with patch("eco_policy_agent.agents.policy_agent.ChatAgent") as mock_chat_agent:
                mock_instance = Mock()
                mock_instance.step.return_value = mock_agent_response
                mock_chat_agent.return_value = mock_instance

                agent = PolicyDocumentAgent(
                    rag_pipeline=mock_rag_pipeline,
                    api_key="test_key"
                )

                # Mock the query method
                agent.query = Mock(return_value="Context answer")

                response = agent.chat("Test message", retrieve_context=True)

                agent.query.assert_called_once_with("Test message")
                assert response == "Context answer"

    def test_chat_without_context_retrieval(self, mock_rag_pipeline):
        """Test chat without context retrieval."""
        mock_agent_response = Mock()
        mock_agent_response.msg.content = "Direct answer"

        with patch("eco_policy_agent.agents.policy_agent.ModelFactory"):
            with patch("eco_policy_agent.agents.policy_agent.ChatAgent") as mock_chat_agent:
                mock_instance = Mock()
                mock_instance.step.return_value = mock_agent_response
                mock_chat_agent.return_value = mock_instance

                agent = PolicyDocumentAgent(
                    rag_pipeline=mock_rag_pipeline,
                    api_key="test_key"
                )

                response = agent.chat("Test message", retrieve_context=False)

                mock_instance.step.assert_called_once_with("Test message")
                assert response == "Direct answer"


class TestSetHybridAlpha:
    """Test set_hybrid_alpha method."""

    def test_set_hybrid_alpha_with_hybrid_searcher(self, mock_rag_pipeline):
        """Test setting hybrid alpha when hybrid searcher exists."""
        mock_hybrid_searcher = Mock()
        mock_rag_pipeline.hybrid_searcher = mock_hybrid_searcher

        with patch("eco_policy_agent.agents.policy_agent.ModelFactory"):
            with patch("eco_policy_agent.agents.policy_agent.ChatAgent"):
                agent = PolicyDocumentAgent(
                    rag_pipeline=mock_rag_pipeline,
                    api_key="test_key"
                )

                agent.set_hybrid_alpha(0.7)

                mock_hybrid_searcher.set_alpha.assert_called_once_with(0.7)

    def test_set_hybrid_alpha_without_hybrid_searcher(self, mock_rag_pipeline):
        """Test setting hybrid alpha when hybrid searcher doesn't exist."""
        mock_rag_pipeline.hybrid_searcher = None

        with patch("eco_policy_agent.agents.policy_agent.ModelFactory"):
            with patch("eco_policy_agent.agents.policy_agent.ChatAgent"):
                agent = PolicyDocumentAgent(
                    rag_pipeline=mock_rag_pipeline,
                    api_key="test_key"
                )

                # Should not raise
                agent.set_hybrid_alpha(0.7)


class TestCompareSearchMethods:
    """Test compare_search_methods method."""

    def test_compare_search_methods_success(self, mock_rag_pipeline):
        """Test comparing search methods successfully."""
        # Mock RAG pipeline query results
        mock_rag_pipeline.query.side_effect = [
            [{"id": "doc1", "score": 0.9, "combined_score": 0.85}],
            [{"id": "doc2", "score": 0.8}],
            [{"id": "doc3", "score": 0.7, "combined_score": 0.75}],
        ]

        with patch("eco_policy_agent.agents.policy_agent.ModelFactory"):
            with patch("eco_policy_agent.agents.policy_agent.ChatAgent"):
                agent = PolicyDocumentAgent(
                    rag_pipeline=mock_rag_pipeline,
                    api_key="test_key"
                )

                results = agent.compare_search_methods("test question", top_k=3)

                assert "hybrid" in results
                assert "vector" in results
                assert "bm25" in results
                assert results["hybrid"]["count"] == 1
                assert results["hybrid"]["top_ids"] == ["doc1"]

    def test_compare_search_methods_with_errors(self, mock_rag_pipeline):
        """Test comparing search methods with errors."""
        mock_rag_pipeline.query.side_effect = [
            Exception("Search failed")
        ]

        with patch("eco_policy_agent.agents.policy_agent.ModelFactory"):
            with patch("eco_policy_agent.agents.policy_agent.ChatAgent"):
                agent = PolicyDocumentAgent(
                    rag_pipeline=mock_rag_pipeline,
                    api_key="test_key"
                )

                results = agent.compare_search_methods("test question")

                # Should handle errors gracefully
                for method in ["hybrid", "vector", "bm25"]:
                    assert method in results
                    assert "error" in results[method]


class TestExplainSearch:
    """Test explain_search method."""

    def test_explain_search_with_results(self, mock_rag_pipeline):
        """Test explaining search results."""
        mock_results = [
            {
                "id": "doc1",
                "content": "This is the content of the document",
                "combined_score": 0.85,
                "vector_score": 0.80,
                "bm25_score": 0.90,
                "metadata": {
                    "source": "test_document.pdf",
                    "section_title": "Introduction"
                }
            }
        ]
        mock_rag_pipeline.query.return_value = mock_results

        with patch("eco_policy_agent.agents.policy_agent.ModelFactory"):
            with patch("eco_policy_agent.agents.policy_agent.ChatAgent"):
                agent = PolicyDocumentAgent(
                    rag_pipeline=mock_rag_pipeline,
                    api_key="test_key"
                )

                explanation = agent.explain_search("test question")

                assert "test question" in explanation
                assert "Result 1:" in explanation
                assert "test_document.pdf" in explanation
                assert "Introduction" in explanation
                assert "0.85" in explanation

    def test_explain_search_no_results(self, mock_rag_pipeline):
        """Test explaining search when no results found."""
        mock_rag_pipeline.query.return_value = []

        with patch("eco_policy_agent.agents.policy_agent.ModelFactory"):
            with patch("eco_policy_agent.agents.policy_agent.ChatAgent"):
                agent = PolicyDocumentAgent(
                    rag_pipeline=mock_rag_pipeline,
                    api_key="test_key"
                )

                explanation = agent.explain_search("test question")

                assert "No results found" in explanation

    def test_explain_search_with_missing_metadata(self, mock_rag_pipeline):
        """Test explaining search with missing metadata fields."""
        mock_results = [
            {
                "content": "Test content",
                "score": 0.85
            }
        ]
        mock_rag_pipeline.query.return_value = mock_results

        with patch("eco_policy_agent.agents.policy_agent.ModelFactory"):
            with patch("eco_policy_agent.agents.policy_agent.ChatAgent"):
                agent = PolicyDocumentAgent(
                    rag_pipeline=mock_rag_pipeline,
                    api_key="test_key"
                )

                explanation = agent.explain_search("test question")

                # Should handle missing metadata gracefully
                assert "Result 1:" in explanation
                assert "Unknown" in explanation


# Fixtures

@pytest.fixture
def mock_rag_pipeline():
    """Create a mock RAG pipeline."""
    pipeline = MagicMock()
    pipeline.get_context.return_value = "Test context"
    pipeline.query.return_value = []
    pipeline.hybrid_searcher = MagicMock()
    return pipeline
