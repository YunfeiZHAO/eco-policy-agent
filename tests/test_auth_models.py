"""
Tests for authentication models.

Tests Pydantic models for user authentication, tokens, and requests.
"""

import pytest

from eco_policy_agent.auth.models import (
    CreateUserRequest,
    LoginRequest,
    TokenResponse,
    User,
)


class TestUser:
    """Test User model."""

    def test_user_creation_with_required_fields(self):
        """Test creating a user with only required fields."""
        user = User(username="testuser")
        assert user.username == "testuser"
        assert user.email is None
        assert user.full_name is None
        assert user.roles == []
        assert user.permissions == []
        assert user.disabled is False

    def test_user_creation_with_all_fields(self):
        """Test creating a user with all fields."""
        user = User(
            username="testuser",
            email="test@example.com",
            full_name="Test User",
            roles=["admin", "user"],
            permissions=["read", "write"],
            disabled=False,
        )
        assert user.username == "testuser"
        assert user.email == "test@example.com"
        assert user.full_name == "Test User"
        assert user.roles == ["admin", "user"]
        assert user.permissions == ["read", "write"]
        assert user.disabled is False

    def test_user_model_serialization(self):
        """Test that User model can be serialized to dict."""
        user = User(
            username="testuser",
            email="test@example.com",
            roles=["admin"]
        )
        data = user.model_dump()
        assert data["username"] == "testuser"
        assert data["email"] == "test@example.com"
        assert data["roles"] == ["admin"]

    def test_user_model_from_dict(self):
        """Test creating User from dictionary."""
        data = {
            "username": "testuser",
            "email": "test@example.com",
            "roles": ["user"]
        }
        user = User(**data)
        assert user.username == "testuser"
        assert user.email == "test@example.com"
        assert user.roles == ["user"]


class TestCreateUserRequest:
    """Test CreateUserRequest model."""

    def test_create_user_request_with_required_fields(self):
        """Test creating a user request with only required fields."""
        request = CreateUserRequest(
            username="newuser",
            password="password123"
        )
        assert request.username == "newuser"
        assert request.password == "password123"
        assert request.email is None
        assert request.full_name is None
        assert request.roles == []

    def test_create_user_request_with_all_fields(self):
        """Test creating a user request with all fields."""
        request = CreateUserRequest(
            username="newuser",
            password="password123",
            email="newuser@example.com",
            full_name="New User",
            roles=["user", "editor"]
        )
        assert request.username == "newuser"
        assert request.password == "password123"
        assert request.email == "newuser@example.com"
        assert request.full_name == "New User"
        assert request.roles == ["user", "editor"]

    def test_create_user_request_serialization(self):
        """Test that CreateUserRequest can be serialized."""
        request = CreateUserRequest(
            username="newuser",
            password="password123"
        )
        data = request.model_dump()
        assert data["username"] == "newuser"
        assert data["password"] == "password123"


class TestLoginRequest:
    """Test LoginRequest model."""

    def test_login_request_creation(self):
        """Test creating a login request."""
        request = LoginRequest(
            username="testuser",
            password="password123"
        )
        assert request.username == "testuser"
        assert request.password == "password123"

    def test_login_request_serialization(self):
        """Test that LoginRequest can be serialized."""
        request = LoginRequest(
            username="testuser",
            password="password123"
        )
        data = request.model_dump()
        assert data["username"] == "testuser"
        assert data["password"] == "password123"

    def test_login_request_from_json(self):
        """Test creating LoginRequest from JSON-like dict."""
        data = {
            "username": "testuser",
            "password": "password123"
        }
        request = LoginRequest(**data)
        assert request.username == "testuser"
        assert request.password == "password123"


class TestTokenResponse:
    """Test TokenResponse model."""

    def test_token_response_with_required_fields(self):
        """Test creating a token response with required fields."""
        response = TokenResponse(
            access_token="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
            expires_in=3600
        )
        assert response.access_token == "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
        assert response.token_type == "bearer"
        assert response.expires_in == 3600

    def test_token_response_with_custom_token_type(self):
        """Test creating a token response with custom token type."""
        response = TokenResponse(
            access_token="token123",
            token_type="Bearer",
            expires_in=7200
        )
        assert response.access_token == "token123"
        assert response.token_type == "Bearer"
        assert response.expires_in == 7200

    def test_token_response_serialization(self):
        """Test that TokenResponse can be serialized to JSON."""
        response = TokenResponse(
            access_token="token123",
            expires_in=3600
        )
        data = response.model_dump()
        assert data["access_token"] == "token123"
        assert data["token_type"] == "bearer"
        assert data["expires_in"] == 3600

    def test_token_response_json_compatible(self):
        """Test that TokenResponse is JSON-compatible for API responses."""
        response = TokenResponse(
            access_token="token123",
            expires_in=3600
        )
        # Should be able to convert to dict for FastAPI JSONResponse
        response_dict = response.model_dump(mode="json")
        assert isinstance(response_dict, dict)
        assert "access_token" in response_dict
        assert "token_type" in response_dict
        assert "expires_in" in response_dict


class TestModelValidation:
    """Test model validation and error handling."""

    def test_user_model_requires_username(self):
        """Test that User model requires username field."""
        with pytest.raises(ValueError):
            User()  # Missing required username field

    def test_login_request_requires_all_fields(self):
        """Test that LoginRequest requires username and password."""
        with pytest.raises(ValueError):
            LoginRequest(username="testuser")  # Missing password

        with pytest.raises(ValueError):
            LoginRequest(password="password123")  # Missing username

    def test_create_user_request_requires_username_and_password(self):
        """Test that CreateUserRequest requires username and password."""
        with pytest.raises(ValueError):
            CreateUserRequest(username="testuser")  # Missing password

        with pytest.raises(ValueError):
            CreateUserRequest(password="password123")  # Missing username

    def test_token_response_requires_access_token_and_expires_in(self):
        """Test that TokenResponse requires access_token and expires_in."""
        with pytest.raises(ValueError):
            TokenResponse(access_token="token123")  # Missing expires_in

        with pytest.raises(ValueError):
            TokenResponse(expires_in=3600)  # Missing access_token
