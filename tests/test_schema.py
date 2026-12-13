import pytest
from drf_spectacular.generators import SchemaGenerator


@pytest.fixture(scope="module")
def schema():
    return SchemaGenerator().get_schema(request=None, public=True)


def test_swagger_groups_and_access_requirements(schema):
    groups = {
        "Catálogo público": {
            "/api/v1/categories/": ["get"],
            "/api/v1/categories/{slug}/": ["get"],
            "/api/v1/brands/": ["get"],
            "/api/v1/products/": ["get"],
            "/api/v1/products/{slug}/": ["get"],
            "/api/v1/main-promotions/": ["get"],
            "/api/v1/main-promotions/{id}/": ["get"],
        },
        "Autenticación": {
            "/api/v1/auth/register/": ["post"],
            "/api/v1/auth/login/": ["post"],
            "/api/v1/auth/refresh/": ["post"],
            "/api/v1/auth/logout/": ["post"],
        },
        "Carrito": {
            "/api/v1/cart/": ["get"],
            "/api/v1/cart/items/": ["post"],
            "/api/v1/cart/items/{id}/": ["patch", "delete"],
            "/api/v1/cart/clear/": ["delete"],
        },
        "Cuenta del cliente": {
            "/api/v1/auth/me/": ["get", "patch"],
            "/api/v1/checkout/": ["post"],
            "/api/v1/orders/": ["get"],
            "/api/v1/orders/{id}/": ["get"],
        },
    }
    assert [tag["name"] for tag in schema["tags"]] == list(groups)
    documented_operations = set()
    for group, paths in groups.items():
        for path, methods in paths.items():
            for method in methods:
                operation = schema["paths"][path][method]
                documented_operations.add((path, method))
                assert operation["tags"] == [group]
                security = operation.get("security", [])
                if group == "Carrito":
                    assert {"jwtAuth": []} in security and {} in security
                    assert operation["summary"].startswith("[Público / JWT opcional]")
                    assert any(
                        p["name"] == "X-Cart-Token" and p["in"] == "header"
                        for p in operation["parameters"]
                    )
                elif group == "Cuenta del cliente" or path.endswith("/logout/"):
                    assert security == [{"jwtAuth": []}]
                    assert operation["summary"].startswith("[JWT requerido]")
                else:
                    assert not security
                    assert operation["summary"].startswith(("[Público]", "[Sin access JWT]"))

    assert documented_operations == {
        (path, method)
        for path, item in schema["paths"].items()
        for method in item
        if path.startswith("/api/v1/")
    }


def test_swagger_token_inputs_and_checkout_headers(schema):
    paths = schema["paths"]
    refresh = paths["/api/v1/auth/refresh/"]["post"]
    assert "refresh token válido" in refresh["description"]
    assert refresh["requestBody"]["required"]
    logout = paths["/api/v1/auth/logout/"]["post"]
    assert "refresh token propio" in logout["description"]
    assert logout["requestBody"]["required"]
    checkout = paths["/api/v1/checkout/"]["post"]
    assert any(p["name"] == "Idempotency-Key" and p["required"] for p in checkout["parameters"])
    assert schema["components"]["securitySchemes"]["jwtAuth"]["scheme"] == "bearer"
    assert not any(path.startswith("/admin/") for path in paths)
