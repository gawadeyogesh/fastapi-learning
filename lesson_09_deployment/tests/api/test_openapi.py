"""
CONTRACT tests on the OpenAPI schema (/openapi.json).

Frontend and mobile apps depend on your URLs and JSON shapes. These tests fail
when someone ACCIDENTALLY removes/renames an endpoint or leaks a field -
before the users notice.
"""
from app.main import app

# The public contract. Adding an endpoint = add it here (a conscious decision).
EXPECTED_ROUTES = {
    ("GET", "/api/v1/health"),
    ("GET", "/api/v1/health/db"),
    ("POST", "/api/v1/auth/register"),
    ("POST", "/api/v1/auth/login"),
    ("GET", "/api/v1/users/me"),
    ("GET", "/api/v1/items"),
    ("POST", "/api/v1/items"),
    ("GET", "/api/v1/items/mine"),
    ("GET", "/api/v1/items/{item_id}"),
    ("PATCH", "/api/v1/items/{item_id}"),
    ("DELETE", "/api/v1/items/{item_id}"),
    ("GET", "/api/v1/items/{item_id}/prices"),
    ("GET", "/api/v1/admin/users"),
}


def schema() -> dict:
    return app.openapi()


def test_public_routes_have_not_changed():
    actual = {
        (method.upper(), path)
        for path, operations in schema()["paths"].items()
        if not path.startswith("/api/v1/demo")          # dev-only endpoints
        for method in operations
    }
    assert actual == EXPECTED_ROUTES


def test_error_format_is_documented():
    s = schema()
    assert "ErrorResponse" in s["components"]["schemas"]
    not_found = s["paths"]["/api/v1/items/{item_id}"]["get"]["responses"]["404"]
    assert not_found["content"]["application/json"]["schema"]["$ref"].endswith("/ErrorResponse")


def _refs(node) -> set[str]:
    """All schema names referenced anywhere inside `node` ("$ref": "#/components/schemas/X")."""
    if isinstance(node, dict):
        found = {node["$ref"].rsplit("/", 1)[-1]} if "$ref" in node else set()
        for value in node.values():
            found |= _refs(value)
        return found
    if isinstance(node, list):
        return set().union(*(_refs(v) for v in node)) if node else set()
    return set()


def test_no_response_schema_contains_password_fields():
    """Only REQUEST models may have a password. Nothing we SEND may contain one."""
    s = schema()
    components = s["components"]["schemas"]

    # 1. schemas used directly by responses
    todo = set()
    for operations in s["paths"].values():
        for op in operations.values():
            todo |= _refs(op.get("responses", {}))
    # 2. follow nested references: Page[ItemRead] -> ItemRead, ...
    seen: set[str] = set()
    while todo:
        name = todo.pop()
        if name not in seen:
            seen.add(name)
            todo |= _refs(components.get(name, {}))

    assert {"UserRead", "Token", "ErrorResponse"} <= seen, "test is broken: response schemas not found"
    for name in seen:
        leaked = {p for p in components[name].get("properties", {}) if "password" in p.lower()}
        assert not leaked, f"response schema {name} exposes {leaked}"
    # sanity check: the REQUEST model does have a password (so the check really works)
    assert "password" in components["UserCreate"]["properties"]


def test_every_operation_has_a_summary_and_tag():
    for path, operations in schema()["paths"].items():
        for method, op in operations.items():
            assert op.get("tags"), f"{method.upper()} {path} has no tag"
            assert op.get("summary"), f"{method.upper()} {path} has no summary"
