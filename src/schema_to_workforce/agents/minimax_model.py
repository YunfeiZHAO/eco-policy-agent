"""
Custom model wrapper for Minimax API (Anthropic-compatible).

This module provides a workaround for using Minimax's Anthropic-compatible API
with CamelAI, bypassing the token counting and timeout issues.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Union

import anthropic
from camel.messages import BaseMessage
from camel.models import BaseModelBackend
from camel.types import ChatCompletion, ChatCompletionMessage, ModelType, RoleType
from camel.utils import BaseTokenCounter


class MinimaxTokenCounter(BaseTokenCounter):
    """Simple token counter for Minimax that estimates tokens."""

    def __init__(self, model_type: ModelType | str) -> None:
        self.model_type = model_type

    def encode(self, text: str) -> List[int]:
        """Encode text to tokens (estimate)."""
        # Simple approximation: each character is roughly 0.25 tokens
        return list(range(len(text) // 4))

    def decode(self, tokens: List[int]) -> str:
        """Decode tokens to text (estimate)."""
        # Simple approximation for estimation
        return " " * len(tokens)

    def count_tokens_from_messages(self, messages: List[Dict]) -> int:
        """Estimate token count (rough: 4 chars per token)."""
        total = 0
        for msg in messages:
            content = msg.get("content", "")
            if isinstance(content, str):
                total += len(content) // 4
            elif isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and "text" in block:
                        total += len(block["text"]) // 4
        return total

    def count_tokens_from_prompt(self, prompt: str) -> int:
        """Estimate token count from prompt string."""
        return len(prompt) // 4


class MinimaxModel(BaseModelBackend):
    """Custom model backend for Minimax API (Anthropic-compatible)."""

    def __init__(
        self,
        model_type: ModelType | str,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout: float = 120.0,
        model_config_dict: Optional[Dict[str, Any]] = None,
    ) -> None:
        # Provide default model_config_dict if not specified
        if model_config_dict is None:
            model_config_dict = {"stream": False}
        super().__init__(model_type, model_config_dict, api_key)
        self.base_url = base_url or "https://token-plan-ams.xiaomimimo.com/anthropic"
        self.timeout = timeout

        # Create the Anthropic client (use _api_key from parent class)
        self.client = anthropic.Anthropic(
            api_key=self._api_key,
            base_url=self.base_url,
        )

        # Use the actual model name from env or default
        import os
        self.actual_model = os.getenv("ANTHROPIC_MODEL", str(self.model_type))

        # Create our custom token counter
        self._token_counter = MinimaxTokenCounter(self.model_type)

    @property
    def token_counter(self) -> BaseTokenCounter:
        return self._token_counter

    def _convert_messages(
        self, messages: List[Dict[str, str]]
    ) -> tuple[str, List[Dict[str, str]]]:
        """Convert OpenAI-style messages to Anthropic format.

        Returns:
            tuple of (system_message, user_messages)
        """
        system_content = ""
        user_messages = []

        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")

            if role == "system":
                system_content = content
            elif role == "user":
                user_messages.append({"role": "user", "content": content})
            elif role == "assistant":
                user_messages.append({"role": "assistant", "content": content})

        return system_content, user_messages

    def _run(
        self,
        messages: List[Dict[str, str]],
        response_format: Optional[Any] = None,
        tools: Optional[List[Dict]] = None,
    ) -> ChatCompletion:
        """Run inference using the Minimax API."""

        system_content, user_messages = self._convert_messages(messages)

        # Build kwargs
        kwargs = {
            "model": self.actual_model,
            "max_tokens": 4096,
            "messages": user_messages,
        }

        if system_content:
            kwargs["system"] = system_content

        if tools:
            # Convert tools to Anthropic format if provided
            pass

        try:
            response = self.client.messages.create(**kwargs)

            # Extract text content from response
            text_content = ""
            for block in response.content:
                if hasattr(block, "text"):
                    text_content += block.text

            # Convert to ChatCompletion format
            return ChatCompletion(
                id=response.id or "minimax-response",
                choices=[
                    {
                        "finish_reason": "stop",
                        "index": 0,
                        "message": ChatCompletionMessage(
                            content=text_content,
                            role="assistant",
                        ),
                    }
                ],
                created=int(response.timestamp.timestamp()) if hasattr(response, "timestamp") else 0,
                model=self.actual_model,
                object="chat.completion",
                usage={
                    "completion_tokens": response.usage.output_tokens if hasattr(response, "usage") else 0,
                    "prompt_tokens": response.usage.input_tokens if hasattr(response, "usage") else 0,
                    "total_tokens": (response.usage.input_tokens + response.usage.output_tokens) if hasattr(response, "usage") else 0,
                },
            )
        except Exception as e:
            # Return a minimal response on error
            return ChatCompletion(
                id="error",
                choices=[
                    {
                        "finish_reason": "stop",
                        "index": 0,
                        "message": ChatCompletionMessage(
                            content=f"Error: {str(e)}",
                            role="assistant",
                        ),
                    }
                ],
                created=0,
                model=self.actual_model,
                object="chat.completion",
                usage={"completion_tokens": 0, "prompt_tokens": 0, "total_tokens": 0},
            )

    def check_model_input(self, model_type: ModelType | str) -> bool:
        """Check if model type is valid."""
        return True  # Accept any model name for Minimax

    async def _arun(
        self,
        messages: List[Dict[str, str]],
        response_format: Optional[Any] = None,
        tools: Optional[List[Dict]] = None,
    ) -> ChatCompletion:
        """Async version - just calls the sync version."""
        return self._run(messages, response_format, tools)
