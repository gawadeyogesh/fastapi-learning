import logging
import re

from app.core.config import get_settings
from tests.conftest import API


# ---------------- request id ----------------
async def test_request_id_generated(client):
    r = await client.get(f"{API}/health")
    assert re.fullmatch(r"[0-9a-f]{32}", r.headers["X-Request-ID"])


async def test_request_id_unique_per_request(client):
    ids = {(await client.get(f"{API}/health")).headers["X-Request-ID"] for _ in range(5)}
    assert len(ids) == 5


async def test_client_request_id_is_reused(client):
    # e.g. a gateway / frontend already created an id -> keep it, so logs of
    # ALL services for this request share one id
    r = await client.get(f"{API}/health", headers={"X-Request-ID": "frontend-abc.123"})
    assert r.headers["X-Request-ID"] == "frontend-abc.123"


async def test_unsafe_client_request_id_is_replaced(client):
    for bad in ["has space", "x" * 65, "new\\nline", "<script>"]:
        r = await client.get(f"{API}/health", headers={"X-Request-ID": bad})
        assert r.headers["X-Request-ID"] != bad


# ---------------- timing + security headers ----------------
async def test_server_timing_header(client):
    r = await client.get(f"{API}/health")
    assert re.fullmatch(r"app;dur=\d+(\.\d+)?", r.headers["Server-Timing"])


async def test_security_headers(client):
    r = await client.get(f"{API}/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["Referrer-Policy"] == "no-referrer"


# ---------------- access log ----------------
async def test_access_log_line(client, caplog):
    with caplog.at_level(logging.INFO, logger="app.access"):
        r = await client.get(f"{API}/items/999")
    record = next(rec for rec in caplog.records if rec.name == "app.access")
    assert record.levelno == logging.WARNING           # 4xx -> WARNING
    assert record.method == "GET"
    assert record.path == f"{API}/items/999"
    assert record.status == 404
    assert record.duration_ms >= 0
    assert record.request_id == r.headers["X-Request-ID"]


async def test_route_logs_carry_request_id(client, caplog):
    """Logs written INSIDE the request (here by the error handler) get the same id."""
    with caplog.at_level(logging.INFO):
        r = await client.get(f"{API}/items/999")
    error_log = next(rec for rec in caplog.records if rec.name == "app.errors")
    assert error_log.request_id == r.headers["X-Request-ID"]


# ---------------- CORS ----------------
async def test_cors_preflight_allowed_origin(client):
    origin = get_settings().cors_origins[0]
    r = await client.options(
        f"{API}/items",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Authorization, Content-Type",
        },
    )
    assert r.status_code == 200
    assert r.headers["Access-Control-Allow-Origin"] == origin


async def test_cors_unknown_origin_not_allowed(client):
    r = await client.options(
        f"{API}/items",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert "Access-Control-Allow-Origin" not in r.headers


async def test_cors_exposes_request_id(client):
    origin = get_settings().cors_origins[0]
    r = await client.get(f"{API}/health", headers={"Origin": origin})
    assert r.headers["Access-Control-Allow-Origin"] == origin
    assert "x-request-id" in r.headers["Access-Control-Expose-Headers"].lower()
