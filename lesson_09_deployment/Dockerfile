# syntax=docker/dockerfile:1
#
# MULTI-STAGE build:
#   stage 1 "builder": install dependencies into a virtualenv (has pip, caches...)
#   stage 2 "runtime": copy ONLY the finished virtualenv + our code
#   -> smaller image, fewer tools for an attacker, faster to pull.
#
# Build:  docker build -t items-api .
# Run:    see docker-compose.yml

ARG PYTHON_VERSION=3.10

# ============================ stage 1: builder ============================
FROM python:${PYTHON_VERSION}-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy requirements FIRST and install, THEN copy the code (stage 2).
# Docker caches each step: changing app code does NOT re-install packages
# -> rebuilds take seconds instead of minutes.
COPY requirements.txt .
RUN pip install -r requirements.txt


# ============================ stage 2: runtime ============================
FROM python:${PYTHON_VERSION}-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    ENVIRONMENT=production \
    LOG_JSON=true \
    WEB_CONCURRENCY=2

# Never run as root inside the container: if the app is hacked, the attacker
# is a powerless user, not root.
RUN groupadd --system app && useradd --system --gid app --no-create-home app

WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY --chown=app:app alembic.ini ./
COPY --chown=app:app alembic ./alembic
COPY --chown=app:app app ./app

USER app
EXPOSE 8000

# Docker checks the app every 30 s; 3 failures in a row -> "unhealthy".
# (python is used because the slim image has no curl)
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4).status == 200 else 1)"

# 1. `python -m app.check_config` stops here (exit 1) if the config is unsafe.
#    Without it, workers crash-loop forever (see app/check_config.py).
# 2. `sh -c` reads $WEB_CONCURRENCY; `exec` then REPLACES the shell
# with uvicorn, so uvicorn is PID 1 and receives SIGTERM directly
# -> graceful shutdown (finish running requests, run lifespan shutdown).
# (Without `exec`, the shell gets SIGTERM, ignores it, and Docker kills
#  everything hard after 10 s.)
#   --workers           several processes = use several CPU cores
#   --proxy-headers     trust X-Forwarded-For/Proto from the load balancer
#   --timeout-graceful-shutdown  max seconds to finish requests on shutdown
CMD ["sh", "-c", "python -m app.check_config && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers ${WEB_CONCURRENCY} --proxy-headers --forwarded-allow-ips='*' --timeout-graceful-shutdown 20 --no-access-log"]
