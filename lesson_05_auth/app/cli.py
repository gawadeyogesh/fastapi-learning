"""
Small command-line tool to create the first admin (superuser).
You can't create an admin through the public API - that would let anyone
become admin. Admins are created by someone with server access:

    python -m app.cli create-superuser admin@example.com "StrongPass123"
"""
import sys

from app.db.session import SessionLocal
from app.schemas.user import UserCreate
from app.services.user_service import EmailAlreadyRegisteredError, UserService


def main() -> None:
    if len(sys.argv) != 4 or sys.argv[1] != "create-superuser":
        print(__doc__)
        sys.exit(1)
    _, _, email, password = sys.argv
    with SessionLocal() as db:
        try:
            user = UserService(db).create(UserCreate(email=email, password=password), is_superuser=True)
        except EmailAlreadyRegisteredError:
            print(f"User {email} already exists")
            sys.exit(1)
    print(f"Superuser created: id={user.id} email={user.email}")


if __name__ == "__main__":
    main()
