"""Authentication endpoints: login, logout, and session inspection."""

import os

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from ..auth import (
    User,
    authenticate,
    clear_session_cookie,
    current_user_optional,
    set_session_cookie,
)
from ..schemas import AuthMeResponse, LoginRequest, StatusResponse, UserInfo
from ..security import RateLimit, require_csrf

router = APIRouter(prefix="/auth", tags=["auth"])
login_limit = RateLimit(20)


@router.post("/login", response_model=UserInfo, dependencies=[Depends(login_limit)])
def login(body: LoginRequest, request: Request, response: Response) -> UserInfo:
    """Authenticate credentials and set a signed HttpOnly session cookie."""
    user = authenticate(body.username, body.password)
    if not user:
        raise HTTPException(401, "Invalid username or password.")
    set_session_cookie(response, request, user)
    return UserInfo(username=user.username, name=user.name, role=user.role)


@router.post("/logout", response_model=StatusResponse, dependencies=[Depends(require_csrf)])
def logout(response: Response) -> StatusResponse:
    """Clear the active session cookie."""
    clear_session_cookie(response)
    return StatusResponse(status="signed_out")


@router.get("/me", response_model=AuthMeResponse)
def me(user: User | None = Depends(current_user_optional)) -> AuthMeResponse:
    """Return current authentication state, active user profile, and demo mode flag."""
    return AuthMeResponse(
        authenticated=user is not None,
        user=UserInfo(username=user.username, name=user.name, role=user.role) if user else None,
        demo_mode=os.getenv("DEMO_MODE") == "true",
    )
