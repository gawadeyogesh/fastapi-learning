"""
Tests for the external-API endpoint. The real internet is NEVER called:
conftest.py plugs an httpx.MockTransport into the shared HTTP client.
"""
from tests.conftest import API


async def make_item(client, alice, price=100):
    r = await client.post(f"{API}/items", json={"name": "Phone", "price": price}, headers=alice)
    return r.json()["id"]


async def test_convert_multiple_currencies(client, alice, rates_handler):
    item_id = await make_item(client, alice)
    r = await client.get(f"{API}/items/{item_id}/prices?currencies=eur&currencies=INR")
    assert r.status_code == 200, r.text
    assert r.json() == {
        "item_id": item_id,
        "base_currency": "USD",
        "price": 100.0,
        "converted": {"EUR": 90.0, "INR": 8300.0},   # "eur" was upper-cased
    }
    # One outgoing call per currency, sent to the configured base URL
    assert len(rates_handler.calls) == 2
    assert all(str(c.url).startswith("https://rates.test/latest") for c in rates_handler.calls)


async def test_base_currency_needs_no_http_call(client, alice, rates_handler):
    item_id = await make_item(client, alice)
    r = await client.get(f"{API}/items/{item_id}/prices?currencies=USD")
    assert r.json()["converted"] == {"USD": 100.0}
    assert rates_handler.calls == []


async def test_duplicates_removed(client, alice, rates_handler):
    item_id = await make_item(client, alice)
    await client.get(f"{API}/items/{item_id}/prices?currencies=EUR&currencies=eur")
    assert len(rates_handler.calls) == 1


async def test_currency_validation(client, alice):
    item_id = await make_item(client, alice)
    assert (await client.get(f"{API}/items/{item_id}/prices")).status_code == 422                    # none
    assert (await client.get(f"{API}/items/{item_id}/prices?currencies=EURO")).status_code == 422    # 4 letters
    six = "&".join(f"currencies={c}" for c in ["EUR", "INR", "GBP", "JPY", "CHF", "CAD"])
    assert (await client.get(f"{API}/items/{item_id}/prices?{six}")).status_code == 422              # > 5


async def test_upstream_error_returns_502(client, alice, rates_handler):
    item_id = await make_item(client, alice)
    rates_handler.behaviour = "error"
    r = await client.get(f"{API}/items/{item_id}/prices?currencies=EUR")
    assert r.status_code == 502


async def test_unknown_currency_returns_502(client, alice):
    item_id = await make_item(client, alice)
    r = await client.get(f"{API}/items/{item_id}/prices?currencies=XYZ")
    assert r.status_code == 502


async def test_upstream_timeout_returns_504(client, alice, rates_handler):
    item_id = await make_item(client, alice)
    rates_handler.behaviour = "timeout"
    r = await client.get(f"{API}/items/{item_id}/prices?currencies=EUR")
    assert r.status_code == 504


async def test_missing_item_404_before_calling_api(client, rates_handler):
    r = await client.get(f"{API}/items/999/prices?currencies=EUR")
    assert r.status_code == 404
    assert rates_handler.calls == []
