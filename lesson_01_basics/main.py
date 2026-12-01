"""
LESSON 1 - FastAPI Basics
=========================
Run:   fastapi dev lesson_01_basics/main.py
Open:  http://127.0.0.1:8000/docs   <- interactive Swagger UI (auto-generated!)

Concepts covered:
  1. Creating the app
  2. Path operations (GET / POST / PUT / DELETE)
  3. Path parameters   -> /items/5
  4. Query parameters  -> /items?skip=0&limit=10
  5. Request body with Pydantic models (validation for free)
  6. Response models (control what goes OUT)
  7. Status codes & HTTPException (proper error handling)
"""

from fastapi import FastAPI, HTTPException, Query, Path, status
from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# 1. Create the application
# ---------------------------------------------------------------------------
# title/version/description show up in /docs - always set them in real projects.
app = FastAPI(
    title="Lesson 1 - Items API",
    version="0.1.0",
    description="Learning FastAPI basics the production way.",
)


# ---------------------------------------------------------------------------
# 5 & 6. Pydantic models (schemas)
# ---------------------------------------------------------------------------
# PRODUCTION HABIT: separate models for input (Create/Update) and output (Read).
# This stops clients from setting fields they shouldn't (like `id`) and
# stops you from leaking internal fields in responses.

class ItemCreate(BaseModel):
    """What the client SENDS when creating an item."""
    name: str = Field(min_length=1, max_length=100, examples=["Laptop"])
    price: float = Field(gt=0, description="Must be greater than zero")
    in_stock: bool = True


class ItemUpdate(BaseModel):
    """All fields optional -> partial update (PATCH-style)."""
    name: str | None = Field(default=None, min_length=1, max_length=100)
    price: float | None = Field(default=None, gt=0)
    in_stock: bool | None = None


class ItemRead(BaseModel):
    """What the API RETURNS."""
    id: int
    name: str
    price: float
    in_stock: bool


# ---------------------------------------------------------------------------
# Fake in-memory "database" (we replace this with a real DB in a later lesson)
# ---------------------------------------------------------------------------
fake_db: dict[int, dict] = {}
next_id = 1


# ---------------------------------------------------------------------------
# 2. Simplest possible endpoint
# ---------------------------------------------------------------------------
@app.get("/")
def root():
    return {"message": "Hello, FastAPI!"}


# A health check endpoint - every production service has one
# (load balancers / Kubernetes call it to know if your app is alive).
@app.get("/health", tags=["system"])
def health():
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# 4. Query parameters: /items?skip=0&limit=10
# ---------------------------------------------------------------------------
# Any function arg that is NOT in the path becomes a query parameter.
# Query(...) adds validation: limit can't be 0 or 10_000 -> protects your server.
@app.get("/items", response_model=list[ItemRead], tags=["items"])
def list_items(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=10, ge=1, le=100),
    in_stock: bool | None = None,
):
    items = list(fake_db.values())
    if in_stock is not None:
        items = [i for i in items if i["in_stock"] == in_stock]
    return items[skip : skip + limit]


# ---------------------------------------------------------------------------
# 3. Path parameters: /items/5
# ---------------------------------------------------------------------------
# The type hint `int` means FastAPI converts "5" -> 5, and returns a 422 error
# automatically if someone calls /items/abc.
@app.get("/items/{item_id}", response_model=ItemRead, tags=["items"])
def get_item(item_id: int = Path(ge=1)):
    item = fake_db.get(item_id)
    if item is None:
        # 7. Proper error: correct status code + clear message
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Item {item_id} not found",
        )
    return item


# ---------------------------------------------------------------------------
# POST - create (returns 201 Created, not 200)
# ---------------------------------------------------------------------------
@app.post(
    "/items",
    response_model=ItemRead,
    status_code=status.HTTP_201_CREATED,
    tags=["items"],
)
def create_item(payload: ItemCreate):
    # `payload` is already validated. Bad JSON -> automatic 422 response.
    global next_id
    item = {"id": next_id, **payload.model_dump()}
    fake_db[next_id] = item
    next_id += 1
    return item


# ---------------------------------------------------------------------------
# PATCH - partial update
# ---------------------------------------------------------------------------
@app.patch("/items/{item_id}", response_model=ItemRead, tags=["items"])
def update_item(payload: ItemUpdate, item_id: int = Path(ge=1)):
    item = fake_db.get(item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Item {item_id} not found")
    # exclude_unset=True -> only update fields the client actually sent
    item.update(payload.model_dump(exclude_unset=True))
    return item


# ---------------------------------------------------------------------------
# DELETE - returns 204 No Content (empty body)
# ---------------------------------------------------------------------------
@app.delete("/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["items"])
def delete_item(item_id: int = Path(ge=1)):
    if fake_db.pop(item_id, None) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Item {item_id} not found")
