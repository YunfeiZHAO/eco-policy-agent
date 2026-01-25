"""
JWT (JSON Web Token) management for authentication.

Handles token generation, verification, and refresh logic.
"""

import os
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

import jwt

# JWT configuration
JWT_SECRET = os.getenv("JWT_SECRET", "your-secret-key-change-in-production")
JWT_ALGORITHM = "HS256"

# Token expiration times (in seconds)
ACCESS_TOKEN_EXPIRE = int(os.getenv("ACCESS_TOKEN_EXPIRE", "3600"))  # 1 hour
REFRESH_TOKEN_EXPIRE = int(os.getenv("REFRESH_TOKEN_EXPIRE", "2592000"))  # 30 days


class TokenType(Enum):
    """Token types."""
    ACCESS = "access"
    REFRESH = "refresh"


@dataclass
class TokenPayload:
    """JWT token payload."""
    user_id: str
    username: str
    email: str
    roles: List[str] = field(default_factory=list)
    permissions: List[str] = field(default_factory=list)
    token_type: str = TokenType.ACCESS.value
    exp: int = field(init=False)
    iat: int = field(init=False)
    jti: str = field(init=False)

    def __post_init__(self):
        """Set timestamps and generate unique ID."""
        now = int(time.time())
        self.iat = now
        self.jti = f"{self.user_id}-{now}"

        # Set expiration based on token type
        if self.token_type == TokenType.ACCESS.value:
            self.exp = now + ACCESS_TOKEN_EXPIRE
        else:
            self.exp = now + REFRESH_TOKEN_EXPIRE


class JWTManager:
    """
    Manages JWT token creation and verification.

    Features:
    - Access and refresh token generation
    - Token validation and decoding
    - Token refresh mechanism
    - Configurable expiration times
    """

    def __init__(
        self,
        secret: str = JWT_SECRET,
        algorithm: str = JWT_ALGORITHM,
        access_token_expire: int = ACCESS_TOKEN_EXPIRE,
        refresh_token_expire: int = REFRESH_TOKEN_EXPIRE,
    ):
        """
        Initialize JWT manager.

        Args:
            secret: Secret key for signing tokens
            algorithm: JWT algorithm to use
            access_token_expire: Access token expiration in seconds
            refresh_token_expire: Refresh token expiration in seconds
        """
        self.secret = secret
        self.algorithm = algorithm
        self.access_token_expire = access_token_expire
        self.refresh_token_expire = refresh_token_expire

        # Warn if using default secret
        if secret == "your-secret-key-change-in-production":
            import logging
            logging.warning(
                "Using default JWT secret! "
                "Set JWT_SECRET environment variable in production."
            )

    def create_access_token(
        self,
        user_id: str,
        username: str,
        email: str,
        roles: List[str],
        permissions: List[str],
    ) -> str:
        """
        Create an access token.

        Args:
            user_id: User ID
            username: Username
            email: User email
            roles: List of user roles
            permissions: List of user permissions

        Returns:
            Encoded JWT access token
        """
        payload = TokenPayload(
            user_id=user_id,
            username=username,
            email=email,
            roles=roles,
            permissions=permissions,
            token_type=TokenType.ACCESS.value,
        )

        return self._encode_token(payload.__dict__)

    def create_refresh_token(
        self,
        user_id: str,
        username: str,
        email: str,
    ) -> str:
        """
        Create a refresh token.

        Args:
            user_id: User ID
            username: Username
            email: User email

        Returns:
            Encoded JWT refresh token
        """
        payload = TokenPayload(
            user_id=user_id,
            username=username,
            email=email,
            token_type=TokenType.REFRESH.value,
        )

        return self._encode_token(payload.__dict__)

    def create_token_pair(
        self,
        user_id: str,
        username: str,
        email: str,
        roles: List[str],
        permissions: List[str],
    ) -> Dict[str, str]:
        """
        Create both access and refresh tokens.

        Args:
            user_id: User ID
            username: Username
            email: User email
            roles: List of user roles
            permissions: List of user permissions

        Returns:
            Dictionary with access_token and refresh_token
        """
        access_token = self.create_access_token(
            user_id=user_id,
            username=username,
            email=email,
            roles=roles,
            permissions=permissions,
        )

        refresh_token = self.create_refresh_token(
            user_id=user_id,
            username=username,
            email=email,
        )

        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "Bearer",
            "expires_in": self.access_token_expire,
        }

    def verify_token(self, token: str) -> Optional[Dict[str, Any]]:
        """
        Verify and decode a token.

        Args:
            token: JWT token to verify

        Returns:
            Decoded token payload or None if invalid
        """
        try:
            payload = jwt.decode(
                token,
                self.secret,
                algorithms=[self.algorithm],
            )

            # Check expiration
            if payload.get("exp", 0) < int(time.time()):
                return None

            result: Dict[str, Any] = payload  # type: ignore[return-value]
            return result

        except jwt.ExpiredSignatureError:
            # Token has expired
            return None
        except jwt.InvalidTokenError:
            # Invalid token
            return None

    def refresh_access_token(self, refresh_token: str) -> Optional[Dict[str, str]]:
        """
        Create new access token from refresh token.

        Args:
            refresh_token: Valid refresh token

        Returns:
            Dictionary with new access_token or None if invalid
        """
        payload = self.verify_token(refresh_token)

        if not payload:
            return None

        # Verify it's a refresh token
        if payload.get("token_type") != TokenType.REFRESH.value:
            return None

        # Create new access token
        new_access_token = self.create_access_token(
            user_id=payload["user_id"],
            username=payload["username"],
            email=payload["email"],
            roles=payload.get("roles", []),
            permissions=payload.get("permissions", []),
        )

        return {
            "access_token": new_access_token,
            "token_type": "Bearer",
            "expires_in": self.access_token_expire,
        }

    def get_token_expiry(self, token: str) -> Optional[int]:
        """
        Get token expiration timestamp.

        Args:
            token: JWT token

        Returns:
            Expiration timestamp (Unix epoch) or None
        """
        try:
            payload = jwt.decode(
                token,
                self.secret,
                algorithms=[self.algorithm],
                options={"verify_exp": False},
            )
            exp: Optional[int] = payload.get("exp")  # type: ignore[return-value]
            return exp
        except jwt.InvalidTokenError:
            return None

    def is_token_expired(self, token: str) -> bool:
        """
        Check if token is expired.

        Args:
            token: JWT token

        Returns:
            True if expired, False otherwise
        """
        expiry = self.get_token_expiry(token)
        if expiry is None:
            return True

        return expiry < int(time.time())

    def _encode_token(self, payload: Dict[str, Any]) -> str:
        """
        Encode payload to JWT token.

        Args:
            payload: Token payload

        Returns:
            Encoded JWT token
        """
        return jwt.encode(
            payload,
            self.secret,
            algorithm=self.algorithm,
        )


# Global JWT manager instance
_global_jwt_manager: Optional[JWTManager] = None


def get_jwt_manager() -> JWTManager:
    """Get or create global JWT manager instance."""
    global _global_jwt_manager

    if _global_jwt_manager is None:
        _global_jwt_manager = JWTManager()

    return _global_jwt_manager
