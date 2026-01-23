"""
Authentication and authorization system for eco-policy-agent.

Provides:
- JWT token generation and verification
- Role-based access control (RBAC)
- API key management
- User authentication endpoints
"""

from .jwt_manager import JWTManager, TokenPayload, TokenType
from .rbac import Role, Permission, RBACManager, require_permission, require_role
from .models import User, CreateUserRequest, LoginRequest, TokenResponse

__all__ = [
    "JWTManager",
    "TokenPayload",
    "TokenType",
    "Role",
    "Permission",
    "RBACManager",
    "require_permission",
    "require_role",
    "User",
    "CreateUserRequest",
    "LoginRequest",
    "TokenResponse",
]
