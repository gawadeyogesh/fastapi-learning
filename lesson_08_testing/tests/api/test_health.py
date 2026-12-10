"""Health checks, including the "database is down" case."""
from sqlalchemy.exc import OperationalError

from app.db.session import get_db
from app.main import app
from tests.conftest import API


async def test_liveness(client):
    r = await client.get(f"{API}/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


async def test_readiness_ok(client):
    assert (await client.get(f"{API}/health/db")).json() == {"database": "ok"}


async def test_readiness_when_database_is_down(client):
    """A load balancer must see 503, so it stops sending traffic to this instance."""
    class BrokenSession:
        async def execute(self, *args, **kwargs):
            raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    app.dependency_overrides[get_db] = lambda: BrokenSession()
    r = await client.get(f"{API}/health/db")
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "service_unavailable"
    assert "connection refused" not in r.text          # no internal details leaked
