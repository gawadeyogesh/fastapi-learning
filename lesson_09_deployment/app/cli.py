"""
Create the first admin (superuser):

    python -m app.cli create-superuser admin@example.com "StrongPass123"
"""
import asyncio
import sys

from app.db.session import AsyncSessionLocal, engine
from app.schemas.user import UserCreate
from app.services.user_service import EmailAlreadyRegisteredError, UserService


async def create_superuser(email: str, password: str) -> int:
    try:
        async with AsyncSessionLocal() as db:
            try:
                user = await UserService(db).create(
                    UserCreate(email=email, password=password), is_superuser=True
                )
            except EmailAlreadyRegisteredError:
                print(f"User {email} already exists")
                return 1
        print(f"Superuser created: id={user.id} email={user.email}")
        return 0
    finally:
        await engine.dispose()


def main() -> None:
    if len(sys.argv) != 4 or sys.argv[1] != "create-superuser":
        print(__doc__)
        sys.exit(1)
    # A normal script has no event loop -> asyncio.run() starts one
    sys.exit(asyncio.run(create_superuser(sys.argv[2], sys.argv[3])))


if __name__ == "__main__":
    main()
