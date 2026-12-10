from fastapi import APIRouter, Depends

from app.api.deps import UserServiceDep, get_current_superuser
from app.schemas.user import UserRead

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(get_current_superuser)])


@router.get("/users", response_model=list[UserRead])
async def list_users(users: UserServiceDep):
    return await users.list()
