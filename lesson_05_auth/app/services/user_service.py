from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import DUMMY_HASH, hash_password, verify_password
from app.models.user import User
from app.schemas.user import UserCreate


class EmailAlreadyRegisteredError(Exception):
    pass


class UserService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, user_id: int) -> User | None:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        return self.db.scalar(select(User).where(User.email == email.lower()))

    def create(self, data: UserCreate, is_superuser: bool = False) -> User:
        email = data.email.lower()          # normalise: "A@x.com" == "a@x.com"
        if self.get_by_email(email):
            raise EmailAlreadyRegisteredError(email)
        user = User(
            email=email,
            hashed_password=hash_password(data.password),
            full_name=data.full_name,
            is_superuser=is_superuser,
        )
        self.db.add(user)
        try:
            self.db.commit()
        except IntegrityError:
            # Two requests registering the same email at the same moment:
            # the UNIQUE constraint in the DB is the real protection.
            self.db.rollback()
            raise EmailAlreadyRegisteredError(email)
        self.db.refresh(user)
        return user

    def authenticate(self, email: str, password: str) -> User | None:
        user = self.get_by_email(email)
        if user is None:
            verify_password(password, DUMMY_HASH)   # same timing as a real check
            return None
        if not verify_password(password, user.hashed_password):
            return None
        return user
