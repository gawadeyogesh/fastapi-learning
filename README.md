# FastAPI — Learning to Production Level

Step-by-step lessons, from basics to a production-ready API.

## Setup
```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements-dev.txt   # app + test tools
```

## Lessons
| # | Topic | Folder | Run |
|---|-------|--------|-----|
| 1 | Basics: routes, params, Pydantic, status codes | `lesson_01_basics` | `fastapi dev lesson_01_basics/main.py` |
| 2 | Project structure: routers, config, service layer, versioning | `lesson_02_structure` | `cd lesson_02_structure && fastapi dev app/main.py` |
| 3 | Database: SQLAlchemy 2.0, sessions, Alembic migrations | `lesson_03_database` | `cd lesson_03_database && alembic upgrade head && fastapi dev app/main.py` |
| 4 | Dependency injection: Annotated deps, pagination, sorting, guards | `lesson_04_dependencies` | `cd lesson_04_dependencies && alembic upgrade head && fastapi dev app/main.py` |
| 5 | Auth: users, Argon2 password hashing, JWT, ownership, admin | `lesson_05_auth` | `cd lesson_05_auth && alembic upgrade head && fastapi dev app/main.py` |
| 6 | Async: async SQLAlchemy, httpx, lifespan, background tasks | `lesson_06_async` | `cd lesson_06_async && alembic upgrade head && fastapi dev app/main.py` |
| 7 | Errors & observability: error format, JSON logs, request IDs, middleware, CORS | `lesson_07_errors_logging` | `cd lesson_07_errors_logging && alembic upgrade head && fastapi dev app/main.py` |
| 8 | Testing: pyramid, rollback-per-test, factories, PostgreSQL, Hypothesis, coverage, CI | `lesson_08_testing` | `cd lesson_08_testing && pytest --cov` |
| 9 | Deployment: multi-stage Docker, compose (PostgreSQL + migrations + workers), secrets, smoke test | `lesson_09_deployment` | `cd lesson_09_deployment && docker compose up -d --build --wait` |

Each lesson folder has its own tests (`pytest -v` inside the folder).
Lesson notes: see `NOTES.md` inside each lesson folder.

![tests](https://github.com/gawadeyogesh/fastapi-learning/actions/workflows/tests.yml/badge.svg)

CI (GitHub Actions) runs Lesson 8's test suite on SQLite and PostgreSQL, and builds + deploys Lesson 9 with Docker and runs a smoke test, on every push.
