"""
SMOKE TEST: quick checks against a RUNNING deployment (after every deploy).

    python scripts/smoke_test.py http://localhost:8000

Exit code 0 = deployment works, 1 = something is broken (CI/CD can roll back).
"""
import secrets
import sys

import httpx

base = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")
api = f"{base}/api/v1"
failures = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global failures
    failures += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {name}{'  - ' + detail if detail and not ok else ''}")


with httpx.Client(timeout=10) as c:
    r = c.get(f"{api}/health")
    check("liveness /health", r.status_code == 200, r.text)
    check("runs in production mode", r.json().get("environment") == "production", r.text)
    check("database reachable /health/db", c.get(f"{api}/health/db").status_code == 200)
    check("docs hidden in production", c.get(f"{base}/docs").status_code == 404)
    check("demo endpoints not mounted", c.get(f"{api}/demo/crash").status_code == 404)

    email, password = f"smoke-{secrets.token_hex(4)}@example.com", "SmokeTest123!"
    check("register", c.post(f"{api}/auth/register", json={"email": email, "password": password}).status_code == 201)
    r = c.post(f"{api}/auth/login", data={"username": email, "password": password})
    check("login", r.status_code == 200, r.text)
    headers = {"Authorization": f"Bearer {r.json().get('access_token', '')}"}

    r = c.post(f"{api}/items", json={"name": "Smoke item", "price": 1}, headers=headers)
    check("create item (write to PostgreSQL)", r.status_code == 201, r.text)
    item_id = r.json().get("id")
    check("read item back", c.get(f"{api}/items/{item_id}").status_code == 200)
    check("delete item", c.delete(f"{api}/items/{item_id}", headers=headers).status_code == 204)

    r = c.get(f"{api}/items/999999")
    check("errors use JSON format + request id", r.json().get("error", {}).get("request_id") == r.headers.get("x-request-id"))
    check("security headers present", r.headers.get("x-content-type-options") == "nosniff")

print(f"\n{'ALL CHECKS PASSED' if not failures else f'{failures} CHECK(S) FAILED'}")
sys.exit(1 if failures else 0)
