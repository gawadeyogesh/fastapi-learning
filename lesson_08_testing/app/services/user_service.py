from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError
from app.core.security import DUMMY_HASH, hash_password_async, verify_password_async
from app.models.user import User
from app.schemas.user import UserCreate


class EmailAlreadyRegisteredError(ConflictError):
    code = "email_already_registered"
    message = "Email already registered"


class UserService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get(self, user_id: int) -> User | None:
        return await self.db.get(User, user_id)

    async def get_by_email(self, email: str) -> User | None:
        return await self.db.scalar(select(User).where(User.email == email.lower()))

    async def list(self) -> list[User]:
        return list(await self.db.scalars(select(User).order_by(User.id)))

    async def create(self, data: UserCreate, is_superuser: bool = False) -> User:
        email = data.email.lower()
        if await self.get_by_email(email):
            raise EmailAlreadyRegisteredError()
        user = User(
            email=email,
            hashed_password=await hash_password_async(data.password),   # in a thread
            full_name=data.full_name,
            is_superuser=is_superuser,
        )
        self.db.add(user)            # add() is NOT async - it only stages the object
        try:
            await self.db.commit()   # talks to the DB -> await
        except IntegrityError:
            await self.db.rollback()
            raise EmailAlreadyRegisteredError()
        await self.db.refresh(user)
        return user

    async def authenticate(self, email: str, password: str) -> User | None:
        user = await self.get_by_email(email)
        if user is None:
            await verify_password_async(password, DUMMY_HASH)
            return None
        if not await verify_password_async(password, user.hashed_password):
            return None
        return user
