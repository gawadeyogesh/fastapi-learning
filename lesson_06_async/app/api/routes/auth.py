"""
Authentication endpoints (async).
NEW: registration sends a welcome email in the BACKGROUND.
"""
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import CurrentUserDep, EmailSenderDep, SettingsDep, UserServiceDep
from app.core.security import create_access_token
from app.schemas.user import Token, UserCreate, UserRead
from app.services.user_service import EmailAlreadyRegisteredError

router = APIRouter(tags=["auth"])


@router.post("/auth/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
async def register(
    payload: UserCreate,
    users: UserServiceDep,
    background_tasks: BackgroundTasks,   # injected by FastAPI, no Depends needed
    email: EmailSenderDep,
):
    try:
        user = await users.create(payload)
    except EmailAlreadyRegisteredError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")

    # Runs AFTER the response is sent -> the client doesn't wait ~1 s for the email.
    # Pass plain values (user.email), NOT the DB session/ORM object: the request's
    # session may already be closed when the task runs.
    background_tasks.add_task(
        email.send, user.email, "Welcome!", f"Hi {user.full_name or user.email}, thanks for joining."
    )
    return user


@router.post("/auth/login", response_model=Token)
async def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    users: UserServiceDep,
    settings: SettingsDep,
):
    user = await users.authenticate(form.username, form.password)
    if user is None or not user.is_active:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token(user.id, settings)
    return Token(access_token=token, expires_in=settings.access_token_expire_minutes * 60)


@router.get("/users/me", response_model=UserRead)
async def read_me(user: CurrentUserDep):
    return user
