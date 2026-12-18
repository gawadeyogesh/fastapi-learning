from tests.conftest import API


async def create(client, headers, name="Laptop", price=10):
    r = await client.post(f"{API}/items", json={"name": name, "price": price}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


async def test_health(client):
    assert (await client.get(f"{API}/health")).json()["status"] == "ok"
    assert (await client.get(f"{API}/health/db")).json() == {"database": "ok"}


async def test_read_is_public(client, alice):
    item = await create(client, alice)
    assert (await client.get(f"{API}/items")).json()["total"] == 1
    assert (await client.get(f"{API}/items/{item['id']}")).status_code == 200


async def test_create_requires_login(client):
    assert (await client.post(f"{API}/items", json={"name": "X", "price": 1})).status_code == 401


async def test_owner_can_update_and_delete(client, alice):
    item = await create(client, alice)
    r = await client.patch(f"{API}/items/{item['id']}", json={"price": 20}, headers=alice)
    assert r.status_code == 200 and r.json()["price"] == 20
    assert (await client.delete(f"{API}/items/{item['id']}", headers=alice)).status_code == 204
    assert (await client.get(f"{API}/items/{item['id']}")).status_code == 404


async def test_other_user_gets_403_admin_allowed(client, alice, bob, admin):
    item = await create(client, alice)
    assert (await client.patch(f"{API}/items/{item['id']}", json={"price": 1}, headers=bob)).status_code == 403
    assert (await client.delete(f"{API}/items/{item['id']}", headers=admin)).status_code == 204


async def test_my_items(client, alice, bob):
    await create(client, alice, "a1")
    await create(client, alice, "a2")
    await create(client, bob, "b1")
    mine = (await client.get(f"{API}/items/mine", headers=alice)).json()
    assert mine["total"] == 2


async def test_sorting_and_pagination(client, alice):
    for n, p in [("b", 3), ("a", 10), ("c", 1)]:
        await create(client, alice, n, p)
    names = [i["name"] for i in (await client.get(f"{API}/items?sort=name")).json()["items"]]
    assert names == ["a", "b", "c"]
    assert (await client.get(f"{API}/items?limit=21")).status_code == 422
