"""
Authentication and authorization models.

This module defines the data models used for authentication and authorization.
"""

from pydantic import BaseModel


class User(BaseModel):
    """User model for authentication."""

    username: str
    email: str | None = None
    full_name: str | None = None
    roles: list[str] = []
    permissions: list[str] = []
    disabled: bool = False


class CreateUserRequest(BaseModel):
    """Request model for creating a user."""

    username: str
    password: str
    email: str | None = None
    full_name: str | None = None
    roles: list[str] = []


class LoginRequest(BaseModel):
    """Request model for user login."""

    username: str
    password: str


class TokenResponse(BaseModel):
    """Response model for token generation."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
