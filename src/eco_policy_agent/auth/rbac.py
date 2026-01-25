"""
Role-Based Access Control (RBAC) system.

Defines roles, permissions, and enforcement mechanisms.
"""

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from functools import wraps
from typing import Dict, List, Optional, Set

from fastapi import HTTPException, status


class Role(str, Enum):
    """User roles with hierarchical permissions."""
    ADMIN = "admin"           # Full system access
    ANALYST = "analyst"       # Read/write queries
    VIEWER = "viewer"         # Read-only access
    API_USER = "api_user"     # API-only access


class Permission(str, Enum):
    """Specific permissions for fine-grained access control."""
    # Document management
    DOC_CREATE = "documents:create"
    DOC_READ = "documents:read"
    DOC_UPDATE = "documents:update"
    DOC_DELETE = "documents:delete"

    # Query operations
    QUERY_CREATE = "queries:create"
    QUERY_READ = "queries:read"
    QUERY_DELETE = "queries:delete"

    # System management
    USER_MANAGE = "users:manage"
    CONFIG_MANAGE = "config:manage"
    METRICS_READ = "metrics:read"

    # Advanced features
    ANALYTICS_READ = "analytics:read"
    EXPORT_DATA = "data:export"
    API_KEYS_MANAGE = "api_keys:manage"


# Role-to-permission mapping
ROLE_PERMISSIONS: dict[Role, set[Permission]] = {
    Role.ADMIN: {
        # Full access to everything
        Permission.DOC_CREATE,
        Permission.DOC_READ,
        Permission.DOC_UPDATE,
        Permission.DOC_DELETE,
        Permission.QUERY_CREATE,
        Permission.QUERY_READ,
        Permission.QUERY_DELETE,
        Permission.USER_MANAGE,
        Permission.CONFIG_MANAGE,
        Permission.METRICS_READ,
        Permission.ANALYTICS_READ,
        Permission.EXPORT_DATA,
        Permission.API_KEYS_MANAGE,
    },
    Role.ANALYST: {
        # Can read and create documents, run queries
        Permission.DOC_READ,
        Permission.DOC_CREATE,
        Permission.QUERY_CREATE,
        Permission.QUERY_READ,
        Permission.METRICS_READ,
        Permission.ANALYTICS_READ,
    },
    Role.VIEWER: {
        # Read-only access
        Permission.DOC_READ,
        Permission.QUERY_READ,
        Permission.METRICS_READ,
    },
    Role.API_USER: {
        # API access with restrictions
        Permission.DOC_READ,
        Permission.QUERY_CREATE,
        Permission.QUERY_READ,
    },
}


@dataclass
class UserContext:
    """User context for authorization checks."""
    user_id: str
    username: str
    email: str
    roles: list[Role]
    permissions: set[Permission]

    def has_role(self, role: Role) -> bool:
        """Check if user has a specific role."""
        return role in self.roles

    def has_permission(self, permission: Permission) -> bool:
        """Check if user has a specific permission."""
        return permission in self.permissions

    def has_any_role(self, roles: list[Role]) -> bool:
        """Check if user has any of the specified roles."""
        return any(role in self.roles for role in roles)

    def has_any_permission(self, permissions: list[Permission]) -> bool:
        """Check if user has any of the specified permissions."""
        return any(perm in self.permissions for perm in permissions)


class RBACManager:
    """
    Role-Based Access Control manager.

    Handles role and permission management.
    """

    def __init__(self):
        """Initialize RBAC manager."""
        self._role_permissions = ROLE_PERMISSIONS.copy()

    def get_permissions_for_role(self, role: Role) -> set[Permission]:
        """
        Get all permissions for a role.

        Args:
            role: Role to get permissions for

        Returns:
            Set of permissions
        """
        return self._role_permissions.get(role, set())

    def get_permissions_for_roles(self, roles: list[Role]) -> set[Permission]:
        """
        Get all permissions for multiple roles (union).

        Args:
            roles: List of roles

        Returns:
            Set of permissions
        """
        permissions = set()
        for role in roles:
            permissions.update(self.get_permissions_for_role(role))
        return permissions

    def create_user_context(
        self,
        user_id: str,
        username: str,
        email: str,
        roles: list[str],
    ) -> UserContext:
        """
        Create user context from role strings.

        Args:
            user_id: User ID
            username: Username
            email: User email
            roles: List of role strings

        Returns:
            UserContext object
        """
        # Convert role strings to Role enums
        role_enums = []
        for role_str in roles:
            try:
                role_enums.append(Role(role_str))
            except ValueError:
                # Ignore invalid roles
                pass

        # Get permissions for roles
        permissions = self.get_permissions_for_roles(role_enums)

        return UserContext(
            user_id=user_id,
            username=username,
            email=email,
            roles=role_enums,
            permissions=permissions,
        )

    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """
        Verify a password against a hash.

        Args:
            plain_password: Plain text password
            hashed_password: Hashed password

        Returns:
            True if password matches, False otherwise
        """
        # Use passlib for password verification
        try:
            from passlib.context import CryptContext
            pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
            result: bool = pwd_context.verify(plain_password, hashed_password)  # type: ignore[no-any-return]
            return result
        except ImportError:
            # Fallback if passlib not available
            import hashlib
            return hashlib.sha256(plain_password.encode()).hexdigest() == hashed_password

    def hash_password(self, password: str) -> str:
        """
        Hash a password.

        Args:
            password: Plain text password

        Returns:
            Hashed password
        """
        try:
            from passlib.context import CryptContext
            pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
            result: str = pwd_context.hash(password)  # type: ignore[no-any-return]
            return result
        except ImportError:
            # Fallback if passlib not available
            import hashlib
            return hashlib.sha256(password.encode()).hexdigest()


# Dependency for FastAPI
def get_current_user_optional() -> UserContext | None:
    """
    FastAPI dependency for getting current user (optional).

    Returns None if no authentication provided.
    """
    # This would be implemented with FastAPI security dependencies
    # For now, return None
    return None


def require_permission(permission: Permission):
    """
    Decorator to require specific permission.

    Args:
        permission: Required permission

    Usage:
        @require_permission(Permission.DOC_DELETE)
        def delete_document(document_id: str):
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, current_user: UserContext, **kwargs):
            if current_user is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required",
                )

            if not current_user.has_permission(permission):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Permission required: {permission.value}",
                )

            return await func(*args, current_user=current_user, **kwargs)

        @wraps(func)
        def sync_wrapper(*args, current_user: UserContext, **kwargs):
            if current_user is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required",
                )

            if not current_user.has_permission(permission):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Permission required: {permission.value}",
                )

            return func(*args, current_user=current_user, **kwargs)

        # Return appropriate wrapper based on function type
        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper

    return decorator


def require_role(role: Role):
    """
    Decorator to require specific role.

    Args:
        role: Required role

    Usage:
        @require_role(Role.ADMIN)
        def admin_only_function():
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, current_user: UserContext, **kwargs):
            if current_user is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required",
                )

            if not current_user.has_role(role):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Role required: {role.value}",
                )

            return await func(*args, current_user=current_user, **kwargs)

        @wraps(func)
        def sync_wrapper(*args, current_user: UserContext, **kwargs):
            if current_user is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Authentication required",
                )

            if not current_user.has_role(role):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Role required: {role.value}",
                )

            return func(*args, current_user=current_user, **kwargs)

        # Return appropriate wrapper based on function type
        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper

    return decorator


# Global RBAC manager instance
_global_rbac_manager: RBACManager | None = None


def get_rbac_manager() -> RBACManager:
    """Get or create global RBAC manager instance."""
    global _global_rbac_manager

    if _global_rbac_manager is None:
        _global_rbac_manager = RBACManager()

    return _global_rbac_manager
