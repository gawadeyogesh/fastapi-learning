"""Run:  pytest lesson_01_basics -v"""
from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_create_get_update_delete():
    # create
    r = client.post("/items", json={"name": "Laptop", "price": 999.5})
    assert r.status_code == 201
    item = r.json()
    assert item["name"] == "Laptop" and item["in_stock"] is True

    # read
    r = client.get(f"/items/{item['id']}")
    assert r.status_code == 200

    # partial update
    r = client.patch(f"/items/{item['id']}", json={"price": 899})
    assert r.json()["price"] == 899 and r.json()["name"] == "Laptop"

    # delete
    assert client.delete(f"/items/{item['id']}").status_code == 204
    assert client.get(f"/items/{item['id']}").status_code == 404


def test_validation_errors():
    # negative price -> 422 Unprocessable Entity (automatic!)
    assert client.post("/items", json={"name": "X", "price": -5}).status_code == 422
    # wrong path type -> 422
    assert client.get("/items/abc").status_code == 422
    # limit too big -> 422
    assert client.get("/items?limit=1000").status_code == 422
