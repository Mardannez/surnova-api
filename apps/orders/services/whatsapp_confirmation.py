import re
from urllib.parse import urlencode

from apps.orders.models import OrderAddress

PAYMENT_PREFIX = "Método de pago elegido:"
# Las notas admiten texto libre. Solo se publican nombres de métodos reconocidos.
PAYMENT_METHODS = {
    "transferencia bancaria": "Transferencia bancaria",
    "depósito bancario": "Depósito bancario",
    "pago contra entrega": "Pago contra entrega",
    "pago mediante enlace": "Pago mediante enlace",
    "efectivo": "Efectivo",
    "tarjeta": "Tarjeta",
}


def shipping_address(order):
    return next(
        (
            address
            for address in order.addresses.all()
            if address.address_type == OrderAddress.Type.SHIPPING
        ),
        None,
    )


def normalize_phone(phone, country):
    compact = re.sub(r"[\s-]+", "", phone)
    if re.fullmatch(r"\+?504[0-9]{8}", compact):
        return compact.removeprefix("+")
    if country == "HN" and re.fullmatch(r"[0-9]{8}", compact):
        return f"504{compact}"
    if re.fullmatch(r"\+[1-9][0-9]{7,14}", compact) and not compact.startswith("+504"):
        return compact[1:]
    return ""


def build_confirmation(order):
    address = shipping_address(order)
    if address is None:
        return {"warning": "El pedido no tiene una dirección de envío registrada."}

    phone = normalize_phone(address.phone, address.country)
    method = next(
        (
            line.strip().removeprefix(PAYMENT_PREFIX).strip()
            for line in order.notes.splitlines()
            if line.strip().startswith(PAYMENT_PREFIX)
        ),
        "",
    )
    payment_label = PAYMENT_METHODS.get(method.casefold())
    country = "Honduras" if address.country == "HN" else address.country
    destination = ", ".join(
        part
        for part in (
            address.address_line_1,
            address.city,
            address.state,
            address.postal_code,
            country,
        )
        if part
    )
    lines = [
        f"Hola, {address.full_name}. Somos SURNOVA TECH.",
        f"Recibimos tu pedido {order.public_number}.",
        "",
    ]
    lines.extend(
        f"{item.quantity} × {item.product_name_snapshot} · "
        f"{item.variant_name_snapshot} — L {item.line_total:,.2f}"
        for item in order.items.all()
    )
    lines.extend(("", f"Total: L {order.total:,.2f}"))
    if payment_label:
        lines.append(f"Método de pago: {payment_label}")
    lines.append(f"Dirección de envío: {destination}")
    if reference := address.address_line_2.strip():
        lines.append(f"Referencia: {reference}")
    lines.extend(("", "Coordinaremos contigo el pago y la entrega por este chat."))
    message = "\n".join(lines)

    return {
        "phone": f"+{phone}" if phone else address.phone,
        "message": message,
        "whatsapp_url": f"https://wa.me/{phone}?{urlencode({'text': message})}" if phone else "",
        "warning": ""
        if phone
        else "El teléfono de la dirección de envío tiene un formato inválido.",
    }
