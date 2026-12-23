from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

from apps.orders.models import OrderAddress


def send_order_confirmation(order, recipient):
    context = {
        "order": order,
        "address": order.addresses.get(address_type=OrderAddress.Type.SHIPPING),
        "items": list(order.items.all()),
    }
    template = "orders/email/confirmation"
    message = EmailMultiAlternatives(
        subject=f"SURNOVA · Pedido recibido {order.public_number}",
        body=render_to_string(f"{template}.txt", context),
        to=[recipient],
    )
    message.attach_alternative(render_to_string(f"{template}.html", context), "text/html")
    message.send()
