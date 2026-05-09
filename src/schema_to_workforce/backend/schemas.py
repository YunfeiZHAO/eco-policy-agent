"""Pydantic request / response models shared across routes."""

from __future__ import annotations

from pydantic import BaseModel, Field


class CreateDatabaseRequest(BaseModel):
    name: str
    embedding_model: str = "all-MiniLM-L6-v2"
    chunking_strategy: str = "hierarchical"
    chunk_size: int = 512
    chunk_overlap: int = 50
    use_enhanced: bool = True
    description: str = ""


class QueryRequest(BaseModel):
    query: str
    top_k: int = 5
    method: str = "hybrid"


class AgentQueryRequest(BaseModel):
    question: str
    top_k: int = 3
    method: str = "hybrid"
    max_context_length: int = 2000


class AgentChatRequest(BaseModel):
    message: str
    use_context: bool = True


class HybridAlphaRequest(BaseModel):
    alpha: float = Field(ge=0.0, le=1.0)


class AnnotationRequest(BaseModel):
    is_good: bool | None = None
