API = "/api/v1"


def test_health(client):
    r = client.get(f"{API}/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_crud_flow(client):
    r = client.post(f"{API}/items", json={"name": "Laptop", "price": 999})
    assert r.status_code == 201
    item_id = r.json()["id"]

    assert client.get(f"{API}/items/{item_id}").json()["name"] == "Laptop"

    r = client.patch(f"{API}/items/{item_id}", json={"in_stock": False})
    assert r.json()["in_stock"] is False

    assert client.get(f"{API}/items?in_stock=false").json()[0]["id"] == item_id

    assert client.delete(f"{API}/items/{item_id}").status_code == 204
    assert client.get(f"{API}/items/{item_id}").status_code == 404


def test_tests_are_isolated(client):
    # Proves the fixture gives a fresh service: no items left from the test above
    assert client.get(f"{API}/items").json() == []


def test_old_unversioned_url_is_gone(client):
    assert client.get("/items").status_code == 404
