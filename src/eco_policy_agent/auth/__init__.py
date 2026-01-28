"""
Authentication and authorization system for eco-policy-agent.

Provides:
- JWT token generation and verification
- Role-based access control (RBAC)
- API key management
- User authentication endpoints
"""

from .jwt_manager import JWTManager, TokenPayload, TokenType, get_jwt_manager
from .models import CreateUserRequest, LoginRequest, TokenResponse, User
from .rbac import (
    Permission,
    RBACManager,
    Role,
    UserContext,
    get_rbac_manager,
    require_permission,
    require_role,
)

__all__ = [
    "JWTManager",
    "TokenPayload",
    "TokenType",
    "get_jwt_manager",
    "Role",
    "Permission",
    "RBACManager",
    "get_rbac_manager",
    "require_permission",
    "require_role",
    "UserContext",
    "User",
    "CreateUserRequest",
    "LoginRequest",
    "TokenResponse",
]
