import pytest
from django.contrib.auth.models import Permission
from django.contrib.staticfiles import finders
from django.templatetags.static import static

from apps.catalog.models import ProductVariant
from apps.inventory.models import Inventory, InventoryMovement
from apps.inventory.services.inventory_service import move_stock
from apps.users.models import User

pytestmark = pytest.mark.django_db


def test_admin_uses_surnova_tech_brand_assets(client, admin_user):
    login = client.get("/admin/login/")
    assert login.status_code == 200
    assert static("surnova/logo.svg").encode() in login.content
    assert static("surnova/favicon.ico").encode() in login.content

    client.force_login(admin_user)
    for url in ("/admin/", "/admin/orders/order/"):
        page = client.get(url)
        assert page.status_code == 200
        assert static("surnova/isotipo_transparente.svg").encode() in page.content
        assert static("surnova/favicon.ico").encode() in page.content

    for asset in ("logo.svg", "favicon.ico", "isotipo_transparente.svg"):
        assert finders.find(f"surnova/{asset}")


def test_admin_logout_renders_one_compact_card_and_ends_session(client, admin_user):
    client.force_login(admin_user)
    response = client.post("/admin/logout/")
    assert response.status_code == 200
    content = response.content.decode()
    assert content.count('class="sn-logout-card"') == 1
    assert 'id="page"' not in content
    assert "Sesión cerrada" in content
    assert static("surnova/admin-logout.css") in content
    assert finders.find("surnova/admin-logout.css")
    assert 'href="/admin/login/"' in content
    assert client.get("/admin/").url == "/admin/login/?next=/admin/"


@pytest.mark.parametrize(
    ("next_url", "expected"),
    [
        (None, "/admin/"),
        ("/", "/admin/"),
        ("/accounts/profile/", "/admin/"),
        ("/admin/no-existe/", "/admin/"),
        ("/admin/autocomplete/", "/admin/"),
        ("/api/v1/products/", "/admin/"),
        ("https://example.test/admin/", "/admin/"),
        ("/admin/orders/order/?status__exact=PENDING", "/admin/orders/order/?status__exact=PENDING"),
    ],
)
def test_admin_login_only_redirects_to_admin_pages(client, admin_user, next_url, expected):
    login_url = "/admin/login/" if next_url is None else f"/admin/login/?next={next_url}"
    response = client.post(
        login_url, {"username": admin_user.email, "password": "Testing-admin-983!"}
    )
    assert response.status_code == 302
    assert response.url == expected
    assert "no-store" in response["Cache-Control"]
    assert client.get(response.url).status_code == 200


def test_admin_dashboard_has_mobile_logout_form(client, admin_user):
    client.force_login(admin_user)
    response = client.get("/admin/")
    content = response.content.decode()
    assert 'class="sn-mobile-logout" method="post" action="/admin/logout/"' in content
    assert "Cerrar sesión" in content


def test_dashboard_uses_real_metrics_and_model_permissions(client, admin_user, variant, user):
    client.force_login(admin_user)
    response = client.get("/admin/")
    assert response.status_code == 200
    metrics = {card["label"]: card["value"] for card in response.context["surnova_cards"]}
    assert metrics == {"Productos": 1, "Pedidos pendientes": 0, "Stock bajo": 0, "Clientes": 1}
    Inventory.objects.filter(variant=variant).update(quantity_available=1)
    response = client.get("/admin/")
    assert (
        next(card for card in response.context["surnova_cards"] if card["label"] == "Stock bajo")[
            "value"
        ]
        == 1
    )

    user.is_staff = True
    user.save()
    user.user_permissions.add(
        Permission.objects.get(codename="view_product", content_type__app_label="catalog")
    )
    client.force_login(user)
    restricted = client.get("/admin/")
    assert [card["label"] for card in restricted.context["surnova_cards"]] == ["Productos"]
    assert not restricted.context["surnova_recent_orders"]
    assert b'href="/admin/users/user/"' not in restricted.content
    assert b'href="/admin/orders/order/"' not in restricted.content


def test_product_stock_summary_and_low_stock_filter(client, admin_user, variant):
    extra = ProductVariant.objects.create(
        product=variant.product, sku="SECOND-ACTIVE", name="Grande", price="200.00"
    )
    move_stock(variant_id=extra.pk, movement_type=InventoryMovement.Type.IN, quantity=3)
    client.force_login(admin_user)
    response = client.get("/admin/catalog/product/")
    assert response.status_code == 200
    product = response.context["cl"].result_list[0]
    assert product.stock_amount == 13 and product.min_price == variant.price
    assert product.has_low_stock
    assert b"sn-badge-warning" in response.content
    low = client.get("/admin/inventory/inventory/?low_stock=yes")
    assert list(low.context["cl"].result_list.values_list("variant_id", flat=True)) == [extra.pk]


def test_custom_user_forms_create_and_change_password(client, admin_user):
    client.force_login(admin_user)
    assert client.get("/admin/users/user/add/").status_code == 200
    response = client.post(
        "/admin/users/user/add/",
        {
            "email": "operador@example.test",
            "first_name": "Operador",
            "last_name": "Demo",
            "password1": "Operator-secret-549!",
            "password2": "Operator-secret-549!",
            "usable_password": "true",
            "_save": "Guardar",
        },
    )
    assert response.status_code == 302
    operator = User.objects.get(email="operador@example.test")
    assert operator.check_password("Operator-secret-549!") and not operator.is_superuser
    assert client.get(f"/admin/users/user/{operator.pk}/password/").status_code == 200
