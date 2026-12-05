from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm

from app.core.config import settings
from app.core.deps import ActiveUser, DbSession
from app.core.security import create_access_token
from app.models.user import User
from app.schemas.auth import LoginRequest, Token
from app.schemas.user import UserRead
from app.services.users import authenticate_user

router = APIRouter(prefix="/auth", tags=["auth"])


def _issue_token(user: User) -> Token:
    return Token(
        access_token=create_access_token(str(user.id)),
        expires_in=settings.access_token_expire_minutes * 60,
    )


async def _login(db: DbSession, email: str, password: str) -> Token:
    user = await authenticate_user(db, email, password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled"
        )
    return _issue_token(user)


@router.post("/login", response_model=Token, summary="Log in with email and password")
async def login(payload: LoginRequest, db: DbSession) -> Token:
    return await _login(db, payload.email, payload.password)


@router.post(
    "/token",
    response_model=Token,
    summary="OAuth2 compatible login (used by the Swagger UI)",
)
async def login_form(
    db: DbSession,
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
) -> Token:
    return await _login(db, form_data.username, form_data.password)


@router.get("/me", response_model=UserRead, summary="Current authenticated user")
async def read_me(user: ActiveUser) -> User:
    return user
