"""
Authentication API endpoints.

Provides:
- User login
- Token refresh
- User profile management
- User registration (admin only)
"""

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field, validator

from eco_policy_agent.auth import (
    JWTManager,
    Permission,
    RBACManager,
    Role,
    TokenResponse,
    UserContext,
    get_jwt_manager,
    get_rbac_manager,
)

logger = logging.getLogger(__name__)

# Create router
router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])

# Security schemes
bearer_scheme = HTTPBearer()


# =============================================================================
# Request/Response Models
# =============================================================================

class LoginRequest(BaseModel):
    """Login request."""
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=8)

class RegisterRequest(BaseModel):
    """User registration request (admin only)."""
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(..., min_length=8)
    roles: list[str] = Field(default=["viewer"])

    @validator('roles')
    def validate_roles(self, v):
        """Validate roles are valid."""
        valid_roles = [r.value for r in Role]
        for role in v:
            if role not in valid_roles:
                raise ValueError(f"Invalid role: {role}")
        return v

class UserResponse(BaseModel):
    """User profile response."""
    user_id: str
    username: str
    email: str
    roles: list[str]
    permissions: list[str]

class UpdateUserRequest(BaseModel):
    """Update user request."""
    email: EmailStr | None = None
    roles: list[str] | None = None
    password: str | None = Field(None, min_length=8)

class RefreshTokenRequest(BaseModel):
    """Refresh token request."""
    refresh_token: str


# =============================================================================
# Dependencies
# =============================================================================

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    jwt_manager: JWTManager = Depends(get_jwt_manager),
    rbac_manager: RBACManager = Depends(get_rbac_manager),
) -> UserContext:
    """
    Get current authenticated user from JWT token.

    Args:
        credentials: HTTP Bearer credentials
        jwt_manager: JWT manager instance
        rbac_manager: RBAC manager instance

    Returns:
        UserContext

    Raises:
        HTTPException: If token is invalid or expired
    """
    token = credentials.credentials

    # Verify token
    payload = jwt_manager.verify_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Create user context
    user_context = rbac_manager.create_user_context(
        user_id=payload["user_id"],
        username=payload["username"],
        email=payload["email"],
        roles=payload.get("roles", []),
    )

    logger.debug(f"Authenticated user: {user_context.username}")
    return user_context


async def require_admin(
    current_user: UserContext = Depends(get_current_user),
) -> UserContext:
    """
    Require admin role.

    Args:
        current_user: Current authenticated user

    Returns:
        UserContext

    Raises:
        HTTPException: If user is not admin
    """
    if not current_user.has_role(Role.ADMIN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return current_user


# =============================================================================
# User Storage (In-Memory for Demo)
# =============================================================================

class UserStore:
    """Simple in-memory user store (replace with database in production)."""

    def __init__(self):
        """Initialize user store."""
        self._users: dict[str, dict[str, Any]] = {}
        # Create default admin user
        self._create_default_admin()

    def _create_default_admin(self):
        """Create default admin user."""
        from eco_policy_agent.auth import get_rbac_manager
        rbac = get_rbac_manager()

        admin_user = {
            "user_id": "admin",
            "username": "admin",
            "email": "admin@example.com",
            "password_hash": rbac.hash_password("admin123"),
            "roles": ["admin"],
        }
        self._users["admin"] = admin_user
        logger.info("Created default admin user (username: admin, password: admin123)")

    def get_user(self, username: str) -> dict[str, Any] | None:
        """Get user by username."""
        return self._users.get(username)

    def create_user(self, user_data: dict[str, Any]) -> dict[str, Any]:
        """Create new user."""
        username = user_data["username"]
        if username in self._users:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"User '{username}' already exists",
            )

        # Store user
        self._users[username] = user_data
        return user_data

    def update_user(self, username: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        """Update user."""
        if username not in self._users:
            return None

        self._users[username].update(updates)
        return self._users[username]

    def delete_user(self, username: str) -> bool:
        """Delete user."""
        if username not in self._users:
            return False

        # Don't allow deleting admin
        if username == "admin":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot delete admin user",
            )

        del self._users[username]
        return True

    def list_users(self) -> list[dict[str, Any]]:
        """List all users."""
        return [
            {
                "user_id": u["user_id"],
                "username": u["username"],
                "email": u["email"],
                "roles": u["roles"],
            }
            for u in self._users.values()
        ]


# Global user store
_user_store: UserStore | None = None


def get_user_store() -> UserStore:
    """Get or create user store."""
    global _user_store
    if _user_store is None:
        _user_store = UserStore()
    return _user_store


# =============================================================================
# Endpoints
# =============================================================================

@router.post("/login", response_model=TokenResponse, status_code=status.HTTP_200_OK)
async def login(
    request: LoginRequest,
    jwt_manager: JWTManager = Depends(get_jwt_manager),
    rbac_manager: RBACManager = Depends(get_rbac_manager),
    user_store: UserStore = Depends(get_user_store),
):
    """
    Authenticate user and return tokens.

    Args:
        request: Login request with username and password
        jwt_manager: JWT manager
        rbac_manager: RBAC manager
        user_store: User store

    Returns:
        TokenResponse with access_token and refresh_token

    Raises:
        HTTPException: If credentials are invalid
    """
    # Get user
    user = user_store.get_user(request.username)
    if not user:
        logger.warning(f"Login failed: user '{request.username}' not found")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    # Verify password
    if not rbac_manager.verify_password(request.password, user["password_hash"]):
        logger.warning(f"Login failed: invalid password for '{request.username}'")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    # Create tokens
    tokens = jwt_manager.create_token_pair(
        user_id=user["user_id"],
        username=user["username"],
        email=user["email"],
        roles=user["roles"],
        permissions=[],  # Will be populated from roles
    )

    logger.info(f"User '{request.username}' logged in successfully")
    return TokenResponse(**tokens)  # type: ignore[arg-type]


@router.post("/refresh", response_model=TokenResponse, status_code=status.HTTP_200_OK)
async def refresh_token(
    request: RefreshTokenRequest,
    jwt_manager: JWTManager = Depends(get_jwt_manager),
):
    """
    Refresh access token using refresh token.

    Args:
        request: Refresh token request
        jwt_manager: JWT manager

    Returns:
        TokenResponse with new access_token

    Raises:
        HTTPException: If refresh token is invalid
    """
    new_tokens = jwt_manager.refresh_access_token(request.refresh_token)

    if not new_tokens:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )

    logger.info("Token refreshed successfully")
    return TokenResponse(**new_tokens)  # type: ignore[arg-type]


@router.get("/me", response_model=UserResponse, status_code=status.HTTP_200_OK)
async def get_me(
    current_user: UserContext = Depends(get_current_user),
):
    """
    Get current user profile.

    Args:
        current_user: Current authenticated user

    Returns:
        UserResponse with user information
    """
    return UserResponse(
        user_id=current_user.user_id,
        username=current_user.username,
        email=current_user.email,
        roles=[r.value for r in current_user.roles],
        permissions=[p.value for p in current_user.permissions],
    )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register_user(
    request: RegisterRequest,
    current_user: UserContext = Depends(require_admin),
    rbac_manager: RBACManager = Depends(get_rbac_manager),
    user_store: UserStore = Depends(get_user_store),
):
    """
    Register a new user (admin only).

    Args:
        request: Registration request
        current_user: Current authenticated user (must be admin)
        rbac_manager: RBAC manager
        user_store: User store

    Returns:
        UserResponse with created user information

    Raises:
        HTTPException: If user already exists or lacks admin role
    """
    # Check permission
    if not current_user.has_permission(Permission.USER_MANAGE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission required: users:manage",
        )

    # Hash password
    password_hash = rbac_manager.hash_password(request.password)

    # Create user
    user_data = {
        "user_id": f"user_{request.username}",
        "username": request.username,
        "email": request.email,
        "password_hash": password_hash,
        "roles": request.roles,
    }

    created_user = user_store.create_user(user_data)

    logger.info(f"User '{request.username}' created by admin '{current_user.username}'")

    return UserResponse(
        user_id=created_user["user_id"],
        username=created_user["username"],
        email=created_user["email"],
        roles=created_user["roles"],
        permissions=[],  # Will be populated from roles
    )


@router.get("/users", response_model=list[UserResponse], status_code=status.HTTP_200_OK)
async def list_users(
    current_user: UserContext = Depends(require_admin),
    user_store: UserStore = Depends(get_user_store),
):
    """
    List all users (admin only).

    Args:
        current_user: Current authenticated user (must be admin)
        user_store: User store

    Returns:
        List of UserResponse
    """
    # Check permission
    if not current_user.has_permission(Permission.USER_MANAGE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission required: users:manage",
        )

    users = user_store.list_users()
    return [
        UserResponse(
            user_id=u["user_id"],
            username=u["username"],
            email=u["email"],
            roles=u["roles"],
            permissions=[],
        )
        for u in users
    ]


@router.put("/users/{username}", response_model=UserResponse, status_code=status.HTTP_200_OK)
async def update_user(
    username: str,
    request: UpdateUserRequest,
    current_user: UserContext = Depends(require_admin),
    rbac_manager: RBACManager = Depends(get_rbac_manager),
    user_store: UserStore = Depends(get_user_store),
):
    """
    Update a user (admin only).

    Args:
        username: Username to update
        request: Update request
        current_user: Current authenticated user (must be admin)
        rbac_manager: RBAC manager
        user_store: User store

    Returns:
        Updated UserResponse

    Raises:
        HTTPException: If user not found or lacks permission
    """
    # Check permission
    if not current_user.has_permission(Permission.USER_MANAGE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission required: users:manage",
        )

    # Build updates
    updates: dict[str, Any] = {}

    if request.email is not None:
        updates["email"] = request.email

    if request.roles is not None:
        updates["roles"] = request.roles

    if request.password is not None:
        updates["password_hash"] = rbac_manager.hash_password(request.password)

    # Update user
    updated_user = user_store.update_user(username, updates)

    if not updated_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User '{username}' not found",
        )

    logger.info(f"User '{username}' updated by admin '{current_user.username}'")

    return UserResponse(
        user_id=updated_user["user_id"],
        username=updated_user["username"],
        email=updated_user["email"],
        roles=updated_user["roles"],
        permissions=[],
    )


@router.delete("/users/{username}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    username: str,
    current_user: UserContext = Depends(require_admin),
    user_store: UserStore = Depends(get_user_store),
):
    """
    Delete a user (admin only).

    Args:
        username: Username to delete
        current_user: Current authenticated user (must be admin)
        user_store: User store

    Raises:
        HTTPException: If user not found or lacks permission
    """
    # Check permission
    if not current_user.has_permission(Permission.USER_MANAGE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission required: users:manage",
        )

    # Delete user
    deleted = user_store.delete_user(username)

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User '{username}' not found",
        )

    logger.info(f"User '{username}' deleted by admin '{current_user.username}'")


# =============================================================================
# Export Router
# =============================================================================

def get_auth_router() -> APIRouter:
    """Get authentication router."""
    return router
