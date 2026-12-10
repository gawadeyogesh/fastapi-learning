API = "/api/v1"


def test_health(client):
    assert client.get(f"{API}/health").json()["status"] == "ok"
    assert client.get(f"{API}/health/db").json() == {"database": "ok"}


def test_crud_flow(client):
    r = client.post(f"{API}/items", json={"name": "Laptop", "price": 999.99})
    assert r.status_code == 201
    body = r.json()
    item_id = body["id"]
    assert body["price"] == 999.99
    assert "created_at" in body and "updated_at" in body

    assert client.get(f"{API}/items/{item_id}").json()["name"] == "Laptop"

    r = client.patch(f"{API}/items/{item_id}", json={"in_stock": False})
    assert r.json()["in_stock"] is False

    assert client.get(f"{API}/items?in_stock=false").json()[0]["id"] == item_id

    assert client.delete(f"{API}/items/{item_id}").status_code == 204
    assert client.get(f"{API}/items/{item_id}").status_code == 404


def test_pagination_in_db(client):
    for i in range(15):
        client.post(f"{API}/items", json={"name": f"item{i}", "price": 1})
    page1 = client.get(f"{API}/items?limit=10").json()
    page2 = client.get(f"{API}/items?skip=10&limit=10").json()
    assert len(page1) == 10 and len(page2) == 5
    assert page2[0]["name"] == "item10"


def test_tests_are_isolated(client):
    assert client.get(f"{API}/items").json() == []
