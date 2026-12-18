# Lesson 9 — Deployment: Docker, PostgreSQL, Workers, Migrations, Secrets

Lessons 1–8 built a production-quality API. Lesson 9 **ships it**: one command starts
PostgreSQL, runs the migrations and starts the API with several worker processes, inside containers
that run the same way on your laptop, in CI and on a cloud server.

```
docker compose up -d --build --wait

 ┌──────────┐ healthy  ┌───────────────────────┐ exit 0  ┌────────────────────────────┐
 │    db    │────────▶ │ migrate               │───────▶ │ api                        │
 │ Postgres │          │ alembic upgrade head  │         │ uvicorn: 1 manager+N workers│ :8000
 │ (volume) │◀─────────│ (runs once, exits)    │         │ healthcheck /health        │
 └──────────┘          └───────────────────────┘         └────────────────────────────┘
```

## What was added

```
lesson_09_deployment/
├── Dockerfile                 ← multi-stage image, non-root user, healthcheck   [NEW]
├── .dockerignore              ← secrets/junk never go into the image            [NEW]
├── docker-compose.yml         ← db + migrate + api                              [NEW]
├── deploy.env.example         ← template of production config (real one: deploy.env, NOT committed) [NEW]
├── requirements.txt           ← EXACT pinned runtime dependencies               [NEW]
├── scripts/smoke_test.py      ← checks a running deployment                     [NEW]
├── app/check_config.py        ← refuse to start with bad config                 [NEW]
├── app/core/config.py         ← production safety rules, ENVIRONMENT Literal, pool size [CHANGED]
├── app/db/session.py          ← configurable connection pool                    [CHANGED]
└── tests/unit/test_production_settings.py, test_check_config.py                [NEW]
+ repo root: .github/workflows/tests.yml has a new "docker deploy + smoke test" job
```

## Verified on a real deployment (Docker Desktop)
| Check | Result |
|---|---|
| Image build (multi-stage) | ✅ 325 MB |
| `db` healthy → `migrate` ran both migrations, exit 0 → `api` healthy | ✅ |
| Smoke test (12 checks: health, DB, docs hidden, register/login, CRUD on PostgreSQL…) | ✅ all passed |
| Runs as non-root | ✅ `uid=999(app)` |
| uvicorn is PID 1 with 2 workers | ✅ |
| Graceful stop | ✅ 1 s, both workers ran the lifespan shutdown |
| Data survives `docker compose down` + `up` | ✅ admin could still log in |
| Unsafe config (default secret, SQLite) | ✅ exits in 2 s with a clear error (after a fix, see below) |

## Key concepts

### 1. Multi-stage Dockerfile
```dockerfile
FROM python:3.10-slim AS builder      # stage 1: install packages into /opt/venv
COPY requirements.txt .
RUN pip install -r requirements.txt

FROM python:3.10-slim AS runtime      # stage 2: only the venv + our code
COPY --from=builder /opt/venv /opt/venv
COPY app ./app
```
* The final image contains **no build leftovers** (pip cache and so on), so it's smaller and safer.
* **Layer caching:** requirements are copied and installed **before** the code. Changing your code
  doesn't reinstall packages, so a rebuild takes seconds.
* **`.dockerignore`** keeps `.env`, `deploy.env`, `*.db`, `.venv`, tests and `.git` out of the image.
  ⚠️ Anything copied into an image can be read by anyone who has the image.

### 2. Security in the container
* **Non-root user** (`USER app`): if the app is hacked, the attacker isn't root.
* The database has **no `ports:`** in compose. Only the API can reach it, not the internet.
* Secrets come from **environment variables** at runtime (`deploy.env`), never baked into the image
  and never committed. In the cloud, use a secrets manager (AWS Secrets Manager, Vault, Kubernetes Secrets).

### 3. Pinned dependencies
`requirements.txt` here uses exact versions (`fastapi==0.162.5`), and only what the app needs at **runtime**.
Every build gets the same versions, so you avoid "it broke but we changed nothing".
To upgrade, change a version on purpose, run the tests, then rebuild.

### 4. Workers: using all CPU cores
```
uvicorn app.main:app --workers ${WEB_CONCURRENCY}
PID 1  uvicorn manager  (restarts workers that die)
PID 8  worker 1  ┐ each one: own event loop, own DB connection pool
PID 9  worker 2  ┘
```
* One Python process uses **one CPU core**. Workers = processes. A common start is `workers = CPU cores`.
* **Every worker has its own DB pool:** connections = `workers × (DB_POOL_SIZE + DB_MAX_OVERFLOW)`.
  2 × (5 + 10) = 30. Keep this below PostgreSQL's `max_connections` (default 100).
* In-memory things (`app.state`, caches, rate-limit counters) are **per worker**, not shared.
  Use Redis or the database for shared state.
* Gunicorn + `uvicorn.workers.UvicornWorker` is the older, still common alternative. Today
  `uvicorn --workers` does the same job. In Kubernetes, you often run **1 worker per container** and scale by adding containers.

### 5. PID 1 and graceful shutdown
```dockerfile
CMD ["sh", "-c", "python -m app.check_config && exec uvicorn ..."]
```
On deploy or stop, Docker sends **SIGTERM** to PID 1. `exec` replaces the shell with uvicorn, so
uvicorn receives it, finishes the requests in progress and runs the lifespan shutdown (it closes the HTTP
client and the DB pool). Without `exec`, the shell ignores SIGTERM and Docker **kills everything after 10 s**,
cutting off users' requests mid-way.

### 6. Migrations as a separate one-off step
```yaml
migrate:  command: ["alembic", "upgrade", "head"]      # runs once, exits
api:      depends_on: { migrate: { condition: service_completed_successfully } }
```
* The API **never starts on an old schema**.
* It runs **once**, not once per worker. If 4 workers each ran migrations at startup, they would race each other.
* If a migration fails, the API isn't started, so the old version keeps running.
* Rule for zero-downtime deploys: migrations must work with **both** the old and the new code
  (add the column first, use it in the next release, remove old columns later).

### 7. Health checks
* The Dockerfile's `HEALTHCHECK` calls `/api/v1/health` every 30 s. `docker compose ps` shows `(healthy)`.
* `--wait` in `docker compose up` waits until everything is healthy, which is perfect for CI.
* Load balancers and Kubernetes use the same idea: **liveness** `/health` (restart the container if it fails)
  and **readiness** `/health/db` (stop sending traffic while the database is unreachable).

### 8. Fail fast on bad production config (`config.py`)
With `ENVIRONMENT=production`, the app **refuses to start** if:
the JWT secret is the default or shorter than 32 characters · `DEBUG=true` · the database is SQLite · `CORS_ORIGINS` contains `"*"`.
It reports **all** problems at once. `environment` is a `Literal`, so `ENVIRONMENT=prodution` (a typo) is also an error.

### 🐛 Found by testing the real container: the worker crash loop
The first test of "unsafe config" **never finished**. Each worker crashed with the right error, but the
uvicorn **manager restarted the workers forever**. The container stayed "up (unhealthy)" and the
deployment never failed, so nobody would notice.
**Fix:** `python -m app.check_config` runs **before** uvicorn. It exits with code 1 and the message, so
the container stops and the deploy fails clearly.
Lesson: **test the failure paths of your deployment too**, not only the happy path. CI now checks this on every push.

### 9. Smoke test after every deploy
`python scripts/smoke_test.py http://your-server:8000` runs 12 quick checks against the **running** system:
production mode, docs hidden, demo routes gone, register, login, a write to PostgreSQL, the error format, and security headers.
Exit code 1 means **roll back**. CI runs it against a freshly built stack on every push.

### 10. Behind a load balancer / HTTPS
In production a **reverse proxy** (Nginx, Caddy, Traefik, or a cloud load balancer) sits in front and handles **HTTPS**.
`--proxy-headers` lets the app see the real client IP and `https` from `X-Forwarded-*` headers.
Only trust them (`--forwarded-allow-ips`) when the app is reachable **only** through the proxy.
Once you're on HTTPS, add the `Strict-Transport-Security` header.

## Run it
```powershell
cd C:\Users\hp\Desktop\FastAPI\lesson_09_deployment
copy deploy.env.example deploy.env       # then replace EVERY "CHANGE-ME" with a real secret
python -c "import secrets; print(secrets.token_urlsafe(64))"   # use for JWT_SECRET_KEY

docker compose up -d --build --wait      # build + start everything
# Port 8000 busy? (yours is: rag-helpdesk-api) ->
$env:API_PORT=8001; docker compose up -d --build --wait

docker compose ps                        # all healthy?
docker compose logs -f api               # JSON logs
python scripts/smoke_test.py http://localhost:8001
docker compose exec api python -m app.cli create-superuser admin@example.com "StrongPass123"

docker compose down                      # stop (database kept)
docker compose down -v                   # stop AND DELETE the database
```
Tests (no Docker needed): `pytest` → 115 passed, 1 skipped.

## Deploying to a real server: the path from here
1. **A single VPS** (DigitalOcean, Hetzner, AWS Lightsail): install Docker, copy the repo and `deploy.env`,
   run `docker compose up -d --build --wait`, and put **Caddy** in front for automatic HTTPS.
2. **Managed containers** (AWS ECS/App Runner, Google Cloud Run, Azure Container Apps, Fly.io, Render):
   push the image to a registry, use a **managed PostgreSQL**, put secrets in the platform's secret store,
   and run `alembic upgrade head` as a release or pre-deploy job.
3. **Kubernetes**: Deployment (the api), Job (migrate), Service + Ingress (HTTPS), liveness and readiness probes
   on `/health` and `/health/db`, Secrets for the config.
Use **managed backups** for PostgreSQL. Your data matters more than your code.

## Key notes to remember
* Use multi-stage images, a non-root user, `.dockerignore`, and pinned dependencies.
* Secrets come from the environment and are **never** in the image or in git.
* Run migrations **once, before** the new API starts, as a separate step.
* Workers = processes, and each has its own DB pool and memory. Watch the total number of DB connections.
* `exec` makes uvicorn PID 1 for a graceful shutdown on SIGTERM.
* Health checks, `--wait` and a smoke test after every deploy.
* **Fail fast** on bad config, and test that the failure really stops the deploy.

## Practice tasks
1. Add a **Caddy** service to `docker-compose.yml` in front of `api` (only Caddy publishes a port),
   and add `Strict-Transport-Security` once you have HTTPS.
2. Add a `backup` service that runs `pg_dump` every night into a mounted folder, then practise **restoring** it.
3. Push the image to **GitHub Container Registry** from CI (on `main` only), tagged with the commit SHA.
4. Change `WEB_CONCURRENCY` to 4 and work out the maximum DB connections. Check with
   `docker compose exec db psql -U items -c "select count(*) from pg_stat_activity"`.

🎓 **Course complete.** You went from `@app.get("/")` to a tested, observable, containerised
API with auth, async, migrations, CI and a real deployment.
Ideas for what's next: rate limiting with Redis, a job queue (ARQ or Celery), refresh tokens,
WebSockets, OpenTelemetry tracing, and Kubernetes.
