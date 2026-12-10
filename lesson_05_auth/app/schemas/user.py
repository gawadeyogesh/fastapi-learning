from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserCreate(BaseModel):
    email: EmailStr                                   # validates email format
    # max_length matters: hashing a 1 MB "password" is a cheap DoS attack
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=100)


class UserRead(BaseModel):
    """What we return. NOTE: no password / hashed_password field -> can never leak."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: EmailStr
    full_name: str | None
    is_active: bool
    created_at: datetime


class Token(BaseModel):
    """Response shape required by the OAuth2 spec (and Swagger's Authorize button)."""
    access_token: str
    token_type: str = "bearer"
    expires_in: int   # seconds
