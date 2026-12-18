"""
Every error must have the SAME shape:
    {"error": {"code": ..., "message": ..., "details": ..., "request_id": ...}}
"""
import logging

from tests.conftest import API, PASSWORD


def assert_error(r, status: int, code: str) -> dict:
    assert r.status_code == status, r.text
    body = r.json()
    assert set(body) == {"error"}
    err = body["error"]
    assert set(err) == {"code", "message", "details", "request_id"}
    assert err["code"] == code
    # the request id in the body is the same one as in the response header
    assert err["request_id"] == r.headers["X-Request-ID"]
    return err


# ---------------- AppError subclasses ----------------
async def test_item_not_found(client):
    err = assert_error(await client.get(f"{API}/items/999"), 404, "item_not_found")
    assert err["message"] == "Item 999 not found"
    assert err["details"] == {"item_id": 999}


async def test_conflict(client):
    body = {"email": "c@example.com", "password": PASSWORD}
    await client.post(f"{API}/auth/register", json=body)
    assert_error(await client.post(f"{API}/auth/register", json=body), 409, "email_already_registered")


async def test_permission_denied(client, alice, bob):
    r = await client.post(f"{API}/items", json={"name": "X", "price": 1}, headers=alice)
    err = assert_error(
        await client.delete(f"{API}/items/{r.json()['id']}", headers=bob), 403, "permission_denied"
    )
    assert err["message"] == "You do not own this item"


async def test_bad_token_keeps_www_authenticate_header(client):
    r = await client.get(f"{API}/users/me", headers={"Authorization": "Bearer nope"})
    assert_error(r, 401, "not_authenticated")
    assert r.headers["WWW-Authenticate"] == "Bearer"


async def test_upstream_errors(client, alice, rates_handler):
    r = await client.post(f"{API}/items", json={"name": "X", "price": 1}, headers=alice)
    url = f"{API}/items/{r.json()['id']}/prices?currencies=EUR"
    rates_handler.behaviour = "error"
    assert_error(await client.get(url), 502, "exchange_rate_unavailable")
    rates_handler.behaviour = "timeout"
    assert_error(await client.get(url), 504, "exchange_rate_timeout")


# ---------------- HTTPException from FastAPI / Starlette ----------------
async def test_missing_token_from_oauth2_scheme(client):
    r = await client.get(f"{API}/users/me")          # OAuth2PasswordBearer raises HTTPException
    assert_error(r, 401, "not_authenticated")


async def test_unknown_url(client):
    assert_error(await client.get("/no/such/page"), 404, "not_found")


async def test_wrong_method(client):
    assert_error(await client.put(f"{API}/items"), 405, "method_not_allowed")


async def test_http_exception_from_dependency(client):
    err = assert_error(await client.get(f"{API}/items?sort=password"), 422, "validation_error")
    assert "Allowed" in err["message"]


# ---------------- validation errors ----------------
async def test_validation_error_lists_fields(client):
    r = await client.post(f"{API}/auth/register", json={"email": "bad", "password": "short"})
    err = assert_error(r, 422, "validation_error")
    fields = {d["field"] for d in err["details"]}
    assert fields == {"body.email", "body.password"}


async def test_validation_error_never_echoes_input(client):
    secret = "my-real-password-but-too-long-" + "x" * 120
    r = await client.post(f"{API}/auth/register", json={"email": "a@b.com", "password": secret})
    assert r.status_code == 422
    assert secret not in r.text          # FastAPI's default 422 WOULD include it


# ---------------- unhandled bugs ----------------
async def test_unhandled_exception_is_generic_500(client, caplog):
    with caplog.at_level(logging.ERROR, logger="app.errors"):
        r = await client.get(f"{API}/demo/crash")
    err = assert_error(r, 500, "internal_error")
    assert err["message"] == "Internal server error"
    assert "SuperSecret" not in r.text                 # nothing internal leaked

    # ...but developers get the full story in the logs
    record = next(rec for rec in caplog.records if rec.name == "app.errors")
    assert record.exc_info is not None                 # stack trace logged
    assert "SuperSecret" in str(record.exc_info[1])
    assert record.request_id == err["request_id"]      # log line linked to the response
