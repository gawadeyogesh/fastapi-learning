"""
Authentication endpoints:
  POST /auth/register  -> create account
  POST /auth/login     -> email + password  ->  JWT access token
  GET  /users/me       -> who am I? (needs token)
"""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import CurrentUserDep, SettingsDep, UserServiceDep
from app.core.security import create_access_token
from app.schemas.user import Token, UserCreate, UserRead
from app.services.user_service import EmailAlreadyRegisteredError

router = APIRouter(tags=["auth"])


@router.post("/auth/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(payload: UserCreate, users: UserServiceDep):
    try:
        return users.create(payload)
    except EmailAlreadyRegisteredError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")


@router.post("/auth/login", response_model=Token)
def login(
    # OAuth2 standard: login data is sent as FORM fields "username" + "password"
    # (not JSON). We put the EMAIL in "username". This makes Swagger's
    # "Authorize" button work out of the box.
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    users: UserServiceDep,
    settings: SettingsDep,
):
    user = users.authenticate(form.username, form.password)
    # Same message for "no such email" and "wrong password" -> attackers
    # can't use login to discover which emails are registered.
    if user is None or not user.is_active:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token(user.id, settings)
    return Token(access_token=token, expires_in=settings.access_token_expire_minutes * 60)


@router.get("/users/me", response_model=UserRead)
def read_me(user: CurrentUserDep):
    return user
