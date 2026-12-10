API = "/api/v1"


def make_items(client, auth_headers, specs):
    for name, price in specs:
        r = client.post(f"{API}/items", json={"name": name, "price": price}, headers=auth_headers)
        assert r.status_code == 201


def test_health(client):
    assert client.get(f"{API}/health").json()["status"] == "ok"
    assert client.get(f"{API}/health/db").json() == {"database": "ok"}


def test_crud_flow(client, auth_headers):
    r = client.post(f"{API}/items", json={"name": "Laptop", "price": 999.99}, headers=auth_headers)
    assert r.status_code == 201
    item_id = r.json()["id"]

    assert client.get(f"{API}/items/{item_id}").json()["name"] == "Laptop"

    r = client.patch(f"{API}/items/{item_id}", json={"in_stock": False}, headers=auth_headers)
    assert r.json()["in_stock"] is False

    assert client.delete(f"{API}/items/{item_id}", headers=auth_headers).status_code == 204
    assert client.get(f"{API}/items/{item_id}").status_code == 404


# ---------------- guard dependency ----------------
def test_write_requires_api_key(client):
    body = {"name": "X", "price": 1}
    assert client.post(f"{API}/items", json=body).status_code == 401
    assert client.post(f"{API}/items", json=body, headers={"X-API-Key": "wrong"}).status_code == 401


def test_read_is_public(client):
    assert client.get(f"{API}/items").status_code == 200


def test_404_from_load_dependency(client, auth_headers):
    assert client.get(f"{API}/items/999").status_code == 404
    assert client.patch(f"{API}/items/999", json={}, headers=auth_headers).status_code == 404
    assert client.delete(f"{API}/items/999", headers=auth_headers).status_code == 404


# ---------------- pagination class dependency ----------------
def test_page_response_and_default_size(client, auth_headers):
    make_items(client, auth_headers, [(f"item{i}", 1) for i in range(7)])
    body = client.get(f"{API}/items").json()
    assert body["total"] == 7
    assert body["limit"] == 5                 # default_page_size from test settings
    assert len(body["items"]) == 5

    body = client.get(f"{API}/items?skip=5").json()
    assert [i["name"] for i in body["items"]] == ["item5", "item6"]


def test_max_page_size_from_settings(client):
    assert client.get(f"{API}/items?limit=20").status_code == 200
    assert client.get(f"{API}/items?limit=21").status_code == 422


# ---------------- parameterized sort dependency ----------------
def test_sorting(client, auth_headers):
    make_items(client, auth_headers, [("banana", 3), ("apple", 10), ("cherry", 1)])

    names = [i["name"] for i in client.get(f"{API}/items?sort=name").json()["items"]]
    assert names == ["apple", "banana", "cherry"]

    prices = [i["price"] for i in client.get(f"{API}/items?sort=-price").json()["items"]]
    assert prices == [10, 3, 1]


def test_sort_whitelist(client):
    r = client.get(f"{API}/items?sort=__class__")
    assert r.status_code == 422
    assert "Allowed" in r.json()["detail"]


def test_filter_and_total_together(client, auth_headers):
    make_items(client, auth_headers, [("a", 1), ("b", 1), ("c", 1)])
    client.patch(f"{API}/items/1", json={"in_stock": False}, headers=auth_headers)
    body = client.get(f"{API}/items?in_stock=true").json()
    assert body["total"] == 2
