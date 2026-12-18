"""
Dependencies are plain Python functions/classes -> we can unit-test them
directly, without HTTP.
"""
import pytest
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api.deps import PaginationParams, SortParams
from app.core.config import Settings


def test_sort_params_unit():
    sorter = SortParams(allowed={"name", "price"}, default="name")
    assert sorter(None) == ("name", False)
    assert sorter("-price") == ("price", True)
    with pytest.raises(HTTPException) as exc:
        sorter("password")
    assert exc.value.status_code == 422


def test_pagination_unit():
    s = Settings(default_page_size=7, max_page_size=50, _env_file=None)
    assert PaginationParams(settings=s).limit == 7
    with pytest.raises(HTTPException):
        PaginationParams(settings=s, limit=51)


def test_dependency_is_cached_per_request():
    """
    If the SAME dependency is needed several times in ONE request,
    FastAPI calls it only ONCE and reuses the result (use_cache=True default).
    That's why route + get_item_service + get_item_or_404 all share ONE DB session.
    """
    calls = {"n": 0}

    def counter():
        calls["n"] += 1
        return calls["n"]

    def sub_a(v: int = Depends(counter)):
        return v

    def sub_b(v: int = Depends(counter)):
        return v

    demo = FastAPI()

    @demo.get("/")
    def endpoint(a: int = Depends(sub_a), b: int = Depends(sub_b)):
        return {"a": a, "b": b}

    r = TestClient(demo).get("/")
    assert r.json() == {"a": 1, "b": 1}
    assert calls["n"] == 1
