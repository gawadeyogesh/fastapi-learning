from tests.conftest import API


def create(client, headers, name="Laptop", price=10):
    r = client.post(f"{API}/items", json={"name": name, "price": price}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_health(client):
    assert client.get(f"{API}/health").json()["status"] == "ok"


def test_read_is_public(client, alice):
    item = create(client, alice)
    assert client.get(f"{API}/items").json()["total"] == 1
    assert client.get(f"{API}/items/{item['id']}").status_code == 200


def test_create_requires_login(client):
    assert client.post(f"{API}/items", json={"name": "X", "price": 1}).status_code == 401


def test_owner_is_current_user_not_client_input(client, alice):
    me = client.get(f"{API}/users/me", headers=alice).json()
    r = client.post(f"{API}/items", json={"name": "X", "price": 1, "owner_id": 999}, headers=alice)
    assert r.json()["owner_id"] == me["id"]          # extra field ignored


def test_owner_can_update_and_delete(client, alice):
    item = create(client, alice)
    r = client.patch(f"{API}/items/{item['id']}", json={"price": 20}, headers=alice)
    assert r.status_code == 200 and r.json()["price"] == 20
    assert client.delete(f"{API}/items/{item['id']}", headers=alice).status_code == 204


def test_other_user_gets_403(client, alice, bob):
    item = create(client, alice)
    assert client.patch(f"{API}/items/{item['id']}", json={"price": 1}, headers=bob).status_code == 403
    assert client.delete(f"{API}/items/{item['id']}", headers=bob).status_code == 403


def test_admin_can_modify_anyones_item(client, alice, admin):
    item = create(client, alice)
    assert client.delete(f"{API}/items/{item['id']}", headers=admin).status_code == 204


def test_missing_item_is_404_not_403(client, alice):
    assert client.patch(f"{API}/items/999", json={}, headers=alice).status_code == 404


def test_my_items(client, alice, bob):
    create(client, alice, "a1"); create(client, alice, "a2"); create(client, bob, "b1")
    mine = client.get(f"{API}/items/mine", headers=alice).json()
    assert mine["total"] == 2
    assert {i["name"] for i in mine["items"]} == {"a1", "a2"}
    assert client.get(f"{API}/items/mine").status_code == 401


def test_sorting_and_pagination_still_work(client, alice):
    for n, p in [("b", 3), ("a", 10), ("c", 1)]:
        create(client, alice, n, p)
    assert [i["name"] for i in client.get(f"{API}/items?sort=name").json()["items"]] == ["a", "b", "c"]
    assert client.get(f"{API}/items?sort=owner_id").status_code == 422
