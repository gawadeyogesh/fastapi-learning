"""
Proving the async concepts with real timings.
"""
import asyncio
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.exchange_service import ExchangeRateService
from tests.conftest import API

N = 5           # concurrent requests
DELAY = 0.5     # seconds each demo endpoint waits


async def timed_burst(client, path: str) -> float:
    start = time.perf_counter()
    responses = await asyncio.gather(*(client.get(f"{API}/demo/{path}") for _ in range(N)))
    assert all(r.status_code == 200 for r in responses)
    return time.perf_counter() - start


@pytest.mark.slow
async def test_async_and_sync_endpoints_run_concurrently(client):
    # 5 requests x 0.5 s -> if they overlap, total is ~0.5 s, not 2.5 s
    assert await timed_burst(client, "async-sleep") < DELAY * 2
    assert await timed_burst(client, "sync-sleep") < DELAY * 2


@pytest.mark.slow
async def test_blocking_call_in_async_def_serialises_everything(client):
    took = await timed_burst(client, "blocking-bad")
    assert took >= DELAY * N * 0.9      # ~2.5 s: requests ran ONE AFTER ANOTHER


@pytest.mark.slow
async def test_gather_runs_outgoing_calls_concurrently():
    """3 slow calls (0.3 s each) with asyncio.gather take ~0.3 s, not ~0.9 s."""
    async def slow_handler(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.3)
        return httpx.Response(200, json={"rates": {request.url.params["to"]: 2.0}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(slow_handler)) as http:
        service = ExchangeRateService(http, "https://rates.test")
        start = time.perf_counter()
        result = await service.convert(10, "USD", ["EUR", "INR", "GBP"])
        took = time.perf_counter() - start

    assert result == {"EUR": 20.0, "INR": 20.0, "GBP": 20.0}
    assert took < 0.6


def test_lifespan_creates_and_closes_http_client():
    """TestClient used as a context manager runs startup + shutdown (lifespan)."""
    with TestClient(app):
        http_client = app.state.http_client
        assert isinstance(http_client, httpx.AsyncClient)
        assert not http_client.is_closed
    assert http_client.is_closed      # closed on shutdown
