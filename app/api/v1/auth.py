from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm

from app.core.config import settings
from app.core.deps import ActiveUser, DbSession
from app.core.security import hash_password
from app.models.enums import Role, TokenPurpose
from app.models.user import User
from app.schemas.account import (
    AcceptInviteRequest,
    PasswordResetAccepted,
    PasswordResetComplete,
    PasswordResetRequest,
)
from app.schemas.auth import ChangePasswordRequest, LoginRequest, RefreshRequest, Token
from app.schemas.common import Message
from app.schemas.user import UserRead
from app.services.accounts import consume_token, issue_token
from app.services.login_throttle import (
    clear_failures,
    register_failure,
    seconds_until_unlocked,
)
from app.services.tokens import (
    TokenPairError,
    issue_token_pair,
    logout_user,
    revoke_all_refresh_tokens,
    rotate_refresh_token,
)
from app.services.users import authenticate_user, change_password, get_user_by_email

router = APIRouter(prefix="/auth", tags=["auth"])


def _request_meta(request: Request) -> tuple[str | None, str | None]:
    user_agent = request.headers.get("user-agent")
    ip_address = request.client.host if request.client else None
    return user_agent, ip_address


async def _login(
    db: DbSession, email: str, password: str, request: Request
) -> Token:
    user_agent, ip_address = _request_meta(request)

    locked_for = await seconds_until_unlocked(db, email, ip_address)
    if locked_for:
        minutes = max(1, round(locked_for / 60))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                "Too many failed login attempts. "
                f"Try again in about {minutes} minute(s)."
            ),
            headers={"Retry-After": str(locked_for)},
        )

    user = await authenticate_user(db, email, password)
    if user is None:
        await register_failure(db, email, ip_address)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled"
        )

    await clear_failures(db, email, ip_address)
    token, _ = await issue_token_pair(
        db, user, user_agent=user_agent, ip_address=ip_address
    )
    return token


@router.post("/login", response_model=Token, summary="Log in with email and password")
async def login(payload: LoginRequest, db: DbSession, request: Request) -> Token:
    return await _login(db, payload.email, payload.password, request)


@router.post(
    "/token",
    response_model=Token,
    summary="OAuth2 compatible login (used by the Swagger UI)",
)
async def login_form(
    db: DbSession,
    request: Request,
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
) -> Token:
    return await _login(db, form_data.username, form_data.password, request)


@router.post("/refresh", response_model=Token, summary="Rotate a refresh token")
async def refresh(payload: RefreshRequest, db: DbSession, request: Request) -> Token:
    user_agent, ip_address = _request_meta(request)
    try:
        return await rotate_refresh_token(
            db, payload.refresh_token, user_agent=user_agent, ip_address=ip_address
        )
    except TokenPairError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


@router.get("/me", response_model=UserRead, summary="Current authenticated user")
async def read_me(user: ActiveUser) -> User:
    return user


@router.post(
    "/forgot-password",
    response_model=PasswordResetAccepted,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Request a password reset link",
)
async def forgot_password(
    payload: PasswordResetRequest, db: DbSession
) -> PasswordResetAccepted:
    detail = "If an account exists for this email, a reset link has been sent"
    user = await get_user_by_email(db, payload.email)

    token: str | None = None
    expires_at = None
    if user is not None and user.is_active:
        token, expires_at = await issue_token(
            db, user, TokenPurpose.PASSWORD_RESET, settings.reset_expire_hours
        )

    # Until transactional email exists, development builds return the token.
    exposed = token if not settings.is_production else None
    return PasswordResetAccepted(
        detail=detail,
        reset_token=exposed,
        expires_at=expires_at if exposed else None,
    )


@router.post(
    "/reset-password",
    response_model=Message,
    summary="Set a new password with a reset token",
)
async def reset_password(payload: PasswordResetComplete, db: DbSession) -> Message:
    user = await consume_token(db, payload.token, TokenPurpose.PASSWORD_RESET)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reset link is invalid or has expired",
        )

    user.hashed_password = hash_password(payload.new_password)
    user.token_version += 1
    await revoke_all_refresh_tokens(db, user.id, commit=False)
    await db.commit()
    return Message(detail="Password has been reset; please sign in")


@router.post(
    "/accept-invite",
    response_model=Token,
    summary="Activate a member account with an invitation token",
)
async def accept_invite(
    payload: AcceptInviteRequest, db: DbSession, request: Request
) -> Token:
    user = await consume_token(db, payload.token, TokenPurpose.INVITE)
    if user is None or user.role is not Role.MEMBER:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invitation is invalid or has expired",
        )
    if user.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This invitation has already been accepted",
        )

    user.hashed_password = hash_password(payload.password)
    user.is_active = True
    user.token_version += 1
    await db.commit()

    user_agent, ip_address = _request_meta(request)
    token, _ = await issue_token_pair(
        db, user, user_agent=user_agent, ip_address=ip_address
    )
    return token


@router.post("/logout", response_model=Message, summary="Log out of all sessions")
async def logout(user: ActiveUser, db: DbSession) -> Message:
    """Revoke all refresh tokens and invalidate every issued access token."""
    await logout_user(db, user)
    return Message(detail="Logged out of all sessions")


@router.post("/change-password", response_model=Message, summary="Change your password")
async def update_password(
    payload: ChangePasswordRequest, user: ActiveUser, db: DbSession
) -> Message:
    """Require the current password, then sign out every existing session."""
    changed = await change_password(
        db, user, payload.current_password, payload.new_password
    )
    if not changed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )
    return Message(detail="Password updated; please sign in again")
