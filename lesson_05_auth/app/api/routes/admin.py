"""
Admin-only endpoints - the whole router requires a superuser.
"""
from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.api.deps import SessionDep, get_current_superuser
from app.models.user import User
from app.schemas.user import UserRead

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(get_current_superuser)])


@router.get("/users", response_model=list[UserRead])
def list_users(db: SessionDep):
    return list(db.scalars(select(User).order_by(User.id)))
