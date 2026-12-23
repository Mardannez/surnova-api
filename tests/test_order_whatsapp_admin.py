from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import pytest
from django.contrib.auth.models import Permission
from django.urls import reverse

from apps.orders.models import Order
from apps.orders.services.whatsapp_confirmation import normalize_phone

pytestmark = pytest.mark.django_db


@pytest.fixture
def order(customer, filled_cart, address, variant):
    variant.price = Decimal("6490.00")
    variant.save()
    shipping = address["addresses"][0]
    shipping["address_line_2"] = "  Frente al parque  "
    address["addresses"].insert(0, {**shipping, "address_type": "BILLING", "phone": "22220000"})
    address["notes"] = (
        "Nota interna: no compartir\nMétodo de pago elegido: Transferencia bancaria\n"
        "Cuenta bancaria: 12345678"
    )
    response = customer.post(
        "/api/v1/checkout/", address, format="json", HTTP_IDEMPOTENCY_KEY="whatsapp-test"
    )
    assert response.status_code == 201
    order = Order.objects.get(pk=response.json()["id"])
    variant.price = Decimal("15.00")
    variant.name = "Nombre actual"
    variant.save()
    return order


def preview_url(order):
    return reverse("admin:orders_order_whatsapp_confirmation", args=[order.pk])


def test_preview_uses_shipping_and_saved_lines(client, admin_user, order):
    client.force_login(admin_user)
    change_url = reverse("admin:orders_order_change", args=[order.pk])
    detail = client.get(change_url)
    assert preview_url(order) in detail.content.decode()
    assert "Preparar confirmación por WhatsApp" in detail.content.decode()

    preview = client.get(preview_url(order))
    assert preview.status_code == 200
    url = urlsplit(preview.context["whatsapp_url"])
    assert (url.scheme, url.netloc, url.path) == ("https", "wa.me", "/50499990000")
    (message,) = parse_qs(url.query)["text"]
    assert message == preview.context["message"]
    assert (
        f"Hola, Ana López. Somos SURNOVA TECH.\nRecibimos tu pedido {order.public_number}."
        in message
    )
    assert "2 × Camiseta · Mediana — L 12,980.00" in message
    assert "Total: L 12,980.00\nMétodo de pago: Transferencia bancaria\n" in message
    assert "Dirección de envío: Casa 10, Tegucigalpa, Francisco Morazán, Honduras" in message
    assert "Referencia: Frente al parque\n\nCoordinaremos contigo el pago y la entrega" in message
    assert "Nota interna" not in message and "Cuenta bancaria" not in message
    assert 'target="_blank"' in preview.content.decode()
    order.refresh_from_db()
    assert order.status == Order.Status.PENDING
    assert order.status_history.count() == 1


@pytest.mark.parametrize("phone", ["9999-0000", "teléfono inválido", None])
def test_preview_without_reference_or_valid_shipping(client, admin_user, order, phone):
    shipping = order.addresses.filter(address_type="SHIPPING")
    if phone is None:
        shipping.delete()
    else:
        shipping.update(phone=phone, address_line_2="  ")
    Order.objects.filter(pk=order.pk).update(notes="Nota privada")

    client.force_login(admin_user)
    preview = client.get(preview_url(order))
    assert preview.status_code == 200
    content = preview.content.decode()
    assert "Referencia:" not in content and "Método de pago:" not in content
    if phone == "9999-0000":
        assert preview.context["whatsapp_url"].startswith("https://wa.me/50499990000?")
    else:
        assert (
            "formato inválido" in content if phone else "no tiene una dirección de envío" in content
        )
        assert "https://wa.me/" not in content
        assert "disabled>Abrir WhatsApp" in content


def test_preview_requires_change_permission(client, other_user, order):
    other_user.is_staff = True
    other_user.save()
    client.force_login(other_user)
    assert client.get(preview_url(order)).status_code == 403
    permissions = Permission.objects.filter(content_type__app_label="orders")
    other_user.user_permissions.add(permissions.get(codename="view_order"))
    change_url = reverse("admin:orders_order_change", args=[order.pk])
    detail = client.get(change_url)
    assert detail.status_code == 200
    assert preview_url(order) not in detail.content.decode()
    assert client.get(preview_url(order)).status_code == 403
    other_user.user_permissions.add(permissions.get(codename="change_order"))
    assert client.get(preview_url(order)).status_code == 200


def test_preview_omits_free_text_on_payment_line(client, admin_user, order):
    Order.objects.filter(pk=order.pk).update(
        notes="Método de pago elegido: Transferencia bancaria, cuenta 12345678"
    )
    client.force_login(admin_user)
    preview = client.get(preview_url(order))
    assert preview.status_code == 200
    assert "12345678" not in preview.context["message"]


@pytest.mark.parametrize(
    ("phone", "country", "expected"),
    [
        ("9999 0000", "HN", "50499990000"),
        ("504 9999-0000", "HN", "50499990000"),
        ("+504 9999-0000", "HN", "50499990000"),
        ("+1 202-555-0100", "US", "12025550100"),
        ("1 202-555-0100", "US", ""),
        ("99990000", "US", ""),
        ("+504 9999-000", "HN", ""),
        ("+504 9999-0000 ext 2", "HN", ""),
    ],
)
def test_normalize_phone(phone, country, expected):
    assert normalize_phone(phone, country) == expected
